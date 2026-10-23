"""Hosted AI providers (Groq / OpenAI-compatible, Anthropic): requests, failure causes,
key handling, and the back-office diagnostics."""

import json

import httpx
import pytest
from cryptography.fernet import Fernet

from app.ai.base import LLMError
from app.ai.hosted_clients import AnthropicProvider, OpenAICompatibleProvider, inline_refs
from app.ai.intent import intent_json_schema
from app.ai.parser import parse_intent
from app.core.config import Settings, get_settings
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail, register
from tests.test_platform_admin import make_staff

GOOD = {"intent": "query", "resource": "orders", "operation": "GET", "group_by": "status"}
KEY = "test-key-not-real"


def groq(handler: object, api_key: str | None = KEY) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        name="groq",
        base_url="https://api.groq.example/openai/v1",
        api_key=api_key,
        model="llama-test",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )


def claude(handler: object) -> AnthropicProvider:
    return AnthropicProvider(
        base_url="https://api.anthropic.example",
        api_key=KEY,
        model="claude-test",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )


async def test_openai_compatible_request_and_answer() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        content = json.dumps(GOOD)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    response = await groq(handler).generate_json(system="rules", user="question")
    assert parse_intent(response.content).group_by == "status"
    assert seen["path"] == "/openai/v1/chat/completions"
    assert seen["auth"] == f"Bearer {KEY}"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["model"] == "llama-test" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


async def test_anthropic_forces_a_tool_call_with_a_flat_schema() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers.get("x-api-key")
        seen["version"] = request.headers.get("anthropic-version")
        seen["body"] = json.loads(request.content)
        blocks = [{"type": "tool_use", "name": "submit_intent", "input": GOOD}]
        return httpx.Response(200, json={"content": blocks})

    response = await claude(handler).generate_json(
        system="rules", user="question", json_schema=intent_json_schema()
    )
    assert parse_intent(response.content).group_by == "status"
    assert seen["path"] == "/v1/messages" and seen["key"] == KEY and seen["version"]
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["system"] == "rules"
    assert body["tool_choice"] == {"type": "tool", "name": "submit_intent"}
    schema = json.dumps(body["tools"][0]["input_schema"])
    assert "$ref" not in schema and "$defs" not in schema


def test_inline_refs_resolves_nested_definitions() -> None:
    flat = inline_refs(intent_json_schema())
    assert flat["properties"]["filters"]["items"]["properties"]["operator"]["enum"][0] == "eq"


@pytest.mark.parametrize(
    ("status", "cause"),
    [(401, "auth_failed"), (403, "auth_failed"), (404, "model_not_found"),
     (429, "rate_limited"), (500, "unreachable"), (400, "bad_response")],
)  # fmt: skip
async def test_failure_causes(status: int, cause: str) -> None:
    with pytest.raises(LLMError) as err:
        await groq(lambda _: httpx.Response(status, json={})).generate_json(system="s", user="u")
    assert err.value.cause == cause


async def test_timeout_unreachable_and_malformed() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    for handler, cause in [
        (slow, "timeout"),
        (down, "unreachable"),
        (lambda _: httpx.Response(200, json={"choices": []}), "bad_response"),
        (lambda _: httpx.Response(200, text="not json"), "bad_response"),
    ]:
        with pytest.raises(LLMError) as err:
            await groq(handler).generate_json(system="s", user="u")
        assert err.value.cause == cause


async def test_no_key_means_no_request() -> None:
    def never(_: httpx.Request) -> httpx.Response:
        raise AssertionError("must not call the provider without a key")

    provider = groq(never, api_key=None)
    with pytest.raises(LLMError) as err:
        await provider.generate_json(system="s", user="u")
    assert err.value.cause == "auth_failed"
    assert (await provider.diagnose())["key_status"] == "missing"
    assert await provider.health() is False


