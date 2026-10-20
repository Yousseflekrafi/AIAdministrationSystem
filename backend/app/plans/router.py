"""Plan and usage: what a company may add, and how much it has used."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.organizations.dependencies import OrgContext, require_org_permission
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission
from app.permissions.roles import Permission
from app.plans.service import PLAN_LIMITS, Limits, Plan, limits_for, usage
from app.platform_admin.dependencies import require_platform

router = APIRouter(tags=["plans"])


class PlanOut(BaseModel):
    plan: Plan
    enforced: bool
    limits: dict[str, int | None]
    usage: dict[str, int]


class PlanCatalogEntry(BaseModel):
    plan: Plan
    limits: dict[str, int | None]


class PlanChange(BaseModel):
    plan: Plan


def _limits(limits: Limits) -> dict[str, int | None]:
    return dict(limits.__dict__)


async def plan_out(db: AsyncSession, org: Organization) -> PlanOut:
    return PlanOut(
        plan=Plan(org.plan),
        enforced=get_settings().plans_enforced,
        limits=_limits(limits_for(org)),
        usage=await usage(db, org),
    )


@router.get("/plans", response_model=list[PlanCatalogEntry])
async def plan_catalog() -> list[PlanCatalogEntry]:
    """The plans and their limits (public, for the pricing page)."""
    return [PlanCatalogEntry(plan=p, limits=_limits(lim)) for p, lim in PLAN_LIMITS.items()]


@router.get("/organizations/{organization_id}/plan", response_model=PlanOut)
async def organization_plan(
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> PlanOut:
    return await plan_out(db, ctx.organization)


@router.put("/admin/organizations/{organization_id}/plan", response_model=PlanOut)
async def change_plan(
    organization_id: uuid.UUID,
    body: PlanChange,
    request: Request,
    current: Annotated[
        CurrentUser, Depends(require_platform(PlatformPermission.MANAGE_ORGANIZATIONS))
    ],
    db: AsyncSession = Depends(get_db),
) -> PlanOut:
    """Super admin: move a company to another plan (until online payment exists)."""
    org = await db.get(Organization, organization_id)
    if org is None:
        raise NotFoundError("Organization not found.")
    previous = org.plan
    org.plan = body.plan.value
    record_audit(
        db,
        action="platform.org_plan_change",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=org.id,
        resource_type="organization",
        resource_id=org.id,
        client=get_client_info(request),
        details={"from": previous, "to": body.plan.value},
    )
    await db.commit()
    return await plan_out(db, org)
