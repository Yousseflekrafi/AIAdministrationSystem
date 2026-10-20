"""Evaluate data alerts through the permission pipeline, as their creator."""

import operator
import uuid
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.email import send_email
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.data_alerts.models import DataAlert
from app.database_connections.engines import get_customer_engine
from app.database_connections.models import DatabaseConnection
from app.organizations.models import Organization, OrganizationMember, OrganizationStatus
from app.permissions.engine import ResourceAccess, resolve_access
from app.queries import planner
from app.queries.executor import run_read
from app.queries.schemas import QueryFilter
from app.queries.validator import validate_statement
from app.resources.models import Operation, Resource
from app.resources.service import get_resource
from app.users.models import User

logger = get_logger(__name__)

COMPARISONS: dict[str, Callable[[int, int], bool]] = {
    "gt": operator.gt,
    "gte": operator.ge,
    "lt": operator.lt,
    "lte": operator.le,
    "eq": operator.eq,
}
CHECK_INTERVALS = (15, 60, 360, 1440)
SYMBOLS = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "="}


class AlertUnavailableError(AppError):
    code = "ALERT_UNAVAILABLE"


async def member_access(
    db: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    resource_id: uuid.UUID,
) -> tuple[User, Resource, ResourceAccess]:
    """A member's current read access to a table, for work done on their behalf later.

    Raises ``AlertUnavailableError`` when they can no longer sign in, left the company,
    the company is suspended or requires 2FA they don't have, or the table is gone.
    """
    user = await db.get(User, user_id)
    resource = await get_resource(db, resource_id)
    org = await db.get(Organization, organization_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AlertUnavailableError("This person can no longer sign in.")
    if resource is None or not resource.enabled:
        raise AlertUnavailableError("The table is no longer available.")
    if org is None or org.status is OrganizationStatus.SUSPENDED:
        raise AlertUnavailableError("The organization is suspended.")
    if org.require_two_factor and not user.two_factor_enabled:
        raise AlertUnavailableError("This person needs two-factor authentication.")
    member = await db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org.id, OrganizationMember.user_id == user.id
        )
    )
    if member is None:
        raise AlertUnavailableError("This person is no longer a member of the organization.")
    access = resolve_access(member.role, resource)
    access.require(Operation.GET)
    return user, resource, access


async def creator_access(
    db: AsyncSession, alert: DataAlert
) -> tuple[User, Resource, ResourceAccess]:
    """The creator's current access to the table: lost access disables the alert."""
    return await member_access(db, alert.organization_id, alert.created_by, alert.resource_id)


def parse_filters(raw: list[dict[str, object]]) -> list[QueryFilter]:
    return [QueryFilter.model_validate(f) for f in raw]


async def count_matching(
    db: AsyncSession,
    resource: Resource,
    access: ResourceAccess,
    filters: list[QueryFilter],
    search: str | None = None,
) -> int:
    """How many rows match, read through the planner and validator with ``access``."""
    count_stmt, rows_stmt = planner.build_select(
        access, filters=filters, search=search or None, sort=[], page=1, page_size=1
    )
    validate_statement(count_stmt, access, Operation.GET, max_rows=1)
    validate_statement(rows_stmt, access, Operation.GET, max_rows=1)
    connection = await db.get(DatabaseConnection, resource.connection_id)
    if connection is None:
        raise AlertUnavailableError("The database connection was removed.")
    total, _ = await run_read(get_customer_engine(connection), count_stmt, rows_stmt)
    return int(total or 0)


def is_met(alert: DataAlert, value: int) -> bool:
    return COMPARISONS[alert.comparison](value, alert.threshold)


async def _notify(alert: DataAlert, user: User, resource: Resource, value: int) -> None:
    link = f"{get_settings().frontend_url.rstrip('/')}/app/data/{resource.id}"
    body = (
        f"Hello {user.full_name},\n\n"
        f'Your alert "{alert.name}" on {resource.label} was triggered:\n'
        f"{value} matching records (condition: {SYMBOLS[alert.comparison]} {alert.threshold}).\n\n"
        f"Open the table: {link}\n\n"
        "You get this email once each time the condition becomes true. "
        "Manage your alerts from the table in AAP."
    )
    await send_email(user.email, f"AAP alert: {alert.name}", body)


async def check_alert(db: AsyncSession, alert: DataAlert, now: datetime) -> None:
    """Evaluate one alert; email on the false→true transition. The caller commits."""
    alert.last_checked_at = now
    try:
        user, resource, access = await creator_access(db, alert)
        value = await count_matching(db, resource, access, parse_filters(alert.filters))
    except AppError as exc:
        alert.last_error = exc.message[:300]
        return
    except Exception as exc:  # connection down, timeout: keep trying later
        logger.warning(
            "data_alert_check_failed",
            alert_id=str(alert.id),
            error=type(exc).__name__,
            exc_info=True,
        )
        alert.last_error = "The check could not run (database unreachable or too slow)."
        return
    alert.last_error = None
    alert.last_value = value
    met = is_met(alert, value)
    if met and not alert.triggered:
        alert.last_triggered_at = now
        record_audit(
            db,
            action="data_alert.triggered",
            status=AuditStatus.SUCCESS,
            organization_id=alert.organization_id,
            resource_type="resource",
            resource_id=alert.resource_id,
            details={"alert_id": str(alert.id), "value": value, "threshold": alert.threshold},
        )
        await _notify(alert, user, resource, value)
    alert.triggered = met


async def run_due_alerts(db: AsyncSession, now: datetime) -> int:
    """Check every enabled alert whose interval has passed. Returns how many ran."""
    alerts = (
        await db.scalars(
            select(DataAlert).where(
                DataAlert.enabled.is_(True),
                or_(
                    DataAlert.last_checked_at.is_(None),
                    DataAlert.last_checked_at
                    + func.make_interval(0, 0, 0, 0, 0, DataAlert.check_every_minutes)
                    <= now,
                ),
            )
        )
    ).all()
    for alert in alerts:
        await check_alert(db, alert, now)
        await db.commit()
    return len(alerts)
