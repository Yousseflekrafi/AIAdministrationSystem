"""AI model diagnostics: status, a real test question, and downloading the model."""

import asyncio
import json

import httpx
import pytest

from app.ai.ollama_client import OllamaProvider
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail, login, register
from tests.test_platform_admin import make_staff

GOOD = {"intent": "query", "resource": "orders", "operation": "GET", "group_by": "status"}


def ollama(handler: object, monkeypatch: pytest.MonkeyPatch) -> None:
    provider = OllamaProvider(
        "http://ollama:11434",
        "qwen2.5:7b",
        5,
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )
    monkeypatch.setattr("app.ai.model_admin.get_llm_provider", lambda: provider)


def healthy(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/api/version":
        return httpx.Response(200, json={"version": "0.12.0"})
    if path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b", "size": 4_700_000_000}]})
    if path == "/api/ps":
        return httpx.Response(200, json={"models": []})
    if path == "/api/chat":
        return httpx.Response(200, json={"message": {"content": json.dumps(GOOD)}})
    if path == "/api/pull":
        lines = [
            {"status": "pulling manifest"},
            {"status": "downloading", "completed": 50, "total": 100},
            {"status": "success"},
        ]
        return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines))
    return httpx.Response(404)


@pytest.fixture
async def staff(client: httpx.AsyncClient, outbox: list[SentEmail]) -> dict[str, dict[str, str]]:
    await register(client, "customer@shop.example.com")
    return {
        "super": await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN),
        "dev": await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER),
        "customer": await login(client, "customer@shop.example.com"),
    }


async def test_status_and_a_real_test_question(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    ollama(healthy, monkeypatch)
    status = (await client.get("/api/v1/admin/ai/model", headers=staff["dev"])).json()
    assert status["reachable"] and status["version"] == "0.12.0"
    assert status["model_installed"] is True and status["model_loaded"] is False

    # Running a test or downloading is super admin only.
    assert (
        await client.post("/api/v1/admin/ai/model/test", headers=staff["dev"])
    ).status_code == 403
    assert (
        await client.get("/api/v1/admin/ai/model", headers=staff["customer"])
    ).status_code == 403

    result = (await client.post("/api/v1/admin/ai/model/test", headers=staff["super"])).json()
    assert result["ok"] and result["expected"] and result["advice"] == []
    assert result["intent"]["group_by"] == "status"


async def test_explains_why_the_model_does_not_answer(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    ollama(down, monkeypatch)
    status = (await client.get("/api/v1/admin/ai/model", headers=staff["super"])).json()
    assert status["reachable"] is False
    result = (await client.post("/api/v1/admin/ai/model/test", headers=staff["super"])).json()
    assert result["cause"] == "unreachable" and result["advice"] == ["start_ollama"]

    def missing(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(404, json={"error": "model 'qwen2.5:7b' not found"})
        return healthy(request)

    ollama(missing, monkeypatch)
    result = (await client.post("/api/v1/admin/ai/model/test", headers=staff["super"])).json()
    assert result["cause"] == "model_not_found" and "download_model" in result["advice"]

    def garbage(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": '{"intent": "dance"}'}})
        return healthy(request)

    ollama(garbage, monkeypatch)
    result = (await client.post("/api/v1/admin/ai/model/test", headers=staff["super"])).json()
    assert result["cause"] == "invalid_output" and "intent" in result["detail"]


async def test_download_the_model_with_progress(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    ollama(healthy, monkeypatch)
    assert (
        await client.post("/api/v1/admin/ai/model/pull", headers=staff["dev"])
    ).status_code == 403
    started = await client.post("/api/v1/admin/ai/model/pull", headers=staff["super"])
    assert started.status_code == 202 and started.json()["state"] == "running"
    for _ in range(50):
        state = (await client.get("/api/v1/admin/ai/model", headers=staff["super"])).json()["pull"]
        if state["state"] != "running":
            break
        await asyncio.sleep(0.02)
    assert state["state"] == "done" and state["total"] == 100
