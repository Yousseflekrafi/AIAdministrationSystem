"""Saved AI answers: a repeated question reuses the model's earlier answer for free."""

import json

import httpx
import pytest
from sqlalchemy import select

from app.ai.base import LLMResponse
from app.ai.models import AIInteraction, AIUsageDaily
from app.core.database import get_sessionmaker
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff

BY_COUNTRY = {"intent": "query", "resource": "users", "operation": "GET", "group_by": "country"}


class Counter:
    def __init__(self) -> None:
        self.calls = 0
        self.reply: dict[str, object] = BY_COUNTRY

    def __call__(self, _model: object) -> "Counter":
        return self

    name = "fake"

    async def generate_json(self, **_: object) -> LLMResponse:
        self.calls += 1
        return LLMResponse(
            content=json.dumps(self.reply),
            model="fake-model",
            latency_ms=5,
            input_tokens=1000,
            output_tokens=50,
        )

    async def health(self) -> bool:
        return True


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> Counter:
    c = Counter()
    monkeypatch.setattr("app.ai.router.provider_for", c)
    return c


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


async def ask(
    client: httpx.AsyncClient, t: Tenant, question: str, role: str = "analyst", **extra: object
) -> dict[str, object]:
    r = await client.post(
        f"/api/v1/resources/{t.resources['users']}/ai/ask",
        json={"question": question, **extra},
        headers=t.headers[role],
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_repeated_question_reuses_the_saved_answer(
    client: httpx.AsyncClient, tenant: Tenant, llm: Counter
) -> None:
    first = await ask(client, tenant, "Users per country?")
    again = await ask(client, tenant, "  users PER country ")
    assert llm.calls == 1
    assert first["from_cache"] is False and again["from_cache"] is True
    # Same answer, re-run on current data.
    assert again["aggregate"] == first["aggregate"]
    async with get_sessionmaker()() as db:
        usage = await db.scalar(select(AIUsageDaily))
        rows = (await db.scalars(select(AIInteraction).order_by(AIInteraction.created_at))).all()
    assert usage is not None and usage.questions == 1 and usage.cached == 1
    assert usage.input_tokens == 1000  # the saved answer cost nothing
    assert [r.from_cache for r in rows] == [False, True]
    assert rows[0].input_tokens == 1000 and rows[1].input_tokens == 0
    # "Ask the AI again" forces a fresh model call.
    fresh = await ask(client, tenant, "users per country", fresh=True)
    assert fresh["from_cache"] is False and llm.calls == 2


async def test_saved_answers_stay_within_the_same_access(
    client: httpx.AsyncClient, tenant: Tenant, llm: Counter
) -> None:
    await ask(client, tenant, "users per country")
    # Another role (other columns, other masking) gets its own answer.
    assert (await ask(client, tenant, "users per country", role="viewer"))["from_cache"] is False
    # Another company never reuses this one's answers.
    other = await build_tenant(client, "globex")
    assert (await ask(client, other, "users per country"))["from_cache"] is False
    assert llm.calls == 3
    # Changing the table's configuration makes earlier answers stale.
    await client.patch(
        f"/api/v1/resources/{tenant.resources['users']}",
        headers=tenant.headers["owner"],
        json={"label": "People"},
    )
    assert (await ask(client, tenant, "users per country"))["from_cache"] is False
    assert llm.calls == 4


async def test_filters_and_staff_access(
    client: httpx.AsyncClient, tenant: Tenant, llm: Counter
) -> None:
    await ask(client, tenant, "users per country")
    await ask(client, tenant, "users per country")
    url = f"/api/v1/organizations/{tenant.org_id}/ai/conversations"
    saved = (
        await client.get(url, params={"result": "saved"}, headers=tenant.headers["analyst"])
    ).json()
    assert len(saved) == 1  # only the conversation holding the saved answer
    assert (
        await client.get(
            url, params={"search": "nothing like this"}, headers=tenant.headers["analyst"]
        )
    ).json() == []
    conv = saved[0]["conversation_id"]
    items = (await client.get(f"{url}/{conv}", headers=tenant.headers["analyst"])).json()
    assert {"from_cache", "model", "input_tokens", "intent"} <= set(items[0])

    # Platform developers read conversations (questions and answers) but can't review.
    dev = await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER)
    page = (
        await client.get("/api/v1/admin/ai/interactions", params={"result": "saved"}, headers=dev)
    ).json()
    assert page["total"] == 1 and page["items"][0]["from_cache"] is True
    review = await client.patch(
        f"/api/v1/admin/ai/interactions/{page['items'][0]['id']}",
        headers=dev,
        json={"review_status": "resolved"},
    )
    assert review.status_code == 403


def test_date_filters_mark_answers_as_same_day_only() -> None:
    from app.ai.saved_answers import _has_dates, question_key

    assert _has_dates(
        {"filters": [{"field": "created_at", "operator": "gte", "value": "2026-10-01"}]}
    )
    assert not _has_dates({"filters": [{"field": "country", "operator": "eq", "value": "Morocco"}]})
    assert question_key("Users per country?") == question_key("  users   PER country ")
    assert question_key("users per country") != question_key("users per city")
