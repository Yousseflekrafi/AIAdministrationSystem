"""Plans and limits: enforced on every addition, visible to members, changed by staff."""

import json

import httpx
import pytest
from sqlalchemy import update

from app.ai.base import LLMResponse
from app.ai.models import AIUsageDaily
from app.core.config import get_settings
from app.core.database import get_sessionmaker, utcnow
from app.organizations.models import Organization
from app.permissions.platform import PlatformRole
from tests.conftest import CUSTOMER_CONN, SentEmail, create_org, login, signup
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff


async def set_plan(org_id: str, plan: str) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(update(Organization).where(Organization.id == org_id).values(plan=plan))
        await db.commit()


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


async def test_new_companies_get_the_default_plan(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "default_plan", "starter")
    owner = await signup(client, "owner@example.com")
    org = await create_org(client, owner)
    assert org["plan"] == "starter"
    plan = (await client.get(f"/api/v1/organizations/{org['id']}/plan", headers=owner)).json()
    assert plan["plan"] == "starter" and plan["enforced"] is True
    assert plan["limits"]["members"] == 3 and plan["usage"]["members"] == 1


async def test_starter_limits_are_enforced(
    client: httpx.AsyncClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The tenant already has 5 members, 1 project, 1 connection and 3 tables.
    await set_plan(tenant.org_id, "starter")
    owner = tenant.headers["owner"]

    await signup(client, "extra@example.com")
    owner = await login(client, "owner@acme.example.com")
    member = await client.post(
        f"/api/v1/organizations/{tenant.org_id}/members",
        headers=owner,
        json={"email": "extra@example.com", "role": "viewer"},
    )
    assert member.status_code == 403
    body = member.json()["error"]
    assert body["code"] == "PLAN_LIMIT_REACHED" and "Starter plan allows 3" in body["message"]

    project = await client.post(
        "/api/v1/projects", headers=owner, json={"organization_id": tenant.org_id, "name": "Two"}
    )
    assert project.json()["error"]["code"] == "PLAN_LIMIT_REACHED"

    connection = await client.post(
        f"/api/v1/projects/{tenant.project_id}/connections",
        headers=owner,
        json={**CUSTOMER_CONN, "name": "Second"},
    )
    assert connection.json()["error"]["code"] == "PLAN_LIMIT_REACHED"

    # Existing members and tables keep working: limits only stop additions.
    rows = await client.get(f"/api/v1/resources/{tenant.resources['users']}/records", headers=owner)
    assert rows.status_code == 200

    plan = (await client.get(f"/api/v1/organizations/{tenant.org_id}/plan", headers=owner)).json()
    assert plan["usage"]["members"] == 5 and plan["usage"]["connections"] == 1


async def test_ai_questions_per_month(
    client: httpx.AsyncClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Provider:
        name = "fake"

        async def generate_json(self, **_: object) -> LLMResponse:
            reply = {"intent": "query", "resource": "users", "operation": "GET", "limit": 1}
            return LLMResponse(content=json.dumps(reply), model="fake", latency_ms=1)

        async def health(self) -> bool:
            return True

    monkeypatch.setattr("app.ai.router.provider_for", lambda _model: Provider())
    await set_plan(tenant.org_id, "starter")
    async with get_sessionmaker()() as db:
        db.add(AIUsageDaily(organization_id=tenant.org_id, day=utcnow().date(), questions=100))
        await db.commit()
    url = f"/api/v1/resources/{tenant.resources['users']}/ai/ask"
    refused = await client.post(url, json={"question": "Users"}, headers=tenant.headers["analyst"])
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "PLAN_LIMIT_REACHED"
    await set_plan(tenant.org_id, "team")
    allowed = await client.post(url, json={"question": "Users"}, headers=tenant.headers["analyst"])
    assert allowed.status_code == 200


async def test_embed_keys_limit(client: httpx.AsyncClient, tenant: Tenant) -> None:
    await set_plan(tenant.org_id, "starter")
    body = {
        "name": "Portal",
        "role": "viewer",
        "resource_ids": [tenant.resources["orders"]],
        "allowed_origins": ["https://portal.example.com"],
    }
    url = f"/api/v1/organizations/{tenant.org_id}/embed-keys"
    first = await client.post(url, json=body, headers=tenant.headers["owner"])
    assert first.status_code == 201, first.text
    second = await client.post(url, json=body, headers=tenant.headers["owner"])
    assert second.json()["error"]["code"] == "PLAN_LIMIT_REACHED"


async def test_limits_can_be_turned_off(
    client: httpx.AsyncClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_plan(tenant.org_id, "starter")
    monkeypatch.setattr(get_settings(), "plans_enforced", False)
    project = await client.post(
        "/api/v1/projects",
        headers=tenant.headers["owner"],
        json={"organization_id": tenant.org_id, "name": "Two"},
    )
    assert project.status_code == 201


async def test_staff_change_plans(client: httpx.AsyncClient, tenant: Tenant) -> None:
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    dev = await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER)
    url = f"/api/v1/admin/organizations/{tenant.org_id}/plan"
    assert (await client.put(url, json={"plan": "team"}, headers=dev)).status_code == 403
    assert (
        await client.put(url, json={"plan": "team"}, headers=tenant.headers["owner"])
    ).status_code == 403
    changed = await client.put(url, json={"plan": "team"}, headers=staff)
    assert changed.status_code == 200 and changed.json()["plan"] == "team"
    assert (await client.put(url, json={"plan": "gold"}, headers=staff)).status_code == 422
    orgs = (await client.get("/api/v1/admin/organizations", headers=staff)).json()["items"]
    assert next(o for o in orgs if o["id"] == tenant.org_id)["plan"] == "team"
    catalog = (await client.get("/api/v1/plans")).json()
    assert [p["plan"] for p in catalog] == ["starter", "team", "enterprise"]
    assert catalog[2]["limits"]["members"] is None
