import httpx
import pytest

from tests.conftest import SentEmail, signup
from tests.factories import USERS_FIELDS, build_tenant


def resource_body(
    tenant_conn: str, table: str, ops: list[str], fields: list[dict[str, object]]
) -> dict[str, object]:
    return {
        "connection_id": tenant_conn,
        "table_name": table,
        "allowed_operations": ops,
        "fields": fields,
    }


async def test_resource_config_takes_types_from_the_database(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    r = await client.get(
        f"/api/v1/resources/{tenant.resources['users']}/config", headers=tenant.headers["developer"]
    )
    assert r.status_code == 200
    cfg = r.json()
    assert cfg["primary_key"] == ["id"]
    assert cfg["allowed_operations"] == ["GET", "PUT"]
    fields = {f["column_name"]: f for f in cfg["fields"]}
    assert fields["email"]["data_type"] == "text" and fields["email"]["sensitive"] is True
    assert fields["created_at"]["category"] == "datetime"
    assert fields["created_at"]["visibility"] == "hidden"


@pytest.mark.parametrize(
    ("table", "ops", "fields", "message"),
    [
        ("users", ["GET"], [{"column_name": "nope"}], "Unknown columns"),
        ("no_pk_table", ["GET", "PUT"], [{"column_name": "label"}], "single-column primary key"),
        (
            "users",
            ["GET", "POST"],
            [{"column_name": "name", "access": "editable"}],
            "required columns must be editable",
        ),
        (
            "users",
            ["GET", "PUT"],
            [{"column_name": "id", "access": "editable"}],
            "cannot be editable",
        ),
        ("users", ["GET"], [{"column_name": "id", "searchable": True}], "Only text columns"),
        (
            "users",
            ["GET"],
            [{"column_name": "name", "visibility": "hidden"}],
            "At least one column must be visible",
        ),
        ("missing_table", ["GET"], [{"column_name": "x"}], "was not found"),
    ],
)
async def test_invalid_configurations_are_rejected(
    client: httpx.AsyncClient,
    outbox: list[SentEmail],
    table: str,
    ops: list[str],
    fields: list[dict[str, object]],
    message: str,
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await client.post(
        f"/api/v1/projects/{tenant.project_id}/resources",
        json=resource_body(tenant.connection_id, table, ops, fields),
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 422, r.text
    assert message in r.json()["error"]["message"]


async def test_get_is_required_and_operations_unique(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    for ops in (["PUT"], ["GET", "GET"]):
        r = await client.post(
            f"/api/v1/projects/{tenant.project_id}/resources",
            json=resource_body(tenant.connection_id, "users", ops, USERS_FIELDS),
            headers=tenant.headers["owner"],
        )
        assert r.status_code == 422


async def test_only_configurators_manage_resources(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    rid = tenant.resources["users"]
    for role in ("analyst", "viewer"):
        h = tenant.headers[role]
        assert (await client.get(f"/api/v1/resources/{rid}/config", headers=h)).status_code == 403
        assert (
            await client.patch(f"/api/v1/resources/{rid}", json={"label": "x"}, headers=h)
        ).status_code == 403
        assert (await client.delete(f"/api/v1/resources/{rid}", headers=h)).status_code == 403
        r = await client.post(
            f"/api/v1/projects/{tenant.project_id}/resources",
            json=resource_body(tenant.connection_id, "payments", ["GET"], [{"column_name": "id"}]),
            headers=h,
        )
        assert r.status_code == 403
    outsider = await signup(client, "outsider@evil.example.com")
    assert (await client.get(f"/api/v1/resources/{rid}", headers=outsider)).status_code == 404


async def test_resource_views_differ_by_role(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    rid = tenant.resources["users"]
    owner = (await client.get(f"/api/v1/resources/{rid}", headers=tenant.headers["owner"])).json()
    analyst = (
        await client.get(f"/api/v1/resources/{rid}", headers=tenant.headers["analyst"])
    ).json()
    assert owner["operations"] == ["GET", "PUT"]
    assert analyst["operations"] == ["GET"]
    o_fields = {f["name"]: f for f in owner["fields"]}
    a_fields = {f["name"]: f for f in analyst["fields"]}
    assert "created_at" not in o_fields and "created_at" not in a_fields  # hidden for everyone
    assert o_fields["email"]["masked"] is False and o_fields["email"]["filterable"] is True
    assert a_fields["email"]["masked"] is True
    assert a_fields["email"]["filterable"] is False and a_fields["email"]["searchable"] is False
    assert o_fields["name"]["editable"] is True and a_fields["name"]["editable"] is False


async def test_operations_are_role_capped_per_table(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    """The confirmed matrix (docs/ROLES.md §3c)."""
    tenant = await build_tenant(client)
    expected = {
        "owner": {
            "users": ["GET", "PUT"],
            "orders": ["GET"],
            "products": ["GET", "POST", "PUT", "DELETE"],
        },
        "admin": {
            "users": ["GET", "PUT"],
            "orders": ["GET"],
            "products": ["GET", "POST", "PUT", "DELETE"],
        },
        "developer": {
            "users": ["GET", "PUT"],
            "orders": ["GET"],
            "products": ["GET", "POST", "PUT"],
        },
        "analyst": {"users": ["GET"], "orders": ["GET"], "products": ["GET"]},
        "viewer": {"users": ["GET"], "orders": ["GET"], "products": ["GET"]},
    }
    for role, tables in expected.items():
        listed = (
            await client.get(
                f"/api/v1/projects/{tenant.project_id}/resources", headers=tenant.headers[role]
            )
        ).json()
        got = {r["slug"]: r["operations"] for r in listed}
        assert got == tables, role


async def test_disabled_resources_are_invisible_to_data_users(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    rid = tenant.resources["orders"]
    r = await client.patch(
        f"/api/v1/resources/{rid}", json={"enabled": False}, headers=tenant.headers["developer"]
    )
    assert r.status_code == 200 and r.json()["enabled"] is False
    assert (
        await client.get(f"/api/v1/resources/{rid}", headers=tenant.headers["viewer"])
    ).status_code == 404
    listed = (
        await client.get(
            f"/api/v1/projects/{tenant.project_id}/resources", headers=tenant.headers["viewer"]
        )
    ).json()
    assert "orders" not in {x["slug"] for x in listed}
    dev_view = (
        await client.get(f"/api/v1/resources/{rid}", headers=tenant.headers["developer"])
    ).json()
    assert dev_view["operations"] == []


async def test_update_fields_revalidates(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    rid = tenant.resources["users"]
    r = await client.patch(
        f"/api/v1/resources/{rid}",
        json={
            "fields": [{"column_name": "name"}, {"column_name": "country", "filterable": True}],
            "settings": {"default_sort": None, "page_size": 25},
        },
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 200, r.text
    names = {f["column_name"] for f in r.json()["fields"]}
    assert names == {"id", "name", "country"}  # PK auto-included (hidden)
    bad = await client.patch(
        f"/api/v1/resources/{rid}",
        json={"fields": [{"column_name": "ghost"}]},
        headers=tenant.headers["owner"],
    )
    assert bad.status_code == 422


async def test_duplicate_table_conflicts(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    r = await client.post(
        f"/api/v1/projects/{tenant.project_id}/resources",
        json=resource_body(tenant.connection_id, "users", ["GET"], [{"column_name": "name"}]),
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 409
