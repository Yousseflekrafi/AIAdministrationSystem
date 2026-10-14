"""Who may message whom. The server is the only authority on this.

- staff:   a super admin with another platform staff member (super admin or
           platform developer). Two platform developers cannot open a staff chat.
- support: a super admin with the owner of a company, scoped to that company.
- company: two members of the same (active) company, any roles.

Deleted or deactivated accounts can't take part. Rules are re-checked on every
message, so a chat closes if, say, the owner loses the owner role.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.messaging.models import ConversationKind
from app.organizations.models import Organization, OrganizationMember, OrganizationStatus
from app.permissions.platform import PlatformRole
from app.permissions.roles import OrgRole
from app.users.models import User


@dataclass(frozen=True)
class Pairing:
    kind: ConversationKind
    organization_id: uuid.UUID | None


def usable(user: User) -> bool:
    return user.is_active and user.deleted_at is None


async def _role_in(
    db: AsyncSession, user_id: uuid.UUID, organization_id: uuid.UUID
) -> OrgRole | None:
    return await db.scalar(
        select(OrganizationMember.role).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
        )
    )


async def resolve_pairing(
    db: AsyncSession, me: User, other: User, organization_id: uuid.UUID | None
) -> Pairing | None:
    """The conversation kind these two users may have, or None if not allowed."""
    if me.id == other.id or not usable(me) or not usable(other):
        return None
    me_super = me.platform_role is PlatformRole.SUPER_ADMIN
    other_super = other.platform_role is PlatformRole.SUPER_ADMIN

    if organization_id is None:
        # Staff: at least one super admin, both platform staff.
        if (
            (me_super or other_super)
            and me.platform_role is not None
            and other.platform_role is not None
        ):
            return Pairing(ConversationKind.STAFF, None)
        return None

    org = await db.get(Organization, organization_id)
    if org is None:
        return None
    if me_super or other_super:
        # Support: the non-staff side must own the company. Works even while the
        # company is suspended, so owners can still reach support.
        customer = other if me_super else me
        if (
            customer.platform_role is None
            and await _role_in(db, customer.id, org.id) is OrgRole.OWNER
        ):
            return Pairing(ConversationKind.SUPPORT, org.id)
        return None
    if org.status is OrganizationStatus.SUSPENDED:
        return None
    if await _role_in(db, me.id, org.id) and await _role_in(db, other.id, org.id):
        return Pairing(ConversationKind.COMPANY, org.id)
    return None
