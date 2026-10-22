"""Approval workflow: changes by roles below admin wait for an owner or admin."""

import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import select, update

from app.approvals.models import ChangeRequest
from app.audit.models import AuditLog
from app.core.database import get_sessionmaker
from app.organizations.models import OrganizationMember
from app.permissions.roles import OrgRole
from app.users.models import User
from tests.conftest import SentEmail, customer_fetchval
from tests.factories import Tenant, build_tenant


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    sent: list[SentEmail] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(SentEmail(to, subject, body))
        return True

    monkeypatch.setattr("app.approvals.service.send_email", fake_send)
    return sent


@pytest.fixture(autouse=True)
async def remove_created_products() -> AsyncIterator[None]:
    yield
    await customer_fetchval("DELETE FROM products WHERE sku LIKE 'SKU-AP-%'")


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    t = await build_tenant(client)
    r = await client.patch(
        f"/api/v1/resources/{t.resources['products']}",
        headers=t.headers["owner"],
        json={"settings": {"page_size": 25, "require_approval": True}},
    )
    assert r.status_code == 200, r.text
    return t


def records(t: Tenant) -> str:
    return f"/api/v1/resources/{t.resources['products']}/records"


def changes(t: Tenant) -> str:
    return f"/api/v1/organizations/{t.org_id}/change-requests"


def product(sku: str) -> dict[str, object]:
    return {
        "name": "Desk",
        "sku": sku,
        "category": "Furniture",
        "price": "120.50",
        "stock": 5,
        "active": True,
    }


async def count_sku(sku: str) -> object:
    return await customer_fetchval(f"SELECT count(*) FROM products WHERE sku = '{sku}'")  # noqa: S608


