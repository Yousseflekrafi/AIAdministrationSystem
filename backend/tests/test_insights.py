"""Data overview cards and the activity feed: role scoping, live numbers, isolation."""

import httpx
import pytest

from tests.conftest import CUSTOMER_CONN, SentEmail, create_org, customer_fetchval, signup
from tests.factories import PRODUCTS_FIELDS, Tenant, build_tenant


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def overview_url(t: Tenant) -> str:
    return f"/api/v1/organizations/{t.org_id}/data/overview"


async def _overview(client: httpx.AsyncClient, t: Tenant, role: str) -> dict[str, dict]:
    r = await client.get(overview_url(t), headers=t.headers[role])
    assert r.status_code == 200, r.text
    return {card["slug"]: card for card in r.json()}


async def test_cards_show_access_level_per_role(client: httpx.AsyncClient, tenant: Tenant) -> None:
    owner = await _overview(client, tenant, "owner")
    assert {s: c["access_level"] for s, c in owner.items()} == {
        "users": "read_write",  # configured GET + PUT only
        "orders": "read_only",
        "products": "full",
    }
    developer = await _overview(client, tenant, "developer")
    assert developer["products"]["access_level"] == "read_write"  # developers never delete
    viewer = await _overview(client, tenant, "viewer")
    assert {c["access_level"] for c in viewer.values()} == {"read_only"}
    assert all(c["can_export"] is False for c in viewer.values())
    analyst = await _overview(client, tenant, "analyst")
    assert all(c["can_export"] is True for c in analyst.values())


async def test_record_counts_and_status_hints_are_live(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    cards = await _overview(client, tenant, "viewer")
    for table in ("users", "orders", "products"):
        assert cards[table]["record_count"] == await customer_fetchval(
            f"SELECT count(*) FROM {table}"  # noqa: S608 - fixed table names
        )
        assert cards[table]["error"] is None
    pending = await customer_fetchval("SELECT count(*) FROM orders WHERE status = 'pending'")
    assert {"value": "pending", "count": pending} in cards["orders"]["status"]["items"]
    # Only "attention" values are surfaced, never the healthy majority.
    assert all(i["value"] != "paid" for i in cards["orders"]["status"]["items"])
    # users.created_at is hidden in this configuration, so no trend can be computed.
    assert cards["users"]["trend"] is None


async def test_trend_uses_a_visible_time_column(client: httpx.AsyncClient, tenant: Tenant) -> None:
    project = (
        await client.post(
            "/api/v1/projects",
            json={"organization_id": tenant.org_id, "name": "Catalog"},
            headers=tenant.headers["owner"],
        )
    ).json()
    conn = await client.post(
        f"/api/v1/projects/{project['id']}/connections",
        json={"name": "Customer DB", **CUSTOMER_CONN},
        headers=tenant.headers["owner"],
    )
    r = await client.post(
        f"/api/v1/projects/{project['id']}/resources",
        json={
            "connection_id": conn.json()["id"],
            "table_name": "products",
            "allowed_operations": ["GET"],
            "fields": [*PRODUCTS_FIELDS, {"column_name": "created_at", "filterable": True}],
        },
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 201, r.text
    cards = {
        c["id"]: c
        for c in (await client.get(overview_url(tenant), headers=tenant.headers["viewer"])).json()
    }
    trend = cards[r.json()["id"]]["trend"]
    assert trend["field"] == "created_at"
    assert len(trend["points"]) == 14
    recent = await customer_fetchval(
        "SELECT count(*) FROM products"
        " WHERE created_at >= date_trunc('day', now()) - interval '6 days'"
    )
    assert trend["this_week"] == recent
    assert sum(p["count"] for p in trend["points"]) >= trend["this_week"]


async def test_last_activity_and_feed_follow_role_scope(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    users = f"/api/v1/resources/{tenant.resources['users']}/records"
    r = await client.put(
        f"{users}/2", json={"values": {"plan": "starter"}}, headers=tenant.headers["owner"]
    )
    assert r.status_code == 200, r.text

    cards = await _overview(client, tenant, "viewer")
    last = cards["users"]["last_activity"]
    assert last["action"] == "records.update" and last["actor_name"] == "owner"
    assert last["actor_kind"] == "user"
    assert cards["orders"]["last_activity"] is None

    feed_url = f"/api/v1/organizations/{tenant.org_id}/activity"
    viewer_feed = (
        await client.get(feed_url, params={"scope": "all"}, headers=tenant.headers["viewer"])
    ).json()
    # Viewers cannot read the audit log: "all" quietly falls back to data changes.
    assert [i["action"] for i in viewer_feed] == ["records.update"]
    assert viewer_feed[0]["resource_label"] == "Users" and viewer_feed[0]["record_id"] == "2"

    owner_feed = (
        await client.get(feed_url, params={"scope": "all"}, headers=tenant.headers["owner"])
    ).json()
    actions = {i["action"] for i in owner_feed}
    assert "records.update" in actions and "resource.create" in actions

    filtered = (
        await client.get(
            feed_url,
            params={"resource_id": tenant.resources["orders"]},
            headers=tenant.headers["viewer"],
        )
    ).json()
    assert filtered == []


async def test_other_tenants_get_not_found(client: httpx.AsyncClient, tenant: Tenant) -> None:
    stranger = await signup(client, "stranger@globex.example.com")
    await create_org(client, stranger, "Globex")
    assert (await client.get(overview_url(tenant), headers=stranger)).status_code == 404
    feed = f"/api/v1/organizations/{tenant.org_id}/activity"
    assert (await client.get(feed, headers=stranger)).status_code == 404


async def test_broken_connection_marks_cards_without_failing_the_page(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    r = await client.patch(
        f"/api/v1/connections/{tenant.connection_id}",
        json={"password": "definitely-wrong"},
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 200, r.text
    cards = await _overview(client, tenant, "owner")
    assert all(c["error"] and c["record_count"] is None for c in cards.values())
    assert all("definitely-wrong" not in str(c) for c in cards.values())
