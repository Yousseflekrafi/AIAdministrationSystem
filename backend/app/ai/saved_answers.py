"""Saved answers: the same question on the same table with the same access reuses the
model's earlier answer (its structured intent) instead of calling the model again.

The intent is re-executed through the permission engine, planner and validator with the
asker's own access, so the data is always current and never wider than they may see;
only the model call (time, tokens, money) is saved.
"""

import hashlib
import re
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.intent import StructuredIntent
from app.ai.models import AIInteraction
from app.audit.models import AuditStatus
from app.core.config import get_settings
from app.core.database import utcnow
from app.records.context import DataContext

REUSABLE = ("records", "aggregate", "proposal")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def question_key(question: str) -> str:
    normalized = re.sub(r"\s+", " ", question.strip().lower()).rstrip(" ?!.")
    return hashlib.sha256(normalized.encode()).hexdigest()


def access_key(ctx: DataContext) -> str:
    """Role and table configuration: a change to either makes earlier answers stale."""
    resource = ctx.resource
    stamp = resource.updated_at.isoformat() if resource.updated_at else ""
    return hashlib.sha256(f"{ctx.access.role}|{resource.id}|{stamp}".encode()).hexdigest()


def _has_dates(intent: dict[str, Any]) -> bool:
    return bool(_DATE.search(str(intent.get("filters") or "")))


async def find_saved_answer(
    db: AsyncSession, ctx: DataContext, q_key: str, a_key: str
) -> tuple[AIInteraction, StructuredIntent] | None:
    days = get_settings().ai_answer_cache_days
    if days <= 0:
        return None
    now = utcnow()
    candidates = (
        await db.scalars(
            select(AIInteraction)
            .where(
                AIInteraction.organization_id == ctx.organization_id,
                AIInteraction.resource_id == ctx.resource.id,
                AIInteraction.question_key == q_key,
                AIInteraction.access_key == a_key,
                AIInteraction.status == AuditStatus.SUCCESS,
                AIInteraction.result_kind.in_(REUSABLE),
                AIInteraction.intent.is_not(None),
                AIInteraction.created_at >= now - timedelta(days=days),
            )
            .order_by(AIInteraction.created_at.desc())
            .limit(5)
        )
    ).all()
    for saved in candidates:
        assert saved.intent is not None  # noqa: S101 - filtered above
        # "This month" was turned into dates: only valid the day it was asked.
        if _has_dates(saved.intent) and saved.created_at.date() != now.date():
            continue
        try:
            return saved, StructuredIntent.model_validate(saved.intent)
        except ValueError:
            continue
    return None
