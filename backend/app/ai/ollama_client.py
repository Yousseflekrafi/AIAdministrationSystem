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
        keep_alive: str = "30m",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.keep_alive = keep_alive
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
            # Keep the model in memory between questions: loading a 7B model on CPU can
            # take longer than answering, and would time out the first question.
            "keep_alive": self.keep_alive,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        start = time.perf_counter()
        try:
            async with self._client() as client:
                response = await client.post("/api/chat", json=payload)
                if response.status_code == 404:
                    raise LLMError(f"Model {self.model} is not installed.", "model_not_found")
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise LLMError("The AI model timed out.", "timeout") from exc
        except httpx.HTTPStatusError as exc:
            raise LLMError("The AI model returned an error.", "bad_response") from exc
        except httpx.HTTPError as exc:
            raise LLMError("The AI model is unavailable.", "unreachable") from exc
        except ValueError as exc:
            raise LLMError("The AI model returned invalid JSON.", "bad_response") from exc
        latency_ms = round((time.perf_counter() - start) * 1000, 1)

        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str):
            raise LLMError("The AI model returned an unexpected response.", "bad_response")
        if len(content) > MAX_RESPONSE_CHARS:
            raise LLMError("The AI model response was too large.", "bad_response")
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
