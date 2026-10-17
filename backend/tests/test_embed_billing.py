"""Super admin sees which companies embed AAP, and monthly usage for invoicing."""

from datetime import UTC, datetime

import httpx
import pytest

from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_embed import ORIGIN, create_key, mint
from tests.test_platform_admin import make_staff


@pytest.fixture
def billing_mail(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    sent: list[SentEmail] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(SentEmail(to, subject, body))
        return True

    monkeypatch.setattr("app.embed.router.send_email", fake_send)
    return sent


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


async def test_new_keys_are_announced_and_listed_with_usage(
    client: httpx.AsyncClient, tenant: Tenant, billing_mail: list[SentEmail]
) -> None:
    key = (await create_key(client, tenant, role="developer")).json()
    (mail,) = billing_mail
    assert mail.to == "contact@aap.example.com" and "Acme created an embed key" in mail.subject
    assert key["secret"] not in mail.body and "owner@acme.example.com" in mail.body

    token = (await mint(client, key["secret"])).json()["token"]
    session = await client.post(
        "/api/v1/embed/session", json={"token": token, "parent_origin": ORIGIN}
    )
    headers = {"Authorization": f"Bearer {session.json()['access_token']}"}
    users = f"/api/v1/embed/resources/{tenant.resources['users']}/records"
    assert (
        await client.put(f"{users}/1", json={"values": {"plan": "pro"}}, headers=headers)
    ).status_code == 200

    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    rows = (await client.get("/api/v1/admin/embeds", headers=staff)).json()
    (row,) = rows
    assert row["organization_name"] == "Acme" and row["name"] == "Shop back office"
    assert row["role"] == "developer" and set(row["tables"]) == {"Users", "Products"}
    assert row["created_by_email"] == "owner@acme.example.com"
    assert row["sessions_30d"] == 1 and row["actions_30d"] == 1
    assert "secret" not in row and "key_hash" not in row

    month = f"{datetime.now(UTC):%Y-%m}"
    report = (
        await client.get("/api/v1/admin/embeds/usage", params={"month": month}, headers=staff)
    ).json()
    assert report["month"] == month
    (usage,) = report["rows"]
    assert usage == {
        "organization_id": tenant.org_id,
        "organization_name": "Acme",
        "active_keys": 1,
        "keys_created": 1,
        "sessions": 1,
        "visitors": 1,
        "actions": 1,
    }
    csv_file = await client.get(
        "/api/v1/admin/embeds/usage.csv", params={"month": month}, headers=staff
    )
    assert csv_file.status_code == 200
    lines = csv_file.content.decode("utf-8-sig").strip().splitlines()
    assert lines[0].startswith("month,organization") and lines[1].startswith(
        f"{month},Acme,1,1,1,1,1"
    )

    empty = (
        await client.get("/api/v1/admin/embeds/usage", params={"month": "2001-01"}, headers=staff)
    ).json()
    assert empty["rows"] == []


async def test_billing_is_super_admin_only(
    client: httpx.AsyncClient, tenant: Tenant, billing_mail: list[SentEmail]
) -> None:
    dev = await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER)
    for headers in (dev, tenant.headers["owner"]):
        assert (await client.get("/api/v1/admin/embeds", headers=headers)).status_code == 403
        assert (await client.get("/api/v1/admin/embeds/usage", headers=headers)).status_code == 403
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    bad = await client.get("/api/v1/admin/embeds/usage", params={"month": "2026-13"}, headers=staff)
    assert bad.status_code == 422
