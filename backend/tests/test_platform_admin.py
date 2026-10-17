import json

import httpx
import pytest
from sqlalchemy import update

from app.core.database import get_sessionmaker
from app.permissions.platform import PlatformRole
from app.users.models import User
from tests.conftest import CUSTOMER_CONN, SentEmail, login, register
from tests.factories import build_tenant


async def make_staff(client: httpx.AsyncClient, email: str, role: PlatformRole) -> dict[str, str]:
    await register(client, email)
    async with get_sessionmaker()() as db:
        await db.execute(update(User).where(User.email == email).values(platform_role=role))
        await db.commit()
    return await login(client, email)


@pytest.fixture
async def staff(client: httpx.AsyncClient, outbox: list[SentEmail]) -> dict[str, dict[str, str]]:
    return {
        "super": await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN),
        "dev": await make_staff(
            client, "platform-dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER
        ),
    }


async def test_customers_cannot_reach_the_back_office(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    for path in ("/me", "/overview", "/organizations", "/users", "/audit-logs", "/system"):
        r = await client.get(f"/api/v1/admin{path}", headers=tenant.headers["owner"])
        assert r.status_code == 403, path


async def test_super_admin_sees_company_details_but_not_credentials(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]]
) -> None:
    tenant = await build_tenant(client)
    orgs = (await client.get("/api/v1/admin/organizations", headers=staff["super"])).json()
    row = orgs["items"][0]
    assert row["name"] == "Acme" and row["owner_email"] == "owner@acme.example.com"
    assert row["members"] == 5 and row["projects"] == 1 and row["connections"] == 1
    detail = await client.get(
        f"/api/v1/admin/organizations/{tenant.org_id}", headers=staff["super"]
    )
    assert detail.status_code == 200
    body = detail.json()
    assert {m["role"] for m in body["members"]} == {
        "owner",
        "admin",
        "developer",
        "analyst",
        "viewer",
    }
    conn = body["projects"][0]["connections"][0]
    assert conn["status"] == "healthy" and conn["host"] == CUSTOMER_CONN["host"]
    assert (
        "username" not in conn
        and "password" not in conn
        and "encrypted_password" not in detail.text
    )
    assert body["projects"][0]["resources"] == 3
    assert any(a["action"] == "resource.create" for a in body["recent_activity"])
    # Staff never get a path to customer rows.
    r = await client.get(
        f"/api/v1/resources/{tenant.resources['users']}/records", headers=staff["super"]
    )
    assert r.status_code == 404


async def test_super_admin_tracks_connections(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    for who in ("super", "dev"):
        r = await client.post(
            f"/api/v1/admin/connections/{tenant.connection_id}/check", headers=staff[who]
        )
        assert r.status_code == 200 and r.json()["status"] == "healthy"
        assert "username" not in r.json()


async def test_suspension_locks_out_the_company(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    owner = tenant.headers["owner"]
    assert (
        await client.post(
            f"/api/v1/admin/organizations/{tenant.org_id}/suspend", headers=staff["dev"]
        )
    ).status_code == 403
    r = await client.post(
        f"/api/v1/admin/organizations/{tenant.org_id}/suspend", headers=staff["super"]
    )
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    blocked = await client.get(f"/api/v1/projects/{tenant.project_id}", headers=owner)
    assert (
        blocked.status_code == 403 and blocked.json()["error"]["code"] == "ORGANIZATION_SUSPENDED"
    )
    listed = (await client.get("/api/v1/organizations", headers=owner)).json()
    assert listed[0]["status"] == "suspended"
    await client.post(
        f"/api/v1/admin/organizations/{tenant.org_id}/reactivate", headers=staff["super"]
    )
    assert (
        await client.get(f"/api/v1/projects/{tenant.project_id}", headers=owner)
    ).status_code == 200
    logs = (
        await client.get(
            "/api/v1/admin/audit-logs",
            params={"action": "platform.organization"},
            headers=staff["dev"],
        )
    ).json()
    assert {i["action"] for i in logs["items"]} == {
        "platform.organization_suspend",
        "platform.organization_reactivate",
    }


async def test_user_management(client: httpx.AsyncClient, staff: dict[str, dict[str, str]]) -> None:
    tenant = await build_tenant(client, with_resources=False)
    users = (
        await client.get(
            "/api/v1/admin/users", params={"search": "viewer@acme"}, headers=staff["dev"]
        )
    ).json()
    viewer = users["items"][0]
    assert viewer["organizations"] == 1 and viewer["platform_role"] is None
    assert (
        await client.post(f"/api/v1/admin/users/{viewer['id']}/deactivate", headers=staff["dev"])
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/admin/users/{viewer['id']}/deactivate", headers=staff["super"])
    ).status_code == 204
    assert (
        await client.get("/api/v1/auth/me", headers=tenant.headers["viewer"])
    ).status_code == 401
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@acme.example.com", "password": "correct-horse-battery"},
    )
    assert r.status_code == 401
    assert (
        await client.post(f"/api/v1/admin/users/{viewer['id']}/reactivate", headers=staff["super"])
    ).status_code == 204
    await login(client, "viewer@acme.example.com")
    staff_row = (
        await client.get(
            "/api/v1/admin/users", params={"search": "platform-dev"}, headers=staff["super"]
        )
    ).json()["items"][0]
    assert (
        await client.post(
            f"/api/v1/admin/users/{staff_row['id']}/deactivate", headers=staff["super"]
        )
    ).status_code == 409


async def test_overview_and_system(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]]
) -> None:
    await build_tenant(client)
    overview = (await client.get("/api/v1/admin/overview", headers=staff["dev"])).json()
    assert overview["organizations"] == 1 and overview["users"] == 7 and overview["resources"] == 3
    assert overview["services"]["database"] == "ok"
    system = (await client.get("/api/v1/admin/system", headers=staff["dev"])).json()
    assert system["llm_model"] and "login_per_minute" in system["rate_limits"]
    me = (await client.get("/api/v1/admin/me", headers=staff["dev"])).json()
    assert me["platform_role"] == "platform_developer"
    assert "platform.organizations.manage" not in me["permissions"]
    assert "secret" not in json.dumps(system).lower()


async def test_users_by_day_drilldown(
    client: httpx.AsyncClient, staff: dict[str, dict[str, str]]
) -> None:
    from datetime import UTC, datetime

    from tests.conftest import create_org, signup

    owner = await signup(client, "newcomer@acme.example.com")
    await create_org(client, owner, "Newcomer Inc")
    today = datetime.now(UTC).date().isoformat()

    signups = await client.get(
        "/api/v1/admin/users/by-day",
        params={"kind": "signup", "day": today},
        headers=staff["dev"],
    )
    assert signups.status_code == 200, signups.text
    newcomer = next(u for u in signups.json() if u["email"] == "newcomer@acme.example.com")
    assert newcomer["organizations"] == [
        {"id": newcomer["organizations"][0]["id"], "name": "Newcomer Inc", "role": "owner"}
    ]

    signins = await client.get(
        "/api/v1/admin/users/by-day",
        params={"kind": "signin", "day": today},
        headers=staff["super"],
    )
    entry = next(u for u in signins.json() if u["email"] == "newcomer@acme.example.com")
    assert entry["sign_ins"] >= 1

    empty = await client.get(
        "/api/v1/admin/users/by-day",
        params={"kind": "signup", "day": "2001-01-01"},
        headers=staff["super"],
    )
    assert empty.json() == []
    assert (
        await client.get(
            "/api/v1/admin/users/by-day", params={"kind": "signup", "day": today}, headers=owner
        )
    ).status_code == 403
