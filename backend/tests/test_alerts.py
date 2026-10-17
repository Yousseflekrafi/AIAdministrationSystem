"""Overview drill-downs and company alerts: failed/denied events, connection health,
automatic alerts when a connection breaks, staff alerts and the member banner."""

from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select

from app.audit.models import AuditLog
from app.core.database import get_sessionmaker
from app.database_connections.models import ConnectionStatus
from app.database_connections.schemas import ConnectionTestResult
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    sent: list[SentEmail] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(SentEmail(to, subject, body))
        return True

    monkeypatch.setattr("app.alerts.service.send_email", fake_send)
    return sent


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


@pytest.fixture
async def staff(client: httpx.AsyncClient, outbox: list[SentEmail]) -> dict[str, dict[str, str]]:
    return {
        "super": await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN),
        "dev": await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER),
    }


def fake_probe(monkeypatch: pytest.MonkeyPatch, status: ConnectionStatus, message: str) -> None:
    async def probe(_connection: object) -> ConnectionTestResult:
        return ConnectionTestResult(status=status, message=message)

    monkeypatch.setattr("app.database_connections.service.probe", probe)


async def banner(client: httpx.AsyncClient, t: Tenant, role: str) -> list[dict]:
    r = await client.get(f"/api/v1/organizations/{t.org_id}/alerts", headers=t.headers[role])
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_failed_and_denied_events_of_a_day_name_company_and_user(
    client: httpx.AsyncClient, tenant: Tenant, staff: dict[str, dict[str, str]]
) -> None:
    # The viewer may not delete products: a denied action, audited.
    r = await client.delete(
        f"/api/v1/resources/{tenant.resources['products']}/records/1",
        headers=tenant.headers["viewer"],
    )
    assert r.status_code == 403
    today = datetime.now(UTC).date().isoformat()
    events = (
        await client.get("/api/v1/admin/problems", params={"day": today}, headers=staff["dev"])
    ).json()
    denied = next(e for e in events if e["status"] == "denied")
    assert denied["organization_name"] == "Acme"
    assert denied["actor_email"].startswith("viewer@")
    assert denied["project_name"] == "Back office"
    assert all(e["status"] != "success" for e in events)
    assert (
        await client.get(
            "/api/v1/admin/problems", params={"day": today}, headers=tenant.headers["owner"]
        )
    ).status_code == 403


async def test_connection_health_lists_company_project_tables_and_owner(
    client: httpx.AsyncClient, tenant: Tenant, staff: dict[str, dict[str, str]]
) -> None:
    rows = (await client.get("/api/v1/admin/connections", headers=staff["dev"])).json()
    row = next(r for r in rows if r["id"] == tenant.connection_id)
    assert row["status"] == "healthy"
    assert row["organization_name"] == "Acme" and row["project_name"] == "Back office"
    assert sorted(row["tables"]) == ["Orders", "Products", "Users"]
    assert row["owner_email"].startswith("owner@")
    assert "username" not in row and "password" not in row and "encrypted_password" not in row
    failing = await client.get(
        "/api/v1/admin/connections", params={"status": "unreachable"}, headers=staff["dev"]
    )
    assert failing.json() == []


async def test_a_breaking_connection_alerts_the_technical_team_once_and_recovers(
    client: httpx.AsyncClient,
    tenant: Tenant,
    staff: dict[str, dict[str, str]],
    mails: list[SentEmail],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = f"/api/v1/admin/connections/{tenant.connection_id}/check"
    fake_probe(monkeypatch, ConnectionStatus.UNREACHABLE, "Connection refused.")
    assert (await client.post(check, headers=staff["dev"])).status_code == 200
    assert (await client.post(check, headers=staff["dev"])).status_code == 200  # still failing

    recipients = sorted(m.to.split("@")[0] for m in mails)
    assert recipients == ["admin", "developer", "owner"]  # one email each, not two
    assert "Connection refused." in mails[0].body
    assert all("password" not in m.body.lower() for m in mails)

    shown = await banner(client, tenant, "developer")
    assert len(shown) == 1 and shown[0]["severity"] == "critical" and shown[0]["automatic"]
    assert await banner(client, tenant, "viewer") == []  # technical audience only

    health = (await client.get("/api/v1/admin/connections", headers=staff["dev"])).json()
    assert next(r for r in health if r["id"] == tenant.connection_id)["open_alert"] is True

    fake_probe(monkeypatch, ConnectionStatus.HEALTHY, "ok")
    await client.post(check, headers=staff["dev"])
    assert await banner(client, tenant, "developer") == []


async def test_a_connection_that_never_worked_does_not_alert(
    client: httpx.AsyncClient,
    tenant: Tenant,
    staff: dict[str, dict[str, str]],
    mails: list[SentEmail],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_probe(monkeypatch, ConnectionStatus.AUTH_FAILED, "Authentication failed.")
    r = await client.post(
        f"/api/v1/projects/{tenant.project_id}/connections",
        json={
            "name": "Typo",
            "engine": "postgresql",
            "host": "localhost",
            "port": 5432,
            "database": "nope",
            "username": "nope",
            "password": "wrong-password",
            "ssl_mode": "disable",
        },
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 201, r.text
    assert mails == []
    assert await banner(client, tenant, "owner") == []


async def test_super_admin_alerts_a_company_and_resolves_it(
    client: httpx.AsyncClient,
    tenant: Tenant,
    staff: dict[str, dict[str, str]],
    mails: list[SentEmail],
) -> None:
    url = f"/api/v1/admin/organizations/{tenant.org_id}/alerts"
    body = {
        "title": "Scheduled maintenance",
        "message": "AAP will be read-only tonight from 22:00 UTC.",
        "severity": "info",
        "audience": "all",
    }
    # Platform developers can look but not alert.
    assert (await client.post(url, json=body, headers=staff["dev"])).status_code == 403
    assert (await client.post(url, json=body, headers=tenant.headers["owner"])).status_code == 403

    preview = await client.get(
        f"/api/v1/admin/organizations/{tenant.org_id}/alert-recipients",
        params={"audience": "owners"},
        headers=staff["dev"],
    )
    assert [p["email"].split("@")[0] for p in preview.json()] == ["owner"]

    created = await client.post(url, json=body, headers=staff["super"])
    assert created.status_code == 201, created.text
    alert = created.json()
    assert alert["emailed"] == 5 and len(mails) == 5
    assert alert["created_by_name"] == "superadmin"
    shown = await banner(client, tenant, "viewer")
    assert shown[0]["title"] == "Scheduled maintenance"
    assert shown[0]["created_by_name"] is None  # members don't see which staff member

    other = await build_tenant(client, prefix="globex")
    assert await banner(client, other, "owner") == []  # other tenants never see it

    wrong = await client.post(
        url, json={**body, "connection_id": other.connection_id}, headers=staff["super"]
    )
    assert wrong.status_code == 404

    resolved = await client.post(
        f"/api/v1/admin/alerts/{alert['id']}/resolve", headers=staff["super"]
    )
    assert resolved.status_code == 200 and resolved.json()["resolved_at"]
    assert await banner(client, tenant, "viewer") == []
    listed = (
        await client.get(
            "/api/v1/admin/alerts", params={"organization_id": tenant.org_id}, headers=staff["dev"]
        )
    ).json()
    assert listed[0]["id"] == alert["id"]

    async with get_sessionmaker()() as db:
        actions = set(
            (
                await db.scalars(
                    select(AuditLog.action).where(AuditLog.resource_type == "organization_alert")
                )
            ).all()
        )
    assert actions == {"alert.create", "alert.resolve"}
