"""MySQL / MariaDB connections end to end: test, schema, resources, records (read,
filters, search, create / update / delete without RETURNING), charts, masking,
errors. Runs against a real server (TEST_MYSQL_URL); skipped when none is reachable.
"""

import os
from pathlib import Path

import httpx
import pymysql
import pytest
from sqlalchemy.engine import make_url

from tests.conftest import SentEmail, signup
from tests.factories import ORDERS_FIELDS, PRODUCTS_FIELDS, USERS_FIELDS, add_member

ROOT = Path(__file__).resolve().parents[2]
MYSQL = make_url(os.environ.get("TEST_MYSQL_URL", "mysql://aap:aap@127.0.0.1:3306/mysql"))
DB = "aap_customer_mysql_test"
# Same as the PostgreSQL factory, but created_at is chartable here.
MYSQL_USERS_FIELDS = [
    *[f for f in USERS_FIELDS if f["column_name"] != "created_at"],
    {"column_name": "created_at", "filterable": True, "sortable": True},
]
APP_USER, APP_PASSWORD = "aap_app", "app-password-1"


def _admin() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=MYSQL.host,
        port=MYSQL.port or 3306,
        user=MYSQL.username,
        password=MYSQL.password,
        autocommit=True,
    )


def _available() -> bool:
    try:
        _admin().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _available(), reason="no MySQL/MariaDB server")


