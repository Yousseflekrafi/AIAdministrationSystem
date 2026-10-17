"""Organization data overview (resource cards) and the recent-activity feed.

Every member gets these, scoped by role: cards only for resources the role can read,
numbers computed through the permission engine, and an activity feed of data changes
on those resources. Members who may read the audit log can widen the feed to every
event in the organization.
"""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.audit.labels import target_labels
from app.audit.models import ActorType, AuditLog, AuditStatus
from app.core.database import get_db
from app.database_connections.engines import get_customer_engine
from app.database_connections.models import DatabaseConnection
from app.insights.service import ResourceNumbers, resource_numbers
from app.organizations.dependencies import OrgContext, get_org_context
from app.permissions.engine import ResourceAccess, resolve_access
from app.permissions.roles import ROLES_EXPORTING, Permission, has_permission
from app.projects.models import Project
from app.resources.models import Operation, Resource
from app.users.models import User

router = APIRouter(prefix="/organizations/{organization_id}", tags=["insights"])

DATA_CHANGES = ("records.create", "records.update", "records.delete", "records.bulk_delete")
MAX_PARALLEL = 4


class LastActivity(BaseModel):
    action: str
    at: datetime
    actor_user_id: uuid.UUID | None
    actor_name: str | None
    actor_kind: Literal["user", "embed", "system"]


class ResourceOverview(ResourceNumbers):
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    slug: str
    label: str
    operations: list[Operation]
    access_level: Literal["full", "read_write", "read_only"]
    can_export: bool
    last_activity: LastActivity | None = None


class ActivityItem(BaseModel):
    id: uuid.UUID
    at: datetime
    action: str
    status: AuditStatus
    resource_id: str | None
    resource_label: str | None
    record_id: str | None
    affected_count: int | None
    actor_user_id: uuid.UUID | None
    actor_name: str | None
    actor_kind: Literal["user", "embed", "system"]
    # Drill-down extras. ``details`` / ``ip_address`` / ``request_id`` only for roles
    # that may read the audit log (they already see them on the audit page).
    resource_type: str | None = None
    target_label: str | None = None
    reason: str | None = None
    details: dict[str, Any] | None = None
    ip_address: str | None = None
    request_id: str | None = None


def access_level(access: ResourceAccess) -> Literal["full", "read_write", "read_only"]:
    if Operation.DELETE in access.operations:
        return "full"
    if access.operations & {Operation.POST, Operation.PUT}:
        return "read_write"
    return "read_only"


async def readable_resources(
    db: AsyncSession, ctx: OrgContext
) -> list[tuple[Resource, Project, ResourceAccess]]:
    rows = (
        await db.execute(
            select(Resource, Project)
            .join(Project, Project.id == Resource.project_id)
            .where(Project.organization_id == ctx.organization.id, Resource.enabled.is_(True))
            .options(selectinload(Resource.fields))
            .order_by(Project.name, Resource.label)
        )
    ).all()
    result = []
    for resource, project in rows:
        access = resolve_access(ctx.role, resource)
        if Operation.GET in access.operations:
            result.append((resource, project, access))
    return result


def _actor_kind(log: AuditLog) -> Literal["user", "embed", "system"]:
    if log.actor_type is ActorType.API_KEY:
        return "embed"
    if log.actor_type is ActorType.SYSTEM or log.actor_user_id is None:
        return "system"
    return "user"


def _actor_name(log: AuditLog, user_name: str | None) -> str | None:
    if log.actor_type is ActorType.API_KEY:
        name = (log.details or {}).get("external_user_name")
        return str(name) if name else None
    return user_name


async def _last_activity(
    db: AsyncSession, organization_id: uuid.UUID, resource_ids: list[uuid.UUID]
) -> dict[str, LastActivity]:
    if not resource_ids:
        return {}
    rows = (
        await db.execute(
            select(AuditLog, User.full_name)
            .join(User, User.id == AuditLog.actor_user_id, isouter=True)
            .where(
                AuditLog.organization_id == organization_id,
                AuditLog.resource_type == "resource",
                AuditLog.resource_id.in_([str(r) for r in resource_ids]),
                AuditLog.action.in_(DATA_CHANGES),
                AuditLog.status == AuditStatus.SUCCESS,
            )
            .ext(distinct_on(AuditLog.resource_id))
            .order_by(AuditLog.resource_id, AuditLog.created_at.desc())
        )
    ).all()
    return {
        str(log.resource_id): LastActivity(
            action=log.action,
            at=log.created_at,
            actor_user_id=log.actor_user_id,
            actor_name=_actor_name(log, name),
            actor_kind=_actor_kind(log),
        )
        for log, name in rows
    }


