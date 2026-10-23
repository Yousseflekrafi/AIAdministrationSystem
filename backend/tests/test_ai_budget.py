"""AI spending guard: per-company and platform caps stop model calls before they cost."""

import itertools

import httpx
import pytest
from cryptography.fernet import Fernet
from redis.exceptions import RedisError
from sqlalchemy import select

from app.ai.models import AIUsageDaily
from app.core.config import Settings, get_settings
from app.core.database import get_sessionmaker
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_ai_usage import QUERY, CountingProvider, llm  # noqa: F401 - fixture

__all__ = ["llm"]


class Calls(CountingProvider):
    count: int = 0

    async def generate_json(self, **kwargs: object):  # type: ignore[no-untyped-def,override]
        self.count += 1
        return await super().generate_json(**kwargs)  # type: ignore[arg-type]


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> Calls:
    p = Calls()
    monkeypatch.setattr("app.ai.router.provider_for", lambda _model: p)
    return p


@pytest.fixture
def alerts(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    sent: list[SentEmail] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(SentEmail(to, subject, body))
        return True

    monkeypatch.setattr("app.ai.budget.send_email", fake_send)
    return sent


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


_questions = itertools.count()


async def ask(client: httpx.AsyncClient, t: Tenant, role: str = "analyst") -> httpx.Response:
    return await client.post(
        f"/api/v1/resources/{t.resources['users']}/ai/ask",
        # A different question each time: a repeated one would reuse the saved answer.
        json={"question": f"Show users #{next(_questions)}"},
        headers=t.headers[role],
    )


async def test_company_daily_question_cap(
    client: httpx.AsyncClient, tenant: Tenant, provider: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_org_questions_per_day", 2)
    assert (await ask(client, tenant)).status_code == 200
    assert (await ask(client, tenant, "developer")).status_code == 200
    blocked = await ask(client, tenant, "owner")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "AI_DAILY_LIMIT_REACHED"
    assert provider.count == 2  # the model was never called for the blocked question


async def test_platform_dollar_budget_pauses_everyone_and_alerts(
    client: httpx.AsyncClient,
    tenant: Tenant,
    provider: Calls,
    alerts: list[SentEmail],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_price_input_per_mtok", 0.5)
    monkeypatch.setattr(settings, "llm_price_output_per_mtok", 2.0)
    # Each fake call costs (1000 * 0.5 + 50 * 2) / 1e6 = $0.0006.
    monkeypatch.setattr(settings, "ai_platform_budget_usd_per_day", 0.001)
    assert (await ask(client, tenant)).status_code == 200
    assert (await ask(client, tenant)).status_code == 200
    paused = await ask(client, tenant)
    assert paused.status_code == 429
    assert paused.json()["error"]["code"] == "AI_PLATFORM_LIMIT_REACHED"
    assert "0.001" not in paused.json()["error"]["message"]  # no figures to customers
    # Another company is paused too; the platform is told once.
    other = await build_tenant(client, "globex")
    assert (await ask(client, other)).status_code == 429
    reached = [m for m in alerts if "paused" in m.subject]
    assert len(reached) == 1 and reached[0].to == settings.contact_email
    assert provider.count == 2


async def test_platform_token_cap_warns_at_80_percent(
    client: httpx.AsyncClient,
    tenant: Tenant,
    provider: Calls,
    alerts: list[SentEmail],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "ai_platform_tokens_per_day", 1200)
    assert (await ask(client, tenant)).status_code == 200  # 1050 tokens: 87%
    assert (await ask(client, tenant)).status_code == 200
    assert any("80%" in m.subject for m in alerts)
    assert (await ask(client, tenant)).status_code == 429


async def test_company_rate_limit_counts_every_member(
    client: httpx.AsyncClient, tenant: Tenant, provider: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_ai_org_per_minute", 2)
    assert (await ask(client, tenant, "analyst")).status_code == 200
    assert (await ask(client, tenant, "developer")).status_code == 200
    assert (await ask(client, tenant, "owner")).status_code == 429


async def test_ai_refuses_when_rate_limiter_is_down(
    client: httpx.AsyncClient, tenant: Tenant, provider: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> object:
        raise RedisError("down")

    monkeypatch.setattr("app.core.rate_limit.get_redis", broken)
    r = await ask(client, tenant)
    assert r.status_code == 503
    assert provider.count == 0


async def test_tokens_of_unusable_answers_count(
    client: httpx.AsyncClient, tenant: Tenant, provider: Calls
) -> None:
    provider.replies.extend(["not json", "still not json"])
    assert (await ask(client, tenant)).status_code == 422
    async with get_sessionmaker()() as db:
        row = await db.scalar(select(AIUsageDaily))
    assert row is not None and row.input_tokens == 2000 and row.failed == 1


def test_production_requires_prices_for_hosted_models() -> None:
    base = {
        "environment": "production",
        "secret_key": "s" * 48,
        "credentials_encryption_keys": Fernet.generate_key().decode(),
        "cookie_secure": True,
        "llm_provider": "groq",
        "llm_api_key": "k",
    }
    with pytest.raises(ValueError, match="LLM_PRICE"):
        Settings(**base)
    Settings(**base, llm_price_input_per_mtok=0.6, llm_price_output_per_mtok=0.8)