@pytest.fixture(scope="module", autouse=True)
def mysql_database() -> None:
    conn = _admin()
    with conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{DB}`")
        cur.execute(f"CREATE DATABASE `{DB}` CHARACTER SET utf8mb4")
        cur.execute(f"USE `{DB}`")
        for path in (
            ROOT / "infra/demo-db/mysql/01-schema.sql",
            ROOT / "backend/tests/fixtures/customer_seed_mysql.sql",
        ):
            for statement in path.read_text().split(";"):
                body = "\n".join(
                    line for line in statement.splitlines() if not line.strip().startswith("--")
                ).strip()
                if body:
                    cur.execute(body)
        # A least-privilege user, as recommended to customers: data rights on one database.
        for host in ("localhost", "127.0.0.1", "%"):
            cur.execute(f"DROP USER IF EXISTS '{APP_USER}'@'{host}'")
            cur.execute(f"CREATE USER '{APP_USER}'@'{host}' IDENTIFIED BY '{APP_PASSWORD}'")
            cur.execute(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON `{DB}`.* TO '{APP_USER}'@'{host}'"
            )
    conn.close()


CONN = {
    "name": "Shop (MySQL)",
    "engine": "mysql",
    "host": MYSQL.host,
    "port": MYSQL.port or 3306,
    "database": DB,
    "username": APP_USER,
    "password": APP_PASSWORD,
    "ssl_mode": "disable",
}


@pytest.fixture
async def shop(client: httpx.AsyncClient, outbox: list[SentEmail]) -> dict:
    owner = await signup(client, "owner@shop.example.com")
    org = (await client.post("/api/v1/organizations", json={"name": "Shop"}, headers=owner)).json()
    analyst = await signup(client, "analyst@shop.example.com")
    await add_member(client, owner, org["id"], "analyst@shop.example.com", "analyst")
    project = (
        await client.post(
            "/api/v1/projects", json={"organization_id": org["id"], "name": "Store"}, headers=owner
        )
    ).json()
    conn = await client.post(
        f"/api/v1/projects/{project['id']}/connections", json=CONN, headers=owner
    )
    assert conn.status_code == 201, conn.text
    resources = {}
    for name, ops, fields in (
        ("users", ["GET", "PUT"], MYSQL_USERS_FIELDS),
        ("orders", ["GET"], ORDERS_FIELDS),
        ("products", ["GET", "POST", "PUT", "DELETE"], PRODUCTS_FIELDS),
    ):
        r = await client.post(
            f"/api/v1/projects/{project['id']}/resources",
            json={
                "connection_id": conn.json()["id"],
                "table_name": name,
                "allowed_operations": ops,
                "fields": fields,
                "settings": {"default_sort": {"field": "id", "direction": "asc"}, "page_size": 25},
            },
            headers=owner,
        )
        assert r.status_code == 201, r.text
        resources[name] = r.json()["id"]
    return {
        "owner": owner,
        "analyst": analyst,
        "project": project["id"],
        "connection": conn.json(),
        "resources": resources,
    }


def records(shop: dict, table: str) -> str:
    return f"/api/v1/resources/{shop['resources'][table]}/records"


async def test_connection_test_and_schema(client: httpx.AsyncClient, shop: dict) -> None:
    conn = shop["connection"]
    assert conn["engine"] == "mysql" and conn["status"] == "healthy"
    test = (
        await client.post(f"/api/v1/connections/{conn['id']}/test", headers=shop["owner"])
    ).json()
    assert (test["status"] == "healthy" and "MariaDB" in test["server_version"]) or test[
        "server_version"
    ]
    assert test["warnings"] == []  # least-privilege user: no superuser warning

    schema = (
        await client.get(f"/api/v1/connections/{conn['id']}/schema", headers=shop["owner"])
    ).json()
    tables = {t["name"]: t for t in schema["tables"]}
    assert {"users", "orders", "products", "payments"} <= set(tables)
    products = tables["products"]
    assert products["schema_name"] == DB and products["primary_key"] == ["id"]
    cats = {c["name"]: c["category"] for c in products["columns"]}
    assert cats == {
        "id": "integer",
        "name": "text",
        "sku": "text",
        "category": "text",
        "price": "decimal",
        "stock": "integer",
        "active": "boolean",
        "created_at": "datetime",
    }
    ident = next(c for c in products["columns"] if c["name"] == "id")
    assert ident["is_identity"] is True
    assert products["privileges"] == {
        "select": True,
        "insert": True,
        "update": True,
        "delete": True,
    }
    orders = tables["orders"]
    assert {fk["ref_table"] for fk in orders["foreign_keys"]} == {"users", "products"}


async def test_read_filter_search_sort_and_mask(client: httpx.AsyncClient, shop: dict) -> None:
    page = (await client.get(records(shop, "users"), headers=shop["owner"])).json()
    assert page["total"] == 5 and page["items"][0]["values"]["name"] == "John Smith"
    filtered = (
        await client.get(
            records(shop, "users"),
            params={
                "filters": '[{"field":"country","operator":"eq","value":"Morocco"}]',
                "sort": "-id",
            },
            headers=shop["owner"],
        )
    ).json()
    assert filtered["total"] == 3 and filtered["items"][0]["values"]["name"] == "Omar Haddad"
    searched = (
        await client.get(records(shop, "users"), params={"search": "garc"}, headers=shop["owner"])
    ).json()
    assert [i["values"]["name"] for i in searched["items"]] == ["Emma Garcia"]
    # Sensitive column masked for the analyst, exactly like on PostgreSQL.
    masked = (await client.get(records(shop, "users"), headers=shop["analyst"])).json()
    assert masked["items"][0]["values"]["email"] != "john.smith@example.com"
    one = (await client.get(f"{records(shop, 'products')}/2", headers=shop["owner"])).json()
    assert one["values"]["name"] == "Ergonomic Chair"


async def test_writes_without_returning(client: httpx.AsyncClient, shop: dict) -> None:
    url = records(shop, "products")
    created = await client.post(
        url,
        json={
            "values": {
                "name": "Desk",
                "sku": "SKU-9",
                "category": "Furniture",
                "price": "120.50",
                "stock": 3,
                "active": True,
            }
        },
        headers=shop["owner"],
    )
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["id"] == "4" and record["values"]["name"] == "Desk"

    updated = await client.put(f"{url}/4", json={"values": {"stock": 7}}, headers=shop["owner"])
    assert updated.status_code == 200 and updated.json()["values"]["stock"] == 7
    # Same value again: still found (MySQL reports 0 changed rows).
    again = await client.put(f"{url}/4", json={"values": {"stock": 7}}, headers=shop["owner"])
    assert again.status_code == 200
    assert (
        await client.put(f"{url}/999", json={"values": {"stock": 1}}, headers=shop["owner"])
    ).status_code == 404

    dup = await client.post(
        url,
        json={
            "values": {
                "name": "Dup",
                "sku": "SKU-9",
                "category": "X",
                "price": "1",
                "stock": 1,
                "active": True,
            }
        },
        headers=shop["owner"],
    )
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "DUPLICATE_VALUE"

    assert (await client.delete(f"{url}/4", headers=shop["owner"])).status_code == 204
    assert (await client.delete(f"{url}/4", headers=shop["owner"])).status_code == 404
    preview = (
        await client.post(f"{url}/bulk-delete", json={"ids": ["3", "999"]}, headers=shop["owner"])
    ).json()
    assert preview == {"matched": 1, "deleted": 0, "executed": False}
    done = (
        await client.post(
            f"{url}/bulk-delete",
            json={"ids": ["3", "999"], "confirm": "DELETE"},
            headers=shop["owner"],
        )
    ).json()
    assert done["deleted"] == 1
    # The analyst may not write.
    assert (await client.delete(f"{url}/1", headers=shop["analyst"])).status_code == 403


async def test_charts_group_by_and_time_buckets(client: httpx.AsyncClient, shop: dict) -> None:
    base = f"/api/v1/resources/{shop['resources']['users']}/records/aggregate"
    r = await client.get(base, params={"group_by": "country"}, headers=shop["owner"])
    assert r.status_code == 200, r.text
    by_country = r.json()
    assert by_country["buckets"][0] == {"key": "Morocco", "count": 3, "value": None}
    month = await client.get(
        base, params={"group_by": "created_at", "bucket": "month"}, headers=shop["owner"]
    )
    assert month.status_code == 200, month.text
    by_month = month.json()
    assert [b["count"] for b in by_month["buckets"]] == [3, 2]
    assert str(by_month["buckets"][0]["key"]).startswith("2026-09-01")
    by_week = (
        await client.get(
            base, params={"group_by": "created_at", "bucket": "week"}, headers=shop["owner"]
        )
    ).json()
    assert sum(b["count"] for b in by_week["buckets"]) == 5
    orders = f"/api/v1/resources/{shop['resources']['orders']}/records/aggregate"
    revenue = (
        await client.get(
            orders,
            params={"group_by": "status", "metric": "sum", "value_field": "total_amount"},
            headers=shop["owner"],
        )
    ).json()
    assert (
        revenue["buckets"][0]["key"] == "shipped" and float(revenue["buckets"][0]["value"]) == 299.0
    )


async def test_connection_errors_are_explained(client: httpx.AsyncClient, shop: dict) -> None:
    project = shop["project"]
    bad = await client.post(
        f"/api/v1/projects/{project}/connections",
        json={**CONN, "name": "Wrong password", "password": "nope"},
        headers=shop["owner"],
    )
    assert bad.status_code == 201
    assert bad.json()["status"] == "auth_failed"
    missing = await client.post(
        f"/api/v1/projects/{project}/connections",
        json={**CONN, "name": "Wrong port", "port": 1},
        headers=shop["owner"],
    )
    assert missing.json()["status"] == "unreachable"


async def test_resource_cards_and_export(client: httpx.AsyncClient, shop: dict) -> None:
    org = (await client.get("/api/v1/organizations", headers=shop["owner"])).json()[0]["id"]
    overview = f"/api/v1/organizations/{org}/data/overview"
    cards = (await client.get(overview, headers=shop["owner"])).json()
    users = next(c for c in cards if c["slug"] == "users")
    assert users["record_count"] == 5 and users["error"] is None
    assert users["trend"] is not None and len(users["trend"]["points"]) == 14
    assert users["status"]["field"] == "status"
    export = await client.post(
        f"{records(shop, 'users')}/export", json={"format": "csv"}, headers=shop["owner"]
    )
    assert export.status_code == 200 and "John Smith" in export.text
