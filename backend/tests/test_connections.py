import json

import httpx
import pytest
from sqlalchemy import select

from app.audit.models import AuditLog
from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.database import get_sessionmaker
from app.database_connections.models import DatabaseConnection
from tests.conftest import CUSTOMER_CONN, SentEmail, signup
from tests.factories import build_tenant, create_connection


async def test_create_connection_tests_it_and_never_returns_the_password(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await client.get(
        f"/api/v1/connections/{tenant.connection_id}", headers=tenant.headers["owner"]
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert body["last_error"] is None
    assert "password" not in body and "encrypted_password" not in body


async def test_password_is_encrypted_at_rest_and_absent_from_audit(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    secret = "a-very-distinctive-password-123"
    r = await client.patch(
        f"/api/v1/connections/{tenant.connection_id}",
        json={"password": secret},
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 200
    assert r.json()["test"]["status"] == "auth_failed"
    async with get_sessionmaker()() as db:
        conn = await db.scalar(select(DatabaseConnection))
        assert conn is not None
        assert secret not in conn.encrypted_password
        assert decrypt_secret(conn.encrypted_password) == secret
        assert secret not in (conn.last_error or "")
        logs = list(await db.scalars(select(AuditLog)))
    assert all(secret not in json.dumps(log.details) for log in logs)
    update = next(log for log in logs if log.action == "connection.update")
    assert update.details["fields"] == ["password"]


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"password": "wrong-password-xyz"}, "auth_failed"),
        ({"port": 1}, "unreachable"),
        ({"database": "does_not_exist_db"}, "error"),
    ],
)
async def test_failed_connections_report_a_sanitized_status(
    client: httpx.AsyncClient, outbox: list[SentEmail], overrides: dict[str, object], expected: str
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await create_connection(
        client, tenant.headers["owner"], tenant.project_id, name="Broken", **overrides
    )
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == expected
    assert body["test"]["status"] == expected
    assert "wrong-password-xyz" not in r.text


@pytest.mark.parametrize("host", ["169.254.169.254", "0.0.0.0", "fe80::1", "224.0.0.1"])  # noqa: S104
async def test_ssrf_hosts_are_rejected(
    client: httpx.AsyncClient, outbox: list[SentEmail], host: str
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await create_connection(
        client, tenant.headers["owner"], tenant.project_id, name="Evil", host=host
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "HOST_NOT_ALLOWED"


async def test_loopback_rejected_when_disallowed(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    monkeypatch.setattr(get_settings(), "allow_loopback_connections", False)
    r = await create_connection(
        client, tenant.headers["owner"], tenant.project_id, name="Loop", host="127.0.0.1"
    )
    assert r.status_code == 400


async def test_connection_access_by_role(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    outsider = await signup(client, "outsider@evil.example.com")
    url = f"/api/v1/projects/{tenant.project_id}/connections"
    for role in ("owner", "admin", "developer"):
        assert (await client.get(url, headers=tenant.headers[role])).status_code == 200, role
    for role in ("analyst", "viewer"):
        assert (await client.get(url, headers=tenant.headers[role])).status_code == 403, role
        assert (
            await client.get(
                f"/api/v1/connections/{tenant.connection_id}", headers=tenant.headers[role]
            )
        ).status_code == 403
    assert (await client.get(url, headers=outsider)).status_code == 404
    assert (
        await client.get(f"/api/v1/connections/{tenant.connection_id}", headers=outsider)
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/connections/{tenant.connection_id}/test", headers=outsider)
    ).status_code == 404


async def test_developer_can_test_and_fix_a_connection(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    dev = tenant.headers["developer"]
    url = f"/api/v1/connections/{tenant.connection_id}"
    broken = await client.patch(url, json={"password": "nope-nope-nope"}, headers=dev)
    assert broken.json()["status"] == "auth_failed"
    fixed = await client.patch(url, json={"password": CUSTOMER_CONN["password"]}, headers=dev)
    assert fixed.json()["status"] == "healthy"
    test = await client.post(f"{url}/test", headers=dev)
    assert test.status_code == 200
    assert test.json()["status"] == "healthy"
    assert test.json()["server_version"]
    renamed = await client.patch(url, json={"name": "Primary"}, headers=dev)
    assert renamed.json()["name"] == "Primary" and renamed.json()["test"] is None


async def test_duplicate_connection_name(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await create_connection(client, tenant.headers["owner"], tenant.project_id)
    assert r.status_code == 409


async def test_delete_connection_removes_its_resources(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client)
    owner = tenant.headers["owner"]
    assert (
        await client.delete(f"/api/v1/connections/{tenant.connection_id}", headers=owner)
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/projects/{tenant.project_id}/resources", headers=owner)
    ).json() == []


async def test_schema_introspection(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    tenant = await build_tenant(client, with_resources=False)
    r = await client.get(
        f"/api/v1/connections/{tenant.connection_id}/schema", headers=tenant.headers["developer"]
    )
    assert r.status_code == 200
    tables = {t["name"]: t for t in r.json()["tables"]}
    assert {"users", "orders", "products", "payments", "internal_logs", "no_pk_table"} <= set(
        tables
    )
    users = tables["users"]
    assert users["primary_key"] == ["id"]
    assert users["privileges"]["select"] is True
    cols = {c["name"]: c for c in users["columns"]}
    assert cols["email"]["category"] == "text" and cols["email"]["nullable"] is False
    assert cols["id"]["has_default"] is True
    assert cols["created_at"]["category"] == "datetime"
    assert any(u["columns"] == ["email"] for u in users["unique_constraints"])
    assert any(c["definition"] and "plan" in c["definition"] for c in users["check_constraints"])
    orders = tables["orders"]
    fk = {f["columns"][0]: f for f in orders["foreign_keys"]}
    assert fk["user_id"]["ref_table"] == "users" and fk["user_id"]["ref_columns"] == ["id"]
    assert any(i["definition"].startswith("CREATE INDEX") for i in orders["indexes"])
    assert tables["no_pk_table"]["primary_key"] == []
    assert tables["products"]["columns"][4]["category"] == "decimal"


async def test_schema_requires_configure_permission(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    tenant = await build_tenant(client, with_resources=False)
    for role in ("analyst", "viewer"):
        r = await client.get(
            f"/api/v1/connections/{tenant.connection_id}/schema", headers=tenant.headers[role]
        )
        assert r.status_code == 403
