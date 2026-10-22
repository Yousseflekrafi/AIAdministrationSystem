"""Records API: CRUD on customer data, always through the permission engine.

Flow per request: resource context (tenant) → ResourceAccess (permission engine) →
planner (parameterized statement) → validator (independent check) → executor →
audit (mutations and denials).
"""

import json
from collections.abc import Callable, Coroutine
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals import service as approvals
from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.core.rate_limit import enforce_rate_limit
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
from app.records.context import DataContext, get_data_context
from app.records.export import build_export
from app.resources.models import Operation

DataContextDependency = Callable[..., Coroutine[Any, Any, DataContext]]

_filters_adapter = TypeAdapter(list[QueryFilter])


class ConfirmationRequiredError(AppError):
    status_code = 422
    code = "CONFIRMATION_REQUIRED"
    message = 'Type "DELETE" to confirm this bulk deletion.'


async def audit_denial(
    db: AsyncSession, ctx: DataContext, request: Request, action: str, op: Operation, reason: str
) -> None:
    await record_audit_now(
        db,
        action=action,
        status=AuditStatus.DENIED,
        actor_user_id=ctx.actor_user_id,
        actor_type=ctx.actor_type,
        organization_id=ctx.organization_id,
        project_id=ctx.project_id,
        resource_type="resource",
        resource_id=ctx.resource.id,
        operation=op.value,
        client=get_client_info(request),
        details={"resource": ctx.resource.slug, "reason": reason, **ctx.actor_details},
    )


async def authorize(
    ctx: DataContext, op: Operation, db: AsyncSession, request: Request, action: str | None = None
) -> ResourceAccess:
    """Check the operation; record denials so they show up in monitoring."""
    try:
        ctx.access.require(op)
    except PermissionDeniedError as exc:
        await audit_denial(db, ctx, request, action or f"records.{op.value.lower()}", op, exc.code)
        raise
    return ctx.access


async def submit_for_approval(
    db: AsyncSession,
    ctx: DataContext,
    request: Request,
    op: Operation,
    *,
    record_ids: list[str] | None = None,
    values: dict[str, Any] | None = None,
) -> JSONResponse:
    """The table requires approval: store the change and answer 202 Accepted."""
    change = await approvals.submit(db, ctx, request, op, record_ids=record_ids, values=values)
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"change_request": {"id": str(change.id), "status": change.status}},
    )


async def engine_for(ctx: DataContext, db: AsyncSession) -> Any:
    connection = await db.get(DatabaseConnection, ctx.resource.connection_id)
    if connection is None:
        raise NotFoundError("Connection not found.")
    return get_customer_engine(connection)


def serialize(access: ResourceAccess, row: Row[Any]) -> RecordOut:
    mapping = row._mapping
    pk = access.single_primary_key
    values = {}
    for name, info in access.fields.items():
        raw = mapping.get(name)
        values[name] = mask_value(raw) if info.masked else to_json_value(raw)
    record_id = str(to_json_value(mapping[pk])) if pk and pk in mapping else None
    return RecordOut(id=record_id, values=values)


def _number(value: Any) -> float | None:
    return None if value is None else round(float(value), 4)


def _parse_sort(sort: list[str]) -> list[QuerySort]:
    return [
        QuerySort(field=s.lstrip("-"), direction="desc" if s.startswith("-") else "asc")
        for s in sort
        if s.strip("-")
    ]


def parse_filters(raw: str | None) -> list[QueryFilter]:
    if not raw:
        return []
    try:
        filters = _filters_adapter.validate_python(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise planner.InvalidValueError("The filters parameter is invalid.") from exc
    if len(filters) > 20:
        raise planner.InvalidValueError("At most 20 filters are allowed.")
    return filters


def audit_success(
    db: AsyncSession,
    ctx: DataContext,
    request: Request,
    op: Operation,
    action: str,
    *,
    details: dict[str, Any],
    affected_count: int | None = None,
) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.actor_user_id,
        actor_type=ctx.actor_type,
        organization_id=ctx.organization_id,
        project_id=ctx.project_id,
        resource_type="resource",
        resource_id=ctx.resource.id,
        operation=op.value,
        affected_count=affected_count,
        client=get_client_info(request),
        details={"resource": ctx.resource.slug, **details, **ctx.actor_details},
    )


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["csv", "xlsx"] = "xlsx"
    search: str | None = Field(default=None, max_length=200)
    filters: list[QueryFilter] = Field(default_factory=list, max_length=20)
    sort: list[QuerySort] = Field(default_factory=list, max_length=3)


