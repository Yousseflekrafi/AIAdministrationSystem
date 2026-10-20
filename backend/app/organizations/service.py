import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import ClientInfo
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.text import slugify
from app.organizations.dependencies import OrgContext
from app.organizations.models import Organization, OrganizationMember
from app.permissions.roles import ROLE_RANK, OrgRole
from app.plans import service as plans
from app.users.models import User


async def create_organization(
    db: AsyncSession, user: User, *, name: str, slug: str | None, client: ClientInfo
) -> tuple[Organization, OrganizationMember]:
    base = slug or slugify(name)
    candidate = base
    if slug is None:
        # Auto-generated slugs get a numeric suffix on collision; explicit ones conflict.
        n = 1
        while await db.scalar(select(Organization.id).where(Organization.slug == candidate)):
            n += 1
            candidate = f"{base}-{n}"
    org = Organization(name=name, slug=candidate, plan=get_settings().default_plan)
    db.add(org)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("This organization slug is already taken.", code="SLUG_TAKEN") from exc
    member = OrganizationMember(organization_id=org.id, user_id=user.id, role=OrgRole.OWNER)
    db.add(member)
    record_audit(
        db,
        action="organization.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        organization_id=org.id,
        resource_type="organization",
        resource_id=org.id,
        client=client,
    )
    await db.commit()
    return org, member


async def list_user_organizations(
    db: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Organization, OrganizationMember]]:
    rows = await db.execute(
        select(Organization, OrganizationMember)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(Organization.name)
    )
    return [(o, m) for o, m in rows.all()]


async def list_members(db: AsyncSession, organization_id: uuid.UUID) -> list[OrganizationMember]:
    result = await db.scalars(
        select(OrganizationMember)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == organization_id, User.deleted_at.is_(None))
        .options(selectinload(OrganizationMember.user))
        .order_by(OrganizationMember.created_at)
    )
    return list(result)


def _ensure_can_assign(
    ctx: OrgContext, target_role: OrgRole, current_role: OrgRole | None = None
) -> None:
    """Prevent privilege escalation: you can only grant or change roles below your own,
    except owners, who may manage everything (including other owners)."""
    if ctx.role is OrgRole.OWNER:
        return
    my_rank = ROLE_RANK[ctx.role]
    if ROLE_RANK[target_role] >= my_rank or (current_role and ROLE_RANK[current_role] >= my_rank):
        raise PermissionDeniedError(
            "You cannot assign or modify a role equal to or above your own."
        )


async def _owner_count(db: AsyncSession, organization_id: uuid.UUID) -> int:
    return int(
        await db.scalar(
            select(func.count())
            .select_from(OrganizationMember)
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.role == OrgRole.OWNER,
            )
        )
        or 0
    )


async def add_member(
    db: AsyncSession, ctx: OrgContext, *, email: str, role: OrgRole, client: ClientInfo
) -> OrganizationMember:
    _ensure_can_assign(ctx, role)
    await plans.enforce(db, ctx.organization, "members")
    user = await db.scalar(
        select(User).where(User.email == email.lower(), User.deleted_at.is_(None))
    )
    if user is None:
        # Invitations for users without an account arrive with the notifications module.
        raise NotFoundError("No AAP account exists for this email.", code="USER_NOT_FOUND")
    existing = await db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.organization.id,
            OrganizationMember.user_id == user.id,
        )
    )
    if existing:
        raise ConflictError("This user is already a member.", code="ALREADY_MEMBER")
    member = OrganizationMember(organization_id=ctx.organization.id, user_id=user.id, role=role)
    member.user = user
    db.add(member)
    await db.flush()
    record_audit(
        db,
        action="organization.member_add",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="organization_member",
        resource_id=member.id,
        client=client,
        details={"role": role.value, "user_id": str(user.id)},
    )
    await db.commit()
    return member


async def _get_member(
    db: AsyncSession, ctx: OrgContext, member_id: uuid.UUID
) -> OrganizationMember:
    member = await db.scalar(
        select(OrganizationMember)
        .where(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == ctx.organization.id,
        )
        .options(selectinload(OrganizationMember.user))
    )
    if member is None:
        raise NotFoundError("Member not found.")
    return member


async def update_member_role(
    db: AsyncSession, ctx: OrgContext, member_id: uuid.UUID, role: OrgRole, *, client: ClientInfo
) -> OrganizationMember:
    member = await _get_member(db, ctx, member_id)
    _ensure_can_assign(ctx, role, member.role)
    if (
        member.role is OrgRole.OWNER
        and role is not OrgRole.OWNER
        and await _owner_count(db, ctx.organization.id) <= 1
    ):
        raise ConflictError("An organization must keep at least one owner.", code="LAST_OWNER")
    previous = member.role
    member.role = role
    record_audit(
        db,
        action="organization.member_role_change",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="organization_member",
        resource_id=member.id,
        client=client,
        details={"from": previous.value, "to": role.value},
    )
    await db.commit()
    return member


async def remove_member(
    db: AsyncSession, ctx: OrgContext, member_id: uuid.UUID, *, client: ClientInfo
) -> None:
    member = await _get_member(db, ctx, member_id)
    is_self = member.user_id == ctx.current.user.id
    if not is_self:
        _ensure_can_assign(ctx, member.role, member.role)
    if member.role is OrgRole.OWNER and await _owner_count(db, ctx.organization.id) <= 1:
        raise ConflictError("An organization must keep at least one owner.", code="LAST_OWNER")
    await db.delete(member)
    record_audit(
        db,
        action="organization.member_remove",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="organization_member",
        resource_id=member_id,
        client=client,
        details={"user_id": str(member.user_id), "self": is_self},
    )
    await db.commit()
