"""Ollama provider (local models)."""

import time
from typing import Any

import httpx

from app.ai.base import LLMError, LLMResponse
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_RESPONSE_CHARS = 20_000


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._timeout = httpx.Timeout(timeout_seconds, connect=5.0)
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url, timeout=self._timeout, transport=self._transport
        )

    async def generate_json(
        self, *, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            # Structured outputs: Ollama constrains decoding to the JSON schema.
            "format": json_schema or "json",
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        start = time.perf_counter()
        try:
            async with self._client() as client:
                response = await client.post("/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise LLMError("The AI model timed out.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError("The AI model is unavailable.") from exc
        latency_ms = round((time.perf_counter() - start) * 1000, 1)

        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str):
            raise LLMError("The AI model returned an unexpected response.")
        if len(content) > MAX_RESPONSE_CHARS:
            raise LLMError("The AI model response was too large.")
        # Latency and size only: prompts and completions may contain customer data.
        logger.info(
            "llm_call",
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            chars=len(content),
        )
        return LLMResponse(content=content, model=self.model, latency_ms=latency_ms)

    async def health(self) -> bool:
        try:
            async with self._client() as client:
                response = await client.get("/api/tags", timeout=3.0)
                return response.status_code == 200
        except httpx.HTTPError:
            return False
