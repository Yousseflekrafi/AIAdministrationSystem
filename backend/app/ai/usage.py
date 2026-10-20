"""Record AI usage per company per day (questions, tokens, estimated cost)."""

import uuid
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import AIUsageDaily
from app.core.config import get_settings
from app.core.database import utcnow


def estimate_cost(input_tokens: int, output_tokens: int) -> Decimal:
    settings = get_settings()
    cost = (
        input_tokens * settings.llm_price_input_per_mtok
        + output_tokens * settings.llm_price_output_per_mtok
    ) / 1_000_000
    return Decimal(str(round(cost, 6)))


async def record_usage(
    db: AsyncSession,
    organization_id: uuid.UUID | None,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    failed: bool = False,
) -> None:
    """Add one question to today's row (atomic upsert; the caller commits)."""
    if organization_id is None:
        return
    cost = estimate_cost(input_tokens, output_tokens)
    values = {
        "id": uuid.uuid4(),
        "organization_id": organization_id,
        "day": utcnow().date(),
        "questions": 1,
        "failed": int(failed),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost,
    }
    stmt = insert(AIUsageDaily).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[AIUsageDaily.organization_id, AIUsageDaily.day],
        set_={
            "questions": AIUsageDaily.questions + 1,
            "failed": AIUsageDaily.failed + int(failed),
            "input_tokens": AIUsageDaily.input_tokens + input_tokens,
            "output_tokens": AIUsageDaily.output_tokens + output_tokens,
            "cost_usd": AIUsageDaily.cost_usd + cost,
        },
    )
    await db.execute(stmt)
