"""Data alerts: checked as their creator through the permission engine, by the worker."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import delete, select, update

from app import worker
from app.core.database import get_sessionmaker, utcnow
from app.data_alerts.models import DataAlert
from app.data_alerts.service import run_due_alerts
from app.organizations.models import OrganizationMember
from app.users.models import User
from tests.conftest import SentEmail, customer_fetchval
from tests.factories import Tenant, build_tenant

MOROCCO = [{"field": "country", "operator": "eq", "value": "Morocco"}]


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    sent: list[SentEmail] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(SentEmail(to, subject, body))
        return True

    monkeypatch.setattr("app.data_alerts.service.send_email", fake_send)
    return sent


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def url(t: Tenant, table: str = "users") -> str:
    return f"/api/v1/resources/{t.resources[table]}/alerts"


async def run_later(minutes: int = 120) -> int:
    async with get_sessionmaker()() as db:
        return await run_due_alerts(db, utcnow() + timedelta(minutes=minutes))


async def test_alert_lifecycle(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[SentEmail]
) -> None:
    morocco = int(await customer_fetchval("SELECT count(*) FROM users WHERE country = 'Morocco'"))
    created = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={
            "name": "Many Moroccan users",
            "filters": MOROCCO,
            "comparison": "gt",
            "threshold": morocco + 1000,
            "check_every_minutes": 15,
        },
    )
    assert created.status_code == 201, created.text
    alert = created.json()
    assert alert["last_value"] == morocco and alert["triggered"] is False and alert["mine"]

    # Not due yet: nothing runs.
    async with get_sessionmaker()() as db:
        assert await run_due_alerts(db, utcnow()) == 0
    assert await run_later() == 1 and mails == []

    # The condition becomes true: one email, with counts and a link, no row values.
    lowered = await client.patch(
        f"{url(tenant)}/{alert['id']}", headers=tenant.headers["analyst"], json={"threshold": 0}
    )
    assert lowered.json()["triggered"] is True  # already true: no email for the change itself
    async with get_sessionmaker()() as db:
        await db.execute(update(DataAlert).values(triggered=False))
        await db.commit()
    await run_later(240)
    assert len(mails) == 1
    assert mails[0].to == "analyst@acme.example.com"
    assert "Many Moroccan users" in mails[0].subject
    assert f"{morocco} matching records" in mails[0].body
    assert f"/app/data/{tenant.resources['users']}" in mails[0].body
    # Still true at the next check: no second email (it re-arms once false again).
    await run_later(360)
    assert len(mails) == 1

    # Only the creator (and owners/admins) see it.
    assert (await client.get(url(tenant), headers=tenant.headers["viewer"])).json() == []
    everyone = (await client.get(url(tenant), headers=tenant.headers["owner"])).json()
    assert everyone[0]["created_by_name"] and everyone[0]["mine"] is False
    other = await client.delete(f"{url(tenant)}/{alert['id']}", headers=tenant.headers["viewer"])
    assert other.status_code == 404
    gone = await client.delete(f"{url(tenant)}/{alert['id']}", headers=tenant.headers["analyst"])
    assert gone.status_code == 204


async def test_filters_respect_the_creators_access(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    body = {"name": "x", "comparison": "gt", "threshold": 1}
    hidden = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={
            **body,
            "filters": [{"field": "created_at", "operator": "gt", "value": "2020-01-01"}],
        },
    )
    assert hidden.status_code in (400, 403, 404, 422)
    bad_interval = await client.post(
        url(tenant), headers=tenant.headers["analyst"], json={**body, "check_every_minutes": 1}
    )
    assert bad_interval.status_code == 422
    # Embedded visitors and anonymous callers have no alerts.
    assert (await client.get(url(tenant))).status_code == 401


async def test_lost_access_stops_the_alert(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[SentEmail]
) -> None:
    created = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={"name": "Any user", "comparison": "gte", "threshold": 0},
    )
    alert_id = created.json()["id"]
    async with get_sessionmaker()() as db:
        user = await db.scalar(select(User).where(User.email == "analyst@acme.example.com"))
        assert user is not None
        await db.execute(delete(OrganizationMember).where(OrganizationMember.user_id == user.id))
        await db.execute(update(DataAlert).values(triggered=False))
        await db.commit()
    await run_later()
    async with get_sessionmaker()() as db:
        alert = await db.get(DataAlert, alert_id)
        assert alert is not None and "no longer a member" in (alert.last_error or "")
    assert mails == []


async def test_worker_runs_each_minute_once(
    client: httpx.AsyncClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[int] = []

    async def job(_: object) -> int:
        ran.append(1)
        return 1

    monkeypatch.setattr(worker, "JOBS", {"test": job})
    assert await worker.tick() == {"test": 1}

    async def broken(_: object) -> int:
        raise RuntimeError("boom")

    monkeypatch.setattr(worker, "JOBS", {"broken": broken, "test": job})
    assert await worker.tick() == {"broken": -1, "test": 1}

    # Two workers: the Redis lock lets one of them run the minute's jobs.
    from app.core.redis import get_redis

    redis = get_redis()
    first = await redis.set(worker.LOCK_KEY, "1", nx=True, ex=55)
    second = await redis.set(worker.LOCK_KEY, "1", nx=True, ex=55)
    assert first and not second
