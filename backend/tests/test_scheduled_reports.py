"""Scheduled reports: each recipient gets a file read with their own access, audited."""

import csv
import io
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import delete, select

from app.audit.models import AuditLog
from app.core.database import get_sessionmaker, utcnow
from app.organizations.models import OrganizationMember
from app.scheduled_reports.models import ScheduledReport
from app.scheduled_reports.service import compute_next_run, run_due_reports
from app.users.models import User
from tests.conftest import SentEmail, customer_fetchval
from tests.factories import Tenant, build_tenant

MOROCCO = {"filters": [{"field": "country", "operator": "eq", "value": "Morocco"}]}


@dataclass
class ReportMail:
    to: str
    subject: str
    body: str
    attachments: list[tuple[str, bytes, str]]

    def rows(self) -> list[dict[str, str]]:
        _, content, _ = self.attachments[0]
        return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> list[ReportMail]:
    sent: list[ReportMail] = []

    async def fake_send(
        to: str, subject: str, body: str, attachments: list[tuple[str, bytes, str]]
    ) -> bool:
        sent.append(ReportMail(to, subject, body, list(attachments)))
        return True

    monkeypatch.setattr("app.scheduled_reports.service.send_email", fake_send)
    return sent


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def url(t: Tenant, table: str = "users") -> str:
    return f"/api/v1/resources/{t.resources[table]}/reports"


async def member_ids(client: httpx.AsyncClient, t: Tenant) -> dict[str, str]:
    members = (
        await client.get(f"/api/v1/organizations/{t.org_id}/members", headers=t.headers["owner"])
    ).json()
    return {m["email"].split("@")[0]: m["user_id"] for m in members}


def test_compute_next_run() -> None:
    at = datetime(2026, 10, 20, 9, 30, tzinfo=UTC)  # a Tuesday
    assert compute_next_run("daily", 10, None, None, at) == at.replace(hour=10, minute=0)
    assert compute_next_run("daily", 9, None, None, at) == datetime(2026, 10, 21, 9, tzinfo=UTC)
    assert compute_next_run("weekly", 8, 0, None, at) == datetime(2026, 10, 26, 8, tzinfo=UTC)
    assert compute_next_run("weekly", 10, 1, None, at) == datetime(2026, 10, 20, 10, tzinfo=UTC)
    assert compute_next_run("weekly", 9, 1, None, at) == datetime(2026, 10, 27, 9, tzinfo=UTC)
    assert compute_next_run("monthly", 6, None, 28, at) == datetime(2026, 10, 28, 6, tzinfo=UTC)
    assert compute_next_run("monthly", 6, None, 1, at) == datetime(2026, 11, 1, 6, tzinfo=UTC)
    december = datetime(2026, 12, 5, tzinfo=UTC)
    assert compute_next_run("monthly", 0, None, 1, december) == datetime(2027, 1, 1, tzinfo=UTC)


async def test_recipients_must_be_members_who_can_export(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[ReportMail]
) -> None:
    ids = await member_ids(client, tenant)
    base = {"name": "Weekly", "frequency": "weekly", "weekday": 0, "hour": 8, "state": MOROCCO}
    viewer = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={**base, "recipient_ids": [ids["viewer"]]},
    )
    assert viewer.status_code == 400 and viewer.json()["error"]["code"] == "RECIPIENT_CANNOT_EXPORT"
    other = await build_tenant(client, "globex")
    outsider = (await member_ids(client, other))["owner"]
    foreign = await client.post(
        url(tenant), headers=tenant.headers["analyst"], json={**base, "recipient_ids": [outsider]}
    )
    assert foreign.status_code == 400 and foreign.json()["error"]["code"] == "INVALID_RECIPIENTS"
    # Viewers can't export, so they can't schedule reports either.
    denied = await client.post(
        url(tenant),
        headers=tenant.headers["viewer"],
        json={**base, "recipient_ids": [ids["owner"]]},
    )
    assert denied.status_code == 403
    assert (await client.get(url(tenant), headers=tenant.headers["viewer"])).status_code == 403
    # Weekly without a weekday is rejected.
    incomplete = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={**base, "weekday": None, "recipient_ids": [ids["owner"]]},
    )
    assert incomplete.status_code == 422
    # Another company can't see this table's reports.
    assert (await client.get(url(tenant), headers=other.headers["owner"])).status_code == 404


