"""The AI model catalog: which model answers a company's questions, and at what price."""

import uuid
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import LLMProvider
from app.ai.catalog_models import AIModel
from app.ai.hosted_clients import AnthropicProvider, OpenAICompatibleProvider
from app.ai.ollama_client import OllamaProvider
from app.core.config import HOSTED_AI_DEFAULTS, get_settings
from app.organizations.models import Organization

# Rough size of one Ask AI call, to show companies a price per 1,000 questions.
TYPICAL_INPUT_TOKENS = 1500
TYPICAL_OUTPUT_TOKENS = 150


async def ensure_catalog(db: AsyncSession) -> None:
    """First use: fill the catalog from the environment (the configured hosted model
    and the local Ollama model), so an existing installation keeps working."""
    if await db.scalar(select(AIModel.id).limit(1)) is not None:
        return
    settings = get_settings()
    hosted_provider = settings.llm_provider if settings.ai_hosted else "groq"
    hosted_model = settings.llm_model or HOSTED_AI_DEFAULTS[hosted_provider][1]
    db.add_all(
        [
            AIModel(
                id=uuid.uuid4(),
                label=f"{hosted_provider.capitalize()} · {hosted_model}",
                description="Hosted: fast answers from the provider's servers.",
                provider=hosted_provider,
                model=hosted_model,
                price_input_per_mtok=Decimal(str(settings.llm_price_input_per_mtok)),
                price_output_per_mtok=Decimal(str(settings.llm_price_output_per_mtok)),
                enabled=True,
                is_default=settings.ai_hosted,
            ),
            AIModel(
                id=uuid.uuid4(),
                label=f"Ollama · {settings.ollama_model}",
                description="Private: runs on the platform's own server; no per-question cost.",
                provider="ollama",
                model=settings.ollama_model,
                enabled=True,
                is_default=not settings.ai_hosted,
            ),
        ]
    )
    await db.commit()


async def default_model(db: AsyncSession) -> AIModel | None:
    await ensure_catalog(db)
    return await db.scalar(
        select(AIModel).where(AIModel.enabled.is_(True)).order_by(AIModel.is_default.desc())
    )


async def model_for_organization(db: AsyncSession, organization_id: uuid.UUID) -> AIModel | None:
    """The company's chosen model if still enabled, otherwise the platform default."""
    await ensure_catalog(db)
    chosen_id = await db.scalar(
        select(Organization.ai_model_id).where(Organization.id == organization_id)
    )
    if chosen_id is not None:
        chosen = await db.get(AIModel, chosen_id)
        if chosen is not None and chosen.enabled:
            return chosen
    return await default_model(db)


def cost_per_thousand_questions(model: AIModel) -> Decimal:
    cost = (
        TYPICAL_INPUT_TOKENS * model.price_input_per_mtok
        + TYPICAL_OUTPUT_TOKENS * model.price_output_per_mtok
    ) / 1000  # (tokens * price / 1e6) * 1000 questions
    return round(Decimal(cost), 4)


@lru_cache(maxsize=32)
def _provider(provider: str, model: str, key: str | None) -> LLMProvider:
    settings = get_settings()
    if provider == "ollama":
        return OllamaProvider(
            settings.ollama_base_url,
            model,
            settings.ollama_timeout_seconds,
            keep_alive=settings.ollama_keep_alive,
            num_ctx=settings.ollama_num_ctx,
        )
    base_url = (
        settings.llm_base_url
        if provider == settings.llm_provider and settings.llm_base_url
        else HOSTED_AI_DEFAULTS[provider][0]
    )
    if provider == "anthropic":
        return AnthropicProvider(
            base_url=base_url,
            api_key=key,
            model=model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    return OpenAICompatibleProvider(
        name=provider,
        base_url=base_url,
        api_key=key,
        model=model,
        timeout_seconds=settings.llm_timeout_seconds,
    )


def provider_for(model: AIModel) -> LLMProvider:
    return _provider(model.provider, model.model, get_settings().api_key_for(model.provider))
