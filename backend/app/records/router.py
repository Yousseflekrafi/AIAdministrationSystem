"""Records API: CRUD on customer data, always through the permission engine.

Flow per request: resource context (tenant) → ResourceAccess (permission engine) →
planner (parameterized statement) → validator (independent check) → executor →
audit (mutations and denials).
"""

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.database_connections.engines import get_customer_engine
from app.database_connections.models import DatabaseConnection
from app.permissions.engine import FieldNotAllowedError, ResourceAccess
from app.queries import planner
from app.queries.executor import run_read, run_scalar, run_write
from app.queries.schemas import (
    AggregateBucket,
    AggregateResult,
    BulkDeleteRequest,
    BulkDeleteResult,
    QueryFilter,
    QuerySort,
    RecordOut,
    RecordPage,
    RecordValues,
)
from app.queries.types import mask_value, to_json_value
from app.queries.validator import validate_statement
from app.resources.dependencies import ResourceContext, get_resource_context
from app.resources.models import Operation

router = APIRouter(prefix="/resources/{resource_id}/records", tags=["records"])

_filters_adapter = TypeAdapter(list[QueryFilter])


class ConfirmationRequiredError(AppError):
    status_code = 422
    code = "CONFIRMATION_REQUIRED"
    message = 'Type "DELETE" to confirm this bulk deletion.'


async def _authorize(
    ctx: ResourceContext, op: Operation, db: AsyncSession, request: Request
) -> ResourceAccess:
    """Check the operation; record denials so they show up in monitoring."""
    try:
        ctx.access.require(op)
    except PermissionDeniedError as exc:
        await record_audit_now(
            db,
            action=f"records.{op.value.lower()}",
            status=AuditStatus.DENIED,
            actor_user_id=ctx.project.org.current.user.id,
            organization_id=ctx.project.project.organization_id,
            project_id=ctx.project.project.id,
            resource_type="resource",
            resource_id=ctx.resource.id,
            operation=op.value,
            client=get_client_info(request),
            details={"resource": ctx.resource.slug, "reason": exc.code},
        )
        raise
    return ctx.access


async def _engine_for(ctx: ResourceContext, db: AsyncSession) -> Any:
    connection = await db.get(DatabaseConnection, ctx.resource.connection_id)
    if connection is None:
        raise NotFoundError("Connection not found.")
    return get_customer_engine(connection)


def _serialize(access: ResourceAccess, row: Row[Any]) -> RecordOut:
    mapping = row._mapping
    pk = access.single_primary_key
    values = {}
    for name, info in access.fields.items():
        raw = mapping.get(name)
        values[name] = mask_value(raw) if info.masked else to_json_value(raw)
    record_id = str(to_json_value(mapping[pk])) if pk and pk in mapping else None
    return RecordOut(id=record_id, values=values)


def _parse_sort(sort: list[str]) -> list[QuerySort]:
    return [
        QuerySort(field=s.lstrip("-"), direction="desc" if s.startswith("-") else "asc")
        for s in sort
        if s.strip("-")
    ]


def _parse_filters(raw: str | None) -> list[QueryFilter]:
    if not raw:
        return []
    try:
        filters = _filters_adapter.validate_python(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise planner.InvalidValueError("The filters parameter is invalid.") from exc
    if len(filters) > 20:
        raise planner.InvalidValueError("At most 20 filters are allowed.")
    return filters


def _audit(
    db: AsyncSession,
    ctx: ResourceContext,
    request: Request,
    op: Operation,
    action: str,
    **kwargs: Any,
) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.project.org.current.user.id,
        organization_id=ctx.project.project.organization_id,
        project_id=ctx.project.project.id,
        resource_type="resource",
        resource_id=ctx.resource.id,
        operation=op.value,
        client=get_client_info(request),
        **kwargs,
    )


