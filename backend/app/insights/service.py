"""Live numbers for resource cards: record count, 14-day trend and status hints.

Every number is computed through the permission engine: statements are built by the
planner from the caller's ``ResourceAccess`` and checked by the validator, so a card
can never reveal a hidden column, a masked column's distribution, or a resource the
role cannot read.
"""

import asyncio
import re
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import utcnow
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.permissions.engine import FieldAccessInfo, ResourceAccess
from app.queries import planner
from app.queries.executor import run_read, run_scalar
from app.queries.schemas import QueryFilter
from app.queries.types import FilterOperator, TypeCategory, to_json_value
from app.queries.validator import validate_statement
from app.resources.models import Operation

logger = get_logger(__name__)

TREND_DAYS = 14
RESOURCE_TIMEOUT_SECONDS = 10
_TIME_PREFERRED = re.compile(
    r"^(created|inserted|ordered|placed|signed_up|registered)(_at|_on)?$|date", re.I
)
_STATUS_FIELD = re.compile(r"^(status|state|\w+_status)$", re.I)
ATTENTION = re.compile(
    r"pending|fail|error|refund|cancel|overdue|past_due|block|suspend|unpaid|declin|disput"
    r"|paus|inactive|churn|reject|expired|open",
    re.I,
)


class DailyPoint(BaseModel):
    date: date
    count: int


class Trend(BaseModel):
    field: str
    points: list[DailyPoint]
    this_week: int
    last_week: int
    change_pct: float | None


class StatusCount(BaseModel):
    value: str
    count: int


class StatusHint(BaseModel):
    field: str
    items: list[StatusCount]


class ResourceNumbers(BaseModel):
    record_count: int | None = None
    trend: Trend | None = None
    status: StatusHint | None = None
    error: str | None = None


def trend_field(access: ResourceAccess) -> FieldAccessInfo | None:
    candidates = [
        f
        for f in access.fields.values()
        if f.filterable and f.category in (TypeCategory.DATE, TypeCategory.DATETIME)
    ]
    preferred = [f for f in candidates if _TIME_PREFERRED.search(f.name)]
    ordered = preferred or candidates
    return ordered[0] if ordered else None


def status_field(access: ResourceAccess) -> FieldAccessInfo | None:
    for f in access.fields.values():
        if f.filterable and f.category is TypeCategory.TEXT and _STATUS_FIELD.match(f.name):
            return f
    return None


def _calendar(today: date) -> list[date]:
    first = today - timedelta(days=TREND_DAYS - 1)
    return [first + timedelta(days=i) for i in range(TREND_DAYS)]


async def _numbers(access: ResourceAccess, engine: AsyncEngine) -> ResourceNumbers:
    max_rows = planner.MAX_TIME_BUCKETS
    count_stmt, _ = planner.build_select(
        access, filters=[], search=None, sort=[], page=1, page_size=1
    )
    validate_statement(count_stmt, access, Operation.GET, max_rows=1)
    numbers = ResourceNumbers(record_count=int(await run_scalar(engine, count_stmt)))
    rows: Any

    time_info = trend_field(access)
    if time_info is not None:
        days = _calendar(utcnow().date())
        since = QueryFilter(
            field=time_info.name, operator=FilterOperator.GTE, value=days[0].isoformat()
        )
        _, stmt, _ = planner.build_aggregate(
            access, field=time_info.name, bucket="day", filters=[since], search=None
        )
        validate_statement(stmt, access, Operation.GET, max_rows=max_rows)
        _, rows = await run_read(engine, None, stmt)
        by_day: dict[date, int] = {}
        for row in rows:
            key = row._mapping["key"]
            day = key.date() if hasattr(key, "date") else key
            by_day[day] = by_day.get(day, 0) + int(row._mapping["count"])
        points = [DailyPoint(date=d, count=by_day.get(d, 0)) for d in days]
        this_week = sum(p.count for p in points[-7:])
        last_week = sum(p.count for p in points[:7])
        change = round((this_week - last_week) / last_week * 100, 1) if last_week else None
        numbers.trend = Trend(
            field=time_info.name,
            points=points,
            this_week=this_week,
            last_week=last_week,
            change_pct=change,
        )

    status_info = status_field(access)
    if status_info is not None:
        _, stmt, _ = planner.build_aggregate(
            access, field=status_info.name, bucket="day", filters=[], search=None
        )
        validate_statement(stmt, access, Operation.GET, max_rows=max_rows)
        _, rows = await run_read(engine, None, stmt)
        items = [
            StatusCount(value=str(to_json_value(r._mapping["key"])), count=int(r._mapping["count"]))
            for r in rows
            if r._mapping["key"] is not None and ATTENTION.search(str(r._mapping["key"]))
        ]
        if items:
            numbers.status = StatusHint(field=status_info.name, items=items[:3])
    return numbers


async def resource_numbers(access: ResourceAccess, engine: AsyncEngine) -> ResourceNumbers:
    """Numbers for one resource; failures stay on that card instead of breaking the page."""
    try:
        return await asyncio.wait_for(_numbers(access, engine), RESOURCE_TIMEOUT_SECONDS)
    except AppError as exc:
        return ResourceNumbers(error=exc.message)
    except TimeoutError:
        return ResourceNumbers(error="The database took too long to answer.")
