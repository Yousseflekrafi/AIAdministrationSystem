"""Back office: a user's detail, activity history, history export and soft delete.

History = audit events the user performed plus actions platform staff took on the
account. Visible to super admins and platform developers; soft delete and restore
are super-admin only. Audit events themselves are never deleted.
"""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.series import DailyActivity, daily_activity
from app.audit.models import AuditLog, AuditStatus
from app.audit.router import AuditLogOut, AuditLogPage
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.auth.models import AuthSession
from app.auth.service import revoke_all_sessions
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.rate_limit import enforce_rate_limit
from app.organizations.models import Organization, OrganizationMember
from app.permissions.platform import PlatformPermission as P
from app.permissions.platform import PlatformRole
from app.permissions.roles import OrgRole
from app.platform_admin.dependencies import require_platform
from app.user_history.export import to_csv, to_xlsx
from app.users.models import User

router = APIRouter(prefix="/admin/users/{user_id}", tags=["platform-admin"])

MAX_EXPORT_ROWS = 50_000


class MembershipOut(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    role: OrgRole
    joined_at: datetime


class UserDetail(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    is_active: bool
    deleted_at: datetime | None
    platform_role: PlatformRole | None
    created_at: datetime
    last_login_at: datetime | None
    active_sessions: int
    memberships: list[MembershipOut]
    activity: list[DailyActivity]


class ExportRequest(BaseModel):
    format: Literal["xlsx", "csv"] = "xlsx"
    # Either explicit rows (ticked checkboxes) or a time window; neither = everything.
    ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_EXPORT_ROWS)
    date_from: datetime | None = None
    date_to: datetime | None = None
    status: AuditStatus | None = None
    action: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _check(self) -> "ExportRequest":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be before date_to")
        return self


async def _user(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def _history_scope(user_id: uuid.UUID) -> ColumnElement[bool]:
    return or_(
        AuditLog.actor_user_id == user_id,
        and_(AuditLog.resource_type == "user", AuditLog.resource_id == str(user_id)),
    )


def _filters(
    user_id: uuid.UUID,
    date_from: datetime | None,
    date_to: datetime | None,
    status: AuditStatus | None,
    action: str | None,
) -> list[ColumnElement[bool]]:
    conditions = [_history_scope(user_id)]
    if date_from:
        conditions.append(AuditLog.created_at >= date_from)
    if date_to:
        conditions.append(AuditLog.created_at <= date_to)
    if status:
        conditions.append(AuditLog.status == status)
    if action:
        escaped = action.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(AuditLog.action.ilike(f"%{escaped}%"))
    return conditions


@router.get("", response_model=UserDetail)
async def user_detail(
    user_id: uuid.UUID,
    _: CurrentUser = Depends(require_platform(P.VIEW_USERS)),
    db: AsyncSession = Depends(get_db),
) -> UserDetail:
    user = await _user(db, user_id)
    memberships = (
        await db.execute(
            select(OrganizationMember, Organization)
            .join(Organization, Organization.id == OrganizationMember.organization_id)
            .where(OrganizationMember.user_id == user.id)
            .order_by(Organization.name)
        )
    ).all()
    sessions = await db.scalar(
        select(func.count())
        .select_from(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utcnow(),
        )
    )
    return UserDetail(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        email_verified=user.email_verified,
        is_active=user.is_active,
        deleted_at=user.deleted_at,
        platform_role=user.platform_role,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        active_sessions=int(sessions or 0),
        memberships=[
            MembershipOut(
                organization_id=o.id, organization_name=o.name, role=m.role, joined_at=m.created_at
            )
            for m, o in memberships
        ],
        activity=await daily_activity(db, 30, _history_scope(user.id)),
    )


@router.get("/history", response_model=AuditLogPage)
async def user_history(
    user_id: uuid.UUID,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    status: AuditStatus | None = None,
    action: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    _: CurrentUser = Depends(require_platform(P.VIEW_AUDIT)),
    db: AsyncSession = Depends(get_db),
) -> AuditLogPage:
    await _user(db, user_id)
    conditions = _filters(user_id, date_from, date_to, status, action)
    total = await db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = await db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return AuditLogPage(
        items=[AuditLogOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.post("/history/export")
async def export_history(
    user_id: uuid.UUID,
    body: ExportRequest,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.VIEW_AUDIT)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    user = await _user(db, user_id)
    await enforce_rate_limit(
        "export", str(current.user.id), get_settings().rate_limit_exports_per_hour, 3600
    )
    conditions = _filters(user_id, body.date_from, body.date_to, body.status, body.action)
    if body.ids is not None:
        if not body.ids:
            raise AppError("Select at least one event to export.", code="NOTHING_SELECTED")
        # Selected rows still have to belong to this user's history.
        conditions.append(AuditLog.id.in_(body.ids))
    logs = list(
        await db.scalars(
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc())
            .limit(MAX_EXPORT_ROWS + 1)
        )
    )
    if len(logs) > MAX_EXPORT_ROWS:
        raise AppError(
            f"More than {MAX_EXPORT_ROWS:,} events match. Narrow the date range.",
            code="EXPORT_TOO_LARGE",
        )
    record_audit(
        db,
        action="platform.user_history_export",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        resource_type="user_history",
        resource_id=user.id,
        affected_count=len(logs),
        client=get_client_info(request),
        details={
            "format": body.format,
            "selected": len(body.ids) if body.ids is not None else None,
            "date_from": body.date_from.isoformat() if body.date_from else None,
            "date_to": body.date_to.isoformat() if body.date_to else None,
        },
    )
    await db.commit()
    stamp = utcnow().strftime("%Y%m%d-%H%M")
    filename = f"history-{user.id}-{stamp}.{body.format}"
    if body.format == "csv":
        content, media = to_csv(logs), "text/csv; charset=utf-8"
    else:
        content = to_xlsx(logs, "History")
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _owned_without_other_owner(db: AsyncSession, user: User) -> list[str]:
    """Organizations where this user is the only active owner."""
    owned = (
        await db.execute(
            select(Organization.id, Organization.name)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user.id, OrganizationMember.role == OrgRole.OWNER)
        )
    ).all()
    blocked = []
    for org_id, name in owned:
        others = await db.scalar(
            select(func.count())
            .select_from(OrganizationMember)
            .join(User, User.id == OrganizationMember.user_id)
            .where(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.role == OrgRole.OWNER,
                OrganizationMember.user_id != user.id,
                User.deleted_at.is_(None),
            )
        )
        if not others:
            blocked.append(name)
    return blocked


@router.post("/delete", status_code=204)
async def soft_delete_user(
    user_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> None:
    user = await _user(db, user_id)
    if user.id == current.user.id or user.platform_role is not None:
        raise ConflictError("Platform staff accounts cannot be deleted here.", code="STAFF_ACCOUNT")
    if user.deleted_at is not None:
        return
    blocked = await _owned_without_other_owner(db, user)
    if blocked:
        raise ConflictError(
            f"This user is the only owner of: {', '.join(blocked)}. Transfer ownership first.",
            code="LAST_OWNER",
        )
    user.deleted_at = utcnow()
    user.is_active = False
    await revoke_all_sessions(db, user.id)
    record_audit(
        db,
        action="platform.user_soft_delete",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        resource_type="user",
        resource_id=user.id,
        client=get_client_info(request),
    )
    await db.commit()


@router.post("/restore", status_code=204)
async def restore_user(
    user_id: uuid.UUID,
    request: Request,
    current: CurrentUser = Depends(require_platform(P.MANAGE_USERS)),
    db: AsyncSession = Depends(get_db),
) -> None:
    user = await _user(db, user_id)
    if user.deleted_at is None:
        return
    user.deleted_at = None
    user.is_active = True
    record_audit(
        db,
        action="platform.user_restore",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        resource_type="user",
        resource_id=user.id,
        client=get_client_info(request),
    )
    await db.commit()
