"""Data alerts on a table: create, list, change, delete (organization members only)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.database import get_db, utcnow
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.data_alerts.models import DataAlert
from app.data_alerts.service import CHECK_INTERVALS, count_matching, is_met
from app.organizations.models import OrganizationMember
from app.permissions.roles import Permission, has_permission
from app.queries.schemas import QueryFilter
from app.records.context import DataContext, get_data_context
from app.resources.models import Operation
from app.users.models import User

router = APIRouter(prefix="/resources/{resource_id}/alerts", tags=["data-alerts"])
MAX_ALERTS_PER_PERSON = 20


class AlertIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    filters: list[QueryFilter] = Field(default_factory=list, max_length=10)
    comparison: Literal["gt", "gte", "lt", "lte", "eq"]
    threshold: int = Field(ge=0, le=1_000_000_000)
    check_every_minutes: int = 60

    @field_validator("check_every_minutes")
    @classmethod
    def _interval(cls, value: int) -> int:
        if value not in CHECK_INTERVALS:
            raise ValueError(f"Choose one of {CHECK_INTERVALS} minutes")
        return value


class AlertUpdate(BaseModel):
    enabled: bool | None = None
    threshold: int | None = Field(default=None, ge=0, le=1_000_000_000)


class AlertOut(BaseModel):
    id: uuid.UUID
    name: str
    filters: list[dict[str, Any]]
    comparison: str
    threshold: int
    check_every_minutes: int
    enabled: bool
    triggered: bool
    last_value: int | None
    last_checked_at: datetime | None
    last_triggered_at: datetime | None
    last_error: str | None
    created_by: uuid.UUID
    created_by_name: str | None
    mine: bool


def _out(alert: DataAlert, creator: str | None, me: uuid.UUID | None) -> AlertOut:
    return AlertOut(
        id=alert.id,
        name=alert.name,
        filters=alert.filters,
        comparison=alert.comparison,
        threshold=alert.threshold,
        check_every_minutes=alert.check_every_minutes,
        enabled=alert.enabled,
        triggered=alert.triggered,
        last_value=alert.last_value,
        last_checked_at=alert.last_checked_at,
        last_triggered_at=alert.last_triggered_at,
        last_error=alert.last_error,
        created_by=alert.created_by,
        created_by_name=creator,
        mine=alert.created_by == me,
    )


async def _can_manage_all(db: AsyncSession, ctx: DataContext) -> bool:
    role = await db.scalar(
        select(OrganizationMember.role).where(
            OrganizationMember.organization_id == ctx.organization_id,
            OrganizationMember.user_id == ctx.actor_user_id,
        )
    )
    return role is not None and has_permission(role, Permission.ORG_UPDATE)


async def _load(db: AsyncSession, ctx: DataContext, alert_id: uuid.UUID) -> DataAlert:
    alert = await db.get(DataAlert, alert_id)
    if alert is None or alert.resource_id != ctx.resource.id:
        raise NotFoundError("Alert not found.")
    if alert.created_by != ctx.actor_user_id and not await _can_manage_all(db, ctx):
        raise NotFoundError("Alert not found.")
    return alert


def _audit(
    db: AsyncSession, ctx: DataContext, action: str, alert: DataAlert, request: Request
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
        details={"alert_id": str(alert.id), "name": alert.name},
    )


@router.get("", response_model=list[AlertOut])
async def list_alerts(
    ctx: DataContext = Depends(get_data_context), db: AsyncSession = Depends(get_db)
) -> list[AlertOut]:
    """Your alerts on this table (owners and admins see everyone's)."""
    ctx.access.require(Operation.GET)
    stmt = (
        select(DataAlert, User.full_name)
        .join(User, User.id == DataAlert.created_by)
        .where(DataAlert.resource_id == ctx.resource.id)
        .order_by(DataAlert.created_at.desc())
    )
    if not await _can_manage_all(db, ctx):
        stmt = stmt.where(DataAlert.created_by == ctx.actor_user_id)
    return [_out(a, name, ctx.actor_user_id) for a, name in (await db.execute(stmt)).all()]


@router.post("", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
async def create_alert(
    body: AlertIn,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    ctx.access.require(Operation.GET)
    assert ctx.actor_user_id is not None  # noqa: S101 - members only (get_data_context)
    mine = await db.scalars(select(DataAlert.id).where(DataAlert.created_by == ctx.actor_user_id))
    if len(mine.all()) >= MAX_ALERTS_PER_PERSON:
        raise PermissionDeniedError(
            f"You can have up to {MAX_ALERTS_PER_PERSON} alerts.", code="ALERT_LIMIT_REACHED"
        )
    # Validates the filters against this person's access and gives the current value.
    value = await count_matching(db, ctx.resource, ctx.access, list(body.filters))
    alert = DataAlert(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        resource_id=ctx.resource.id,
        created_by=ctx.actor_user_id,
        name=body.name,
        filters=[f.model_dump(mode="json") for f in body.filters],
        comparison=body.comparison,
        threshold=body.threshold,
        check_every_minutes=body.check_every_minutes,
        last_checked_at=utcnow(),
        last_value=value,
    )
    # Already true now: no email for that; the next change from false to true sends one.
    alert.triggered = is_met(alert, value)
    db.add(alert)
    await db.flush()
    _audit(db, ctx, "data_alert.create", alert, request)
    await db.commit()
    return _out(alert, None, ctx.actor_user_id)


@router.patch("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: uuid.UUID,
    body: AlertUpdate,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    alert = await _load(db, ctx, alert_id)
    if body.enabled is not None:
        alert.enabled = body.enabled
    if body.threshold is not None:
        alert.threshold = body.threshold
        if alert.last_value is not None:
            alert.triggered = is_met(alert, alert.last_value)
    _audit(db, ctx, "data_alert.update", alert, request)
    await db.commit()
    return _out(alert, None, ctx.actor_user_id)


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alert(
    alert_id: uuid.UUID,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    alert = await _load(db, ctx, alert_id)
    _audit(db, ctx, "data_alert.delete", alert, request)
    await db.delete(alert)
    await db.commit()
