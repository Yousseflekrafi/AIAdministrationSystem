import csv
import io
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from openpyxl import load_workbook

from app.permissions.platform import PlatformRole
from tests.conftest import DEFAULT_PASSWORD, SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff


@pytest.fixture
async def setup(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> tuple[Tenant, dict[str, dict[str, str]], str]:
    tenant = await build_tenant(client)
    staff = {
        "super": await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN),
        "dev": await make_staff(
            client, "platform-dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER
        ),
    }
    # Some history for the developer: an update and a denied delete.
    dev = tenant.headers["developer"]
    await client.put(
        f"/api/v1/resources/{tenant.resources['users']}/records/1",
        json={"values": {"plan": "pro"}},
        headers=dev,
    )
    await client.delete(f"/api/v1/resources/{tenant.resources['products']}/records/1", headers=dev)
    users = (
        await client.get(
            "/api/v1/admin/users", params={"search": "developer@acme"}, headers=staff["dev"]
        )
    ).json()
    return tenant, staff, users["items"][0]["id"]


async def test_platform_developer_sees_user_history(
    client: httpx.AsyncClient, setup: tuple[Tenant, dict, str]
) -> None:
    tenant, staff, user_id = setup
    detail = (await client.get(f"/api/v1/admin/users/{user_id}", headers=staff["dev"])).json()
    assert detail["memberships"][0]["role"] == "developer" and detail["active_sessions"] >= 1
    assert detail["activity"][-1]["succeeded"] >= 1 and detail["activity"][-1]["problems"] == 1
    history = (
        await client.get(f"/api/v1/admin/users/{user_id}/history", headers=staff["dev"])
    ).json()
    actions = [i["action"] for i in history["items"]]
    assert {"records.update", "records.delete", "auth.login"} <= set(actions)
    denied = (
        await client.get(
            f"/api/v1/admin/users/{user_id}/history",
            params={"status": "denied"},
            headers=staff["dev"],
        )
    ).json()
    assert [i["action"] for i in denied["items"]] == ["records.delete"]
    future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    empty = (
        await client.get(
            f"/api/v1/admin/users/{user_id}/history",
            params={"date_from": future},
            headers=staff["dev"],
        )
    ).json()
    assert empty["total"] == 0
    # Customers never reach this.
    assert (
        await client.get(f"/api/v1/admin/users/{user_id}/history", headers=tenant.headers["owner"])
    ).status_code == 403


async def test_export_all_as_excel(
    client: httpx.AsyncClient, setup: tuple[Tenant, dict, str]
) -> None:
    _, staff, user_id = setup
    r = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export",
        json={"format": "xlsx"},
        headers=staff["dev"],
    )
    assert r.status_code == 200
    assert "spreadsheetml" in r.headers["content-type"]
    assert r.headers["content-disposition"].startswith('attachment; filename="history-')
    sheet = load_workbook(io.BytesIO(r.content)).active
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][:3] == ("time_utc", "action", "status")
    assert {"records.update", "records.delete"} <= {row[1] for row in rows[1:]}


async def test_export_selected_rows_and_time_window_as_csv(
    client: httpx.AsyncClient, setup: tuple[Tenant, dict, str]
) -> None:
    _, staff, user_id = setup
    history = (
        await client.get(f"/api/v1/admin/users/{user_id}/history", headers=staff["dev"])
    ).json()["items"]
    picked = [i["id"] for i in history if i["action"] == "records.update"]
    r = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export",
        json={"format": "csv", "ids": picked},
        headers=staff["dev"],
    )
    lines = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(lines) == 2 and lines[1][1] == "records.update"

    window = {
        "format": "csv",
        "date_from": (datetime.now(UTC) - timedelta(minutes=10)).isoformat(),
        "date_to": (datetime.now(UTC) + timedelta(minutes=1)).isoformat(),
    }
    r = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export", json=window, headers=staff["dev"]
    )
    assert len(list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))) == len(history) + 1

    # Selected ids that are not this user's history are ignored, not leaked.
    other = (
        await client.get(
            "/api/v1/admin/audit-logs",
            params={"action": "organization.create"},
            headers=staff["dev"],
        )
    ).json()
    r = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export",
        json={"format": "csv", "ids": [other["items"][0]["id"]]},
        headers=staff["dev"],
    )
    assert len(list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))) == 1  # header only

    bad = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export",
        json={"date_from": window["date_to"], "date_to": window["date_from"]},
        headers=staff["dev"],
    )
    assert bad.status_code == 422


