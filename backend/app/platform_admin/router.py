"""Super admin panel API: the back office of AAP itself.

Platform staff see every organization's metadata, members, projects, connection
health and activity. They never see database credentials (no username or password
is ever serialized here) or customer data rows: this module does not import the
records/query layer at all.
"""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider import get_llm_provider
from app.alerts.models import OrganizationAlert
from app.analytics.series import (
    DailyActivity,
    DailyCount,
    NamedCount,
    daily_activity,
    daily_counts,
    window,
)
from app.audit.labels import target_labels
from app.audit.models import AuditLog, AuditStatus
from app.audit.router import AuditLogOut, AuditLogPage
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.auth.service import revoke_all_sessions
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.exceptions import ConflictError, NotFoundError
from app.database_connections.models import ConnectionStatus, DatabaseConnection
from app.database_connections.service import run_health_check
from app.health.router import _check_database, _check_redis
from app.organizations.models import Organization, OrganizationMember, OrganizationStatus
from app.permissions.platform import PlatformPermission as P
from app.permissions.platform import PlatformRole, platform_permissions_for
from app.permissions.roles import OrgRole
from app.platform_admin.dependencies import require_platform
from app.projects.models import Project
from app.resources.models import Resource
from app.users.models import User

router = APIRouter(prefix="/admin", tags=["platform-admin"])


# --- Schemas -----------------------------------------------------------------------------


class Me(BaseModel):
    platform_role: PlatformRole
    permissions: list[str]


class ServiceHealth(BaseModel):
    database: str
    redis: str
    ai: str


class Overview(BaseModel):
    organizations: int
    organizations_suspended: int
    users: int
    users_active_30d: int
    signups_30d: int
    projects: int
    connections: int
    connections_unhealthy: int
    resources: int
    failures_24h: int
    denials_24h: int
    services: ServiceHealth