async def test_each_recipient_gets_their_own_access(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[ReportMail]
) -> None:
    ids = await member_ids(client, tenant)
    morocco = int(await customer_fetchval("SELECT count(*) FROM users WHERE country = 'Morocco'"))
    created = await client.post(
        url(tenant),
        headers=tenant.headers["analyst"],
        json={
            "name": "Moroccan users",
            "state": MOROCCO,
            "format": "csv",
            "frequency": "daily",
            "hour": 7,
            "recipient_ids": [ids["analyst"], ids["owner"], ids["analyst"]],
        },
    )
    assert created.status_code == 201, created.text
    report = created.json()
    assert [r["user_id"] for r in report["recipients"]] == [ids["analyst"], ids["owner"]]
    assert report["next_run_at"] and report["mine"]

    sent = await client.post(
        f"{url(tenant)}/{report['id']}/send", headers=tenant.headers["analyst"]
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["last_sent"] == 2 and sent.json()["last_error"] is None
    by_person = {m.to.split("@")[0]: m for m in mails}
    assert set(by_person) == {"analyst", "owner"}
    analyst_rows, owner_rows = by_person["analyst"].rows(), by_person["owner"].rows()
    assert len(analyst_rows) == len(owner_rows) == morocco
    # The sensitive column is masked for the analyst, readable for the owner.
    assert all("***@" in r["Email"] for r in analyst_rows if r["Email"])
    assert not any("***" in r["Email"] for r in owner_rows)

    async with get_sessionmaker()() as db:
        audits = (
            await db.scalars(select(AuditLog).where(AuditLog.action == "scheduled_report.sent"))
        ).all()
    assert {a.details["recipient_user_id"] for a in audits} == {ids["analyst"], ids["owner"]}
    assert all(a.details["manual"] for a in audits)

    # Other members don't see the analyst's report; owners do.
    assert (await client.get(url(tenant), headers=tenant.headers["developer"])).json() == []
    assert len((await client.get(url(tenant), headers=tenant.headers["owner"])).json()) == 1
    assert (
        await client.post(f"{url(tenant)}/{report['id']}/send", headers=tenant.headers["developer"])
    ).status_code == 404


async def test_worker_sends_due_reports_and_skips_people_who_left(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[ReportMail]
) -> None:
    ids = await member_ids(client, tenant)
    created = await client.post(
        url(tenant),
        headers=tenant.headers["owner"],
        json={
            "name": "Monthly",
            "format": "xlsx",
            "frequency": "monthly",
            "day_of_month": 1,
            "hour": 6,
            "recipient_ids": [ids["owner"], ids["developer"]],
        },
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]
    async with get_sessionmaker()() as db:
        assert await run_due_reports(db, utcnow()) == 0
        # The developer leaves the company.
        developer = await db.scalar(select(User).where(User.email == "developer@acme.example.com"))
        assert developer is not None
        await db.execute(
            delete(OrganizationMember).where(OrganizationMember.user_id == developer.id)
        )
        await db.commit()
    later = utcnow() + timedelta(days=32)
    async with get_sessionmaker()() as db:
        assert await run_due_reports(db, later) == 1
    assert [m.to for m in mails] == ["owner@acme.example.com"]
    assert mails[0].attachments[0][0].endswith(".xlsx")
    async with get_sessionmaker()() as db:
        report = await db.get(ScheduledReport, report_id)
        assert report is not None and report.last_sent == 1
        assert "no longer a member" in (report.last_error or "")
        assert report.next_run_at > later
        # Already sent for this period: running again does nothing.
        assert await run_due_reports(db, later) == 0
        skipped = await db.scalar(
            select(AuditLog).where(AuditLog.action == "scheduled_report.skipped")
        )
        assert skipped is not None and skipped.details["recipient_user_id"] == ids["developer"]


async def test_pause_update_and_delete(
    client: httpx.AsyncClient, tenant: Tenant, mails: list[ReportMail]
) -> None:
    ids = await member_ids(client, tenant)
    report = (
        await client.post(
            url(tenant),
            headers=tenant.headers["analyst"],
            json={"name": "R", "frequency": "daily", "hour": 1, "recipient_ids": [ids["analyst"]]},
        )
    ).json()
    target = f"{url(tenant)}/{report['id']}"
    paused = await client.patch(target, headers=tenant.headers["analyst"], json={"enabled": False})
    assert paused.json()["enabled"] is False
    async with get_sessionmaker()() as db:
        assert await run_due_reports(db, utcnow() + timedelta(days=3)) == 0
    changed = await client.patch(
        target,
        headers=tenant.headers["analyst"],
        json={"schedule": {"frequency": "weekly", "weekday": 4, "hour": 9}},
    )
    assert changed.json()["weekday"] == 4 and changed.json()["frequency"] == "weekly"
    bad = await client.patch(
        target, headers=tenant.headers["analyst"], json={"recipient_ids": [ids["viewer"]]}
    )
    assert bad.status_code == 400
    assert (await client.delete(target, headers=tenant.headers["analyst"])).status_code == 204
    assert mails == []


async def test_email_carries_the_attachment(monkeypatch: pytest.MonkeyPatch) -> None:
    from email.message import EmailMessage

    from app.core import email
    from app.core.config import get_settings

    captured: list[EmailMessage] = []

    async def fake_send(message: EmailMessage, **_: object) -> None:
        captured.append(message)

    monkeypatch.setattr(email.aiosmtplib, "send", fake_send)
    monkeypatch.setattr(get_settings(), "email_backend", "smtp")
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert await email.send_email("a@example.com", "Report", "Hi", [("r.xlsx", b"PK\x03", xlsx)])
    parts = list(captured[0].iter_attachments())
    assert [p.get_filename() for p in parts] == ["r.xlsx"]
    assert parts[0].get_content_type() == xlsx and parts[0].get_content() == b"PK\x03"