@router.get("", response_model=RecordPage)
async def list_records(
    request: Request,
    page: int = Query(default=1, ge=1, le=100_000),
    page_size: int | None = Query(default=None, ge=1),
    search: str | None = Query(default=None, max_length=200),
    sort: list[str] = Query(default_factory=list, max_length=3),
    filters: str | None = Query(
        default=None, max_length=10_000, description="JSON list of {field, operator, value}"
    ),
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> RecordPage:
    access = await _authorize(ctx, Operation.GET, db, request)
    settings = get_settings()
    size = min(
        page_size or int((ctx.resource.settings or {}).get("page_size", 25)), settings.max_page_size
    )
    count_stmt, rows_stmt = planner.build_select(
        access,
        filters=_parse_filters(filters),
        search=search,
        sort=_parse_sort(sort),
        page=page,
        page_size=size,
    )
    validate_statement(count_stmt, access, Operation.GET, max_rows=settings.max_page_size)
    validate_statement(rows_stmt, access, Operation.GET, max_rows=settings.max_page_size)
    total, rows = await run_read(await _engine_for(ctx, db), count_stmt, rows_stmt)
    return RecordPage(
        items=[_serialize(access, r) for r in rows], total=total or 0, page=page, page_size=size
    )


@router.get("/aggregate", response_model=AggregateResult)
async def aggregate_records(
    request: Request,
    group_by: str = Query(min_length=1, max_length=63),
    bucket: Literal["day", "week", "month"] = Query(default="day"),
    search: str | None = Query(default=None, max_length=200),
    filters: str | None = Query(default=None, max_length=10_000),
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> AggregateResult:
    """Chart data: counts per category or per time bucket, under the same filters."""
    access = await _authorize(ctx, Operation.GET, db, request)
    count_stmt, stmt, kind = planner.build_aggregate(
        access, field=group_by, bucket=bucket, filters=_parse_filters(filters), search=search
    )
    max_rows = planner.MAX_TIME_BUCKETS
    validate_statement(count_stmt, access, Operation.GET, max_rows=max_rows)
    validate_statement(stmt, access, Operation.GET, max_rows=max_rows)
    total, rows = await run_read(await _engine_for(ctx, db), count_stmt, stmt)
    return AggregateResult(
        field=group_by,
        kind=kind,
        bucket=bucket if kind == "time" else None,
        buckets=[
            AggregateBucket(key=to_json_value(r._mapping["key"]), count=int(r._mapping["count"]))
            for r in rows
        ],
        total=total or 0,
    )


@router.get("/{record_id}", response_model=RecordOut)
async def get_record(
    record_id: str,
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> RecordOut:
    access = await _authorize(ctx, Operation.GET, db, request)
    stmt = planner.build_get_one(access, record_id)
    validate_statement(stmt, access, Operation.GET, max_rows=1)
    _, rows = await run_read(await _engine_for(ctx, db), None, stmt)
    if not rows:
        raise NotFoundError("Record not found.")
    return _serialize(access, rows[0])


@router.post("", response_model=RecordOut, status_code=status.HTTP_201_CREATED)
async def create_record(
    body: RecordValues,
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> RecordOut:
    access = await _authorize(ctx, Operation.POST, db, request)
    stmt = planner.build_insert(access, body.values)
    validate_statement(stmt, access, Operation.POST, max_rows=1)
    rows = await run_write(await _engine_for(ctx, db), stmt, expected=1)
    record = _serialize(access, rows[0])
    _audit(
        db,
        ctx,
        request,
        Operation.POST,
        "records.create",
        affected_count=1,
        details={
            "resource": ctx.resource.slug,
            "record_id": record.id,
            "fields": sorted(body.values),
        },
    )
    await db.commit()
    return record


@router.put("/{record_id}", response_model=RecordOut)
async def update_record(
    record_id: str,
    body: RecordValues,
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> RecordOut:
    access = await _authorize(ctx, Operation.PUT, db, request)
    stmt = planner.build_update(access, record_id, body.values)
    validate_statement(stmt, access, Operation.PUT, max_rows=1)
    rows = await run_write(await _engine_for(ctx, db), stmt, expected=None)
    if not rows:
        raise NotFoundError("Record not found.")
    record = _serialize(access, rows[0])
    _audit(
        db,
        ctx,
        request,
        Operation.PUT,
        "records.update",
        affected_count=len(rows),
        details={
            "resource": ctx.resource.slug,
            "record_id": record.id,
            "fields": sorted(body.values),
        },
    )
    await db.commit()
    return record


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_record(
    record_id: str,
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    access = await _authorize(ctx, Operation.DELETE, db, request)
    stmt = planner.build_delete(access, [record_id])
    validate_statement(stmt, access, Operation.DELETE, max_rows=1)
    rows = await run_write(await _engine_for(ctx, db), stmt, expected=None)
    if not rows:
        raise NotFoundError("Record not found.")
    _audit(
        db,
        ctx,
        request,
        Operation.DELETE,
        "records.delete",
        affected_count=len(rows),
        details={"resource": ctx.resource.slug, "record_id": record_id},
    )
    await db.commit()


@router.post("/bulk-delete", response_model=BulkDeleteResult)
async def bulk_delete(
    body: BulkDeleteRequest,
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> BulkDeleteResult:
    """Without ``confirm`` this only previews how many records match. With
    ``confirm == "DELETE"`` it deletes them in one transaction, rolled back if the
    count changed since the preview."""
    access = await _authorize(ctx, Operation.DELETE, db, request)
    settings = get_settings()
    ids = list(dict.fromkeys(str(i) for i in body.ids))
    if len(ids) > settings.max_bulk_delete:
        raise planner.InvalidValueError(
            f"At most {settings.max_bulk_delete} records can be deleted at once."
        )
    engine = await _engine_for(ctx, db)
    count_stmt = planner.build_count_ids(access, ids)
    validate_statement(count_stmt, access, Operation.GET, max_rows=settings.max_bulk_delete)
    matched = int(await run_scalar(engine, count_stmt))
    if body.confirm is None:
        return BulkDeleteResult(matched=matched, deleted=0, executed=False)
    if body.confirm != "DELETE":
        raise ConfirmationRequiredError()
    stmt = planner.build_delete(access, ids)
    validate_statement(stmt, access, Operation.DELETE, max_rows=settings.max_bulk_delete)
    rows = await run_write(engine, stmt, expected=matched)
    _audit(
        db,
        ctx,
        request,
        Operation.DELETE,
        "records.bulk_delete",
        affected_count=len(rows),
        details={"resource": ctx.resource.slug, "requested": len(ids)},
    )
    await db.commit()
    return BulkDeleteResult(matched=matched, deleted=len(rows), executed=True)


__all__ = ["FieldNotAllowedError", "router"]
