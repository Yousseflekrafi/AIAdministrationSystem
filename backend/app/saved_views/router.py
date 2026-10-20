"""Saved views of a table, and the pinned views shown on a company's Overview."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.database import get_db
from app.core.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.data_alerts.service import count_matching
from app.organizations.dependencies import OrgContext, require_org_permission
from app.organizations.models import OrganizationMember
from app.permissions.engine import resolve_access
from app.permissions.roles import Permission, has_permission
from app.projects.models import Project
from app.queries.schemas import QueryFilter, QuerySort
from app.records.context import DataContext, get_data_context
from app.resources.models import Operation, Resource
from app.resources.service import get_resource
from app.saved_views.models import SavedView
from app.users.models import User

router = APIRouter(prefix="/resources/{resource_id}/views", tags=["saved-views"])
org_router = APIRouter(prefix="/organizations/{organization_id}/views", tags=["saved-views"])
MAX_VIEWS_PER_PERSON = 50
MAX_PINNED_SHOWN = 8


class ViewState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: list[QueryFilter] = Field(default_factory=list, max_length=20)
    sort: QuerySort | None = None
    search: str = Field(default="", max_length=200)
    hidden_columns: list[str] = Field(default_factory=list, max_length=200)


class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    state: ViewState
    shared: bool = False
    pinned: bool = False


class ViewUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    state: ViewState | None = None
    shared: bool | None = None
    pinned: bool | None = None


class ViewOut(BaseModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    name: str
    state: dict[str, Any]
    shared: bool
    pinned: bool
    mine: bool
    created_by_name: str | None
    updated_at: datetime


class PinnedView(BaseModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    resource_label: str
    name: str
    count: int | None
    # Why it can't be shown for this person (a column they can't see…), or None.
    unavailable: str | None = None


def _out(view: SavedView, me: uuid.UUID | None, creator: str | None) -> ViewOut:
    return ViewOut(
        id=view.id,
        resource_id=view.resource_id,
        name=view.name,
        state=view.state,
        shared=view.shared,
        pinned=view.pinned,
        mine=view.created_by == me,
        created_by_name=creator,
        updated_at=view.updated_at,
    )


async def _is_admin(db: AsyncSession, org_id: uuid.UUID, user_id: uuid.UUID | None) -> bool:
    role = await db.scalar(
        select(OrganizationMember.role).where(
            OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user_id
        )
    )
    return role is not None and has_permission(role, Permission.ORG_UPDATE)


async def _validate(ctx: DataContext, db: AsyncSession, state: ViewState) -> None:
    """The filters, sort and search must be valid for the creator's own access."""
    await count_matching(db, ctx.resource, ctx.access, list(state.filters), state.search)
    if state.sort is not None:
        ctx.access.readable(state.sort.field)


async def _editable(db: AsyncSession, ctx: DataContext, view_id: uuid.UUID) -> SavedView:
    view = await db.get(SavedView, view_id)
    if view is None or view.resource_id != ctx.resource.id:
        raise NotFoundError("View not found.")
    if view.created_by != ctx.actor_user_id and not await _is_admin(
        db, ctx.organization_id, ctx.actor_user_id
    ):
        raise NotFoundError("View not found.")
    return view


def _audit(
    db: AsyncSession, ctx: DataContext, action: str, view: SavedView, request: Request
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
        details={"view_id": str(view.id), "name": view.name, "shared": view.shared},
    )


@router.get("", response_model=list[ViewOut])
async def list_views(
    ctx: DataContext = Depends(get_data_context), db: AsyncSession = Depends(get_db)
) -> list[ViewOut]:
    """Your views of this table and the ones shared with the team."""
    ctx.access.require(Operation.GET)
    rows = await db.execute(
        select(SavedView, User.full_name)
        .join(User, User.id == SavedView.created_by)
        .where(
            SavedView.resource_id == ctx.resource.id,
            or_(SavedView.created_by == ctx.actor_user_id, SavedView.shared.is_(True)),
        )
        .order_by(SavedView.name)
    )
    return [_out(v, ctx.actor_user_id, name) for v, name in rows.all()]


@router.post("", response_model=ViewOut, status_code=status.HTTP_201_CREATED)
async def create_view(
    body: ViewIn,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> ViewOut:
    ctx.access.require(Operation.GET)
    assert ctx.actor_user_id is not None  # noqa: S101 - members only (get_data_context)
    mine = await db.scalars(select(SavedView.id).where(SavedView.created_by == ctx.actor_user_id))
    if len(mine.all()) >= MAX_VIEWS_PER_PERSON:
        raise PermissionDeniedError(
            f"You can have up to {MAX_VIEWS_PER_PERSON} views.", code="VIEW_LIMIT_REACHED"
        )
    await _validate(ctx, db, body.state)
    view = SavedView(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        resource_id=ctx.resource.id,
        created_by=ctx.actor_user_id,
        name=body.name,
        state=body.state.model_dump(mode="json"),
        shared=body.shared,
        pinned=body.pinned,
    )
    db.add(view)
    await db.flush()
    _audit(db, ctx, "saved_view.create", view, request)
    await db.commit()
    await db.refresh(view)
    return _out(view, ctx.actor_user_id, None)


@router.patch("/{view_id}", response_model=ViewOut)
async def update_view(
    view_id: uuid.UUID,
    body: ViewUpdate,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> ViewOut:
    view = await _editable(db, ctx, view_id)
    if body.state is not None:
        await _validate(ctx, db, body.state)
        view.state = body.state.model_dump(mode="json")
    for name in ("name", "shared", "pinned"):
        value = getattr(body, name)
        if value is not None:
            setattr(view, name, value)
    _audit(db, ctx, "saved_view.update", view, request)
    await db.commit()
    await db.refresh(view)
    return _out(view, ctx.actor_user_id, None)


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_view(
    view_id: uuid.UUID,
    request: Request,
    ctx: DataContext = Depends(get_data_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    view = await _editable(db, ctx, view_id)
    _audit(db, ctx, "saved_view.delete", view, request)
    await db.delete(view)
    await db.commit()


@org_router.get("/pinned", response_model=list[PinnedView])
async def pinned_views(
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> list[PinnedView]:
    """Pinned views this person can see, with a live count read with their own access."""
    me = ctx.current.user.id
    views = (
        await db.scalars(
            select(SavedView)
            .join(Resource, Resource.id == SavedView.resource_id)
            .join(Project, Project.id == Resource.project_id)
            .where(
                Project.organization_id == ctx.organization.id,
                SavedView.pinned.is_(True),
                or_(SavedView.created_by == me, SavedView.shared.is_(True)),
            )
            .order_by(SavedView.name)
            .limit(MAX_PINNED_SHOWN)
        )
    ).all()
    out: list[PinnedView] = []
    for view in views:
        resource = await get_resource(db, view.resource_id)
        if resource is None or not resource.enabled:
            continue
        access = resolve_access(ctx.role, resource)
        item = PinnedView(
            id=view.id,
            resource_id=resource.id,
            resource_label=resource.label,
            name=view.name,
            count=None,
        )
        try:
            access.require(Operation.GET)
            state = ViewState.model_validate(view.state)
            item.count = await count_matching(
                db, resource, access, list(state.filters), state.search
            )
        except AppError as exc:
            item.unavailable = exc.message[:200]
        except Exception:
            item.unavailable = "The count could not be read right now."
        out.append(item)
    return out
