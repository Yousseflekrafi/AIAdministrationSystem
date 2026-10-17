"""Company alerts: tell the right people in a company that something is wrong.

An alert is emailed to its audience (owners, the technical team, or everyone) and
shown as a banner in the app until it is resolved. Connection health checks raise
one automatically when a connection that was healthy starts failing, and resolve it
when the connection recovers. Alerts carry connection metadata only (name, host,
database, the error message) — never credentials.
"""

import asyncio
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import AUDIENCE_ROLES, AlertAudience, AlertSeverity, OrganizationAlert
from app.audit.models import ActorType, AuditStatus
from app.audit.service import record_audit
from app.core.client_info import ClientInfo
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.email import send_email
from app.core.logging import get_logger
from app.database_connections.models import ConnectionStatus, DatabaseConnection
from app.organizations.models import Organization, OrganizationMember
from app.projects.models import Project
from app.users.models import User

logger = get_logger(__name__)


async def recipients(
    db: AsyncSession, organization_id: uuid.UUID, audience: AlertAudience
) -> list[User]:
    """Active members of the company whose role is in the audience."""
    return list(
        (
            await db.scalars(
                select(User)
                .join(OrganizationMember, OrganizationMember.user_id == User.id)
                .where(
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.role.in_(AUDIENCE_ROLES[audience]),
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(User.email)
            )
        ).all()
    )


async def _email(alert: OrganizationAlert, organization: Organization, people: list[User]) -> int:
    settings = get_settings()
    body = "\n".join(
        [
            f"Hello from AAP. There is a {alert.severity.value} notice for {organization.name}:",
            "",
            alert.title,
            "",
            alert.message,
            "",
            f"Open AAP: {settings.frontend_url.rstrip('/')}/app",
            "",
            "Reply to this email or use Messages in AAP to reach the support team.",
        ]
    )
    subject = f"[AAP] {organization.name}: {alert.title}"
    results = await asyncio.gather(*(send_email(p.email, subject, body) for p in people))
    return sum(1 for ok in results if ok)


async def create_alert(
    db: AsyncSession,
    *,
    organization: Organization,
    title: str,
    message: str,
    severity: AlertSeverity,
    audience: AlertAudience,
    created_by: uuid.UUID | None,
    project_id: uuid.UUID | None = None,
    connection_id: uuid.UUID | None = None,
    send_email_to_members: bool = True,
    client: ClientInfo | None = None,
) -> OrganizationAlert:
    alert = OrganizationAlert(
        id=uuid.uuid4(),
        created_at=utcnow(),
        organization_id=organization.id,
        project_id=project_id,
        connection_id=connection_id,
        severity=severity,
        audience=audience,
        title=title,
        message=message,
        created_by=created_by,
        emailed=0,
    )
    db.add(alert)
    if send_email_to_members:
        alert.emailed = await _email(
            alert, organization, await recipients(db, organization.id, audience)
        )
    record_audit(
        db,
        action="alert.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=created_by,
        actor_type=None if created_by else ActorType.SYSTEM,
        organization_id=organization.id,
        project_id=project_id,
        resource_type="organization_alert",
        resource_id=alert.id,
        client=client,
        details={
            "severity": severity.value,
            "audience": audience.value,
            "emailed": alert.emailed,
            "automatic": created_by is None,
        },
    )
    return alert


def resolve(alert: OrganizationAlert, resolved_by: uuid.UUID | None) -> None:
    alert.resolved_at = utcnow()
    alert.resolved_by = resolved_by


async def on_connection_health(
    db: AsyncSession, connection: DatabaseConnection, previous: ConnectionStatus
) -> None:
    """Raise an alert when a healthy connection starts failing; resolve it on recovery.

    A connection that never worked (untested -> failed, e.g. a typo while creating it)
    does not alert: the person creating it sees the error right away.
    """
    status = connection.status
    open_alerts = list(
        (
            await db.scalars(
                select(OrganizationAlert).where(
                    OrganizationAlert.connection_id == connection.id,
                    OrganizationAlert.resolved_at.is_(None),
                    OrganizationAlert.created_by.is_(None),
                )
            )
        ).all()
    )
    if status is ConnectionStatus.HEALTHY:
        for alert in open_alerts:
            resolve(alert, None)
            record_audit(
                db,
                action="alert.resolve",
                status=AuditStatus.SUCCESS,
                actor_type=ActorType.SYSTEM,
                organization_id=alert.organization_id,
                project_id=alert.project_id,
                resource_type="organization_alert",
                resource_id=alert.id,
                details={"automatic": True},
            )
        return
    if previous is not ConnectionStatus.HEALTHY or status is ConnectionStatus.UNTESTED:
        return
    if open_alerts:
        return
    project = await db.get(Project, connection.project_id)
    organization = await db.get(Organization, project.organization_id) if project else None
    if project is None or organization is None:
        return
    await create_alert(
        db,
        organization=organization,
        title=f"Database connection “{connection.name}” is failing",
        message=(
            f"AAP can no longer reach the database behind “{connection.name}” in the project "
            f"“{project.name}” ({connection.host}:{connection.port}/{connection.database}). "
            f"Status: {status.value.replace('_', ' ')}. "
            f"Error: {connection.last_error or 'unknown'}. "
            "Its tables cannot be read or edited until this is fixed. "
            "Check that the server is running, reachable and that the credentials are valid, "
            "then use “Test connection” in the project."
        ),
        severity=AlertSeverity.CRITICAL,
        audience=AlertAudience.TECHNICAL,
        created_by=None,
        project_id=project.id,
        connection_id=connection.id,
    )
    logger.warning("connection_alert_raised", connection_id=str(connection.id))
