"""Scheduled email reports on a table (organization members whose role may export)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.core.rate_limit import enforce_rate_limit
from app.data_alerts.service import count_matching
from app.organizations.models import OrganizationMember
from app.permissions.roles import ROLES_EXPORTING, Permission, has_permission
from app.queries.schemas import QueryFilter, QuerySort
from app.records.context import DataContext, get_data_context
from app.scheduled_reports.models import ScheduledReport
from app.scheduled_reports.service import schedule_next, send_report
from app.users.models import User

router = APIRouter(prefix="/resources/{resource_id}/reports", tags=["scheduled-reports"])
MAX_REPORTS_PER_PERSON = 20
MAX_RECIPIENTS = 20


class InvalidRecipientsError(AppError):
    code = "INVALID_RECIPIENTS"


class ReportState(BaseModel):
    filters: list[QueryFilter] = Field(default_factory=list, max_length=20)
    sort: QuerySort | None = None
    search: str = Field(default="", max_length=200)


class Schedule(BaseModel):
    frequency: Literal["daily", "weekly", "monthly"]
    hour: int = Field(ge=0, le=23)
    weekday: int | None = Field(default=None, ge=0, le=6)
    day_of_month: int | None = Field(default=None, ge=1, le=28)

    @model_validator(mode="after")
    def _complete(self) -> "Schedule":
        if self.frequency == "weekly" and self.weekday is None:
            raise ValueError("Choose a weekday for a weekly report")
        if self.frequency == "monthly" and self.day_of_month is None:
            raise ValueError("Choose a day of the month for a monthly report")
        return self


class ReportIn(Schedule):
    name: str = Field(min_length=1, max_length=120)
    state: ReportState = Field(default_factory=ReportState)
    format: Literal["csv", "xlsx"] = "xlsx"
    recipient_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_RECIPIENTS)


class ReportUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    recipient_ids: list[uuid.UUID] | None = Field(
        default=None, min_length=1, max_length=MAX_RECIPIENTS
    )
    schedule: Schedule | None = None


class Recipient(BaseModel):
    user_id: uuid.UUID
    full_name: str | None


class ReportOut(BaseModel):
    id: uuid.UUID
    name: str
    state: dict[str, Any]
    format: str
    frequency: str
    hour: int
    weekday: int | None
    day_of_month: int | None
    recipients: list[Recipient]
    enabled: bool
    next_run_at: datetime
    last_run_at: datetime | None
    last_sent: int | None
    last_error: str | None
    created_by_name: str | None
    mine: bool


async def _role(db: AsyncSession, ctx: DataContext) -> Any:
    return await db.scalar(
        select(OrganizationMember.role).where(
            OrganizationMember.organization_id == ctx.organization_id,
            OrganizationMember.user_id == ctx.actor_user_id,
        )
    )


async def _out(db: AsyncSession, report: ScheduledReport, me: uuid.UUID | None) -> ReportOut:
    ids = [uuid.UUID(r) for r in report.recipient_ids]
    names = dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all())
    creator = await db.scalar(select(User.full_name).where(User.id == report.created_by))
    return ReportOut(
        id=report.id,
        name=report.name,
        state=report.state,
        format=report.format,
        frequency=report.frequency,
        hour=report.hour,
        weekday=report.weekday,
        day_of_month=report.day_of_month,
        recipients=[Recipient(user_id=i, full_name=names.get(i)) for i in ids],
        enabled=report.enabled,
        next_run_at=report.next_run_at,
        last_run_at=report.last_run_at,
        last_sent=report.last_sent,
        last_error=report.last_error,
        created_by_name=creator,
        mine=report.created_by == me,
    )


def _require_export(ctx: DataContext) -> None:
    if not ctx.can_export:
        raise PermissionDeniedError("Your role cannot export data.", code="EXPORT_NOT_ALLOWED")


async def _check_recipients(db: AsyncSession, ctx: DataContext, ids: list[uuid.UUID]) -> list[str]:
    """Recipients must be members of this organization whose role may export."""
    unique = list(dict.fromkeys(ids))
    roles = dict(
        (
            await db.execute(
                select(OrganizationMember.user_id, OrganizationMember.role).where(
                    OrganizationMember.organization_id == ctx.organization_id,
                    OrganizationMember.user_id.in_(unique),
                )
            )
        ).all()
    )
    for user_id in unique:
        if user_id not in roles:
            raise InvalidRecipientsError("Recipients must be members of this organization.")
        if roles[user_id] not in ROLES_EXPORTING:
            raise InvalidRecipientsError(
                "Some recipients' roles cannot export data.", code="RECIPIENT_CANNOT_EXPORT"
            )
    return [str(u) for u in unique]


async def _load(db: AsyncSession, ctx: DataContext, report_id: uuid.UUID) -> ScheduledReport:
    report = await db.get(ScheduledReport, report_id)
    if report is None or report.resource_id != ctx.resource.id:
        raise NotFoundError("Report not found.")
    if report.created_by != ctx.actor_user_id:
        role = await _role(db, ctx)
        if role is None or not has_permission(role, Permission.ORG_UPDATE):
            raise NotFoundError("Report not found.")
    return report


def _audit(
    db: AsyncSession, ctx: DataContext, action: str, report: ScheduledReport, request: Request
) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.actor_user_id,
        organization_id=ctx.organization_id,
        project_id=ctx.project_id,
        resource_type="resource",
        resource_id=ctx.resource.id,
        client=get_client_info(request),
        details={
            "report_id": str(report.id),
            "name": report.name,
            "recipients": report.recipient_ids,
            "frequency": report.frequency,
        },
    )


@router.get("", response_model=list[ReportOut])
async def list_reports(
    ctx: DataContext = Depends(get_data_context), db: AsyncSession = Depends(get_db)
) -> list[ReportOut]:
    """Your reports on this table (owners and admins see everyone's)."""
    _require_export(ctx)
    stmt = (
        select(ScheduledReport)
        .where(ScheduledReport.resource_id == ctx.resource.id)
        .order_by(ScheduledReport.created_at.desc())
    )
    role = await _role(db, ctx)
    if role is None or not has_permission(role, Permission.ORG_UPDATE):
        stmt = stmt.where(ScheduledReport.created_by == ctx.actor_user_id)
    return [await _out(db, r, ctx.actor_user_id) for r in (await db.scalars(stmt)).all()]


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def create_report(
    body: ReportIn,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    _require_export(ctx)
    assert ctx.actor_user_id is not None  # noqa: S101 - members only (get_data_context)
    mine = await db.scalars(
        select(ScheduledReport.id).where(ScheduledReport.created_by == ctx.actor_user_id)
    )
    if len(mine.all()) >= MAX_REPORTS_PER_PERSON:
        raise PermissionDeniedError(
            f"You can have up to {MAX_REPORTS_PER_PERSON} reports.", code="REPORT_LIMIT_REACHED"
        )
    # The filters, search and sort must be valid for the creator's own access.
    await count_matching(db, ctx.resource, ctx.access, list(body.state.filters), body.state.search)
    if body.state.sort is not None:
        ctx.access.readable(body.state.sort.field)
    report = ScheduledReport(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        resource_id=ctx.resource.id,
        created_by=ctx.actor_user_id,
        name=body.name,
        state=body.state.model_dump(mode="json"),
        format=body.format,
        frequency=body.frequency,
        hour=body.hour,
        weekday=body.weekday if body.frequency == "weekly" else None,
        day_of_month=body.day_of_month if body.frequency == "monthly" else None,
        recipient_ids=await _check_recipients(db, ctx, body.recipient_ids),
    )
    schedule_next(report, utcnow())
    db.add(report)
    await db.flush()
    _audit(db, ctx, "scheduled_report.create", report, request)
    await db.commit()
    return await _out(db, report, ctx.actor_user_id)


@router.patch("/{report_id}", response_model=ReportOut)
async def update_report(
    report_id: uuid.UUID,
    body: ReportUpdate,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    _require_export(ctx)
    report = await _load(db, ctx, report_id)
    if body.name is not None:
        report.name = body.name
    if body.recipient_ids is not None:
        report.recipient_ids = await _check_recipients(db, ctx, body.recipient_ids)
    if body.schedule is not None:
        report.frequency = body.schedule.frequency
        report.hour = body.schedule.hour
        report.weekday = body.schedule.weekday if report.frequency == "weekly" else None
        report.day_of_month = body.schedule.day_of_month if report.frequency == "monthly" else None
    if body.enabled is not None:
        report.enabled = body.enabled
    if body.schedule is not None or body.enabled:
        schedule_next(report, utcnow())
    _audit(db, ctx, "scheduled_report.update", report, request)
    await db.commit()
    return await _out(db, report, ctx.actor_user_id)


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    report_id: uuid.UUID,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    report = await _load(db, ctx, report_id)
    _audit(db, ctx, "scheduled_report.delete", report, request)
    await db.delete(report)
    await db.commit()


@router.post("/{report_id}/send", response_model=ReportOut)
async def send_now(
    report_id: uuid.UUID,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    """Send the report right away (counts against the export rate limit)."""
    _require_export(ctx)
    report = await _load(db, ctx, report_id)
    await enforce_rate_limit(
        "records_export", ctx.actor_key, get_settings().rate_limit_exports_per_hour, 3600
    )
    _audit(db, ctx, "scheduled_report.send_now", report, request)
    await send_report(db, report, utcnow(), manual=True)
    await db.commit()
    return await _out(db, report, ctx.actor_user_id)