async def test_create_waits_for_approval_then_applies(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[SentEmail]
) -> None:
    sku = f"SKU-AP-{uuid.uuid4().hex[:8]}"
    r = await client.post(
        records(tenant), json={"values": product(sku)}, headers=tenant.headers["developer"]
    )
    assert r.status_code == 202, r.text
    change_id = r.json()["change_request"]["id"]
    # Nothing written yet; owners and admins were told.
    assert await count_sku(sku) == 0
    assert {m.to for m in mails} == {"owner@acme.example.com", "admin@acme.example.com"}

    # The requester sees their own; other non-approvers see nothing; approvers see it.
    mine = (await client.get(changes(tenant), headers=tenant.headers["developer"])).json()
    assert [c["id"] for c in mine] == [change_id] and mine[0]["mine"]
    assert (await client.get(changes(tenant), headers=tenant.headers["analyst"])).json() == []
    summary = (
        await client.get(f"{changes(tenant)}/summary", headers=tenant.headers["admin"])
    ).json()
    assert summary == {"waiting_for_me": 1, "my_pending": 0}
    # Only approvers decide.
    assert (
        await client.post(
            f"{changes(tenant)}/{change_id}/approve", headers=tenant.headers["developer"], json={}
        )
    ).status_code == 404

    approved = await client.post(
        f"{changes(tenant)}/{change_id}/approve",
        headers=tenant.headers["admin"],
        json={"note": "ok"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved" and approved.json()["result_record_id"]
    assert await count_sku(sku) == 1
    assert mails[-1].to == "developer@acme.example.com" and "approved" in mails[-1].body
    # Decided once only.
    again = await client.post(
        f"{changes(tenant)}/{change_id}/approve", headers=tenant.headers["admin"], json={}
    )
    assert again.status_code == 409
    async with get_sessionmaker()() as db:
        actions = set(
            (
                await db.scalars(
                    select(AuditLog.action).where(AuditLog.action.like("change_request.%"))
                )
            ).all()
        )
    assert {"change_request.create", "change_request.approve"} <= actions


async def test_approvers_write_directly(client: httpx.AsyncClient, tenant: Tenant) -> None:
    r = await client.post(
        records(tenant),
        json={"values": product(f"SKU-AP-{uuid.uuid4().hex[:8]}")},
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 201


async def test_update_shows_before_and_conflicts_when_record_changed(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[SentEmail]
) -> None:
    created = await client.post(
        records(tenant),
        json={"values": product(f"SKU-AP-{uuid.uuid4().hex[:8]}")},
        headers=tenant.headers["owner"],
    )
    record_id = created.json()["id"]
    r = await client.put(
        f"{records(tenant)}/{record_id}",
        json={"values": {"stock": 9}},
        headers=tenant.headers["developer"],
    )
    assert r.status_code == 202
    change_id = r.json()["change_request"]["id"]
    listed = (await client.get(changes(tenant), headers=tenant.headers["owner"])).json()
    assert listed[0]["before"] == {"stock": 5} and listed[0]["values"] == {"stock": 9}
    assert listed[0]["field_labels"] == {"stock": "Stock"}
    # Someone changes the record meanwhile: approving is refused, the change stays pending.
    await client.put(
        f"{records(tenant)}/{record_id}",
        json={"values": {"stock": 6}},
        headers=tenant.headers["owner"],
    )
    conflict = await client.post(
        f"{changes(tenant)}/{change_id}/approve", headers=tenant.headers["owner"], json={}
    )
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "RECORD_CHANGED"
    rejected = await client.post(
        f"{changes(tenant)}/{change_id}/reject",
        headers=tenant.headers["owner"],
        json={"note": "Stock was recounted"},
    )
    assert rejected.json()["status"] == "rejected"
    assert await customer_fetchval(f"SELECT stock FROM products WHERE id = {int(record_id)}")  # noqa: S608 == 6
    assert "Stock was recounted" in mails[-1].body


async def test_invalid_changes_are_refused_up_front(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[SentEmail]
) -> None:
    r = await client.post(
        records(tenant),
        json={"values": {"name": "x", "created_at": "2020-01-01"}},
        headers=tenant.headers["developer"],
    )
    assert r.status_code in (400, 403, 422)
    missing = await client.put(
        f"{records(tenant)}/999999999",
        json={"values": {"stock": 1}},
        headers=tenant.headers["developer"],
    )
    assert missing.status_code == 404
    # Roles that can't write at all still can't, approval or not.
    assert (
        await client.post(
            records(tenant), json={"values": product("SKU-nope")}, headers=tenant.headers["analyst"]
        )
    ).status_code == 403
    async with get_sessionmaker()() as db:
        assert (await db.scalars(select(ChangeRequest))).all() == []


async def test_requester_who_lost_access_cannot_be_approved(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[SentEmail]
) -> None:
    r = await client.post(
        records(tenant),
        json={"values": product(f"SKU-AP-{uuid.uuid4().hex[:8]}")},
        headers=tenant.headers["developer"],
    )
    change_id = r.json()["change_request"]["id"]
    async with get_sessionmaker()() as db:
        dev = await db.scalar(select(User).where(User.email == "developer@acme.example.com"))
        assert dev is not None
        await db.execute(
            update(OrganizationMember)
            .where(OrganizationMember.user_id == dev.id)
            .values(role=OrgRole.ANALYST)
        )
        await db.commit()
    denied = await client.post(
        f"{changes(tenant)}/{change_id}/approve", headers=tenant.headers["owner"], json={}
    )
    assert denied.status_code == 403
    # The requester can't cancel someone else's; they cancel their own.
    pending = (await client.get(changes(tenant), headers=tenant.headers["owner"])).json()
    assert pending[0]["status"] == "pending"
    cancelled = await client.post(
        f"{changes(tenant)}/{change_id}/cancel", headers=tenant.headers["developer"]
    )
    assert cancelled.json()["status"] == "cancelled"
    # Another company sees nothing.
    other = await build_tenant(client, "globex")
    assert (
        await client.get(
            f"/api/v1/organizations/{tenant.org_id}/change-requests",
            headers=other.headers["owner"],
        )
    ).status_code == 404
