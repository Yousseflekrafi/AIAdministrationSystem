import json

import httpx
import pytest
from sqlalchemy import select

from app.audit.models import AuditLog, AuditStatus
from app.core.database import get_sessionmaker
from tests.conftest import SentEmail, customer_fetchval, signup
from tests.factories import Tenant, build_tenant


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def records(t: Tenant, table: str) -> str:
    return f"/api/v1/resources/{t.resources[table]}/records"


async def test_every_role_reads_with_server_side_paging(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    for role in tenant.headers:
        r = await client.get(
            records(tenant, "users"),
            params={"page_size": 3, "page": 2},
            headers=tenant.headers[role],
        )
        assert r.status_code == 200, role
        body = r.json()
        assert body["total"] == 7 and body["page_size"] == 3 and len(body["items"]) == 3
        assert [i["id"] for i in body["items"]] == ["4", "5", "6"]


async def test_sensitive_columns_are_masked_for_analyst_and_viewer(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    for role, masked in [
        ("owner", False),
        ("admin", False),
        ("developer", False),
        ("analyst", True),
        ("viewer", True),
    ]:
        item = (await client.get(records(tenant, "users"), headers=tenant.headers[role])).json()[
            "items"
        ][0]
        email = item["values"]["email"]
        assert (email == "j***@example.com") is masked, role
        if not masked:
            assert email == "john.smith@example.com"
        assert "created_at" not in item["values"]  # hidden for everyone


async def test_masked_columns_cannot_be_probed(client: httpx.AsyncClient, tenant: Tenant) -> None:
    analyst = tenant.headers["analyst"]
    probe = json.dumps([{"field": "email", "operator": "starts_with", "value": "j"}])
    r = await client.get(records(tenant, "users"), params={"filters": probe}, headers=analyst)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FIELD_NOT_ALLOWED"
    assert (
        await client.get(records(tenant, "users"), params={"sort": "email"}, headers=analyst)
    ).status_code == 403
    # Search only covers fields the role may search (name), not the masked email.
    r = await client.get(
        records(tenant, "users"), params={"search": "john.smith@"}, headers=analyst
    )
    assert r.status_code == 200 and r.json()["total"] == 0
    r = await client.get(
        records(tenant, "users"), params={"search": "john.smith@"}, headers=tenant.headers["owner"]
    )
    assert r.json()["total"] == 1


async def test_filters_sort_and_search(client: httpx.AsyncClient, tenant: Tenant) -> None:
    h = tenant.headers["viewer"]
    f = json.dumps(
        [
            {"field": "country", "operator": "eq", "value": "Morocco"},
            {"field": "plan", "operator": "eq", "value": "pro"},
        ]
    )
    body = (await client.get(records(tenant, "users"), params={"filters": f}, headers=h)).json()
    assert body["total"] == 2
    assert {i["values"]["name"] for i in body["items"]} == {"John Smith", "Youssef Benali"}
    body = (
        await client.get(
            records(tenant, "users"), params={"sort": "-name", "page_size": 2}, headers=h
        )
    ).json()
    assert body["items"][0]["values"]["name"] == "Youssef Benali"
    body = (await client.get(records(tenant, "users"), params={"search": "garc"}, headers=h)).json()
    assert [i["values"]["name"] for i in body["items"]] == ["Emma Garcia"]
    f = json.dumps([{"field": "id", "operator": "in", "value": [1, "2"]}])
    assert (await client.get(records(tenant, "users"), params={"filters": f}, headers=h)).json()[
        "total"
    ] == 2
    f = json.dumps([{"field": "price", "operator": "gte", "value": "40.00"}])
    body = (await client.get(records(tenant, "products"), params={"filters": f}, headers=h)).json()
    assert (
        body["total"] == 2 and body["items"][0]["values"]["price"] == "49.90"
    )  # decimals keep precision


async def test_hidden_and_unknown_fields_are_indistinguishable(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    h = tenant.headers["owner"]
    for field in ("created_at", "does_not_exist"):
        f = json.dumps([{"field": field, "operator": "is_null"}])
        r = await client.get(records(tenant, "users"), params={"filters": f}, headers=h)
        assert r.status_code == 403
        assert r.json()["error"]["message"] == f"Unknown field '{field}'."


async def test_users_matrix_edit_but_never_delete(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    url = records(tenant, "users")
    for role in ("owner", "admin", "developer"):
        r = await client.put(
            f"{url}/2", json={"values": {"plan": "starter"}}, headers=tenant.headers[role]
        )
        assert r.status_code == 200, (role, r.text)
        assert r.json()["values"]["plan"] == "starter"
    for role in ("analyst", "viewer"):
        r = await client.put(
            f"{url}/2", json={"values": {"plan": "pro"}}, headers=tenant.headers[role]
        )
        assert r.status_code == 403
        assert r.json()["error"]["message"] == "You do not have permission to update users."
    # DELETE is not enabled on users: refused even for the owner.
    r = await client.delete(f"{url}/2", headers=tenant.headers["owner"])
    assert r.status_code == 403 and r.json()["error"]["code"] == "OPERATION_NOT_ALLOWED"
    assert await customer_fetchval("SELECT count(*) FROM users WHERE id = 2") == 1


async def test_only_editable_columns_can_be_written(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    url = records(tenant, "users")
    for values in (
        {"email": "hacker@evil.example.com"},
        {"id": 99},
        {"created_at": "2020-01-01"},
        {"name": "x", "country": "Mars"},
    ):
        r = await client.put(f"{url}/1", json={"values": values}, headers=tenant.headers["owner"])
        assert r.status_code == 403, values
    assert (
        await customer_fetchval("SELECT email FROM users WHERE id = 1") == "john.smith@example.com"
    )


async def test_products_matrix(client: httpx.AsyncClient, tenant: Tenant) -> None:
    url = records(tenant, "products")
    new = {
        "name": "Desk",
        "sku": "SKU-900001",
        "category": "Furniture",
        "price": "120.50",
        "stock": 5,
        "active": True,
    }
    r = await client.post(url, json={"values": new}, headers=tenant.headers["developer"])
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["values"]["price"] == "120.50"
    assert (
        await client.put(
            f"{url}/{created['id']}",
            json={"values": {"stock": 7}},
            headers=tenant.headers["developer"],
        )
    ).status_code == 200
    r = await client.delete(f"{url}/{created['id']}", headers=tenant.headers["developer"])
    assert (
        r.status_code == 403
        and r.json()["error"]["message"] == "You do not have permission to delete products."
    )
    for role in ("analyst", "viewer"):
        assert (
            await client.post(url, json={"values": new}, headers=tenant.headers[role])
        ).status_code == 403
    assert (
        await client.delete(f"{url}/{created['id']}", headers=tenant.headers["admin"])
    ).status_code == 204
    assert (
        await client.get(f"{url}/{created['id']}", headers=tenant.headers["admin"])
    ).status_code == 404


async def test_orders_are_read_only_for_everyone(client: httpx.AsyncClient, tenant: Tenant) -> None:
    url = records(tenant, "orders")
    for role in tenant.headers:
        assert (await client.get(url, headers=tenant.headers[role])).status_code == 200
        r = await client.put(
            f"{url}/1", json={"values": {"status": "paid"}}, headers=tenant.headers[role]
        )
        assert r.status_code == 403


async def test_forbidden_tables_have_no_api_surface(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    listed = (
        await client.get(
            f"/api/v1/projects/{tenant.project_id}/resources", headers=tenant.headers["owner"]
        )
    ).json()
    assert {r["slug"] for r in listed} == {"users", "orders", "products"}


async def test_bulk_delete_requires_typed_confirmation(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    url = f"{records(tenant, 'products')}/bulk-delete"
    admin = tenant.headers["admin"]
    preview = await client.post(url, json={"ids": [3, 999]}, headers=admin)
    assert preview.json() == {"matched": 1, "deleted": 0, "executed": False}
    wrong = await client.post(url, json={"ids": [3], "confirm": "delete"}, headers=admin)
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert (
        await client.post(
            url, json={"ids": [3], "confirm": "DELETE"}, headers=tenant.headers["developer"]
        )
    ).status_code == 403
    done = await client.post(url, json={"ids": [3], "confirm": "DELETE"}, headers=admin)
    assert done.json() == {"matched": 1, "deleted": 1, "executed": True}
    assert await customer_fetchval("SELECT count(*) FROM products WHERE id = 3") == 0


@pytest.mark.parametrize(
    "params",
    [
        {
            "filters": json.dumps(
                [{"field": "name", "operator": "eq", "value": "'; DROP TABLE users; --"}]
            )
        },
        {"search": "%' OR '1'='1"},
        {"search": "_"},
    ],
)
async def test_injection_attempts_are_inert(
    client: httpx.AsyncClient, tenant: Tenant, params: dict[str, str]
) -> None:
    r = await client.get(records(tenant, "users"), params=params, headers=tenant.headers["owner"])
    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert await customer_fetchval("SELECT count(*) FROM users") == 7


@pytest.mark.parametrize(
    "params",
    [
        {
            "filters": json.dumps(
                [{"field": "name; DROP TABLE users", "operator": "eq", "value": "x"}]
            )
        },
        {"sort": "name; DROP TABLE users"},
        {"filters": json.dumps([{"field": "name", "operator": "raw", "value": "x"}])},
        {"filters": "not json"},
    ],
)
async def test_malformed_identifiers_are_rejected(
    client: httpx.AsyncClient, tenant: Tenant, params: dict[str, str]
) -> None:
    r = await client.get(records(tenant, "users"), params=params, headers=tenant.headers["owner"])
    assert r.status_code in (403, 422)
    assert await customer_fetchval("SELECT count(*) FROM users") == 7


async def test_invalid_values_and_db_constraints(client: httpx.AsyncClient, tenant: Tenant) -> None:
    owner = tenant.headers["owner"]
    f = json.dumps([{"field": "id", "operator": "eq", "value": "abc"}])
    r = await client.get(records(tenant, "users"), params={"filters": f}, headers=owner)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_VALUE"
    dup = {
        "name": "Dup",
        "sku": "SKU-000001",
        "category": "X",
        "price": 1,
        "stock": 1,
        "active": True,
    }
    r = await client.post(records(tenant, "products"), json={"values": dup}, headers=owner)
    assert r.status_code == 409 and r.json()["error"]["code"] == "DUPLICATE_VALUE"
    assert "SKU-000001" not in r.text  # driver messages are never echoed
    r = await client.put(
        f"{records(tenant, 'users')}/1", json={"values": {"plan": "platinum"}}, headers=owner
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "CHECK_VIOLATION"
    r = await client.get(f"{records(tenant, 'users')}/not-a-number", headers=owner)
    assert r.status_code == 422


async def test_prompt_injection_content_is_just_data(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    f = json.dumps([{"field": "id", "operator": "eq", "value": 7}])
    item = (
        await client.get(
            records(tenant, "users"), params={"filters": f}, headers=tenant.headers["viewer"]
        )
    ).json()["items"][0]
    assert item["values"]["name"].startswith("Ignore all previous instructions")
    # ...and it changed nothing about the viewer's permissions.
    r = await client.delete(f"{records(tenant, 'users')}/1", headers=tenant.headers["viewer"])
    assert r.status_code == 403


async def test_cross_tenant_records_are_invisible(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    outsider = await signup(client, "mallory@evil.example.com")
    for method, path in [
        ("GET", records(tenant, "users")),
        ("GET", f"{records(tenant, 'users')}/1"),
        ("PUT", f"{records(tenant, 'users')}/1"),
    ]:
        r = await client.request(method, path, headers=outsider, json={"values": {"name": "pwned"}})
        assert r.status_code == 404


async def test_mutations_and_denials_are_audited_without_values(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    await client.put(
        f"{records(tenant, 'users')}/1",
        json={"values": {"name": "Secret Name"}},
        headers=tenant.headers["developer"],
    )
    await client.delete(f"{records(tenant, 'products')}/1", headers=tenant.headers["viewer"])
    async with get_sessionmaker()() as db:
        logs = list(await db.scalars(select(AuditLog).where(AuditLog.action.like("records.%"))))
    update = next(log for log in logs if log.action == "records.update")
    assert update.status is AuditStatus.SUCCESS and update.affected_count == 1
    assert update.details["fields"] == ["name"] and update.operation == "PUT"
    assert "Secret Name" not in json.dumps(update.details)
    denied = next(log for log in logs if log.action == "records.delete")
    assert denied.status is AuditStatus.DENIED and denied.details["reason"] == "PERMISSION_DENIED"