@router.get("/data/overview", response_model=list[ResourceOverview])
async def data_overview(
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> list[ResourceOverview]:
    resources = await readable_resources(db, ctx)
    connection_ids = {r.connection_id for r, _, _ in resources}
    connections = {
        c.id: c
        for c in (
            await db.scalars(
                select(DatabaseConnection).where(DatabaseConnection.id.in_(connection_ids))
            )
        ).all()
    }
    last = await _last_activity(db, ctx.organization.id, [r.id for r, _, _ in resources])
    semaphore = asyncio.Semaphore(MAX_PARALLEL)

    async def numbers(resource: Resource, access: ResourceAccess) -> ResourceNumbers:
        connection = connections.get(resource.connection_id)
        if connection is None:
            return ResourceNumbers(error="Connection not found.")
        async with semaphore:
            return await resource_numbers(access, get_customer_engine(connection))

    results = await asyncio.gather(*(numbers(r, a) for r, _, a in resources))
    return [
        ResourceOverview(
            **result.model_dump(),
            id=resource.id,
            project_id=project.id,
            project_name=project.name,
            slug=resource.slug,
            label=resource.label,
            operations=sorted(access.operations, key=lambda o: list(Operation).index(o)),
            access_level=access_level(access),
            can_export=ctx.role in ROLES_EXPORTING,
            last_activity=last.get(str(resource.id)),
        )
        for (resource, project, access), result in zip(resources, results, strict=True)
    ]


@router.get("/activity", response_model=list[ActivityItem])
async def activity_feed(
    limit: int = Query(default=20, ge=1, le=200),
    scope: Literal["data", "all"] = Query(default="data"),
    resource_id: uuid.UUID | None = None,
    day: date | None = None,
    outcome: Literal["success", "problem"] | None = None,
    action: str | None = Query(default=None, max_length=100),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> list[ActivityItem]:
    """Recent changes. ``data``: record changes on resources this role can read.
    ``all``: every organization event, for roles that may read the audit log.

    Drill-down filters: one UTC ``day``, ``outcome`` (success / failed-or-denied) and
    ``action`` (exact, or a prefix ending with "." such as ``records.``)."""
    resources = await readable_resources(db, ctx)
    labels = {str(r.id): r.label for r, _, _ in resources}
    stmt: Any = (
        select(AuditLog, User.full_name)
        .join(User, User.id == AuditLog.actor_user_id, isouter=True)
        .where(AuditLog.organization_id == ctx.organization.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    if day is not None:
        start = datetime.combine(day, datetime.min.time()).replace(tzinfo=UTC)
        stmt = stmt.where(
            AuditLog.created_at >= start, AuditLog.created_at < start + timedelta(days=1)
        )
    if outcome == "success":
        stmt = stmt.where(AuditLog.status == AuditStatus.SUCCESS)
    elif outcome == "problem":
        stmt = stmt.where(AuditLog.status != AuditStatus.SUCCESS)
    if action:
        stmt = stmt.where(
            AuditLog.action.startswith(action, autoescape=True)
            if action.endswith(".")
            else AuditLog.action == action
        )
    full = scope == "all" and has_permission(ctx.role, Permission.AUDIT_READ)
    if full:
        if resource_id is not None:
            stmt = stmt.where(AuditLog.resource_id == str(resource_id))
    else:
        allowed = list(labels)
        if resource_id is not None:
            allowed = [r for r in allowed if r == str(resource_id)]
        stmt = stmt.where(
            AuditLog.resource_type == "resource",
            AuditLog.resource_id.in_(allowed),
            AuditLog.action.in_(DATA_CHANGES),
            AuditLog.status == AuditStatus.SUCCESS,
        )
    rows = (await db.execute(stmt)).all()
    targets = await target_labels(db, [log for log, _ in rows])
    return [
        ActivityItem(
            id=log.id,
            at=log.created_at,
            action=log.action,
            status=log.status,
            resource_id=log.resource_id,
            resource_label=labels.get(log.resource_id or "") or (log.details or {}).get("resource"),
            record_id=(
                str((log.details or {})["record_id"])
                if (log.details or {}).get("record_id") is not None
                else None
            ),
            affected_count=log.affected_count,
            actor_user_id=log.actor_user_id,
            actor_name=_actor_name(log, name),
            actor_kind=_actor_kind(log),
            resource_type=log.resource_type,
            target_label=targets.get(log.id),
            reason=_reason(log),
            details=_safe_details(log.details) if full else None,
            ip_address=str(log.ip_address) if full and log.ip_address else None,
            request_id=log.request_id if full else None,
        )
        for log, name in rows
    ]


def _reason(log: AuditLog) -> str | None:
    details = log.details or {}
    for key in ("reason", "cause", "status", "error"):
        value = details.get(key)
        if isinstance(value, str) and value:
            return value[:200]
    return None


def _safe_details(details: dict[str, Any] | None) -> dict[str, Any]:
    """Scalar audit details only (they never contain secrets or record values)."""
    return {
        k: v
        for k, v in (details or {}).items()
        if isinstance(v, str | int | float | bool) and k not in ("question_chars",)
    }
