import httpx

from tests.conftest import SentEmail, signup
from tests.factories import build_tenant


async def test_developer_monitors_own_company(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    dev = tenant.headers["developer"]
    # Generate security events: a denied delete and a failed sign-in of a member.
    await client.delete(
        f"/api/v1/resources/{tenant.resources['products']}/records/1",
        headers=tenant.headers["viewer"],
    )
    await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@acme.example.com", "password": "wrong-password!"},
    )
    # Break the connection so it shows as unhealthy.
    await client.patch(
        f"/api/v1/connections/{tenant.connection_id}",
        json={"password": "bad-password-1"},
        headers=dev,
    )

    r = await client.get(f"/api/v1/organizations/{tenant.org_id}/monitoring", headers=dev)
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["connections_total"] == 1
    assert body["summary"]["connections_unhealthy"] == 1
    assert body["summary"]["denials_24h"] >= 1
    assert body["summary"]["failed_logins_24h"] == 1
    assert body["connections"][0]["status"] == "auth_failed"
    actions = {e["action"] for e in body["recent_events"]}
    assert {"records.delete", "auth.login"} <= actions


async def test_monitoring_is_scoped_and_role_gated(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    acme = await build_tenant(client, "acme", with_resources=False)
    globex = await build_tenant(client, "globex", with_resources=False)
    await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@globex.example.com", "password": "wrong-password!"},
    )
    body = (
        await client.get(
            f"/api/v1/organizations/{acme.org_id}/monitoring", headers=acme.headers["developer"]
        )
    ).json()
    assert body["summary"]["failed_logins_24h"] == 0  # Globex's events never leak into Acme
    for role in ("analyst", "viewer"):
        r = await client.get(
            f"/api/v1/organizations/{acme.org_id}/monitoring", headers=acme.headers[role]
        )
        assert r.status_code == 403
    r = await client.get(
        f"/api/v1/organizations/{acme.org_id}/monitoring", headers=globex.headers["developer"]
    )
    assert r.status_code == 404


async def test_check_all_connections(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await client.post(
        f"/api/v1/organizations/{tenant.org_id}/monitoring/check",
        headers=tenant.headers["developer"],
    )
    assert r.status_code == 200 and r.json()[0]["status"] == "healthy"
    r = await client.post(
        f"/api/v1/organizations/{tenant.org_id}/monitoring/check", headers=tenant.headers["analyst"]
    )
    assert r.status_code == 403
    outsider = await signup(client, "x@evil.example.com")
    r = await client.post(
        f"/api/v1/organizations/{tenant.org_id}/monitoring/check", headers=outsider
    )
    assert r.status_code == 404
