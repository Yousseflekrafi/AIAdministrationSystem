"""Changes waiting for approval: the requester's own, and every one for approvers."""

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.models import ChangeRequest, ChangeStatus
from app.approvals.service import apply, notify_requester
from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.core.client_info import get_client_info
from app.core.database import get_db, utcnow
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.data_alerts.service import member_access
from app.organizations.dependencies import OrgContext, require_org_permission
from app.permissions.engine import resolve_access
from app.permissions.roles import ROLES_APPROVING, Permission
from app.resources.models import Operation, Resource
from app.resources.service import get_resource
from app.users.models import User

router = APIRouter(prefix="/organizations/{organization_id}/change-requests", tags=["approvals"])


class ChangeOut(BaseModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    resource_label: str
    operation: str
    record_ids: list[str]
    values: dict[str, Any]
    before: dict[str, Any] | None
    field_labels: dict[str, str]
    status: str
    requested_by_name: str | None
    mine: bool
    decided_by_name: str | None
    decided_at: datetime | None
    note: str | None
    result_record_id: str | None
    created_at: datetime


class ChangeSummary(BaseModel):
    waiting_for_me: int
    my_pending: int


class Decision(BaseModel):
    note: str | None = Field(default=None, max_length=500)


async def _out(db: AsyncSession, change: ChangeRequest, me: uuid.UUID) -> ChangeOut:
    resource = await get_resource(db, change.resource_id)
    names = dict(
        (
            await db.execute(
                select(User.id, User.full_name).where(
                    User.id.in_([u for u in (change.requested_by, change.decided_by) if u])
                )
            )
        ).all()
    )
    labels = {f.column_name: f.label or f.column_name for f in resource.fields} if resource else {}
    return ChangeOut(
        id=change.id,
        resource_id=change.resource_id,
        resource_label=resource.label if resource else "",
        operation=change.operation,
        record_ids=change.record_ids,
        values=change.values,
        before=change.before,
        field_labels={k: v for k, v in labels.items() if k in change.values},
        status=change.status,
        requested_by_name=names.get(change.requested_by),
        mine=change.requested_by == me,
        decided_by_name=names.get(change.decided_by) if change.decided_by else None,
        decided_at=change.decided_at,
        note=change.note,
        result_record_id=change.result_record_id,
        created_at=change.created_at,
    )


def _is_approver(ctx: OrgContext) -> bool:
    return ctx.role in ROLES_APPROVING


async def _load(db: AsyncSession, ctx: OrgContext, change_id: uuid.UUID) -> ChangeRequest:
    change = await db.get(ChangeRequest, change_id)
    if change is None or change.organization_id != ctx.organization.id:
        raise NotFoundError("Change not found.")
    if change.requested_by != ctx.current.user.id and not _is_approver(ctx):
        raise NotFoundError("Change not found.")
    return change


def _require_pending(change: ChangeRequest) -> None:
    if change.status != ChangeStatus.PENDING:
        raise ConflictError("This change was already decided.", code="ALREADY_DECIDED")


def _audit_kwargs(
    ctx: OrgContext, change: ChangeRequest, request: Request, action: str
) -> dict[str, Any]:
    return {
        "action": action,
        "actor_user_id": ctx.current.user.id,
        "organization_id": change.organization_id,
        "project_id": change.project_id,
        "resource_type": "resource",
        "resource_id": change.resource_id,
        "operation": change.operation,
        "client": get_client_info(request),
        "details": {
            "change_request_id": str(change.id),
            "requested_by": str(change.requested_by),
            "fields": sorted(change.values),
        },
    }


@router.get("", response_model=list[ChangeOut])
async def list_changes(
    status_filter: Literal["pending", "decided", "all"] = Query("pending", alias="status"),
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> list[ChangeOut]:
    me = ctx.current.user.id
    stmt = (
        select(ChangeRequest)
        .where(ChangeRequest.organization_id == ctx.organization.id)
        .order_by(ChangeRequest.created_at.desc())
        .limit(200)
    )
    if status_filter == "pending":
        stmt = stmt.where(ChangeRequest.status == ChangeStatus.PENDING)
    elif status_filter == "decided":
        stmt = stmt.where(ChangeRequest.status != ChangeStatus.PENDING)
    if not _is_approver(ctx):
        stmt = stmt.where(ChangeRequest.requested_by == me)
    return [await _out(db, c, me) for c in (await db.scalars(stmt)).all()]


@router.get("/summary", response_model=ChangeSummary)
async def summary(
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> ChangeSummary:
    base = (
        select(func.count())
        .select_from(ChangeRequest)
        .where(
            ChangeRequest.organization_id == ctx.organization.id,
            ChangeRequest.status == ChangeStatus.PENDING,
        )
    )
    waiting = int(await db.scalar(base) or 0) if _is_approver(ctx) else 0
    mine = int(await db.scalar(base.where(ChangeRequest.requested_by == ctx.current.user.id)) or 0)
    return ChangeSummary(waiting_for_me=waiting, my_pending=mine)


@router.post("/{change_id}/approve", response_model=ChangeOut)
async def approve(
    change_id: uuid.UUID,
    body: Decision,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> ChangeOut:
    """Apply the change with the requester's current access (the approver's must allow
    the operation too). Fails, and stays pending, if either lost it."""
    change = await _load(db, ctx, change_id)
    if not _is_approver(ctx):
        raise NotFoundError("Change not found.")
    _require_pending(change)
    op = Operation(change.operation)
    resource: Resource | None = await get_resource(db, change.resource_id)
    try:
        if resource is None:
            raise NotFoundError("The table is no longer available.")
        resolve_access(ctx.role, resource).require(op)
        _, _, requester_access = await member_access(
            db, change.organization_id, change.requested_by, change.resource_id
        )
        if requester_access.role in ROLES_APPROVING:
            raise PermissionDeniedError("The requester's role changed; ask them to redo it.")
        result_id = await apply(db, change, requester_access)
    except AppError as exc:
        await record_audit_now(
            db,
            status=AuditStatus.FAILURE,
            **_audit_kwargs(ctx, change, request, "change_request.approve"),
        )
        if exc.code == "ALERT_UNAVAILABLE":
            raise PermissionDeniedError(exc.message, code="REQUESTER_ACCESS_LOST") from exc
        raise
    change.status = ChangeStatus.APPROVED
    change.decided_by = ctx.current.user.id
    change.decided_at = utcnow()
    change.note = body.note
    change.result_record_id = result_id
    kwargs = _audit_kwargs(ctx, change, request, "change_request.approve")
    record_audit(
        db, status=AuditStatus.SUCCESS, affected_count=max(len(change.record_ids), 1), **kwargs
    )
    await db.commit()
    await notify_requester(db, change, resource)
    return await _out(db, change, ctx.current.user.id)


@router.post("/{change_id}/reject", response_model=ChangeOut)
async def reject(
    change_id: uuid.UUID,
    body: Decision,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> ChangeOut:
    change = await _load(db, ctx, change_id)
    if not _is_approver(ctx):
        raise NotFoundError("Change not found.")
    _require_pending(change)
    change.status = ChangeStatus.REJECTED
    change.decided_by = ctx.current.user.id
    change.decided_at = utcnow()
    change.note = body.note
    record_audit(
        db,
        status=AuditStatus.SUCCESS,
        **_audit_kwargs(ctx, change, request, "change_request.reject"),
    )
    await db.commit()
    resource = await get_resource(db, change.resource_id)
    if resource is not None:
        await notify_requester(db, change, resource)
    return await _out(db, change, ctx.current.user.id)


@router.post("/{change_id}/cancel", response_model=ChangeOut)
async def cancel(
    change_id: uuid.UUID,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> ChangeOut:
    """The requester withdraws their own pending change."""
    change = await _load(db, ctx, change_id)
    if change.requested_by != ctx.current.user.id:
        raise NotFoundError("Change not found.")
    _require_pending(change)
    change.status = ChangeStatus.CANCELLED
    change.decided_at = utcnow()
    record_audit(
        db,
        status=AuditStatus.SUCCESS,
        **_audit_kwargs(ctx, change, request, "change_request.cancel"),
    )
    await db.commit()
    return await _out(db, change, ctx.current.user.id)
