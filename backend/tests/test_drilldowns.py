"""Chart drill-downs: events of one day per role, with readable target names."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff

TODAY = datetime.now(UTC).date().isoformat()
YESTERDAY = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def feed(t: Tenant) -> str:
    return f"/api/v1/organizations/{t.org_id}/activity"


async def test_day_drilldown_respects_roles_and_names_targets(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    products = tenant.resources["products"]
    denied = await client.delete(
        f"/api/v1/resources/{products}/records/1", headers=tenant.headers["viewer"]
    )
    assert denied.status_code == 403
    await client.post(
        f"/api/v1/connections/{tenant.connection_id}/test", headers=tenant.headers["owner"]
    )

    # Audit readers: every event of the day, with reason, request id and target names.
    problems = (
        await client.get(
            feed(tenant),
            params={"scope": "all", "day": TODAY, "outcome": "problem", "limit": 200},
            headers=tenant.headers["developer"],
        )
    ).json()
    item = next(i for i in problems if i["action"] == "records.delete")
    assert item["status"] == "denied" and item["target_label"] == "Products"
    assert item["reason"] and item["request_id"]
    all_today = (
        await client.get(
            feed(tenant),
            params={"scope": "all", "day": TODAY, "limit": 200},
            headers=tenant.headers["owner"],
        )
    ).json()
    test = next(i for i in all_today if i["action"] == "connection.test")
    assert test["target_label"].startswith("Customer DB")  # name, not a UUID
    assert ":" in test["target_label"]  # host:port/database, never credentials

    # Another day is empty; action prefixes filter.
    assert (
        await client.get(
            feed(tenant), params={"scope": "all", "day": YESTERDAY}, headers=tenant.headers["owner"]
        )
    ).json() == []
    only_records = (
        await client.get(
            feed(tenant),
            params={"scope": "all", "day": TODAY, "action": "records."},
            headers=tenant.headers["owner"],
        )
    ).json()
    assert only_records and all(i["action"].startswith("records.") for i in only_records)

    # A viewer asking for "all" problems still only gets successful data changes,
    # and no audit details.
    viewer = (
        await client.get(
            feed(tenant),
            params={"scope": "all", "day": TODAY, "outcome": "problem"},
            headers=tenant.headers["viewer"],
        )
    ).json()
    assert viewer == []
    other = await build_tenant(client, prefix="globex")
    assert (await client.get(feed(tenant), headers=other.headers["owner"])).status_code == 404


async def test_admin_day_events_by_company_and_user(
    client: httpx.AsyncClient, tenant: Tenant, outbox: list[SentEmail]
) -> None:
    staff = await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER)
    await client.delete(
        f"/api/v1/resources/{tenant.resources['products']}/records/1",
        headers=tenant.headers["viewer"],
    )
    problems = (
        await client.get(
            "/api/v1/admin/problems",
            params={"day": TODAY, "organization_id": tenant.org_id},
            headers=staff,
        )
    ).json()
    assert problems and all(p["status"] != "success" for p in problems)
    assert any(p["target_label"] == "Products" for p in problems)
    everything = (
        await client.get(
            "/api/v1/admin/problems",
            params={"day": TODAY, "organization_id": tenant.org_id, "include_success": True},
            headers=staff,
        )
    ).json()
    assert len(everything) > len(problems)
    assert any(p["status"] == "success" for p in everything)
