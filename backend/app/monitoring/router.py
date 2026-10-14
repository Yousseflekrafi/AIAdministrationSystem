"""Company monitoring: connection health, failures and security events.

Scoped strictly to one organization. Visible to owner, admin and developer
(``monitoring.read``); health checks need ``connection.manage``.
"""

import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.series import NamedCount, window
from app.audit.models import AuditLog, AuditStatus
from app.audit.router import AuditLogOut
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.database import get_db, utcnow
from app.database_connections.models import ConnectionStatus, DatabaseConnection
from app.database_connections.service import run_health_check
from app.organizations.dependencies import OrgContext, require_org_permission
from app.organizations.models import OrganizationMember
from app.permissions.roles import Permission
from app.projects.models import Project

router = APIRouter(prefix="/organizations/{organization_id}/monitoring", tags=["monitoring"])


class ConnectionHealth(BaseModel):
    id: uuid.UUID
    name: str
    project_id: uuid.UUID
    project_name: str
    engine: str
    status: ConnectionStatus
    last_checked_at: datetime | None
    last_error: str | None


class MonitoringSummary(BaseModel):
    connections_total: int
    connections_unhealthy: int
    failures_24h: int
    denials_24h: int
    failed_logins_24h: int


class DailySecurity(BaseModel):
    date: date
    failures: int
    denials: int
    failed_logins: int


class MonitoringOut(BaseModel):
    summary: MonitoringSummary
    connections: list[ConnectionHealth]
    recent_events: list[AuditLogOut]
    timeline: list[DailySecurity]
    top_problems: list[NamedCount]


async def _connections(
    db: AsyncSession, organization_id: uuid.UUID
) -> list[tuple[DatabaseConnection, Project]]:
    rows = await db.execute(
        select(DatabaseConnection, Project)
        .join(Project, Project.id == DatabaseConnection.project_id)
        .where(Project.organization_id == organization_id)
        .order_by(Project.name, DatabaseConnection.name)
    )
    return [(c, p) for c, p in rows.all()]


def _org_events(organization_id: uuid.UUID):  # type: ignore[no-untyped-def]
    """Failures/denials in the org, plus failed sign-ins of the org's members."""
    members = select(OrganizationMember.user_id).where(
        OrganizationMember.organization_id == organization_id
    )
    return and_(
        AuditLog.status.in_([AuditStatus.FAILURE, AuditStatus.DENIED]),
        or_(
            AuditLog.organization_id == organization_id,
            and_(
                AuditLog.organization_id.is_(None),
                AuditLog.action.like("auth.%"),
                AuditLog.actor_user_id.in_(members),
            ),
        ),
    )


def _health(c: DatabaseConnection, p: Project) -> ConnectionHealth:
    return ConnectionHealth(
        id=c.id,
        name=c.name,
        project_id=p.id,
        project_name=p.name,
        engine=c.engine.value,
        status=c.status,
        last_checked_at=c.last_checked_at,
        last_error=c.last_error,
    )


@router.get("", response_model=MonitoringOut)
async def get_monitoring(
    ctx: OrgContext = Depends(require_org_permission(Permission.MONITORING_READ)),
    db: AsyncSession = Depends(get_db),
) -> MonitoringOut:
    org_id = ctx.organization.id
    since = utcnow() - timedelta(hours=24)
    events = _org_events(org_id)
    counts = dict(
        (
            await db.execute(
                select(AuditLog.status, func.count())
                .where(events, AuditLog.created_at >= since)
                .group_by(AuditLog.status)
            )
        ).all()
    )
    failed_logins = (
        await db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(events, AuditLog.created_at >= since, AuditLog.action == "auth.login")
        )
        or 0
    )
    recent = await db.scalars(
        select(AuditLog).where(events).order_by(AuditLog.created_at.desc()).limit(25)
    )
    connections = await _connections(db, org_id)
    start, calendar = window(14)
    day = func.date(func.timezone("UTC", AuditLog.created_at))
    is_login = AuditLog.action == "auth.login"
    rows = (
        await db.execute(
            select(
                day,
                func.count().filter(AuditLog.status == AuditStatus.FAILURE, ~is_login),
                func.count().filter(AuditLog.status == AuditStatus.DENIED),
                func.count().filter(is_login),
            )
            .where(events, AuditLog.created_at >= start)
            .group_by(day)
        )
    ).all()
    by_day = {d: (f, dn, fl) for d, f, dn, fl in rows}
    top = (
        await db.execute(
            select(AuditLog.action, func.count())
            .where(events, AuditLog.created_at >= start)
            .group_by(AuditLog.action)
            .order_by(func.count().desc())
            .limit(6)
        )
    ).all()
    return MonitoringOut(
        timeline=[
            DailySecurity(
                date=d,
                failures=by_day.get(d, (0, 0, 0))[0],
                denials=by_day.get(d, (0, 0, 0))[1],
                failed_logins=by_day.get(d, (0, 0, 0))[2],
            )
            for d in calendar
        ],
        top_problems=[NamedCount(name=a, count=n) for a, n in top],
        summary=MonitoringSummary(
            connections_total=len(connections),
            connections_unhealthy=sum(
                1 for c, _ in connections if c.status is not ConnectionStatus.HEALTHY
            ),
            failures_24h=counts.get(AuditStatus.FAILURE, 0),
            denials_24h=counts.get(AuditStatus.DENIED, 0),
            failed_logins_24h=failed_logins,
        ),
        connections=[_health(c, p) for c, p in connections],
        recent_events=[AuditLogOut.model_validate(e) for e in recent],
    )


@router.post("/check", response_model=list[ConnectionHealth])
async def check_all_connections(
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.CONNECTION_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> list[ConnectionHealth]:
    connections = await _connections(db, ctx.organization.id)
    for connection, _project in connections:
        await run_health_check(db, connection)
    record_audit(
        db,
        action="monitoring.check_connections",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        client=get_client_info(request),
        details={"checked": len(connections)},
    )
    await db.commit()
    return [_health(c, p) for c, p in connections]
