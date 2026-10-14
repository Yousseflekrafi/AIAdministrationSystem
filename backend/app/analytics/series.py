"""Helpers for daily time series built from the audit log (AAP's own database)."""

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditLog, AuditStatus
from app.core.database import utcnow


class DailyActivity(BaseModel):
    date: date
    succeeded: int
    problems: int  # failures + denials


class DailyCount(BaseModel):
    date: date
    count: int


class DailyOperations(BaseModel):
    date: date
    create: int
    update: int
    delete: int


class NamedCount(BaseModel):
    name: str
    count: int


def window(days: int) -> tuple[datetime, list[date]]:
    """Start timestamp and the list of calendar days (UTC), oldest first."""
    today = utcnow().date()
    first = today - timedelta(days=days - 1)
    start = datetime.combine(first, datetime.min.time()).replace(tzinfo=utcnow().tzinfo)
    return start, [first + timedelta(days=i) for i in range(days)]


def _day(column: Any) -> ColumnElement[Any]:
    return cast(func.timezone("UTC", column), Date)


async def daily_activity(
    db: AsyncSession, days: int, *conditions: ColumnElement[bool]
) -> list[DailyActivity]:
    start, calendar = window(days)
    day = _day(AuditLog.created_at)
    rows = await db.execute(
        select(
            day,
            func.count().filter(AuditLog.status == AuditStatus.SUCCESS),
            func.count().filter(AuditLog.status != AuditStatus.SUCCESS),
        )
        .where(AuditLog.created_at >= start, *conditions)
        .group_by(day)
    )
    by_day = {d: (ok, bad) for d, ok, bad in rows.all()}
    return [
        DailyActivity(date=d, succeeded=by_day.get(d, (0, 0))[0], problems=by_day.get(d, (0, 0))[1])
        for d in calendar
    ]


async def daily_operations(
    db: AsyncSession, days: int, organization_id: uuid.UUID
) -> list[DailyOperations]:
    start, calendar = window(days)
    day = _day(AuditLog.created_at)
    kind = case(
        (AuditLog.action == "records.create", "create"),
        (AuditLog.action == "records.update", "update"),
        else_="delete",
    )
    rows = await db.execute(
        select(day, kind, func.coalesce(func.sum(AuditLog.affected_count), func.count()))
        .where(
            AuditLog.created_at >= start,
            AuditLog.organization_id == organization_id,
            AuditLog.status == AuditStatus.SUCCESS,
            AuditLog.action.in_(
                ["records.create", "records.update", "records.delete", "records.bulk_delete"]
            ),
        )
        .group_by(day, kind)
    )
    by_day: dict[date, dict[str, int]] = {}
    for d, k, n in rows.all():
        by_day.setdefault(d, {})[k] = int(n)
    return [
        DailyOperations(
            date=d,
            create=by_day.get(d, {}).get("create", 0),
            update=by_day.get(d, {}).get("update", 0),
            delete=by_day.get(d, {}).get("delete", 0),
        )
        for d in calendar
    ]


async def daily_counts(
    db: AsyncSession, column: Any, days: int, *conditions: ColumnElement[bool]
) -> list[DailyCount]:
    start, calendar = window(days)
    day = _day(column)
    table = column.class_
    rows = await db.execute(
        select(day, func.count())
        .select_from(table)
        .where(column >= start, *conditions)
        .group_by(day)
    )
    by_day: dict[date, int] = {d: int(n) for d, n in rows.all()}
    return [DailyCount(date=d, count=int(by_day.get(d, 0))) for d in calendar]
