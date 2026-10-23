"""AI model catalog: companies choose a model; each model has its own price."""

import itertools
import json
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.ai.base import LLMResponse
from app.ai.catalog_models import AIModel
from app.ai.models import AIUsageDaily
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff

QUERY = {"intent": "query", "resource": "users", "operation": "GET", "limit": 5}


class Recorder:
    """Stands in for every provider; remembers which catalog model answered."""

    def __init__(self) -> None:
        self.used: list[str] = []

    def __call__(self, model: AIModel) -> "Recorder":
        self.used.append(f"{model.provider}:{model.model}")
        return self

    name = "fake"

    async def generate_json(self, **_: object) -> LLMResponse:
        return LLMResponse(
            content=json.dumps(QUERY),
            model="fake",
            latency_ms=1,
            input_tokens=1_000_000,
            output_tokens=100_000,
        )

    async def health(self) -> bool:
        return True


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    r = Recorder()
    monkeypatch.setattr("app.ai.router.provider_for", r)
    monkeypatch.setattr("app.ai.catalog_router.provider_for", r)
    return r


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def choice_url(t: Tenant) -> str:
    return f"/api/v1/organizations/{t.org_id}/ai-model"


_questions = itertools.count()


async def ask(client: httpx.AsyncClient, t: Tenant) -> httpx.Response:
    return await client.post(
        f"/api/v1/resources/{t.resources['users']}/ai/ask",
        # A different question each time: a repeated one would reuse the saved answer.
        json={"question": f"Show users #{next(_questions)}"},
        headers=t.headers["analyst"],
    )


