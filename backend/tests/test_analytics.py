import json

import httpx
import pytest

from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail, signup
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def agg(t: Tenant, table: str) -> str:
    return f"/api/v1/resources/{t.resources[table]}/records/aggregate"


async def test_org_analytics_series_and_role_gating(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    owner = tenant.headers["owner"]
    await client.put(
        f"/api/v1/resources/{tenant.resources['users']}/records/1",
        json={"values": {"plan": "pro"}},
        headers=owner,
    )
    await client.delete(
        f"/api/v1/resources/{tenant.resources['products']}/records/1",
        headers=tenant.headers["viewer"],
    )

    body = (
        await client.get(f"/api/v1/organizations/{tenant.org_id}/analytics", headers=owner)
    ).json()
    assert body["days"] == 30 and len(body["activity"]) == 30 and len(body["operations"]) == 30
    today = body["activity"][-1]
    assert today["succeeded"] >= 1 and today["problems"] == 1  # the viewer's denied delete
    assert body["operations"][-1]["update"] == 1
    assert {r["name"]: r["count"] for r in body["members_by_role"]} == {
        "owner": 1,
        "admin": 1,
        "developer": 1,
        "analyst": 1,
        "viewer": 1,
    }
    assert body["resources_by_project"] == [{"name": "Back office", "count": 3}]
    assert any(a["name"] == "resource.create" for a in body["top_actions"])

    viewer = (
        await client.get(
            f"/api/v1/organizations/{tenant.org_id}/analytics", headers=tenant.headers["viewer"]
        )
    ).json()
    assert (
        viewer["activity"] is None
        and viewer["operations"] is None
        and viewer["top_actions"] is None
    )
    assert viewer["members_by_role"]

    outsider = await signup(client, "x@evil.example.com")
    assert (
        await client.get(f"/api/v1/organizations/{tenant.org_id}/analytics", headers=outsider)
    ).status_code == 404


async def test_monitoring_timeline(client: httpx.AsyncClient, tenant: Tenant) -> None:
    await client.delete(
        f"/api/v1/resources/{tenant.resources['products']}/records/1",
        headers=tenant.headers["viewer"],
    )
    await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@acme.example.com", "password": "nope-nope-nope"},
    )
    body = (
        await client.get(
            f"/api/v1/organizations/{tenant.org_id}/monitoring", headers=tenant.headers["developer"]
        )
    ).json()
    assert len(body["timeline"]) == 14
    assert body["timeline"][-1] == {
        **body["timeline"][-1],
        "denials": 1,
        "failed_logins": 1,
        "failures": 0,
    }
    assert {p["name"] for p in body["top_problems"]} == {"records.delete", "auth.login"}


async def test_platform_analytics(client: httpx.AsyncClient, tenant: Tenant) -> None:
    staff = await make_staff(
        client, "platform-dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER
    )
    body = (await client.get("/api/v1/admin/analytics", headers=staff)).json()
    assert body["signups"][-1]["count"] == 6  # five members + staff
    assert body["sign_ins"][-1]["count"] >= 6
    assert body["top_organizations"][0]["name"] == "Acme"
    assert {c["name"]: c["count"] for c in body["connections_by_status"]}["healthy"] == 1
    detail = (
        await client.get(f"/api/v1/admin/organizations/{tenant.org_id}", headers=staff)
    ).json()
    assert len(detail["activity"]) == 30 and detail["activity"][-1]["succeeded"] > 0
    assert (
        await client.get("/api/v1/admin/analytics", headers=tenant.headers["owner"])
    ).status_code == 403


