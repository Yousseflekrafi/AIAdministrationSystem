"""Build and email scheduled reports, one file per recipient with their own access."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.email import send_email
from app.core.exceptions import AppError, PermissionDeniedError
from app.core.logging import get_logger
from app.data_alerts.service import member_access
from app.database_connections.engines import get_customer_engine
from app.database_connections.models import DatabaseConnection
from app.permissions.roles import ROLES_EXPORTING
from app.queries.schemas import QueryFilter, QuerySort
from app.records.export import build_export
from app.scheduled_reports.models import ScheduledReport

logger = get_logger(__name__)

FREQUENCIES = ("daily", "weekly", "monthly")


def compute_next_run(
    frequency: str, hour: int, weekday: int | None, day_of_month: int | None, after: datetime
) -> datetime:
    """The first scheduled time strictly after ``after`` (UTC)."""
    after = after.astimezone(UTC)
    candidate = after.replace(hour=hour, minute=0, second=0, microsecond=0)
    if frequency == "daily":
        return candidate if candidate > after else candidate + timedelta(days=1)
    if frequency == "weekly":
        target = weekday or 0
        candidate += timedelta(days=(target - candidate.weekday()) % 7)
        return candidate if candidate > after else candidate + timedelta(days=7)
    day = day_of_month or 1
    candidate = candidate.replace(day=day)
    if candidate > after:
        return candidate
    year, month = (after.year + 1, 1) if after.month == 12 else (after.year, after.month + 1)
    return candidate.replace(year=year, month=month)


def schedule_next(report: ScheduledReport, after: datetime) -> None:
    report.next_run_at = compute_next_run(
        report.frequency, report.hour, report.weekday, report.day_of_month, after
    )


async def _send_to(
    db: AsyncSession, report: ScheduledReport, recipient_id: uuid.UUID, manual: bool
) -> None:
    """Build this recipient's file with their own access and email it; audited."""
    user, resource, access = await member_access(
        db, report.organization_id, recipient_id, report.resource_id
    )
    if access.role not in ROLES_EXPORTING:
        raise PermissionDeniedError("This person's role cannot export data.")
    connection = await db.get(DatabaseConnection, resource.connection_id)
    if connection is None:
        raise PermissionDeniedError("The database connection was removed.")
    state = report.state or {}
    sort = state.get("sort")
    file = await build_export(
        get_customer_engine(connection),
        resource.label,
        access,
        filters=[QueryFilter.model_validate(f) for f in state.get("filters", [])],
        search=state.get("search") or None,
        sort=[QuerySort.model_validate(sort)] if sort else [],
        fmt="xlsx" if report.format == "xlsx" else "csv",
    )
    link = f"{get_settings().frontend_url.rstrip('/')}/app/data/{resource.id}"
    truncated = (
        f"\nOnly the first {file.exported} of {file.total} records are included.\n"
        if file.total > file.exported
        else ""
    )
    body = (
        f"Hello {user.full_name},\n\n"
        f'Here is the report "{report.name}" on {resource.label}: '
        f"{file.exported} records, read with your own access.\n{truncated}\n"
        f"Open the table: {link}\n\n"
        "You get this email because a member of your organization added you to this "
        "scheduled report in AAP."
    )
    filename = f"{resource.slug}-{datetime.now(UTC):%Y-%m-%d}.{report.format}"
    sent = await send_email(
        user.email,
        f"AAP report: {report.name}",
        body,
        attachments=[(filename, file.content, file.media_type)],
    )
    record_audit(
        db,
        action="scheduled_report.sent",
        status=AuditStatus.SUCCESS if sent else AuditStatus.FAILURE,
        actor_user_id=report.created_by,
        organization_id=report.organization_id,
        resource_type="resource",
        resource_id=report.resource_id,
        affected_count=file.exported,
        details={
            "report_id": str(report.id),
            "recipient_user_id": str(user.id),
            "format": report.format,
            "fields": file.columns,
            "truncated": file.total > file.exported,
            "manual": manual,
        },
    )
    if not sent:
        raise PermissionDeniedError("The email could not be sent.")


async def send_report(
    db: AsyncSession, report: ScheduledReport, now: datetime, *, manual: bool = False
) -> int:
    """Send to every recipient still allowed; returns how many got it. Caller commits."""
    sent, problems = 0, []
    for raw in report.recipient_ids:
        try:
            await _send_to(db, report, uuid.UUID(raw), manual)
            sent += 1
        except AppError as exc:
            problems.append(exc.message)
            record_audit(
                db,
                action="scheduled_report.skipped",
                status=AuditStatus.FAILURE,
                actor_user_id=report.created_by,
                organization_id=report.organization_id,
                resource_type="resource",
                resource_id=report.resource_id,
                details={"report_id": str(report.id), "recipient_user_id": raw, "code": exc.code},
            )
        except Exception as exc:  # connection down, timeout
            logger.warning(
                "scheduled_report_failed",
                report_id=str(report.id),
                error=type(exc).__name__,
                exc_info=True,
            )
            problems.append("The report could not be built (database unreachable or too slow).")
    report.last_run_at = now
    report.last_sent = sent
    report.last_error = "; ".join(dict.fromkeys(problems))[:500] or None
    return sent


async def run_due_reports(db: AsyncSession, now: datetime) -> int:
    """Send every enabled report whose time has come. Returns how many ran."""
    reports = (
        await db.scalars(
            select(ScheduledReport).where(
                ScheduledReport.enabled.is_(True), ScheduledReport.next_run_at <= now
            )
        )
    ).all()
    for report in reports:
        # Move the schedule first: a crash mid-send never sends the same report twice.
        schedule_next(report, now)
        await db.commit()
        await send_report(db, report, now)
        await db.commit()
    return len(reports)
