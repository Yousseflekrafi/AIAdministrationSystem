"""Company alerts API: staff raise and resolve them; members see the active ones."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import AUDIENCE_ROLES, AlertAudience, AlertSeverity, OrganizationAlert
from app.alerts.service import create_alert, recipients, resolve
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.client_info import get_client_info
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.database_connections.models import DatabaseConnection
from app.organizations.dependencies import OrgContext, get_org_context
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission as P
from app.platform_admin.dependencies import require_platform
from app.projects.models import Project
from app.users.models import User

router = APIRouter(tags=["alerts"])

Reader = Annotated[CurrentUser, Depends(require_platform(P.VIEW_ORGANIZATIONS))]
Manager = Annotated[CurrentUser, Depends(require_platform(P.MANAGE_ALERTS))]


class AlertOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    organization_id: uuid.UUID
    organization_name: str | None = None
    project_id: uuid.UUID | None
    connection_id: uuid.UUID | None
    severity: AlertSeverity
    audience: AlertAudience
    title: str
    message: str
    automatic: bool
    created_by_name: str | None = None
    emailed: int
    resolved_at: datetime | None


class AlertCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=4000)]
    severity: AlertSeverity = AlertSeverity.WARNING
    audience: AlertAudience = AlertAudience.TECHNICAL
    connection_id: uuid.UUID | None = None
    send_email: bool = True


class Recipient(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str


async def _out(db: AsyncSession, alerts: list[OrganizationAlert]) -> list[AlertOut]:
    org_ids = {a.organization_id for a in alerts}
    user_ids = {a.created_by for a in alerts if a.created_by}
    orgs = (
        dict(
            (
                await db.execute(
                    select(Organization.id, Organization.name).where(Organization.id.in_(org_ids))
                )
            ).all()
        )
        if org_ids
        else {}
    )
    users = (
        dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all())
        if user_ids
        else {}
    )
    return [
        AlertOut(
            id=a.id,
            created_at=a.created_at,
            organization_id=a.organization_id,
            organization_name=orgs.get(a.organization_id),
            project_id=a.project_id,
            connection_id=a.connection_id,
            severity=a.severity,
            audience=a.audience,
            title=a.title,
            message=a.message,
            automatic=a.created_by is None,
            created_by_name=users.get(a.created_by) if a.created_by else None,
            emailed=a.emailed,
            resolved_at=a.resolved_at,
        )
        for a in alerts
    ]


# --- Members ---------------------------------------------------------------------------


@router.get("/organizations/{organization_id}/alerts", response_model=list[AlertOut])
async def active_alerts(
    ctx: OrgContext = Depends(get_org_context), db: AsyncSession = Depends(get_db)
) -> list[AlertOut]:
    """Unresolved alerts addressed to the caller's role (shown as a banner)."""
    audiences = [a for a, roles in AUDIENCE_ROLES.items() if ctx.role in roles]
    rows = (
        await db.scalars(
            select(OrganizationAlert)
            .where(
                OrganizationAlert.organization_id == ctx.organization.id,
                OrganizationAlert.resolved_at.is_(None),
                OrganizationAlert.audience.in_(audiences),
            )
            .order_by(OrganizationAlert.created_at.desc())
            .limit(5)
        )
    ).all()
    out = await _out(db, list(rows))
    # Members don't need to know which staff member wrote it.
    return [a.model_copy(update={"created_by_name": None}) for a in out]


# --- Platform staff --------------------------------------------------------------------


@router.get("/admin/alerts", response_model=list[AlertOut])
async def list_alerts(
    _: Reader,
    organization_id: uuid.UUID | None = None,
    active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[AlertOut]:
    stmt = select(OrganizationAlert)
    if organization_id:
        stmt = stmt.where(OrganizationAlert.organization_id == organization_id)
    if active is True:
        stmt = stmt.where(OrganizationAlert.resolved_at.is_(None))
    elif active is False:
        stmt = stmt.where(OrganizationAlert.resolved_at.is_not(None))
    rows = (await db.scalars(stmt.order_by(OrganizationAlert.created_at.desc()).limit(limit))).all()
    return await _out(db, list(rows))


@router.get(
    "/admin/organizations/{organization_id}/alert-recipients", response_model=list[Recipient]
)
async def alert_recipients(
    organization_id: uuid.UUID,
    _: Reader,
    audience: AlertAudience = AlertAudience.TECHNICAL,
    db: AsyncSession = Depends(get_db),
) -> list[Recipient]:
    if await db.get(Organization, organization_id) is None:
        raise NotFoundError("Organization not found.")
    return [
        Recipient(id=u.id, full_name=u.full_name, email=u.email)
        for u in await recipients(db, organization_id, audience)
    ]


@router.post(
    "/admin/organizations/{organization_id}/alerts", response_model=AlertOut, status_code=201
)
async def raise_alert(
    organization_id: uuid.UUID,
    body: AlertCreate,
    request: Request,
    current: Manager,
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    organization = await db.get(Organization, organization_id)
    if organization is None:
        raise NotFoundError("Organization not found.")
    project_id: uuid.UUID | None = None
    if body.connection_id:
        # The connection must belong to this company.
        project_id = await db.scalar(
            select(Project.id)
            .join(DatabaseConnection, DatabaseConnection.project_id == Project.id)
            .where(
                DatabaseConnection.id == body.connection_id,
                Project.organization_id == organization_id,
            )
        )
        if project_id is None:
            raise NotFoundError("Connection not found.")
    alert = await create_alert(
        db,
        organization=organization,
        title=body.title,
        message=body.message,
        severity=body.severity,
        audience=body.audience,
        created_by=current.user.id,
        project_id=project_id,
        connection_id=body.connection_id,
        send_email_to_members=body.send_email,
        client=get_client_info(request),
    )
    await db.commit()
    return (await _out(db, [alert]))[0]


@router.post("/admin/alerts/{alert_id}/resolve", response_model=AlertOut)
async def resolve_alert(
    alert_id: uuid.UUID,
    request: Request,
    current: Manager,
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    alert = await db.get(OrganizationAlert, alert_id)
    if alert is None:
        raise NotFoundError("Alert not found.")
    if alert.resolved_at is None:
        resolve(alert, current.user.id)
        record_audit(
            db,
            action="alert.resolve",
            status=AuditStatus.SUCCESS,
            actor_user_id=current.user.id,
            organization_id=alert.organization_id,
            project_id=alert.project_id,
            resource_type="organization_alert",
            resource_id=alert.id,
            client=get_client_info(request),
        )
        await db.commit()
    return (await _out(db, [alert]))[0]
