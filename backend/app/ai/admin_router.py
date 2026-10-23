"""Super admin: AI conversation history and safety review.

Shows every question asked to the AI across organizations, flagged ones first, with the
interpreted intent and a summary of the outcome — never the customer rows returned.
Super admin only (``PlatformPermission.REVIEW_AI``); review decisions are audited.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.history import result_conditions
from app.ai.models import AIInteraction, ReviewStatus
from app.ai.safety import Flag, Severity
from app.analytics.series import NamedCount, window
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.client_info import get_client_info
from app.core.database import get_db, utcnow
from app.core.exceptions import NotFoundError
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission
from app.platform_admin.dependencies import require_platform
from app.users.models import User

router = APIRouter(prefix="/admin/ai", tags=["ai-review"])
Viewer = Annotated[CurrentUser, Depends(require_platform(PlatformPermission.VIEW_AI))]
Staff = Annotated[CurrentUser, Depends(require_platform(PlatformPermission.REVIEW_AI))]


class InteractionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    conversation_id: uuid.UUID
    organization_id: uuid.UUID | None
    organization_name: str | None
    resource_label: str
    actor_kind: Literal["user", "embed", "system"]
    actor_user_id: uuid.UUID | None
    actor_name: str | None
    actor_email: str | None
    question: str
    intent: dict[str, Any] | None
    result_kind: str
    result_summary: str | None
    status: AuditStatus
    model: str | None
    latency_ms: float | None
    from_cache: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    flags: list[str]
    severity: Severity
    review_status: ReviewStatus | None
    reviewed_by_name: str | None
    reviewed_at: datetime | None
    review_note: str | None


class InteractionPage(BaseModel):
    items: list[InteractionOut]
    total: int


class DailyAI(BaseModel):
    date: date
    total: int
    flagged: int


class AIStats(BaseModel):
    days: int
    daily: list[DailyAI]
    by_flag: list[NamedCount]
    by_severity: list[NamedCount]
    total: int
    flagged: int
    open_reviews: int
    critical_open: int


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_status: ReviewStatus
    note: str | None = Field(default=None, max_length=2000)


async def _out(db: AsyncSession, rows: list[AIInteraction]) -> list[InteractionOut]:
    org_ids = {r.organization_id for r in rows if r.organization_id}
    user_ids = {r.actor_user_id for r in rows if r.actor_user_id} | {
        r.reviewed_by for r in rows if r.reviewed_by
    }
    orgs = (
        dict(
            (
                await db.execute(
                    select(Organization.id, Organization.name).where(Organization.id.in_(org_ids))
                )
            ).all()
        )
        if org_ids
        else {}
    )
    users = (
        {u.id: u for u in await db.scalars(select(User).where(User.id.in_(user_ids)))}
        if user_ids
        else {}
    )
    result = []
    for r in rows:
        user = users.get(r.actor_user_id) if r.actor_user_id else None
        reviewer = users.get(r.reviewed_by) if r.reviewed_by else None
        result.append(
            InteractionOut(
                id=r.id,
                created_at=r.created_at,
                conversation_id=r.conversation_id,
                organization_id=r.organization_id,
                organization_name=orgs.get(r.organization_id) if r.organization_id else None,
                resource_label=r.resource_label,
                actor_kind="embed"
                if r.actor_type.value == "api_key"
                else ("user" if user else "system"),
                actor_user_id=r.actor_user_id,
                actor_name=user.full_name if user else r.external_user_name,
                actor_email=user.email if user else None,
                question=r.question,
                intent=r.intent,
                result_kind=r.result_kind,
                result_summary=r.result_summary,
                status=r.status,
                model=r.model,
                latency_ms=r.latency_ms,
                from_cache=r.from_cache,
                input_tokens=r.input_tokens,
                output_tokens=r.output_tokens,
                flags=list(r.flags),
                severity=r.severity,
                review_status=r.review_status,
                reviewed_by_name=reviewer.full_name if reviewer else None,
                reviewed_at=r.reviewed_at,
                review_note=r.review_note,
            )
        )
    return result


@router.get("/stats", response_model=AIStats)
async def ai_stats(
    _: Viewer,
    days: int = Query(default=30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> AIStats:
    start, calendar = window(days)
    day = func.date(func.timezone("UTC", AIInteraction.created_at))
    flagged_expr = func.cardinality(AIInteraction.flags) > 0
    rows = (
        await db.execute(
            select(day, func.count(), func.count().filter(flagged_expr))
            .where(AIInteraction.created_at >= start)
            .group_by(day)
        )
    ).all()
    by_day = {d: (int(t), int(f)) for d, t, f in rows}
    flag = func.unnest(AIInteraction.flags).label("flag")
    flag_rows = (
        await db.execute(
            select(flag, func.count())
            .where(AIInteraction.created_at >= start)
            .group_by(flag)
            .order_by(func.count().desc())
        )
    ).all()
    severity_rows = dict(
        (
            await db.execute(
                select(AIInteraction.severity, func.count())
                .where(AIInteraction.created_at >= start)
                .group_by(AIInteraction.severity)
            )
        ).all()
    )
    open_reviews = await db.scalar(
        select(func.count())
        .select_from(AIInteraction)
        .where(AIInteraction.review_status == ReviewStatus.OPEN)
    )
    critical_open = await db.scalar(
        select(func.count())
        .select_from(AIInteraction)
        .where(
            AIInteraction.review_status == ReviewStatus.OPEN,
            AIInteraction.severity == Severity.CRITICAL,
        )
    )
    daily = [
        DailyAI(date=d, total=by_day.get(d, (0, 0))[0], flagged=by_day.get(d, (0, 0))[1])
        for d in calendar
    ]
    return AIStats(
        days=days,
        daily=daily,
        by_flag=[NamedCount(name=f, count=int(n)) for f, n in flag_rows],
        by_severity=[
            NamedCount(name=s.value, count=int(severity_rows.get(s, 0))) for s in Severity
        ],
        total=sum(d.total for d in daily),
        flagged=sum(d.flagged for d in daily),
        open_reviews=int(open_reviews or 0),
        critical_open=int(critical_open or 0),
    )


@router.get("/interactions", response_model=InteractionPage)
async def list_interactions(
    _: Viewer,
    flagged: bool | None = None,
    severity: Severity | None = None,
    flag: Flag | None = None,
    review_status: ReviewStatus | None = None,
    organization_id: uuid.UUID | None = None,
    day: date | None = None,
    result: Literal["answered", "failed", "saved"] | None = None,
    model: str | None = Query(default=None, max_length=100),
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> InteractionPage:
    conditions: list[ColumnElement[bool]] = []
    if flagged is True:
        conditions.append(func.cardinality(AIInteraction.flags) > 0)
    elif flagged is False:
        conditions.append(func.cardinality(AIInteraction.flags) == 0)
    if severity:
        conditions.append(AIInteraction.severity == severity)
    if flag:
        conditions.append(AIInteraction.flags.contains([flag.value]))
    if review_status:
        conditions.append(AIInteraction.review_status == review_status)
    if organization_id:
        conditions.append(AIInteraction.organization_id == organization_id)
    if day:
        start = datetime.combine(day, datetime.min.time()).replace(tzinfo=UTC)
        conditions.append(AIInteraction.created_at >= start)
        conditions.append(AIInteraction.created_at < start + timedelta(days=1))
    conditions.extend(result_conditions(result))
    if model:
        conditions.append(AIInteraction.model == model)
    if search and search.strip():
        term = (
            "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        conditions.append(
            or_(
                AIInteraction.question.ilike(term, escape="\\"),
                AIInteraction.resource_label.ilike(term, escape="\\"),
                AIInteraction.external_user_name.ilike(term, escape="\\"),
            )
        )
    total = await db.scalar(select(func.count()).select_from(AIInteraction).where(*conditions))
    rows = (
        await db.scalars(
            select(AIInteraction)
            .where(*conditions)
            .order_by(AIInteraction.created_at.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).all()
    return InteractionPage(items=await _out(db, list(rows)), total=total or 0)


@router.get("/interactions/{interaction_id}", response_model=InteractionOut)
async def get_interaction(
    interaction_id: uuid.UUID, _: Viewer, db: AsyncSession = Depends(get_db)
) -> InteractionOut:
    interaction = await db.get(AIInteraction, interaction_id)
    if interaction is None:
        raise NotFoundError("Interaction not found.")
    return (await _out(db, [interaction]))[0]


@router.get("/conversations/{conversation_id}", response_model=list[InteractionOut])
async def conversation(
    conversation_id: uuid.UUID, _: Viewer, db: AsyncSession = Depends(get_db)
) -> list[InteractionOut]:
    rows = (
        await db.scalars(
            select(AIInteraction)
            .where(AIInteraction.conversation_id == conversation_id)
            .order_by(AIInteraction.created_at)
        )
    ).all()
    if not rows:
        raise NotFoundError("Conversation not found.")
    return await _out(db, list(rows))


@router.patch("/interactions/{interaction_id}", response_model=InteractionOut)
async def review(
    interaction_id: uuid.UUID,
    body: ReviewRequest,
    request: Request,
    current: Staff,
    db: AsyncSession = Depends(get_db),
) -> InteractionOut:
    interaction = await db.get(AIInteraction, interaction_id)
    if interaction is None:
        raise NotFoundError("Interaction not found.")
    interaction.review_status = body.review_status
    interaction.review_note = body.note
    interaction.reviewed_by = current.user.id
    interaction.reviewed_at = utcnow()
    record_audit(
        db,
        action="ai.review",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=interaction.organization_id,
        resource_type="ai_interaction",
        resource_id=interaction.id,
        client=get_client_info(request),
        details={"review_status": body.review_status.value, "severity": interaction.severity.value},
    )
    await db.commit()
    await db.refresh(interaction)
    return (await _out(db, [interaction]))[0]
