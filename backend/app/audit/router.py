import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import ActorType, AuditLog, AuditStatus
from app.auth.dependencies import CurrentUser, get_current_user
from app.core.database import get_db
from app.organizations.dependencies import load_org_context
from app.permissions.roles import Permission

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    organization_id: uuid.UUID | None
    project_id: uuid.UUID | None
    actor_type: ActorType
    actor_user_id: uuid.UUID | None
    action: str
    status: AuditStatus
    resource_type: str | None
    resource_id: str | None
    operation: str | None
    affected_count: int | None
    ip_address: str | None
    request_id: str | None
    details: dict[str, object]

    @field_validator("ip_address", mode="before")
    @classmethod
    def _ip_to_str(cls, value: object) -> str | None:
        return str(value) if value is not None else None


class AuditLogPage(BaseModel):
    items: list[AuditLogOut]
    total: int
    limit: int
    offset: int


@router.get("", response_model=AuditLogPage)
async def list_audit_logs(
    organization_id: uuid.UUID,
    project_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100_000),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AuditLogPage:
    ctx = await load_org_context(db, current, organization_id)
    ctx.require(Permission.AUDIT_READ)
    conditions = [AuditLog.organization_id == ctx.organization.id]
    if project_id is not None:
        conditions.append(AuditLog.project_id == project_id)
    if action:
        conditions.append(AuditLog.action == action)
    total = await db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = await db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [AuditLogOut.model_validate(r) for r in rows]
    return AuditLogPage(items=items, total=total, limit=limit, offset=offset)
