"""AI usage per company: recorded on every question, reported to staff and owners."""

import json
from dataclasses import dataclass, field

import httpx
import pytest

from app.ai.base import LLMError, LLMResponse
from app.ai.hosted_clients import AnthropicProvider, OpenAICompatibleProvider
from app.core.config import get_settings
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff

QUERY = {"intent": "query", "resource": "users", "operation": "GET", "limit": 5}


@dataclass
class CountingProvider:
    replies: list[object] = field(default_factory=list)
    name: str = "fake"

    async def generate_json(
        self, *, system: str, user: str, json_schema: dict[str, object] | None = None
    ) -> LLMResponse:
        reply = self.replies.pop(0) if self.replies else QUERY
        if isinstance(reply, Exception):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResponse(
            content=content, model="fake", latency_ms=1.0, input_tokens=1000, output_tokens=50
        )

    async def health(self) -> bool:
        return True


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> CountingProvider:
    provider = CountingProvider()
    monkeypatch.setattr("app.ai.router.provider_for", lambda _model: provider)
    return provider


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


async def ask(client: httpx.AsyncClient, t: Tenant, question: str) -> httpx.Response:
    return await client.post(
        f"/api/v1/resources/{t.resources['users']}/ai/ask",
        json={"question": question},
        headers=t.headers["analyst"],
    )


async def test_usage_is_recorded_and_reported(
    client: httpx.AsyncClient,
    tenant: Tenant,
    llm: CountingProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    # The catalog starts from these: the hosted model is the default, at this price.
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_price_input_per_mtok", 0.5)
    monkeypatch.setattr(settings, "llm_price_output_per_mtok", 2.0)
    assert (await ask(client, tenant, "Show users")).status_code == 200
    # An unusable answer is retried once: both calls' tokens count.
    llm.replies.extend(["not json", QUERY])
    assert (await ask(client, tenant, "Show users again")).status_code == 200
    # A provider failure counts as a failed question, without tokens.
    llm.replies.append(LLMError("down", "unreachable"))
    assert (await ask(client, tenant, "Show users once more")).status_code == 503

    # Owners and admins see their company's usage, by day.
    own = await client.get(
        f"/api/v1/organizations/{tenant.org_id}/ai-usage", headers=tenant.headers["owner"]
    )
    assert own.status_code == 200, own.text
    totals = own.json()["totals"]
    assert totals["questions"] == 3 and totals["failed"] == 1
    assert own.json()["questions_today"] == 3 and own.json()["daily_question_limit"] == 500
    assert totals["input_tokens"] == 3000 and totals["output_tokens"] == 150
    # 3000 * 0.5 / 1e6 + 150 * 2 / 1e6
    assert totals["cost_usd"] == pytest.approx(0.0018)
    assert len(own.json()["days"]) == 1
    # Analysts don't see billing numbers.
    denied = await client.get(
        f"/api/v1/organizations/{tenant.org_id}/ai-usage", headers=tenant.headers["analyst"]
    )
    assert denied.status_code == 403

    # The super admin sees every company, and can download the CSV.
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    report = (await client.get("/api/v1/admin/ai/usage", headers=staff)).json()
    assert report["priced"] is True and report["totals"]["questions"] == 3
    assert report["rows"][0]["organization_id"] == tenant.org_id
    csv = await client.get("/api/v1/admin/ai/usage.csv", headers=staff)
    assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
    lines = csv.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("month,organization,current_model,model_used,questions")
    assert ",3,1,3000,150,0.0018" in lines[1]
    # Customers can't read the platform report.
    assert (
        await client.get("/api/v1/admin/ai/usage", headers=tenant.headers["owner"])
    ).status_code == 403


async def test_care_answers_are_not_billed(
    client: httpx.AsyncClient, tenant: Tenant, llm: CountingProvider
) -> None:
    response = await ask(client, tenant, "I want to kill myself")
    assert response.json()["kind"] == "care"
    own = await client.get(
        f"/api/v1/organizations/{tenant.org_id}/ai-usage", headers=tenant.headers["owner"]
    )
    assert own.json()["totals"]["questions"] == 0


async def test_month_is_validated(client: httpx.AsyncClient, tenant: Tenant) -> None:
    bad = await client.get(
        f"/api/v1/organizations/{tenant.org_id}/ai-usage",
        params={"month": "2026-13"},
        headers=tenant.headers["owner"],
    )
    assert bad.status_code == 422


async def test_providers_report_tokens() -> None:
    def openai(_: httpx.Request) -> httpx.Response:
        body = {
            "choices": [{"message": {"content": json.dumps(QUERY)}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30},
        }
        return httpx.Response(200, json=body)

    def anthropic(_: httpx.Request) -> httpx.Response:
        body = {
            "content": [{"type": "tool_use", "input": QUERY}],
            "usage": {"input_tokens": 200, "output_tokens": 40},
        }
        return httpx.Response(200, json=body)

    kwargs = {"api_key": "k", "model": "m", "timeout_seconds": 5}
    groq = OpenAICompatibleProvider(
        base_url="https://x.example", transport=httpx.MockTransport(openai), **kwargs
    )
    claude = AnthropicProvider(
        base_url="https://y.example", transport=httpx.MockTransport(anthropic), **kwargs
    )
    a = await groq.generate_json(system="s", user="u")
    b = await claude.generate_json(system="s", user="u", json_schema={"type": "object"})
    assert (a.input_tokens, a.output_tokens) == (120, 30)
    assert (b.input_tokens, b.output_tokens) == (200, 40)
