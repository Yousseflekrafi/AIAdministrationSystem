"""Tenant context resolution.

Every organization-scoped request resolves the caller's membership first. Callers
who are not members get NOT_FOUND (not PERMISSION_DENIED) so organization IDs from
other tenants cannot be probed.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.database import get_db
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.organizations.models import Organization, OrganizationMember, OrganizationStatus
from app.permissions.roles import OrgRole, Permission, has_permission


@dataclass(frozen=True)
class OrgContext:
    current: CurrentUser
    organization: Organization
    membership: OrganizationMember

    @property
    def role(self) -> OrgRole:
        return self.membership.role

    def require(self, permission: Permission) -> None:
        if not has_permission(self.role, permission):
            raise PermissionDeniedError()


async def load_org_context(
    db: AsyncSession, current: CurrentUser, organization_id: uuid.UUID
) -> OrgContext:
    row = (
        await db.execute(
            select(Organization, OrganizationMember)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(
                Organization.id == organization_id, OrganizationMember.user_id == current.user.id
            )
        )
    ).first()
    if row is None:
        raise NotFoundError("Organization not found.")
    if row[0].status is OrganizationStatus.SUSPENDED:
        raise PermissionDeniedError(
            "This organization is suspended. Contact AAP support.", code="ORGANIZATION_SUSPENDED"
        )
    if row[0].require_two_factor and not current.user.two_factor_enabled:
        raise PermissionDeniedError(
            "This organization requires two-factor authentication. Turn it on in your account.",
            code="TWO_FACTOR_REQUIRED",
        )
    return OrgContext(current=current, organization=row[0], membership=row[1])


async def get_org_context(
    organization_id: uuid.UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrgContext:
    return await load_org_context(db, current, organization_id)


def require_org_permission(permission: Permission) -> Callable[..., Awaitable[OrgContext]]:
    async def dependency(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        ctx.require(permission)
        return ctx

    return dependency
