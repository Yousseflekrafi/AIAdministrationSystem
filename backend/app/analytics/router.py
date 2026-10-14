"""Organization analytics for the dashboard and audit pages.

Aggregates only (counts per day / per category) from AAP's own metadata. Sections a
role may not see are returned as null rather than leaked as zeros.
"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.series import (
    DailyActivity,
    DailyOperations,
    NamedCount,
    daily_activity,
    daily_operations,
    window,
)
from app.audit.models import AuditLog
from app.core.database import get_db
from app.organizations.dependencies import OrgContext, get_org_context
from app.organizations.models import OrganizationMember
from app.permissions.roles import Permission, has_permission
from app.projects.models import Project
from app.resources.models import Resource

router = APIRouter(prefix="/organizations/{organization_id}/analytics", tags=["analytics"])


class OrganizationAnalytics(BaseModel):
    days: int
    members_by_role: list[NamedCount]
    resources_by_project: list[NamedCount]
    activity: list[DailyActivity] | None
    operations: list[DailyOperations] | None
    top_actions: list[NamedCount] | None


@router.get("", response_model=OrganizationAnalytics)
async def organization_analytics(
    days: int = Query(default=30, ge=7, le=90),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> OrganizationAnalytics:
    org_id = ctx.organization.id
    roles = (
        await db.execute(
            select(OrganizationMember.role, func.count())
            .where(OrganizationMember.organization_id == org_id)
            .group_by(OrganizationMember.role)
        )
    ).all()
    resources = (
        await db.execute(
            select(Project.name, func.count(Resource.id))
            .join(Resource, Resource.project_id == Project.id, isouter=True)
            .where(Project.organization_id == org_id)
            .group_by(Project.name)
            .order_by(func.count(Resource.id).desc(), Project.name)
            .limit(8)
        )
    ).all()
    can_audit = has_permission(ctx.role, Permission.AUDIT_READ)
    activity = operations = top = None
    if can_audit:
        activity = await daily_activity(db, days, AuditLog.organization_id == org_id)
        operations = await daily_operations(db, days, org_id)
        start, _ = window(days)
        top_rows = (
            await db.execute(
                select(AuditLog.action, func.count())
                .where(AuditLog.organization_id == org_id, AuditLog.created_at >= start)
                .group_by(AuditLog.action)
                .order_by(func.count().desc())
                .limit(8)
            )
        ).all()
        top = [NamedCount(name=a, count=n) for a, n in top_rows]
    order = ["owner", "admin", "developer", "analyst", "viewer"]
    by_role = {r.value: n for r, n in roles}
    return OrganizationAnalytics(
        days=days,
        members_by_role=[NamedCount(name=r, count=by_role.get(r, 0)) for r in order],
        resources_by_project=[NamedCount(name=p, count=n) for p, n in resources],
        activity=activity,
        operations=operations,
        top_actions=top,
    )