class OrganizationRow(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    status: OrganizationStatus
    owner_email: str | None
    members: int
    projects: int
    connections: int
    connections_unhealthy: int
    created_at: datetime
    plan: str = "starter"


class OrganizationPage(BaseModel):
    items: list[OrganizationRow]
    total: int


class MemberRow(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: OrgRole
    joined_at: datetime
    last_login_at: datetime | None


class ConnectionRow(BaseModel):
    """Connection metadata for tracking. Deliberately no username and no password."""

    id: uuid.UUID
    name: str
    engine: str
    host: str
    port: int
    database: str
    ssl_mode: str
    status: ConnectionStatus
    last_checked_at: datetime | None
    last_error: str | None


class ProjectRow(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime
    resources: int
    connections: list[ConnectionRow]


class OrganizationDetail(BaseModel):
    organization: OrganizationRow
    members: list[MemberRow]
    projects: list[ProjectRow]
    recent_activity: list[AuditLogOut]
    activity: list[DailyActivity]


class UserRow(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    is_active: bool
    deleted_at: datetime | None
    platform_role: PlatformRole | None
    organizations: int
    last_login_at: datetime | None
    created_at: datetime


class UserPage(BaseModel):
    items: list[UserRow]
    total: int


class PlatformAnalytics(BaseModel):
    days: int
    signups: list[DailyCount]
    sign_ins: list[DailyCount]
    activity: list[DailyActivity]
    connections_by_status: list[NamedCount]
    top_organizations: list[NamedCount]


class SystemInfo(BaseModel):
    environment: str
    version: str
    services: ServiceHealth
    llm_provider: str
    llm_model: str
    rate_limits: dict[str, int]
    customer_statement_timeout_ms: int
    max_page_size: int


# --- Helpers -----------------------------------------------------------------------------


async def _services() -> ServiceHealth:
    db_ok, redis_ok, ai_ok = await asyncio.gather(
        _check_database(), _check_redis(), get_llm_provider().health()
    )
    return ServiceHealth(
        database="ok" if db_ok else "unavailable",
        redis="ok" if redis_ok else "unavailable",
        ai="ok" if ai_ok else "unavailable",
    )


async def _count(db: AsyncSession, stmt) -> int:  # type: ignore[no-untyped-def]
    return int(await db.scalar(stmt) or 0)


async def _org_rows(db: AsyncSession, orgs: list[Organization]) -> list[OrganizationRow]:
    if not orgs:
        return []
    ids = [o.id for o in orgs]
    members = dict(
        (
            await db.execute(
                select(OrganizationMember.organization_id, func.count())
                .where(OrganizationMember.organization_id.in_(ids))
                .group_by(OrganizationMember.organization_id)
            )
        ).all()
    )
    projects = dict(
        (
            await db.execute(
                select(Project.organization_id, func.count())
                .where(Project.organization_id.in_(ids))
                .group_by(Project.organization_id)
            )
        ).all()
    )
    conn_rows = (
        await db.execute(
            select(Project.organization_id, DatabaseConnection.status, func.count())
            .join(Project, Project.id == DatabaseConnection.project_id)
            .where(Project.organization_id.in_(ids))
            .group_by(Project.organization_id, DatabaseConnection.status)
        )
    ).all()
    connections: dict[uuid.UUID, int] = {}
    unhealthy: dict[uuid.UUID, int] = {}
    for org_id, conn_status, n in conn_rows:
        connections[org_id] = connections.get(org_id, 0) + n
        if conn_status is not ConnectionStatus.HEALTHY:
            unhealthy[org_id] = unhealthy.get(org_id, 0) + n
    owners: dict[uuid.UUID, str] = {}
    for org_id, email in (
        await db.execute(
            select(OrganizationMember.organization_id, User.email)
            .join(User, User.id == OrganizationMember.user_id)
            .where(
                OrganizationMember.organization_id.in_(ids),
                OrganizationMember.role == OrgRole.OWNER,
            )
            .order_by(OrganizationMember.created_at)
        )
    ).all():
        owners.setdefault(org_id, email)
    return [
        OrganizationRow(
            id=o.id,
            name=o.name,
            slug=o.slug,
            status=o.status,
            owner_email=owners.get(o.id),
            members=members.get(o.id, 0),
            projects=projects.get(o.id, 0),
            connections=connections.get(o.id, 0),
            connections_unhealthy=unhealthy.get(o.id, 0),
            created_at=o.created_at,
            plan=o.plan,
        )
        for o in orgs
    ]


def _connection_row(c: DatabaseConnection) -> ConnectionRow:
    return ConnectionRow(
        id=c.id,
        name=c.name,
        engine=c.engine.value,
        host=c.host,
        port=c.port,
        database=c.database,
        ssl_mode=c.ssl_mode,
        status=c.status,
        last_checked_at=c.last_checked_at,
        last_error=c.last_error,
    )


def _like(search: str) -> str:
    escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# --- Endpoints ---------------------------------------------------------------------------


@router.get("/me", response_model=Me)
async def me(current: CurrentUser = Depends(require_platform(P.VIEW_OVERVIEW))) -> Me:
    role = current.user.platform_role
    assert role is not None  # noqa: S101 - guaranteed by require_platform
    return Me(platform_role=role, permissions=platform_permissions_for(role))


@router.get("/overview", response_model=Overview)
async def overview(
    _: CurrentUser = Depends(require_platform(P.VIEW_OVERVIEW)), db: AsyncSession = Depends(get_db)
) -> Overview:
    now = utcnow()
    month, day = now - timedelta(days=30), now - timedelta(hours=24)
    unhealthy = await _count(
        db,
        select(func.count())
        .select_from(DatabaseConnection)
        .where(DatabaseConnection.status != ConnectionStatus.HEALTHY),
    )
    return Overview(
        organizations=await _count(db, select(func.count()).select_from(Organization)),
        organizations_suspended=await _count(
            db,
            select(func.count())
            .select_from(Organization)
            .where(Organization.status == OrganizationStatus.SUSPENDED),
        ),
        users=await _count(db, select(func.count()).select_from(User)),
        users_active_30d=await _count(
            db, select(func.count()).select_from(User).where(User.last_login_at >= month)
        ),
        signups_30d=await _count(
            db, select(func.count()).select_from(User).where(User.created_at >= month)
        ),
        projects=await _count(db, select(func.count()).select_from(Project)),
        connections=await _count(db, select(func.count()).select_from(DatabaseConnection)),
        connections_unhealthy=unhealthy,
        resources=await _count(db, select(func.count()).select_from(Resource)),
        failures_24h=await _count(
            db,
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.status == AuditStatus.FAILURE, AuditLog.created_at >= day),
        ),
        denials_24h=await _count(
            db,
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.status == AuditStatus.DENIED, AuditLog.created_at >= day),
        ),
        services=await _services(),
    )


@router.get("/analytics", response_model=PlatformAnalytics)
async def platform_analytics(
    days: int = Query(default=30, ge=7, le=90),
    _: CurrentUser = Depends(require_platform(P.VIEW_OVERVIEW)),
    db: AsyncSession = Depends(get_db),
) -> PlatformAnalytics:
    start, _calendar = window(days)
    statuses = dict(
        (
            await db.execute(
                select(DatabaseConnection.status, func.count()).group_by(DatabaseConnection.status)
            )
        ).all()
    )
    top = (
        await db.execute(
            select(Organization.name, func.count(AuditLog.id))
            .join(AuditLog, AuditLog.organization_id == Organization.id)
            .where(AuditLog.created_at >= start)
            .group_by(Organization.id, Organization.name)
            .order_by(func.count(AuditLog.id).desc())
            .limit(8)
        )
    ).all()
    return PlatformAnalytics(
        days=days,
        signups=await daily_counts(db, User.created_at, days),
        sign_ins=await daily_counts(
            db,
            AuditLog.created_at,
            days,
            AuditLog.action == "auth.login",
            AuditLog.status == AuditStatus.SUCCESS,
        ),
        activity=await daily_activity(db, days),
        connections_by_status=[
            NamedCount(name=s.value, count=statuses.get(s, 0)) for s in ConnectionStatus
        ],
        top_organizations=[NamedCount(name=n, count=c) for n, c in top],
    )


@router.get("/organizations", response_model=OrganizationPage)
async def list_organizations(
    search: str | None = Query(default=None, max_length=100),
    status_filter: OrganizationStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: CurrentUser = Depends(require_platform(P.VIEW_ORGANIZATIONS)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationPage:
    conditions = []
    if search:
        conditions.append(
            or_(Organization.name.ilike(_like(search)), Organization.slug.ilike(_like(search)))
        )
    if status_filter:
        conditions.append(Organization.status == status_filter)
    total = await _count(db, select(func.count()).select_from(Organization).where(*conditions))
    orgs = list(
        await db.scalars(
            select(Organization)
            .where(*conditions)
            .order_by(Organization.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return OrganizationPage(items=await _org_rows(db, orgs), total=total)


@router.get("/organizations/{organization_id}", response_model=OrganizationDetail)
async def organization_detail(
    organization_id: uuid.UUID,
    _: CurrentUser = Depends(require_platform(P.VIEW_ORGANIZATIONS)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationDetail:
    org = await db.get(Organization, organization_id)
    if org is None:
        raise NotFoundError("Organization not found.")
    members = (
        await db.execute(
            select(OrganizationMember, User)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org.id)
            .order_by(OrganizationMember.created_at)
        )
    ).all()
    projects = list(
        await db.scalars(
            select(Project).where(Project.organization_id == org.id).order_by(Project.name)
        )
    )
    project_ids = [p.id for p in projects]
    connections = (
        list(
            await db.scalars(
                select(DatabaseConnection)
                .where(DatabaseConnection.project_id.in_(project_ids))
                .order_by(DatabaseConnection.name)
            )
        )
        if project_ids
        else []
    )
    resource_counts = (
        dict(
            (
                await db.execute(
                    select(Resource.project_id, func.count())
                    .where(Resource.project_id.in_(project_ids))
                    .group_by(Resource.project_id)
                )
            ).all()
        )
        if project_ids
        else {}
    )
    activity = await db.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id == org.id)
        .order_by(AuditLog.created_at.desc())
        .limit(30)
    )
    return OrganizationDetail(
        organization=(await _org_rows(db, [org]))[0],
        members=[
            MemberRow(
                user_id=u.id,
                email=u.email,
                full_name=u.full_name,
                role=m.role,
                joined_at=m.created_at,
                last_login_at=u.last_login_at,
            )
            for m, u in members
        ],
        projects=[
            ProjectRow(
                id=p.id,
                name=p.name,
                slug=p.slug,
                created_at=p.created_at,
                resources=resource_counts.get(p.id, 0),
                connections=[_connection_row(c) for c in connections if c.project_id == p.id],
            )
            for p in projects
        ],
        recent_activity=[AuditLogOut.model_validate(a) for a in activity],
        activity=await daily_activity(db, 30, AuditLog.organization_id == org.id),
    )


async def _set_org_status(
    db: AsyncSession,
    organization_id: uuid.UUID,
    new_status: OrganizationStatus,
    current: CurrentUser,
    request: Request,
) -> OrganizationRow:
    org = await db.get(Organization, organization_id)
    if org is None:
        raise NotFoundError("Organization not found.")
    org.status = new_status
    verb = "suspend" if new_status is OrganizationStatus.SUSPENDED else "reactivate"
    record_audit(
        db,
        action=f"platform.organization_{verb}",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=org.id,
        resource_type="organization",
        resource_id=org.id,
        client=get_client_info(request),
    )
    await db.commit()
    return (await _org_rows(db, [org]))[0]


@router.post("/organizations/{organization_id}/suspend", response_model=OrganizationRow)
async def suspend_organization(
    organization_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_ORGANIZATIONS)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRow:
    return await _set_org_status(
        db, organization_id, OrganizationStatus.SUSPENDED, current, request
    )


@router.post("/organizations/{organization_id}/reactivate", response_model=OrganizationRow)
async def reactivate_organization(
    organization_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_ORGANIZATIONS)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRow:
    return await _set_org_status(db, organization_id, OrganizationStatus.ACTIVE, current, request)


@router.post("/connections/{connection_id}/check", response_model=ConnectionRow)
async def check_connection(
    connection_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.VIEW_SYSTEM)),
    db: AsyncSession = Depends(get_db),
) -> ConnectionRow:
    """Track a customer connection: run a health check with its stored credentials
    (which the staff member never sees)."""
    connection = await db.get(DatabaseConnection, connection_id)
    if connection is None:
        raise NotFoundError("Connection not found.")
    project = await db.get(Project, connection.project_id)
    await run_health_check(db, connection)
    record_audit(
        db,
        action="platform.connection_check",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=project.organization_id if project else None,
        project_id=connection.project_id,
        resource_type="database_connection",
        resource_id=connection.id,
        client=get_client_info(request),
        details={"status": connection.status.value},
    )
    await db.commit()
    return _connection_row(connection)


class ProblemEvent(AuditLogOut):
    """A failed or denied action, with names resolved for the drill-down."""

    actor_name: str | None = None
    actor_email: str | None = None
    organization_name: str | None = None
    project_name: str | None = None
    target_label: str | None = None


@router.get("/problems", response_model=list[ProblemEvent])
async def problems_by_day(
    day: date,
    organization_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    include_success: bool = False,
    _: CurrentUser = Depends(require_platform(P.VIEW_AUDIT)),
    db: AsyncSession = Depends(get_db),
) -> list[ProblemEvent]:
    """Failed and denied actions of one UTC day (drill-down from the activity chart);
    with ``include_success``, every event of that day (organization / user charts)."""
    start = datetime.combine(day, datetime.min.time()).replace(tzinfo=UTC)
    conditions = [
        AuditLog.created_at >= start,
        AuditLog.created_at < start + timedelta(days=1),
    ]
    if not include_success:
        conditions.append(AuditLog.status != AuditStatus.SUCCESS)
    if organization_id:
        conditions.append(AuditLog.organization_id == organization_id)
    if user_id:
        conditions.append(AuditLog.actor_user_id == user_id)
    rows = (
        await db.execute(
            select(AuditLog, User.full_name, User.email, Organization.name, Project.name)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .outerjoin(Organization, Organization.id == AuditLog.organization_id)
            .outerjoin(Project, Project.id == AuditLog.project_id)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc())
            .limit(500)
        )
    ).all()
    targets = await target_labels(db, [row[0] for row in rows])
    return [
        ProblemEvent.model_validate(
            {
                **AuditLogOut.model_validate(log).model_dump(),
                "actor_name": name,
                "actor_email": email,
                "organization_name": org_name,
                "project_name": project_name,
                "target_label": targets.get(log.id),
            }
        )
        for log, name, email, org_name, project_name in rows
    ]


class ConnectionHealthRow(ConnectionRow):
    """A customer connection with where it lives and who to contact. No credentials."""

    organization_id: uuid.UUID
    organization_name: str
    project_id: uuid.UUID
    project_name: str
    tables: list[str]
    owner_id: uuid.UUID | None
    owner_name: str | None
    owner_email: str | None
    open_alert: bool


@router.get("/connections", response_model=list[ConnectionHealthRow])
async def connection_health(
    status_filter: ConnectionStatus | None = Query(default=None, alias="status"),
    _: CurrentUser = Depends(require_platform(P.VIEW_SYSTEM)),
    db: AsyncSession = Depends(get_db),
) -> list[ConnectionHealthRow]:
    """Every customer connection with its health, company, project and exposed tables."""
    stmt = (
        select(DatabaseConnection, Project, Organization)
        .join(Project, Project.id == DatabaseConnection.project_id)
        .join(Organization, Organization.id == Project.organization_id)
    )
    if status_filter:
        stmt = stmt.where(DatabaseConnection.status == status_filter)
    rows = (
        await db.execute(
            stmt.order_by(
                (DatabaseConnection.status == ConnectionStatus.HEALTHY).asc(),
                Organization.name,
                DatabaseConnection.name,
            ).limit(500)
        )
    ).all()
    connection_ids = [c.id for c, _, _ in rows]
    org_ids = {o.id for _, _, o in rows}
    tables: dict[uuid.UUID, list[str]] = {}
    owners: dict[uuid.UUID, User] = {}
    alerted: set[uuid.UUID] = set()
    if connection_ids:
        for connection_id, label in (
            await db.execute(
                select(Resource.connection_id, Resource.label)
                .where(Resource.connection_id.in_(connection_ids))
                .order_by(Resource.label)
            )
        ).all():
            tables.setdefault(connection_id, []).append(label)
        for org_id, user in (
            await db.execute(
                select(OrganizationMember.organization_id, User)
                .join(User, User.id == OrganizationMember.user_id)
                .where(
                    OrganizationMember.organization_id.in_(org_ids),
                    OrganizationMember.role == OrgRole.OWNER,
                )
                .order_by(OrganizationMember.created_at)
            )
        ).all():
            owners.setdefault(org_id, user)
        alerted = {
            cid
            for cid in (
                await db.scalars(
                    select(OrganizationAlert.connection_id).where(
                        OrganizationAlert.connection_id.in_(connection_ids),
                        OrganizationAlert.resolved_at.is_(None),
                    )
                )
            ).all()
            if cid is not None
        }
    result = []
    for c, project, org in rows:
        owner = owners.get(org.id)
        result.append(
            ConnectionHealthRow(
                **_connection_row(c).model_dump(),
                organization_id=org.id,
                organization_name=org.name,
                project_id=project.id,
                project_name=project.name,
                tables=tables.get(c.id, []),
                owner_id=owner.id if owner else None,
                owner_name=owner.full_name if owner else None,
                owner_email=owner.email if owner else None,
                open_alert=c.id in alerted,
            )
        )
    return result


class DayUserOrganization(BaseModel):
    id: uuid.UUID
    name: str
    role: OrgRole


class DayUser(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    platform_role: PlatformRole | None
    deleted_at: datetime | None
    created_at: datetime
    # Sign-up time, or the latest sign-in of that day.
    at: datetime
    sign_ins: int
    organizations: list[DayUserOrganization]


@router.get("/users/by-day", response_model=list[DayUser])
async def users_by_day(
    kind: Literal["signup", "signin"],
    day: date,
    _: CurrentUser = Depends(require_platform(P.VIEW_USERS)),
    db: AsyncSession = Depends(get_db),
) -> list[DayUser]:
    """Who signed up / signed in on one UTC day (drill-down from the overview charts)."""
    start = datetime.combine(day, datetime.min.time()).replace(tzinfo=UTC)
    end = start + timedelta(days=1)
    if kind == "signup":
        rows = (
            await db.execute(
                select(User, User.created_at, literal(0))
                .where(User.created_at >= start, User.created_at < end)
                .order_by(User.created_at.desc())
                .limit(200)
            )
        ).all()
    else:
        logins = (
            select(
                AuditLog.actor_user_id.label("user_id"),
                func.max(AuditLog.created_at).label("at"),
                func.count().label("n"),
            )
            .where(
                AuditLog.action == "auth.login",
                AuditLog.status == AuditStatus.SUCCESS,
                AuditLog.created_at >= start,
                AuditLog.created_at < end,
                AuditLog.actor_user_id.is_not(None),
            )
            .group_by(AuditLog.actor_user_id)
            .subquery()
        )
        rows = (
            await db.execute(
                select(User, logins.c.at, logins.c.n)
                .join(logins, logins.c.user_id == User.id)
                .order_by(logins.c.at.desc())
                .limit(200)
            )
        ).all()
    user_ids = [u.id for u, _, _ in rows]
    memberships: dict[uuid.UUID, list[DayUserOrganization]] = {}
    if user_ids:
        for member, org in (
            await db.execute(
                select(OrganizationMember, Organization)
                .join(Organization, Organization.id == OrganizationMember.organization_id)
                .where(OrganizationMember.user_id.in_(user_ids))
                .order_by(Organization.name)
            )
        ).all():
            memberships.setdefault(member.user_id, []).append(
                DayUserOrganization(id=org.id, name=org.name, role=member.role)
            )
    return [
        DayUser(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            platform_role=u.platform_role,
            deleted_at=u.deleted_at,
            created_at=u.created_at,
            at=at,
            sign_ins=int(n),
            organizations=memberships.get(u.id, []),
        )
        for u, at, n in rows
    ]


@router.get("/users", response_model=UserPage)
async def list_users(
    search: str | None = Query(default=None, max_length=100),
    include_deleted: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: CurrentUser = Depends(require_platform(P.VIEW_USERS)),
    db: AsyncSession = Depends(get_db),
) -> UserPage:
    conditions: list[ColumnElement[bool]] = [] if include_deleted else [User.deleted_at.is_(None)]
    if search:
        conditions.append(or_(User.email.ilike(_like(search)), User.full_name.ilike(_like(search))))
    total = await _count(db, select(func.count()).select_from(User).where(*conditions))
    org_count = (
        select(func.count())
        .select_from(OrganizationMember)
        .where(OrganizationMember.user_id == User.id)
        .scalar_subquery()
    )
    rows = (
        await db.execute(
            select(User, org_count)
            .where(*conditions)
            .order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return UserPage(
        items=[
            UserRow(
                id=u.id,
                email=u.email,
                full_name=u.full_name,
                email_verified=u.email_verified,
                is_active=u.is_active,
                deleted_at=u.deleted_at,
                platform_role=u.platform_role,
                organizations=n,
                last_login_at=u.last_login_at,
                created_at=u.created_at,
            )
            for u, n in rows
        ],
        total=total,
    )


async def _target_user(db: AsyncSession, user_id: uuid.UUID, current: CurrentUser) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    if user.id == current.user.id or user.platform_role is not None:
        raise ConflictError("Platform staff accounts cannot be changed here.", code="STAFF_ACCOUNT")
    return user


async def _user_action(
    db: AsyncSession, user: User, action: str, current: CurrentUser, request: Request
) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        resource_type="user",
        resource_id=user.id,
        client=get_client_info(request),
    )
    await db.commit()


@router.post("/users/{user_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> None:
    user = await _target_user(db, user_id, current)
    user.is_active = False
    await revoke_all_sessions(db, user.id)
    await _user_action(db, user, "platform.user_deactivate", current, request)


@router.post("/users/{user_id}/reactivate", status_code=status.HTTP_204_NO_CONTENT)
async def reactivate_user(
    user_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> None:
    user = await _target_user(db, user_id, current)
    user.is_active = True
    await _user_action(db, user, "platform.user_reactivate", current, request)


@router.post("/users/{user_id}/revoke-sessions", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_user_sessions(
    user_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> None:
    user = await _target_user(db, user_id, current)
    await revoke_all_sessions(db, user.id)
    await _user_action(db, user, "platform.user_revoke_sessions", current, request)


@router.get("/audit-logs", response_model=AuditLogPage)
async def global_audit_logs(
    organization_id: uuid.UUID | None = None,
    status_filter: AuditStatus | None = Query(default=None, alias="status"),
    action: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100_000),
    _: CurrentUser = Depends(require_platform(P.VIEW_AUDIT)),
    db: AsyncSession = Depends(get_db),
) -> AuditLogPage:
    conditions = []
    if organization_id:
        conditions.append(AuditLog.organization_id == organization_id)
    if status_filter:
        conditions.append(AuditLog.status == status_filter)
    if action:
        conditions.append(AuditLog.action.ilike(_like(action)))
    total = await _count(db, select(func.count()).select_from(AuditLog).where(*conditions))
    rows = await db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return AuditLogPage(
        items=[AuditLogOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get("/system", response_model=SystemInfo)
async def system(_: CurrentUser = Depends(require_platform(P.VIEW_SYSTEM))) -> SystemInfo:
    settings = get_settings()
    return SystemInfo(
        environment=settings.environment,
        version="0.2.0",
        services=await _services(),
        llm_provider=settings.llm_provider,
        llm_model=settings.ai_model,
        rate_limits={
            "login_per_minute": settings.rate_limit_login_per_minute,
            "api_per_minute": settings.rate_limit_api_per_minute,
            "ai_per_minute": settings.rate_limit_ai_per_minute,
            "exports_per_hour": settings.rate_limit_exports_per_hour,
        },
        customer_statement_timeout_ms=settings.customer_statement_timeout_ms,
        max_page_size=settings.max_page_size,
    )
