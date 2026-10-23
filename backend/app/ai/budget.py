"""AI spending guard: hard caps checked before every model call.

Layers, from the narrowest:
- per person (``RATE_LIMIT_AI_PER_MINUTE``) and per company
  (``RATE_LIMIT_AI_ORG_PER_MINUTE``) rate limits; for AI they fail *closed* if Redis
  is down, so an outage can't remove the brakes;
- per company per day: questions and tokens, whatever its plan (the plan's monthly
  question quota is checked separately);
- the whole platform, hosted providers only: tokens and estimated dollars per day and
  per month. When one is reached the assistant pauses for everyone until the period
  ends, and the platform is emailed (also once at 80%).

Usage comes from ``ai_usage_daily`` (written after each call), so concurrent questions
can overshoot a cap by at most a few calls of ``MAX_OUTPUT_TOKENS``.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import AIUsageDaily
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.email import send_email
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.redis import get_redis

logger = get_logger(__name__)
WARN_AT = 0.8


class AIBudgetError(AppError):
    status_code = 429
    code = "AI_LIMIT_REACHED"
    message = "The assistant has reached its usage limit. Please try again later."


@dataclass(frozen=True)
class Usage:
    questions: int
    tokens: int
    cost: Decimal


async def _usage(db: AsyncSession, since: date, organization_id: uuid.UUID | None = None) -> Usage:
    stmt = select(
        func.coalesce(func.sum(AIUsageDaily.questions), 0),
        func.coalesce(func.sum(AIUsageDaily.input_tokens + AIUsageDaily.output_tokens), 0),
        func.coalesce(func.sum(AIUsageDaily.cost_usd), 0),
    ).where(AIUsageDaily.day >= since)
    if organization_id is not None:
        stmt = stmt.where(AIUsageDaily.organization_id == organization_id)
    questions, tokens, cost = (await db.execute(stmt)).one()
    return Usage(int(questions), int(tokens), Decimal(cost))


async def _alert_once(key: str, subject: str, body: str) -> None:
    """Email the platform once per key (Redis dedupe; sends anyway if Redis is down)."""
    settings = get_settings()
    try:
        if not await get_redis().set(f"aap:ai-budget-alert:{key}", "1", nx=True, ex=40 * 86400):
            return
    except RedisError:
        pass
    logger.warning("ai_budget_alert", key=key)
    await send_email(settings.ai_budget_alert_email or settings.contact_email, subject, body)


async def _check_platform(db: AsyncSession, today: date) -> None:
    settings = get_settings()
    month_start = today.replace(day=1)
    day, month = await _usage(db, today), await _usage(db, month_start)
    caps = [
        ("tokens today", day.tokens, settings.ai_platform_tokens_per_day, f"day-{today}"),
        (
            "tokens this month",
            month.tokens,
            settings.ai_platform_tokens_per_month,
            f"month-{month_start}",
        ),
        (
            "USD today",
            float(day.cost),
            settings.ai_platform_budget_usd_per_day,
            f"usd-day-{today}",
        ),
        (
            "USD this month",
            float(month.cost),
            settings.ai_platform_budget_usd_per_month,
            f"usd-month-{month_start}",
        ),
    ]
    for label, used, cap, key in caps:
        if used >= cap:
            await _alert_once(
                f"{key}-{label}-reached",
                "AAP: AI paused — platform limit reached",
                f"The AI assistant is paused for every company: {used:g} {label} "
                f"(limit {cap:g}). It resumes when the period ends, or raise the limit "
                "in the environment (AI_PLATFORM_*).",
            )
            logger.warning("ai_platform_limit_reached", limit=label)
            raise AIBudgetError(
                "The assistant is paused for now because of high demand. Please try again later.",
                code="AI_PLATFORM_LIMIT_REACHED",
            )
        if used >= cap * WARN_AT:
            await _alert_once(
                f"{key}-{label}-warning",
                "AAP: AI usage at 80% of the platform limit",
                f"AI usage is at {used:g} {label} of {cap:g}. "
                "At 100% the assistant pauses for every company.",
            )


async def check_budget(
    db: AsyncSession, organization_id: uuid.UUID, *, hosted: bool | None = None
) -> None:
    """Raise ``AIBudgetError`` if this question would go past a cap."""
    settings = get_settings()
    today = utcnow().date()
    org = await _usage(db, today, organization_id)
    if org.questions >= settings.ai_org_questions_per_day:
        raise AIBudgetError(
            f"Your company reached its {settings.ai_org_questions_per_day} AI questions "
            "for today. It resets at midnight UTC.",
            code="AI_DAILY_LIMIT_REACHED",
        )
    if org.tokens >= settings.ai_org_tokens_per_day:
        raise AIBudgetError(
            "Your company reached its AI usage for today. It resets at midnight UTC.",
            code="AI_DAILY_LIMIT_REACHED",
        )
    # Platform caps protect the provider bill: local (Ollama) models don't add to it.
    if settings.ai_hosted if hosted is None else hosted:
        await _check_platform(db, today)
