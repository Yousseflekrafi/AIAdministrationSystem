"""Submit changes for approval, and apply them once an owner or admin approves."""

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.models import ChangeRequest, ChangeStatus
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.email import send_email
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.database_connections.engines import get_customer_engine
from app.database_connections.models import DatabaseConnection
from app.organizations.models import OrganizationMember
from app.permissions.engine import ResourceAccess
from app.permissions.roles import ROLES_APPROVING
from app.queries import planner
from app.queries.executor import run_read, run_write
from app.queries.validator import validate_statement
from app.records.context import DataContext
from app.resources.models import Operation, Resource
from app.users.models import User

MAX_PENDING_PER_PERSON = 50


def requires_approval(ctx: DataContext) -> bool:
    return bool((ctx.resource.settings or {}).get("require_approval")) and (
        ctx.access.role not in ROLES_APPROVING
    )


def build_statement(
    access: ResourceAccess, op: Operation, record_ids: list[str], values: dict[str, Any]
) -> Any:
    """The planner statement for a change, checked by the validator."""
    if op is Operation.POST:
        stmt = planner.build_insert(access, values)
    elif op is Operation.PUT:
        stmt = planner.build_update(access, record_ids[0], values)
    else:
        stmt = planner.build_delete(access, record_ids)
    validate_statement(stmt, access, op, max_rows=max(len(record_ids), 1))
    return stmt


async def _engine(db: AsyncSession, resource: Resource) -> Any:
    connection = await db.get(DatabaseConnection, resource.connection_id)
    if connection is None:
        raise NotFoundError("Connection not found.")
    return get_customer_engine(connection)


async def _current_values(
    db: AsyncSession, resource: Resource, access: ResourceAccess, record_id: str, fields: list[str]
) -> dict[str, Any]:
    stmt = planner.build_get_one(access, record_id)
    validate_statement(stmt, access, Operation.GET, max_rows=1)
    _, rows = await run_read(await _engine(db, resource), None, stmt)
    if not rows:
        raise NotFoundError("Record not found.")
    from app.records.router import serialize  # avoid an import cycle with the router

    # Read like the table shows it to them: masked columns stay masked.
    shown = serialize(access, rows[0]).values
    return {f: shown.get(f) for f in fields}


async def submit(
    db: AsyncSession,
    ctx: DataContext,
    request: Request,
    op: Operation,
    *,
    record_ids: list[str] | None = None,
    values: dict[str, Any] | None = None,
) -> ChangeRequest:
    """Validate the change with the requester's access and store it for approval."""
    if ctx.actor_user_id is None:
        raise PermissionDeniedError(
            "Changes to this table need approval and can't be made from here.",
            code="APPROVAL_REQUIRED",
        )
    ids, vals = record_ids or [], values or {}
    build_statement(ctx.access, op, ids, vals)  # invalid changes are refused right away
    pending = await db.scalar(
        select(func.count())
        .select_from(ChangeRequest)
        .where(
            ChangeRequest.requested_by == ctx.actor_user_id,
            ChangeRequest.status == ChangeStatus.PENDING,
        )
    )
    if (pending or 0) >= MAX_PENDING_PER_PERSON:
        raise PermissionDeniedError(
            f"You have {MAX_PENDING_PER_PERSON} changes waiting for approval already.",
            code="APPROVAL_QUEUE_FULL",
        )
    before = None
    if op is Operation.PUT:
        before = await _current_values(db, ctx.resource, ctx.access, ids[0], sorted(vals))
    change = ChangeRequest(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        project_id=ctx.project_id,
        resource_id=ctx.resource.id,
        requested_by=ctx.actor_user_id,
        operation=op.value,
        record_ids=ids,
        values=vals,
        before=before,
        status=ChangeStatus.PENDING,
    )
    db.add(change)
    await db.flush()
    record_audit(
        db,
        action="change_request.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.actor_user_id,
        organization_id=ctx.organization_id,
        project_id=ctx.project_id,
        resource_type="resource",
        resource_id=ctx.resource.id,
        operation=op.value,
        affected_count=max(len(ids), 1),
        client=get_client_info(request),
        details={"change_request_id": str(change.id), "fields": sorted(vals)},
    )
    await db.commit()
    await _notify_approvers(db, change, ctx.resource)
    return change


async def _notify_approvers(db: AsyncSession, change: ChangeRequest, resource: Resource) -> None:
    requester = await db.get(User, change.requested_by)
    emails = await db.scalars(
        select(User.email)
        .join(OrganizationMember, OrganizationMember.user_id == User.id)
        .where(
            OrganizationMember.organization_id == change.organization_id,
            OrganizationMember.role.in_(ROLES_APPROVING),
            User.is_active.is_(True),
        )
    )
    link = f"{get_settings().frontend_url.rstrip('/')}/app/approvals"
    who = requester.full_name if requester else "A member"
    for email in emails.all():
        await send_email(
            email,
            f"AAP: a change on {resource.label} needs your approval",
            f"{who} asked to change {resource.label}.\n\nReview it: {link}\n",
        )


async def apply(
    db: AsyncSession, change: ChangeRequest, requester_access: ResourceAccess
) -> str | None:
    """Run the approved change with the requester's access; returns the record id."""
    from app.records.router import serialize  # avoid an import cycle with the router

    op = Operation(change.operation)
    resource = requester_access.resource
    requester_access.require(op)
    if op is Operation.PUT and change.before is not None:
        now = await _current_values(
            db, resource, requester_access, change.record_ids[0], sorted(change.before)
        )
        if now != change.before:
            raise ConflictError(
                "The record changed since this was requested. Reject it and ask for a new one.",
                code="RECORD_CHANGED",
            )
    stmt = build_statement(requester_access, op, change.record_ids, change.values)
    expected = 1 if op is Operation.POST else None
    rows = await run_write(await _engine(db, resource), stmt, expected=expected)
    if op is not Operation.POST and not rows:
        raise NotFoundError("The record no longer exists.")
    if op is Operation.DELETE:
        return None
    return serialize(requester_access, rows[0]).id


async def notify_requester(db: AsyncSession, change: ChangeRequest, resource: Resource) -> None:
    requester = await db.get(User, change.requested_by)
    if requester is None:
        return
    outcome = "approved and applied" if change.status == ChangeStatus.APPROVED else "rejected"
    note = f"\nNote: {change.note}\n" if change.note else ""
    await send_email(
        requester.email,
        f"AAP: your change on {resource.label} was {outcome.split()[0]}",
        f"Hello {requester.full_name},\n\nYour change on {resource.label} was {outcome}.\n{note}",
    )