async def test_diagnose_and_cached_health() -> None:
    calls = {"n": 0}

    def models(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert request.url.path.endswith("/models")
        return httpx.Response(200, json={"data": [{"id": "llama-test"}]})

    provider = groq(models)
    info = await provider.diagnose()
    assert info == {"key_status": "ok", "reachable": True, "models": ["llama-test"]}
    assert await provider.health() and await provider.health()
    assert calls["n"] == 2  # diagnose + one health call; the second health is cached

    rejected = await groq(lambda _: httpx.Response(401)).diagnose()
    assert rejected["key_status"] == "rejected" and not rejected["reachable"]


def test_production_requires_the_api_key() -> None:
    secure = {
        "environment": "production",
        "secret_key": "s" * 48,
        "credentials_encryption_keys": Fernet.generate_key().decode(),
        "cookie_secure": True,
        "llm_price_input_per_mtok": 0.59,
        "llm_price_output_per_mtok": 0.79,
    }
    with pytest.raises(ValueError, match="LLM_API_KEY is required"):
        Settings(**secure, llm_provider="groq")  # type: ignore[arg-type]
    ok = Settings(**secure, llm_provider="groq", llm_api_key=KEY)  # type: ignore[arg-type]
    assert ok.ai_model == "openai/gpt-oss-120b"
    assert ok.ai_base_url == "https://api.groq.com/openai/v1"
    # The key never appears when settings are printed or logged.
    assert KEY not in repr(ok) and KEY not in str(ok.model_dump())


async def test_back_office_status_for_a_hosted_provider(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    await register(client, "customer@shop.example.com")
    headers = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_model", "llama-test")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "llama-test"}]})
        content = json.dumps(GOOD)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = groq(handler)
    monkeypatch.setattr("app.ai.model_admin.get_llm_provider", lambda: provider)

    status = (await client.get("/api/v1/admin/ai/model", headers=headers)).json()
    assert status["hosted"] and status["provider"] == "groq"
    assert status["key_status"] == "ok" and status["model_installed"]
    assert KEY not in json.dumps(status)

    result = (await client.post("/api/v1/admin/ai/model/test", headers=headers)).json()
    assert result["ok"] and result["expected"]

    # A rejected key is explained, with the advice to check it.
    monkeypatch.setattr(
        "app.ai.model_admin.get_llm_provider", lambda: groq(lambda _: httpx.Response(401))
    )
    status = (await client.get("/api/v1/admin/ai/model", headers=headers)).json()
    assert status["key_status"] == "rejected" and not status["reachable"]
    result = (await client.post("/api/v1/admin/ai/model/test", headers=headers)).json()
    assert result["cause"] == "auth_failed" and result["advice"] == ["check_api_key"]
    # Downloading is Ollama only.
    assert (await client.post("/api/v1/admin/ai/model/pull", headers=headers)).status_code == 409


async def test_groq_json_validation_failure_is_retried() -> None:
    """Groq answers 400 ``json_validate_failed`` when the model's JSON is invalid: retried."""
    from app.ai.context import AIContext
    from app.ai.service import interpret

    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            error = {"code": "json_validate_failed", "message": "Failed to generate JSON"}
            return httpx.Response(400, json={"error": error})
        content = json.dumps(GOOD)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    context = AIContext(project_name="Shop", resources=(), today="2026-10-23")
    result = await interpret(groq(handler), context, "orders per status")
    assert result.intent.group_by == "status" and len(calls) == 2

    def other_400(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"code": "invalid_request"}})

    with pytest.raises(LLMError) as caught:
        await interpret(groq(other_400), context, "orders per status")
    assert caught.value.cause == "bad_response"


async def test_retired_model_lists_the_models_the_key_can_use(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    await register(client, "customer@shop.example.com")
    headers = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_model", "llama-3.3-70b-versatile")
    listed = ["openai/gpt-oss-120b", "whisper-large-v3", "qwen/qwen3.6-27b"]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"id": m} for m in listed]})

    monkeypatch.setattr("app.ai.model_admin.get_llm_provider", lambda: groq(handler))
    status = (await client.get("/api/v1/admin/ai/model", headers=headers)).json()
    assert not status["model_installed"]
    # Speech models can't answer questions: left out.
    assert status["available_models"] == ["openai/gpt-oss-120b", "qwen/qwen3.6-27b"]


async def test_reasoning_models_think_briefly() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        content = json.dumps(GOOD)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = OpenAICompatibleProvider(
        name="groq",
        base_url="https://api.groq.example/openai/v1",
        api_key=KEY,
        model="openai/gpt-oss-120b",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )
    await provider.generate_json(system="rules", user="question")
    assert seen["reasoning_effort"] == "low" and seen["max_tokens"] == 2048
