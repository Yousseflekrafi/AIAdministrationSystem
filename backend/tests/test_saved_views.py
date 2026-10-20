"""Saved views: personal or shared, pinned to the Overview, never widening access."""

import httpx
import pytest

from tests.conftest import SentEmail, customer_fetchval
from tests.factories import Tenant, build_tenant

MOROCCO = {"filters": [{"field": "country", "operator": "eq", "value": "Morocco"}]}


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def url(t: Tenant, table: str = "users") -> str:
    return f"/api/v1/resources/{t.resources[table]}/views"


async def test_personal_and_shared_views(client: httpx.AsyncClient, tenant: Tenant) -> None:
    personal = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={
            "name": "Moroccans",
            "state": {**MOROCCO, "sort": {"field": "id", "direction": "desc"}},
        },
    )
    assert personal.status_code == 201, personal.text
    assert personal.json()["mine"] and personal.json()["shared"] is False
    shared = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={"name": "Team view", "state": {"search": "a"}, "shared": True},
    )
    assert shared.status_code == 201

    # Other members see only the shared one, and can't change it.
    seen = (await client.get(url(tenant), headers=tenant.headers["viewer"])).json()
    assert [v["name"] for v in seen] == ["Team view"] and seen[0]["mine"] is False
    view_id = shared.json()["id"]
    assert (
        await client.patch(
            f"{url(tenant)}/{view_id}", headers=tenant.headers["viewer"], json={"name": "x"}
        )
    ).status_code == 404
    # Owners and admins can.
    renamed = await client.patch(
        f"{url(tenant)}/{view_id}", headers=tenant.headers["owner"], json={"name": "Team"}
    )
    assert renamed.status_code == 200 and renamed.json()["name"] == "Team"
    assert (
        await client.delete(
            f"{url(tenant)}/{personal.json()['id']}", headers=tenant.headers["analyst"]
        )
    ).status_code == 204


async def test_views_are_validated_against_the_creators_access(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    hidden = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={
            "name": "Hidden column",
            "state": {
                "filters": [{"field": "created_at", "operator": "gt", "value": "2020-01-01"}]
            },
        },
    )
    assert hidden.status_code in (400, 403, 404, 422)
    bad_sort = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={"name": "Bad sort", "state": {"sort": {"field": "created_at", "direction": "asc"}}},
    )
    assert bad_sort.status_code in (400, 403, 404, 422)
    junk = await client.post(
        url(tenant), headers=tenant.headers["analyst"], json={"name": "x", "state": {"sql": "DROP"}}
    )
    assert junk.status_code == 422


async def test_pinned_views_count_with_each_viewers_access(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    morocco = int(await customer_fetchval("SELECT count(*) FROM users WHERE country = 'Morocco'"))
    await client.post(
        url(tenant),
        headers=tenant.headers["owner"],
        json={"name": "Moroccan users", "state": MOROCCO, "shared": True, "pinned": True},
    )
    # The owner filters on a column the viewer only sees masked: unavailable to them.
    await client.post(
        url(tenant),
        headers=tenant.headers["owner"],
        json={
            "name": "Recent",
            "state": {"filters": [{"field": "email", "operator": "contains", "value": "@"}]},
            "shared": True,
            "pinned": True,
        },
    )
    pinned = f"/api/v1/organizations/{tenant.org_id}/views/pinned"
    for_owner = {
        v["name"]: v for v in (await client.get(pinned, headers=tenant.headers["owner"])).json()
    }
    assert for_owner["Moroccan users"]["count"] == morocco
    assert for_owner["Recent"]["count"] is not None
    for_viewer = {
        v["name"]: v for v in (await client.get(pinned, headers=tenant.headers["viewer"])).json()
    }
    assert for_viewer["Moroccan users"]["count"] == morocco
    assert for_viewer["Recent"]["count"] is None and for_viewer["Recent"]["unavailable"]
    # Another company sees nothing.
    other = await build_tenant(client, "globex")
    assert (await client.get(pinned, headers=other.headers["owner"])).status_code == 404
