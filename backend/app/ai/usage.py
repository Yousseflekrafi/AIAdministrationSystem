"""Record AI usage per company per day (questions, tokens, estimated cost)."""

import uuid
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.catalog_models import AIModel
from app.ai.models import AIUsageDaily
from app.core.config import get_settings
from app.core.database import utcnow


def estimate_cost(input_tokens: int, output_tokens: int, model: AIModel | None = None) -> Decimal:
    """At the model's catalog price, or the environment's LLM_PRICE_* without one."""
    settings = get_settings()
    price_in = float(model.price_input_per_mtok) if model else settings.llm_price_input_per_mtok
    price_out = float(model.price_output_per_mtok) if model else settings.llm_price_output_per_mtok
    cost = (input_tokens * price_in + output_tokens * price_out) / 1_000_000
    return Decimal(str(round(cost, 6)))


async def record_usage(
    db: AsyncSession,
    organization_id: uuid.UUID | None,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    failed: bool = False,
    model: AIModel | None = None,
    cached: bool = False,
) -> None:
    """Add one question to today's row (atomic upsert; the caller commits)."""
    if organization_id is None:
        return
    cost = estimate_cost(input_tokens, output_tokens, model)
    values = {
        "id": uuid.uuid4(),
        "organization_id": organization_id,
        "day": utcnow().date(),
        "model": f"{model.provider}:{model.model}" if model else "",
        "questions": 0 if cached else 1,
        "cached": int(cached),
        "failed": int(failed),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost,
    }
    stmt = insert(AIUsageDaily).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[AIUsageDaily.organization_id, AIUsageDaily.day, AIUsageDaily.model],
        set_={
            "questions": AIUsageDaily.questions + (0 if cached else 1),
            "cached": AIUsageDaily.cached + int(cached),
            "failed": AIUsageDaily.failed + int(failed),
            "input_tokens": AIUsageDaily.input_tokens + input_tokens,
            "output_tokens": AIUsageDaily.output_tokens + output_tokens,
            "cost_usd": AIUsageDaily.cost_usd + cost,
        },
    )
    await db.execute(stmt)
