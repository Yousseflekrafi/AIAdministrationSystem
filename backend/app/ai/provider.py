from functools import lru_cache

from app.ai.base import LLMProvider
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
    raise RuntimeError(f"Unsupported LLM provider: {settings.llm_provider}")
