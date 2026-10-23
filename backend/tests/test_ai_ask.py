"""Ask AI end to end with a fake model: what the model sees, and what it may do."""

import json
from dataclasses import dataclass, field

import httpx
import pytest
from sqlalchemy import select

from app.ai.base import LLMError, LLMResponse
from app.audit.models import AuditLog, AuditStatus
from app.core.database import get_sessionmaker
from tests.conftest import CUSTOMER_CONN, SentEmail, customer_fetchval, signup
from tests.factories import Tenant, build_tenant


@dataclass
class FakeProvider:
    replies: list[object] = field(default_factory=list)
    calls: list[dict[str, str]] = field(default_factory=list)
    healthy: bool = True
    name: str = "fake"

    async def generate_json(
        self, *, system: str, user: str, json_schema: dict[str, object] | None = None
    ) -> LLMResponse:
        self.calls.append({"system": system, "user": user})
        reply = self.replies.pop(0) if self.replies else {"intent": "unsupported", "reason": "?"}
        if isinstance(reply, Exception):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResponse(content=content, model="fake-model", latency_ms=1.0)

    async def health(self) -> bool:
        return self.healthy


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    provider = FakeProvider()
    monkeypatch.setattr("app.ai.router.provider_for", lambda _model: provider)
    return provider


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def ask_url(t: Tenant, table: str) -> str:
    return f"/api/v1/resources/{t.resources[table]}/ai/ask"


def query(**overrides: object) -> dict[str, object]:
    return {"intent": "query", "resource": "users", "operation": "GET", **overrides}


async def _ask(
    client: httpx.AsyncClient, t: Tenant, role: str, question: str, table: str = "users"
) -> httpx.Response:
    return await client.post(
        ask_url(t, table), json={"question": question}, headers=t.headers[role]
    )


