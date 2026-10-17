"""Customer reviews: owners/admins write, the super admin moderates, the home page
shows approved ones only."""

import httpx
import pytest

from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_platform_admin import make_staff

REVIEW = {
    "rating": 5,
    "title": "Our back office in an afternoon",
    "body": "We connected our database and the team had a safe admin panel the same day.",
    "display_name": "Youssef L., operations",
    "show_company": True,
}


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client, with_resources=False)


async def test_review_lifecycle(client: httpx.AsyncClient, tenant: Tenant) -> None:
    url = f"/api/v1/organizations/{tenant.org_id}/review"
    assert (await client.put(url, json=REVIEW, headers=tenant.headers["viewer"])).status_code == 403
    assert (
        await client.put(url, json={**REVIEW, "rating": 9}, headers=tenant.headers["owner"])
    ).status_code == 422
    saved = await client.put(url, json=REVIEW, headers=tenant.headers["owner"])
    assert saved.status_code == 200 and saved.json()["status"] == "pending"
    assert (await client.get(url, headers=tenant.headers["owner"])).json()["title"] == REVIEW[
        "title"
    ]

    # Not public until approved.
    public = (await client.get("/api/v1/public/reviews")).json()
    assert public == {"items": [], "count": 0, "average": None}

    sa = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    dev = await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER)
    assert (await client.get("/api/v1/admin/reviews", headers=dev)).status_code == 403
    pending = (
        await client.get("/api/v1/admin/reviews", params={"status": "pending"}, headers=sa)
    ).json()
    assert pending[0]["organization_name"] == "Acme"
    review_id = pending[0]["id"]
    approved = await client.post(
        f"/api/v1/admin/reviews/{review_id}/moderate", json={"status": "approved"}, headers=sa
    )
    assert approved.json()["status"] == "approved"

    public = (await client.get("/api/v1/public/reviews")).json()
    assert public["count"] == 1 and public["average"] == 5.0
    item = public["items"][0]
    assert item["company"] == "Acme" and item["display_name"] == "Youssef L., operations"
    assert "author_email" not in item and "organization_id" not in item

    # Editing sends it back to moderation; hiding the company is respected.
    await client.put(
        url, json={**REVIEW, "show_company": False, "rating": 4}, headers=tenant.headers["owner"]
    )
    assert (await client.get("/api/v1/public/reviews")).json()["count"] == 0
    await client.post(
        f"/api/v1/admin/reviews/{review_id}/moderate", json={"status": "approved"}, headers=sa
    )
    item = (await client.get("/api/v1/public/reviews")).json()["items"][0]
    assert item["company"] is None and item["rating"] == 4

    other = await build_tenant(client, prefix="globex", with_resources=False)
    assert (await client.get(url, headers=other.headers["owner"])).status_code == 404
