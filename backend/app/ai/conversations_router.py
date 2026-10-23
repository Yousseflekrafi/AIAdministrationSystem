"""A member's own AI conversations across the company (the "AI conversations" folder
of the documents area). Each person sees only their own questions — owners do not
read their employees' questions; safety review is the platform's job."""

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.history import result_conditions
from app.ai.models import AIInteraction
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.documents.service import file_response
from app.organizations.dependencies import OrgContext, get_org_context

router = APIRouter(prefix="/organizations/{organization_id}/ai/conversations", tags=["ai"])


class ConversationSummary(BaseModel):
    conversation_id: uuid.UUID
    resource_id: uuid.UUID | None
    resource_label: str
    title: str
    questions: int
    first_at: datetime
    last_at: datetime


class ConversationItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    resource_label: str
    question: str
    result_kind: str
    result_summary: str | None
    intent: dict[str, Any] | None
    model: str | None = None
    latency_ms: float | None = None
    from_cache: bool = False
    input_tokens: int = 0
    output_tokens: int = 0


def _mine(ctx: OrgContext) -> list:  # type: ignore[type-arg]
    return [
        AIInteraction.organization_id == ctx.organization.id,
        AIInteraction.actor_key == f"user:{ctx.current.user.id}",
    ]


@router.get("", response_model=list[ConversationSummary])
async def my_conversations(
    search: str | None = Query(default=None, max_length=200),
    resource_id: uuid.UUID | None = None,
    result: Literal["answered", "failed", "saved"] | None = None,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationSummary]:
    """My conversations, newest first; filters keep conversations with a matching question."""
    matching = [*_mine(ctx), *result_conditions(result)]
    if resource_id:
        matching.append(AIInteraction.resource_id == resource_id)
    if search and search.strip():
        term = (
            "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        matching.append(AIInteraction.question.ilike(term, escape="\\"))
    kept = select(AIInteraction.conversation_id).where(*matching).distinct()
    first = (
        select(
            AIInteraction.conversation_id,
            func.min(AIInteraction.created_at).label("first_at"),
            func.max(AIInteraction.created_at).label("last_at"),
            func.count().label("n"),
        )
        .where(*_mine(ctx), AIInteraction.conversation_id.in_(kept))
        .group_by(AIInteraction.conversation_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(AIInteraction, first.c.first_at, first.c.last_at, first.c.n)
            .join(
                first,
                (first.c.conversation_id == AIInteraction.conversation_id)
                & (first.c.first_at == AIInteraction.created_at),
            )
            .where(*_mine(ctx))
            .order_by(first.c.last_at.desc())
            .limit(200)
        )
    ).all()
    return [
        ConversationSummary(
            conversation_id=i.conversation_id,
            resource_id=i.resource_id,
            resource_label=i.resource_label,
            title=i.question[:120],
            questions=int(n),
            first_at=first_at,
            last_at=last_at,
        )
        for i, first_at, last_at, n in rows
    ]


async def _items(
    db: AsyncSession, ctx: OrgContext, conversation_id: uuid.UUID
) -> list[AIInteraction]:
    rows = list(
        (
            await db.scalars(
                select(AIInteraction)
                .where(*_mine(ctx), AIInteraction.conversation_id == conversation_id)
                .order_by(AIInteraction.created_at)
            )
        ).all()
    )
    if not rows:
        raise NotFoundError("Conversation not found.")
    return rows


@router.get("/{conversation_id}", response_model=list[ConversationItem])
async def my_conversation(
    conversation_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationItem]:
    return [
        ConversationItem(
            id=i.id,
            created_at=i.created_at,
            resource_label=i.resource_label,
            question=i.question,
            result_kind=i.result_kind,
            result_summary=i.result_summary,
            intent=i.intent,
            model=i.model,
            latency_ms=i.latency_ms,
            from_cache=i.from_cache,
            input_tokens=i.input_tokens,
            output_tokens=i.output_tokens,
        )
        for i in await _items(db, ctx, conversation_id)
    ]


@router.get("/{conversation_id}/export")
async def export_conversation(
    conversation_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The conversation as a Markdown file: questions and outcomes, never data rows."""
    items = await _items(db, ctx, conversation_id)
    lines = [
        f"# AI conversation — {items[0].resource_label}",
        "",
        f"{ctx.organization.name} · {ctx.current.user.full_name} · "
        f"{items[0].created_at:%Y-%m-%d %H:%M} UTC",
        "",
    ]
    for i in items:
        lines += [
            f"## {i.created_at:%Y-%m-%d %H:%M} UTC",
            "",
            f"**Question:** {i.question}",
            "",
            f"**Answer:** {i.result_kind}" + (f" — {i.result_summary}" if i.result_summary else ""),
            "",
        ]
    name = f"ai-conversation-{items[0].created_at:%Y%m%d-%H%M}.md"
    return file_response(name, "text/markdown; charset=utf-8", "\n".join(lines).encode())