async def test_query_runs_through_the_permission_engine(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    llm.replies.append(
        query(
            fields=["name", "email", "country"],
            filters=[{"field": "country", "operator": "eq", "value": "Morocco"}],
            sort=[{"field": "id", "direction": "desc"}],
            limit=10,
        )
    )
    r = await _ask(client, tenant, "analyst", "Show customers in Morocco")
    assert r.status_code == 200, r.text
    answer = r.json()
    assert answer["kind"] == "records" and answer["fields"] == ["name", "email", "country"]
    expected = await customer_fetchval("SELECT count(*) FROM users WHERE country = 'Morocco'")
    assert answer["records"]["total"] == expected
    items = answer["records"]["items"]
    assert [int(i["id"]) for i in items] == sorted((int(i["id"]) for i in items), reverse=True)
    assert all("***@" in i["values"]["email"] for i in items)  # still masked for analysts
    assert all("created_at" not in i["values"] for i in items)  # hidden column never returned


async def test_model_sees_only_what_the_user_may_use(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    await _ask(client, tenant, "analyst", "anything")
    prompt = llm.calls[0]["user"]
    assert "resource users (Users)" in prompt
    assert "- country: text [filterable]" in prompt and '"Morocco"' in prompt
    assert "- email" not in prompt  # masked for analysts: left out entirely
    assert "created_at" not in prompt  # hidden
    for secret in ("payments", "internal_logs", CUSTOMER_CONN["password"], "orders"):
        assert str(secret) not in prompt.split("<USER REQUEST>")[0]
    assert "operations: GET" in prompt and "PUT" not in prompt.split("<USER REQUEST>")[0]

    await _ask(client, tenant, "owner", "anything")
    owner_prompt = llm.calls[1]["user"]
    assert "- email: text" in owner_prompt  # the owner sees email unmasked
    assert "operations: GET, PUT" in owner_prompt


async def test_group_by_returns_chart_data(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    llm.replies.append(query(group_by="country"))
    answer = (await _ask(client, tenant, "viewer", "How many users per country?")).json()
    assert answer["kind"] == "aggregate"
    buckets = {b["key"]: b["count"] for b in answer["aggregate"]["buckets"]}
    assert buckets["Morocco"] == await customer_fetchval(
        "SELECT count(*) FROM users WHERE country = 'Morocco'"
    )


@pytest.mark.parametrize(
    ("role", "reply"),
    [
        # Hidden column.
        (
            "owner",
            query(filters=[{"field": "created_at", "operator": "gte", "value": "2026-01-01"}]),
        ),
        # Masked column for analysts cannot be probed through the AI either.
        ("analyst", query(filters=[{"field": "email", "operator": "contains", "value": "john"}])),
        ("analyst", query(group_by="email")),
    ],
)
async def test_out_of_bounds_intents_are_refused_and_audited(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider, role: str, reply: dict
) -> None:
    llm.replies.append(reply)
    r = await _ask(client, tenant, role, "try to read more than allowed")
    assert r.status_code == 200
    assert r.json()["kind"] == "refused"
    async with get_sessionmaker()() as db:
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "ai.ask"))
    assert log is not None and log.status is AuditStatus.DENIED


async def test_unsupported_and_other_resources(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    llm.replies.append({"intent": "unsupported", "reason": "payments is not available"})
    answer = (await _ask(client, tenant, "owner", "show payments")).json()
    assert answer == {**answer, "kind": "unsupported", "message": "payments is not available"}

    llm.replies.append(query(resource="payments"))
    answer = (await _ask(client, tenant, "owner", "show payments")).json()
    assert answer["kind"] == "unsupported" and "Users" in answer["message"]


async def test_mutations_are_proposals_never_executed(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    before = await customer_fetchval("SELECT plan FROM users WHERE id = 1")
    llm.replies.append(
        {
            "intent": "mutation",
            "resource": "users",
            "operation": "PUT",
            "filters": [{"field": "id", "operator": "eq", "value": 1}],
            "values": {"plan": "enterprise" if before != "enterprise" else "free"},
        }
    )
    answer = (await _ask(client, tenant, "owner", "Upgrade user 1")).json()
    assert answer["kind"] == "proposal"
    proposal = answer["proposal"]
    assert proposal["operation"] == "PUT" and proposal["total_matches"] == 1
    assert proposal["matches"][0]["id"] == "1"
    assert await customer_fetchval("SELECT plan FROM users WHERE id = 1") == before


@pytest.mark.parametrize(
    ("role", "table", "reply"),
    [
        (
            "developer",  # developers never delete
            "products",
            {
                "intent": "mutation",
                "resource": "products",
                "operation": "DELETE",
                "filters": [{"field": "sku", "operator": "eq", "value": "SKU-000001"}],
            },
        ),
        (
            "viewer",
            "users",
            {
                "intent": "mutation",
                "resource": "users",
                "operation": "PUT",
                "filters": [{"field": "id", "operator": "eq", "value": 1}],
                "values": {"plan": "pro"},
            },
        ),
        (
            "owner",  # email is not editable in this configuration
            "users",
            {
                "intent": "mutation",
                "resource": "users",
                "operation": "PUT",
                "filters": [{"field": "id", "operator": "eq", "value": 1}],
                "values": {"email": "x@example.com"},
            },
        ),
    ],
)
async def test_proposals_respect_role_and_field_rules(
    client: httpx.AsyncClient,
    tenant: Tenant,
    llm: FakeProvider,
    role: str,
    table: str,
    reply: dict,
) -> None:
    llm.replies.append(reply)
    answer = (await _ask(client, tenant, role, "change things", table)).json()
    assert answer["kind"] == "refused", answer


async def test_model_failures(client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider) -> None:
    llm.replies.append(LLMError("down"))
    r = await _ask(client, tenant, "owner", "anything")
    assert r.status_code == 503 and r.json()["error"]["code"] == "AI_UNAVAILABLE"

    llm.replies.extend(["not json", '{"intent": "query"}'])
    r = await _ask(client, tenant, "owner", "anything")
    assert r.status_code == 422 and r.json()["error"]["code"] == "AI_INVALID_OUTPUT"

    # One bad answer, then a good one: the retry recovers.
    llm.replies.extend(["oops", query(limit=1)])
    r = await _ask(client, tenant, "owner", "anything")
    assert r.status_code == 200 and r.json()["kind"] == "records"
    assert "previous answer was rejected" in llm.calls[-1]["user"]

    async with get_sessionmaker()() as db:
        statuses = [
            log.status
            for log in (
                await db.scalars(
                    select(AuditLog)
                    .where(AuditLog.action == "ai.ask")
                    .order_by(AuditLog.created_at)
                )
            ).all()
        ]
    assert statuses == [AuditStatus.FAILURE, AuditStatus.FAILURE, AuditStatus.SUCCESS]
    async with get_sessionmaker()() as db:
        failures = (
            await db.scalars(
                select(AuditLog)
                .where(AuditLog.action == "ai.ask", AuditLog.status == AuditStatus.FAILURE)
                .order_by(AuditLog.created_at)
            )
        ).all()
    # The audit says why: which provider failure, and which part of the answer was invalid.
    assert failures[0].details["cause"] == "unreachable"
    assert failures[1].details["reason"] == "invalid_output"
    assert "validation" in failures[1].details["cause"]


async def test_questions_are_not_stored(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    llm.replies.append(query(limit=5))
    await _ask(client, tenant, "owner", "SECRET-QUESTION-TEXT show users")
    async with get_sessionmaker()() as db:
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "ai.ask"))
    assert log is not None
    assert "SECRET-QUESTION-TEXT" not in json.dumps(log.details)
    assert log.details["intent"] == "query" and log.details["result"] == "records"


async def test_rate_limit_isolation_and_auth(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    for _ in range(20):
        assert (await _ask(client, tenant, "viewer", "hello")).status_code == 200
    assert (await _ask(client, tenant, "viewer", "hello")).status_code == 429
    # Another user has their own budget.
    assert (await _ask(client, tenant, "analyst", "hello")).status_code == 200

    stranger = await signup(client, "stranger@globex.example.com")
    r = await client.post(ask_url(tenant, "users"), json={"question": "hi"}, headers=stranger)
    assert r.status_code == 404
    r = await client.post(ask_url(tenant, "users"), json={"question": "hi"})
    assert r.status_code == 401


async def test_status_endpoint(
    client: httpx.AsyncClient, tenant: Tenant, llm: FakeProvider
) -> None:
    r = await client.get("/api/v1/ai/status", headers=tenant.headers["viewer"])
    assert r.json() == {"provider": "fake", "model": "qwen2.5:7b", "available": True}
    llm.healthy = False
    r = await client.get("/api/v1/ai/status", headers=tenant.headers["viewer"])
    assert r.json()["available"] is False