async def test_export_neutralizes_spreadsheet_formulas(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "evil@example.com", "full_name": "Evil", "password": DEFAULT_PASSWORD},
    )
    await client.post(
        "/api/v1/auth/login",
        json={"email": "evil@example.com", "password": DEFAULT_PASSWORD},
        headers={"User-Agent": '=HYPERLINK("http://evil.example.com")'},
    )
    users = (
        await client.get("/api/v1/admin/users", params={"search": "evil@"}, headers=staff)
    ).json()
    user_id = users["items"][0]["id"]
    r = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export", json={"format": "xlsx"}, headers=staff
    )
    agents = [
        row[11]
        for row in load_workbook(io.BytesIO(r.content)).active.iter_rows(
            min_row=2, values_only=True
        )
    ]
    assert '\'=HYPERLINK("http://evil.example.com")' in agents
    r = await client.post(
        f"/api/v1/admin/users/{user_id}/history/export", json={"format": "csv"}, headers=staff
    )
    assert "'=HYPERLINK" in r.content.decode("utf-8-sig")


async def test_soft_delete_and_restore(
    client: httpx.AsyncClient, setup: tuple[Tenant, dict, str]
) -> None:
    tenant, staff, user_id = setup
    url = f"/api/v1/admin/users/{user_id}"
    assert (
        await client.post(f"{url}/delete", headers=staff["dev"])
    ).status_code == 403  # super admin only
    assert (await client.post(f"{url}/delete", headers=staff["super"])).status_code == 204
    # Signed out, cannot sign in, hidden from lists and team, history kept.
    assert (
        await client.get("/api/v1/auth/me", headers=tenant.headers["developer"])
    ).status_code == 401
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "developer@acme.example.com", "password": DEFAULT_PASSWORD},
    )
    assert r.status_code == 401
    listed = (
        await client.get(
            "/api/v1/admin/users", params={"search": "developer@acme"}, headers=staff["dev"]
        )
    ).json()
    assert listed["items"] == []
    with_deleted = (
        await client.get(
            "/api/v1/admin/users",
            params={"search": "developer@acme", "include_deleted": True},
            headers=staff["dev"],
        )
    ).json()
    assert with_deleted["items"][0]["deleted_at"] is not None
    members = (
        await client.get(
            f"/api/v1/organizations/{tenant.org_id}/members", headers=tenant.headers["owner"]
        )
    ).json()
    assert "developer@acme.example.com" not in {m["email"] for m in members}
    history = (await client.get(f"{url}/history", headers=staff["dev"])).json()
    assert {"records.update", "platform.user_soft_delete"} <= {
        i["action"] for i in history["items"]
    }

    assert (await client.post(f"{url}/restore", headers=staff["super"])).status_code == 204
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "developer@acme.example.com", "password": DEFAULT_PASSWORD},
    )
    assert r.status_code == 200


async def test_cannot_delete_sole_owner_or_staff(
    client: httpx.AsyncClient, setup: tuple[Tenant, dict, str]
) -> None:
    _, staff, _ = setup
    owner = (
        await client.get(
            "/api/v1/admin/users", params={"search": "owner@acme"}, headers=staff["super"]
        )
    ).json()["items"][0]
    r = await client.post(f"/api/v1/admin/users/{owner['id']}/delete", headers=staff["super"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "LAST_OWNER"
    dev = (
        await client.get(
            "/api/v1/admin/users", params={"search": "platform-dev"}, headers=staff["super"]
        )
    ).json()["items"][0]
    assert (
        await client.post(f"/api/v1/admin/users/{dev['id']}/delete", headers=staff["super"])
    ).status_code == 409