async def test_aggregate_by_category_respects_filters(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    h = tenant.headers["viewer"]
    body = (
        await client.get(agg(tenant, "users"), params={"group_by": "country"}, headers=h)
    ).json()
    assert body["kind"] == "category" and body["total"] == 7
    assert body["buckets"][0] == {"key": "Morocco", "count": 3, "value": None}
    f = json.dumps([{"field": "plan", "operator": "eq", "value": "pro"}])
    body = (
        await client.get(
            agg(tenant, "users"), params={"group_by": "country", "filters": f}, headers=h
        )
    ).json()
    assert body["total"] == 3
    assert {b["key"]: b["count"] for b in body["buckets"]} == {"Morocco": 2, "France": 1}


async def test_aggregate_over_time(client: httpx.AsyncClient, tenant: Tenant) -> None:
    r = await client.get(
        agg(tenant, "users"), params={"group_by": "created_at"}, headers=tenant.headers["owner"]
    )
    assert r.status_code == 403  # hidden columns cannot be charted
    patched = await client.patch(
        f"/api/v1/resources/{tenant.resources['users']}",
        json={
            "fields": [{"column_name": "name"}, {"column_name": "created_at", "filterable": True}],
            "settings": {"default_sort": None, "page_size": 25},
        },
        headers=tenant.headers["owner"],
    )
    assert patched.status_code == 200, patched.text
    body = (
        await client.get(
            agg(tenant, "users"),
            params={"group_by": "created_at", "bucket": "day"},
            headers=tenant.headers["viewer"],
        )
    ).json()
    assert body["kind"] == "time" and body["bucket"] == "day"
    assert len(body["buckets"]) == 7 and body["buckets"][0]["key"].startswith("2026-09-01")
    assert sum(b["count"] for b in body["buckets"]) == 7


async def test_aggregate_refuses_masked_and_unknown_fields(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    analyst = tenant.headers["analyst"]
    r = await client.get(agg(tenant, "users"), params={"group_by": "email"}, headers=analyst)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FIELD_NOT_ALLOWED"
    # The owner may chart email (not masked for them) - it is a filterable field.
    assert (
        await client.get(
            agg(tenant, "users"), params={"group_by": "email"}, headers=tenant.headers["owner"]
        )
    ).status_code == 200
    r = await client.get(
        agg(tenant, "users"), params={"group_by": "secret_column"}, headers=analyst
    )
    assert r.status_code == 403
    r = await client.get(
        agg(tenant, "users"), params={"group_by": "name; DROP TABLE users"}, headers=analyst
    )
    assert r.status_code == 403
    r = await client.get(
        agg(tenant, "users"),
        params={"group_by": "country", "bucket": "year; drop"},
        headers=analyst,
    )
    assert r.status_code == 422
    outsider = await signup(client, "y@evil.example.com")
    assert (
        await client.get(agg(tenant, "users"), params={"group_by": "country"}, headers=outsider)
    ).status_code == 404


async def test_aggregate_metrics_on_numeric_fields(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    from tests.conftest import customer_fetchval

    r = await client.get(
        agg(tenant, "products"),
        params={"group_by": "category", "metric": "sum", "value_field": "stock"},
        headers=tenant.headers["viewer"],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["metric"] == "sum" and body["value_field"] == "stock"
    by_key = {b["key"]: b["value"] for b in body["buckets"]}
    expected = await customer_fetchval(
        "SELECT sum(stock) FROM products WHERE category = 'Electronics'"
    )
    assert by_key["Electronics"] == float(expected)  # type: ignore[arg-type]

    avg = await client.get(
        agg(tenant, "orders"),
        params={"group_by": "status", "metric": "avg", "value_field": "total_amount"},
        headers=tenant.headers["analyst"],
    )
    assert avg.status_code == 200
    assert all(b["value"] is not None for b in avg.json()["buckets"])


@pytest.mark.parametrize(
    ("params", "status", "code"),
    [
        ({"metric": "sum"}, 422, "INVALID_VALUE"),  # no value field
        ({"metric": "sum", "value_field": "category"}, 422, "INVALID_VALUE"),  # not numeric
        ({"metric": "sum", "value_field": "secret"}, 403, "FIELD_NOT_ALLOWED"),
        ({"metric": "median", "value_field": "stock"}, 422, None),
    ],
)
async def test_aggregate_metric_validation(
    client: httpx.AsyncClient, tenant: Tenant, params: dict[str, str], status: int, code: str | None
) -> None:
    r = await client.get(
        agg(tenant, "products"),
        params={"group_by": "category", **params},
        headers=tenant.headers["owner"],
    )
    assert r.status_code == status, r.text
    if code:
        assert r.json()["error"]["code"] == code


async def test_masked_numeric_fields_cannot_be_measured(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    owner = tenant.headers["owner"]
    r = await client.patch(
        f"/api/v1/resources/{tenant.resources['products']}",
        json={
            "allowed_operations": ["GET"],
            "fields": [
                {"column_name": "id", "sortable": True},
                {"column_name": "category", "filterable": True},
                {"column_name": "price", "sensitive": True, "filterable": True},
            ],
        },
        headers=owner,
    )
    assert r.status_code == 200, r.text
    params = {"group_by": "category", "metric": "avg", "value_field": "price"}
    analyst = await client.get(
        agg(tenant, "products"), params=params, headers=tenant.headers["analyst"]
    )
    assert analyst.status_code == 403
    assert (
        await client.get(agg(tenant, "products"), params=params, headers=owner)
    ).status_code == 200
