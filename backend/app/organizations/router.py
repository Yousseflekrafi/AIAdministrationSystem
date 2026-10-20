import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser, get_current_user
from app.core.client_info import get_client_info
from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.organizations import service
from app.organizations.dependencies import OrgContext, get_org_context, require_org_permission
from app.organizations.models import Organization, OrganizationMember
from app.organizations.schemas import (
    MemberAdd,
    MemberOut,
    MemberUpdate,
    OrganizationCreate,
    OrganizationOut,
    OrganizationSecurityUpdate,
    OrganizationUpdate,
)
from app.permissions.roles import Permission, permissions_for

router = APIRouter(prefix="/organizations", tags=["organizations"])


def _org_out(org: Organization, member: OrganizationMember) -> OrganizationOut:
    return OrganizationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        status=org.status,
        role=member.role,
        permissions=permissions_for(member.role),
        created_at=org.created_at,
        require_two_factor=org.require_two_factor,
        plan=org.plan,
    )


def _member_out(m: OrganizationMember) -> MemberOut:
    return MemberOut(
        id=m.id,
        user_id=m.user_id,
        email=m.user.email,
        full_name=m.user.full_name,
        role=m.role,
        created_at=m.created_at,
    )


@router.get("", response_model=list[OrganizationOut])
async def list_organizations(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[OrganizationOut]:
    return [_org_out(o, m) for o, m in await service.list_user_organizations(db, current.user.id)]


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
async def create_organization(
    body: OrganizationCreate,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationOut:
    org, member = await service.create_organization(
        db, current.user, name=body.name, slug=body.slug, client=get_client_info(request)
    )
    return _org_out(org, member)


@router.get("/{organization_id}", response_model=OrganizationOut)
async def get_organization(ctx: OrgContext = Depends(get_org_context)) -> OrganizationOut:
    return _org_out(ctx.organization, ctx.membership)


@router.patch("/{organization_id}", response_model=OrganizationOut)
async def update_organization(
    body: OrganizationUpdate,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_UPDATE)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationOut:
    ctx.organization.name = body.name
    record_audit(
        db,
        action="organization.update",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="organization",
        resource_id=ctx.organization.id,
        client=get_client_info(request),
    )
    await db.commit()
    return _org_out(ctx.organization, ctx.membership)


@router.put("/{organization_id}/security", response_model=OrganizationOut)
async def update_organization_security(
    body: OrganizationSecurityUpdate,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_UPDATE)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationOut:
    """Require two-factor authentication for every member of the organization."""
    if body.require_two_factor and not ctx.current.user.two_factor_enabled:
        # Otherwise the person turning it on would lock themselves out.
        raise ConflictError(
            "Turn on two-factor authentication for your own account first.",
            code="TWO_FACTOR_REQUIRED",
        )
    ctx.organization.require_two_factor = body.require_two_factor
    record_audit(
        db,
        action="organization.security_update",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="organization",
        resource_id=ctx.organization.id,
        client=get_client_info(request),
        details={"require_two_factor": body.require_two_factor},
    )
    await db.commit()
    return _org_out(ctx.organization, ctx.membership)


@router.get("/{organization_id}/members", response_model=list[MemberOut])
async def list_members(
    ctx: OrgContext = Depends(require_org_permission(Permission.MEMBERS_READ)),
    db: AsyncSession = Depends(get_db),
) -> list[MemberOut]:
    return [_member_out(m) for m in await service.list_members(db, ctx.organization.id)]


@router.post(
    "/{organization_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED
)
async def add_member(
    body: MemberAdd,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.MEMBERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> MemberOut:
    member = await service.add_member(
        db, ctx, email=body.email, role=body.role, client=get_client_info(request)
    )
    return _member_out(member)


@router.patch("/{organization_id}/members/{member_id}", response_model=MemberOut)
async def update_member(
    member_id: uuid.UUID,
    body: MemberUpdate,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.MEMBERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> MemberOut:
    member = await service.update_member_role(
        db, ctx, member_id, body.role, client=get_client_info(request)
    )
    return _member_out(member)


@router.delete("/{organization_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    member_id: uuid.UUID,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    # Any member may leave; removing someone else requires members.manage.
    if member_id != ctx.membership.id:
        ctx.require(Permission.MEMBERS_MANAGE)
    await service.remove_member(db, ctx, member_id, client=get_client_info(request))