async def test_catalog_starts_with_groq_and_ollama_and_companies_choose(
    client: httpx.AsyncClient, tenant: Tenant, recorder: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_price_input_per_mtok", 0.15)
    monkeypatch.setattr(settings, "llm_price_output_per_mtok", 0.6)
    listed = (await client.get(choice_url(tenant), headers=tenant.headers["viewer"])).json()
    by_provider = {m["provider"]: m for m in listed["models"]}
    assert set(by_provider) == {"groq", "ollama"}
    groq, ollama = by_provider["groq"], by_provider["ollama"]
    assert groq["is_default"] and groq["hosted"] and not ollama["hosted"]
    assert Decimal(groq["price_input_per_mtok"]) == Decimal("0.15")
    assert Decimal(ollama["cost_per_1000_questions"]) == 0
    assert listed["selected_id"] is None and listed["effective_id"] == groq["id"]
    assert "model" not in groq  # provider model ids and keys stay with platform staff

    assert (await ask(client, tenant)).status_code == 200
    # Only owners and admins choose.
    denied = await client.put(
        choice_url(tenant), headers=tenant.headers["analyst"], json={"model_id": ollama["id"]}
    )
    assert denied.status_code == 403
    chosen = await client.put(
        choice_url(tenant), headers=tenant.headers["owner"], json={"model_id": ollama["id"]}
    )
    assert chosen.status_code == 200 and chosen.json()["effective_id"] == ollama["id"]
    assert (await ask(client, tenant)).status_code == 200
    assert recorder.used[0].startswith("groq:") and recorder.used[1].startswith("ollama:")
    # Another company keeps the default.
    other = await build_tenant(client, "globex")
    theirs = (await client.get(choice_url(other), headers=other.headers["owner"])).json()
    assert theirs["effective_id"] == groq["id"]
    assert (await client.get(choice_url(tenant), headers=other.headers["owner"])).status_code == 404


async def test_usage_cost_uses_the_chosen_models_price(
    client: httpx.AsyncClient, tenant: Tenant, recorder: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    premium = await client.post(
        "/api/v1/admin/ai/models",
        headers=staff,
        json={
            "label": "Claude",
            "provider": "anthropic",
            "model": "claude-test",
            "price_input_per_mtok": "3",
            "price_output_per_mtok": "15",
        },
    )
    assert premium.status_code == 201, premium.text
    await client.put(
        choice_url(tenant), headers=tenant.headers["owner"], json={"model_id": premium.json()["id"]}
    )
    assert (await ask(client, tenant)).status_code == 200
    async with get_sessionmaker()() as db:
        row = await db.scalar(select(AIUsageDaily))
    # 1M input tokens at $3 + 100k output tokens at $15 = $4.50
    assert row is not None and row.cost_usd == Decimal("4.5")


async def test_staff_manage_the_catalog(
    client: httpx.AsyncClient, tenant: Tenant, recorder: Recorder
) -> None:
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    models = (await client.get("/api/v1/admin/ai/models", headers=staff)).json()
    default = next(m for m in models if m["is_default"])
    other = next(m for m in models if not m["is_default"])
    # Hosted models must have prices.
    free_hosted = await client.post(
        "/api/v1/admin/ai/models",
        headers=staff,
        json={"label": "x", "provider": "groq", "model": "m"},
    )
    assert free_hosted.status_code == 422
    # The default can't be disabled; switch the default first.
    blocked = await client.patch(
        f"/api/v1/admin/ai/models/{default['id']}", headers=staff, json={"enabled": False}
    )
    assert blocked.status_code == 409
    # The seeded hosted model has no price yet: it must get one before becoming default.
    unpriced = await client.patch(
        f"/api/v1/admin/ai/models/{other['id']}", headers=staff, json={"is_default": True}
    )
    assert unpriced.status_code == 400 and unpriced.json()["error"]["code"] == "INVALID_AI_MODEL"
    promoted = await client.patch(
        f"/api/v1/admin/ai/models/{other['id']}",
        headers=staff,
        json={"is_default": True, "price_input_per_mtok": "0.15", "price_output_per_mtok": "0.6"},
    )
    assert promoted.status_code == 200 and promoted.json()["is_default"]
    # A company that chose a model that gets disabled falls back to the default.
    await client.put(
        choice_url(tenant), headers=tenant.headers["owner"], json={"model_id": default["id"]}
    )
    await client.patch(
        f"/api/v1/admin/ai/models/{default['id']}", headers=staff, json={"enabled": False}
    )
    now = (await client.get(choice_url(tenant), headers=tenant.headers["owner"])).json()
    assert now["effective_id"] == other["id"]
    assert default["id"] not in [m["id"] for m in now["models"]]
    # Customers can't manage the catalog.
    assert (
        await client.get("/api/v1/admin/ai/models", headers=tenant.headers["owner"])
    ).status_code == 403
    # Test a model with the fixed question.
    tested = await client.post(f"/api/v1/admin/ai/models/{other['id']}/test", headers=staff)
    assert tested.status_code == 200 and recorder.used


async def test_local_models_skip_the_platform_dollar_cap(
    client: httpx.AsyncClient, tenant: Tenant, recorder: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "ai_platform_tokens_per_day", 10)
    listed = (await client.get(choice_url(tenant), headers=tenant.headers["owner"])).json()
    ollama = next(m for m in listed["models"] if m["provider"] == "ollama")
    await client.put(
        choice_url(tenant), headers=tenant.headers["owner"], json={"model_id": ollama["id"]}
    )
    assert (await ask(client, tenant)).status_code == 200
    assert (await ask(client, tenant)).status_code == 200  # over the hosted cap: still fine


async def test_staff_see_every_company_with_its_model_and_cost(
    client: httpx.AsyncClient, tenant: Tenant, recorder: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_price_input_per_mtok", 1.0)
    monkeypatch.setattr(settings, "llm_price_output_per_mtok", 2.0)
    other = await build_tenant(client, "globex")
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    # Acme asks once with the default (Groq), then switches to Ollama and asks again.
    assert (await ask(client, tenant)).status_code == 200
    listed = (await client.get(choice_url(tenant), headers=tenant.headers["owner"])).json()
    ollama = next(m for m in listed["models"] if m["provider"] == "ollama")
    await client.put(
        choice_url(tenant), headers=tenant.headers["owner"], json={"model_id": ollama["id"]}
    )
    assert (await ask(client, tenant)).status_code == 200

    report = (await client.get("/api/v1/admin/ai/usage", headers=staff)).json()
    assert report["companies_total"] == 2 and report["companies_using"] == 1
    acme, globex = report["rows"]
    assert acme["organization_id"] == tenant.org_id
    assert acme["current_model"].startswith("Ollama") and not acme["follows_default"]
    # 1M input at $1 + 100k output at $2 = $1.20 on Groq; Ollama is free.
    assert acme["cost_usd"] == pytest.approx(1.2) and acme["questions"] == 2
    assert {p["label"].split(" ")[0]: p["cost_usd"] for p in acme["models"]} == {
        "Groq": pytest.approx(1.2),
        "Ollama": 0,
    }
    # A company that never asked is listed too, with the default model.
    assert globex["organization_id"] == other.org_id and globex["questions"] == 0
    assert globex["current_model"].startswith("Groq") and globex["follows_default"]
    by_model = {m["provider"]: m for m in report["by_model"]}
    assert by_model["groq"]["companies"] == 1 and by_model["groq"]["cost_usd"] == pytest.approx(1.2)
    assert report["totals"]["cost_usd"] == pytest.approx(1.2)
    # The CSV has one line per company and model.
    lines = (
        (await client.get("/api/v1/admin/ai/usage.csv", headers=staff))
        .content.decode("utf-8-sig")
        .splitlines()
    )
    assert len(lines) == 1 + 2 + 1  # header, Acme x 2 models, Globex
