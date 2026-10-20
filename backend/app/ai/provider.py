from functools import lru_cache

from app.ai.base import LLMProvider
from app.ai.hosted_clients import AnthropicProvider, OpenAICompatibleProvider
from app.ai.ollama_client import OllamaProvider
from app.core.config import get_settings


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            settings.ollama_base_url,
            settings.ollama_model,
            settings.ollama_timeout_seconds,
            keep_alive=settings.ollama_keep_alive,
            num_ctx=settings.ollama_num_ctx,
        )
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    base_url, model = settings.ai_base_url, settings.ai_model
    timeout = settings.llm_timeout_seconds
    if settings.llm_provider == "anthropic":
        return AnthropicProvider(
            base_url=base_url, api_key=key, model=model, timeout_seconds=timeout
        )
    if settings.llm_provider in ("groq", "openai"):
        return OpenAICompatibleProvider(
            name=settings.llm_provider,
            base_url=base_url,
            api_key=key,
            model=model,
            timeout_seconds=timeout,
        )
    raise RuntimeError(f"Unsupported LLM provider: {settings.llm_provider}")