def build_records_router(prefix: str, dependency: DataContextDependency) -> APIRouter:
    """The records endpoints for one kind of caller (members or embedded visitors)."""
    router = APIRouter(prefix=prefix, tags=["records"])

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
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> RecordPage:
        access = await authorize(ctx, Operation.GET, db, request)
        settings = get_settings()
        size = min(
            page_size or int((ctx.resource.settings or {}).get("page_size", 25)),
            settings.max_page_size,
        )
        count_stmt, rows_stmt = planner.build_select(
            access,
            filters=parse_filters(filters),
            search=search,
            sort=_parse_sort(sort),
            page=page,
            page_size=size,
        )
        validate_statement(count_stmt, access, Operation.GET, max_rows=settings.max_page_size)
        validate_statement(rows_stmt, access, Operation.GET, max_rows=settings.max_page_size)
        total, rows = await run_read(await engine_for(ctx, db), count_stmt, rows_stmt)
        return RecordPage(
            items=[serialize(access, r) for r in rows], total=total or 0, page=page, page_size=size
        )

    @router.get("/aggregate", response_model=AggregateResult)
    async def aggregate_records(
        request: Request,
        group_by: str = Query(min_length=1, max_length=63),
        bucket: Literal["day", "week", "month"] = Query(default="day"),
        metric: Literal["count", "sum", "avg", "min", "max"] = Query(default="count"),
        value_field: str | None = Query(default=None, max_length=63),
        search: str | None = Query(default=None, max_length=200),
        filters: str | None = Query(default=None, max_length=10_000),
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> AggregateResult:
        """Chart data: counts per category or per time bucket, under the same filters."""
        access = await authorize(ctx, Operation.GET, db, request)
        count_stmt, stmt, kind = planner.build_aggregate(
            access,
            field=group_by,
            bucket=bucket,
            filters=parse_filters(filters),
            search=search,
            metric=metric,
            value_field=value_field,
        )
        max_rows = planner.MAX_TIME_BUCKETS
        validate_statement(count_stmt, access, Operation.GET, max_rows=max_rows)
        validate_statement(stmt, access, Operation.GET, max_rows=max_rows)
        total, rows = await run_read(await engine_for(ctx, db), count_stmt, stmt)
        return AggregateResult(
            field=group_by,
            kind=kind,
            bucket=bucket if kind == "time" else None,
            metric=metric,
            value_field=value_field if metric != "count" else None,
            buckets=[
                AggregateBucket(
                    key=to_json_value(r._mapping["key"]),
                    count=int(r._mapping["count"]),
                    value=_number(r._mapping.get("value")),
                )
                for r in rows
            ],
            total=total or 0,
        )

    @router.get("/{record_id}", response_model=RecordOut)
    async def get_record(
        record_id: str,
        request: Request,
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> RecordOut:
        access = await authorize(ctx, Operation.GET, db, request)
        stmt = planner.build_get_one(access, record_id)
        validate_statement(stmt, access, Operation.GET, max_rows=1)
        _, rows = await run_read(await engine_for(ctx, db), None, stmt)
        if not rows:
            raise NotFoundError("Record not found.")
        return serialize(access, rows[0])

    @router.post("", response_model=RecordOut, status_code=status.HTTP_201_CREATED)
    async def create_record(
        body: RecordValues,
        request: Request,
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> RecordOut | JSONResponse:
        access = await authorize(ctx, Operation.POST, db, request)
        if approvals.requires_approval(ctx):
            return await submit_for_approval(db, ctx, request, Operation.POST, values=body.values)
        stmt = planner.build_insert(access, body.values)
        validate_statement(stmt, access, Operation.POST, max_rows=1)
        rows = await run_write(await engine_for(ctx, db), stmt, expected=1)
        record = serialize(access, rows[0])
        audit_success(
            db,
            ctx,
            request,
            Operation.POST,
            "records.create",
            affected_count=1,
            details={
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
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> RecordOut | JSONResponse:
        access = await authorize(ctx, Operation.PUT, db, request)
        if approvals.requires_approval(ctx):
            return await submit_for_approval(
                db, ctx, request, Operation.PUT, record_ids=[record_id], values=body.values
            )
        stmt = planner.build_update(access, record_id, body.values)
        validate_statement(stmt, access, Operation.PUT, max_rows=1)
        rows = await run_write(await engine_for(ctx, db), stmt, expected=None)
        if not rows:
            raise NotFoundError("Record not found.")
        record = serialize(access, rows[0])
        audit_success(
            db,
            ctx,
            request,
            Operation.PUT,
            "records.update",
            affected_count=len(rows),
            details={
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
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> Response:
        access = await authorize(ctx, Operation.DELETE, db, request)
        if approvals.requires_approval(ctx):
            return await submit_for_approval(
                db, ctx, request, Operation.DELETE, record_ids=[record_id]
            )
        stmt = planner.build_delete(access, [record_id])
        validate_statement(stmt, access, Operation.DELETE, max_rows=1)
        rows = await run_write(await engine_for(ctx, db), stmt, expected=None)
        if not rows:
            raise NotFoundError("Record not found.")
        audit_success(
            db,
            ctx,
            request,
            Operation.DELETE,
            "records.delete",
            affected_count=len(rows),
            details={"record_id": record_id},
        )
        await db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post("/bulk-delete", response_model=BulkDeleteResult)
    async def bulk_delete(
        body: BulkDeleteRequest,
        request: Request,
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> BulkDeleteResult | JSONResponse:
        """Without ``confirm`` this only previews how many records match. With
        ``confirm == "DELETE"`` it deletes them in one transaction, rolled back if the
        count changed since the preview."""
        access = await authorize(ctx, Operation.DELETE, db, request)
        settings = get_settings()
        ids = list(dict.fromkeys(str(i) for i in body.ids))
        if len(ids) > settings.max_bulk_delete:
            raise planner.InvalidValueError(
                f"At most {settings.max_bulk_delete} records can be deleted at once."
            )
        engine = await engine_for(ctx, db)
        count_stmt = planner.build_count_ids(access, ids)
        validate_statement(count_stmt, access, Operation.GET, max_rows=settings.max_bulk_delete)
        matched = int(await run_scalar(engine, count_stmt))
        if body.confirm is None:
            return BulkDeleteResult(matched=matched, deleted=0, executed=False)
        if body.confirm != "DELETE":
            raise ConfirmationRequiredError()
        if approvals.requires_approval(ctx):
            return await submit_for_approval(db, ctx, request, Operation.DELETE, record_ids=ids)
        stmt = planner.build_delete(access, ids)
        validate_statement(stmt, access, Operation.DELETE, max_rows=settings.max_bulk_delete)
        rows = await run_write(engine, stmt, expected=matched)
        audit_success(
            db,
            ctx,
            request,
            Operation.DELETE,
            "records.bulk_delete",
            affected_count=len(rows),
            details={"requested": len(ids)},
        )
        await db.commit()
        return BulkDeleteResult(matched=matched, deleted=len(rows), executed=True)

    @router.post("/export")
    async def export_records(
        body: ExportRequest,
        request: Request,
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> Response:
        """Download the records matching the current search, filters and sort.

        Same permission path as listing (masked columns stay masked), plus: the role
        must be allowed to export, at most ``MAX_EXPORT_ROWS`` rows, rate limited.
        """
        access = await authorize(ctx, Operation.GET, db, request, action="records.export")
        if not ctx.can_export:
            await audit_denial(
                db, ctx, request, "records.export", Operation.GET, "EXPORT_NOT_ALLOWED"
            )
            raise PermissionDeniedError("Your role cannot export data.", code="EXPORT_NOT_ALLOWED")
        settings = get_settings()
        await enforce_rate_limit(
            "records_export", ctx.actor_key, settings.rate_limit_exports_per_hour, 3600
        )
        file = await build_export(
            await engine_for(ctx, db),
            ctx.resource.label,
            access,
            filters=body.filters,
            search=body.search,
            sort=body.sort,
            fmt=body.format,
        )
        audit_success(
            db,
            ctx,
            request,
            Operation.GET,
            "records.export",
            affected_count=file.exported,
            details={
                "format": body.format,
                "fields": file.columns,
                "filter_fields": sorted({f.field for f in body.filters}),
                "truncated": file.total > file.exported,
            },
        )
        await db.commit()
        filename = f"{ctx.resource.slug}.{body.format}"
        return Response(
            content=file.content,
            media_type=file.media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Total-Count": str(file.total),
                "X-Exported-Count": str(file.exported),
            },
        )

    return router


router = build_records_router("/resources/{resource_id}/records", get_data_context)

__all__ = ["FieldNotAllowedError", "router"]
