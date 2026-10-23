"""Hosted AI providers: OpenAI-compatible APIs (Groq, OpenAI, Mistral, OpenRouter…)
and Anthropic.

Nothing here sees credentials of customer databases or data rows: the prompt holds the
question and the allowed schema only (``app.ai.context``). The API key is read from
the settings, sent only in the request header to the provider, and never logged.
"""

import json
import time
from typing import Any

import httpx

from app.ai.base import LLMError, LLMResponse
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_RESPONSE_CHARS = 20_000
MAX_OUTPUT_TOKENS = 1024
# Health is asked by the readiness probe and the status endpoints: cache it briefly so
# probes don't call the provider every few seconds.
HEALTH_CACHE_SECONDS = 60.0
INTENT_TOOL = "submit_intent"


def _cause_for_status(status: int) -> str:
    if status in (401, 403):
        return "auth_failed"
    if status == 404:
        return "model_not_found"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "unreachable"
    return "bad_response"


def _json_rejected(response: httpx.Response) -> bool:
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        return False
    return isinstance(error, dict) and error.get("code") == "json_validate_failed"


def _message_for(cause: str) -> str:
    return {
        "auth_failed": "The AI provider rejected the API key.",
        "model_not_found": "The AI provider does not know this model.",
        "rate_limited": "The AI provider's rate limit or quota was reached.",
        "unreachable": "The AI provider is unavailable.",
    }.get(cause, "The AI provider returned an error.")


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve local ``$ref``s so providers that ignore ``$defs`` get a flat schema."""
    defs = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/$defs/"):
                return resolve(defs[ref.removeprefix("#/$defs/")])
            return {k: resolve(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)  # type: ignore[no-any-return]


class _HostedProvider:
    name = "hosted"
    models_path = "/models"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._api_key = api_key or None
        self._timeout = httpx.Timeout(timeout_seconds, connect=5.0)
        self._transport = transport
        self._health: tuple[float, bool] | None = None

    def _headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self._timeout,
            transport=self._transport,
            headers=self._headers(),
        )

    async def _post(self, path: str, payload: dict[str, Any]) -> tuple[Any, float]:
        if not self._api_key:
            raise LLMError("No API key is configured for the AI provider.", "auth_failed")
        start = time.perf_counter()
        try:
            async with self._client() as client:
                response = await client.post(path, json=payload)
                if response.status_code >= 400:
                    cause = _cause_for_status(response.status_code)
                    if response.status_code == 400 and _json_rejected(response):
                        # Groq checks JSON mode itself and answers 400 when the model's
                        # output isn't valid JSON: an unusable answer, worth one retry.
                        cause = "invalid_output"
                    raise LLMError(_message_for(cause), cause)
                data = response.json()
        except httpx.TimeoutException as exc:
            raise LLMError("The AI provider timed out.", "timeout") from exc
        except httpx.HTTPError as exc:
            raise LLMError("The AI provider is unavailable.", "unreachable") from exc
        except ValueError as exc:
            raise LLMError("The AI provider returned invalid JSON.", "bad_response") from exc
        return data, round((time.perf_counter() - start) * 1000, 1)

    def _done(
        self, content: Any, latency_ms: float, input_tokens: int = 0, output_tokens: int = 0
    ) -> LLMResponse:
        if not isinstance(content, str) or not content:
            raise LLMError("The AI provider returned an unexpected response.", "bad_response")
        if len(content) > MAX_RESPONSE_CHARS:
            raise LLMError("The AI provider response was too large.", "bad_response")
        # Latency and size only: prompts and completions may contain customer data.
        logger.info(
            "llm_call",
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            chars=len(content),
        )
        return LLMResponse(
            content=content,
            model=self.model,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    async def diagnose(self) -> dict[str, Any]:
        """Is the key accepted, and does the provider list the configured model?"""
        result: dict[str, Any] = {"key_status": "missing", "reachable": False, "models": []}
        if not self._api_key:
            return result
        try:
            async with self._client() as client:
                response = await client.get(self.models_path, timeout=10.0)
        except httpx.HTTPError:
            result["key_status"] = "unknown"
            return result
        if response.status_code in (401, 403):
            result["key_status"] = "rejected"
            return result
        result["key_status"] = "ok" if response.status_code < 400 else "unknown"
        result["reachable"] = response.status_code < 400
        try:
            items = response.json().get("data", [])
            result["models"] = [m.get("id") for m in items if isinstance(m, dict)]
        except (ValueError, AttributeError):
            pass
        return result

    async def health(self) -> bool:
        now = time.monotonic()
        if self._health and now - self._health[0] < HEALTH_CACHE_SECONDS:
            return self._health[1]
        ok = bool((await self.diagnose())["reachable"])
        self._health = (now, ok)
        return ok


class OpenAICompatibleProvider(_HostedProvider):
    """Any ``/chat/completions`` API: Groq, OpenAI, Mistral, OpenRouter, Together…"""

    def __init__(self, *, name: str = "openai", **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.name = name

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    async def generate_json(
        self, *, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResponse:
        # JSON mode is the widely supported subset; the prompt lists the keys and
        # ``parse_intent`` validates the result strictly.
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if "gpt-oss" in self.model:
            # Reasoning models think before answering and those tokens count towards
            # max_tokens: keep the thinking short and leave room for the JSON.
            payload["reasoning_effort"] = "low"
            payload["max_tokens"] = MAX_OUTPUT_TOKENS * 2
        data, latency_ms = await self._post("/chat/completions", payload)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(
                "The AI provider returned an unexpected response.", "bad_response"
            ) from exc
        usage = data.get("usage") or {}
        return self._done(
            content,
            latency_ms,
            int(usage.get("prompt_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        )


class AnthropicProvider(_HostedProvider):
    """Claude via the Messages API; a forced tool call guarantees a JSON object."""

    name = "anthropic"
    models_path = "/v1/models"
    API_VERSION = "2023-06-01"

    def _headers(self) -> dict[str, str]:
        headers = {"anthropic-version": self.API_VERSION}
        if self._api_key:
            headers["x-api-key"] = self._api_key
        return headers

    async def generate_json(
        self, *, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResponse:
        schema = inline_refs(json_schema) if json_schema else {"type": "object"}
        payload = {
            "model": self.model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "tools": [
                {
                    "name": INTENT_TOOL,
                    "description": "Submit the request as one structured intent object.",
                    "input_schema": schema,
                }
            ],
            "tool_choice": {"type": "tool", "name": INTENT_TOOL},
        }
        data, latency_ms = await self._post("/v1/messages", payload)
        blocks = data.get("content") if isinstance(data, dict) else None
        for block in blocks or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                usage = data.get("usage") or {}
                return self._done(
                    json.dumps(block.get("input")),
                    latency_ms,
                    int(usage.get("input_tokens") or 0),
                    int(usage.get("output_tokens") or 0),
                )
        raise LLMError("The AI provider returned an unexpected response.", "bad_response")
