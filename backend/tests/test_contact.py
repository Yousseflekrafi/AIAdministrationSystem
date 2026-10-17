"""Public contact form: delivery, honeypot, validation and rate limiting."""

from dataclasses import dataclass

import httpx
import pytest

VALID = {
    "name": "Salma Idrissi",
    "email": "salma@company.example.com",
    "company": "Company",
    "topic": "sales",
    "message": "We would like a demo for our PostgreSQL back office.",
}


@dataclass
class Sent:
    to: str
    subject: str
    body: str


@pytest.fixture
def contact_outbox(monkeypatch: pytest.MonkeyPatch) -> list[Sent]:
    sent: list[Sent] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(Sent(to, subject, body))
        return True

    monkeypatch.setattr("app.contact.router.send_email", fake_send)
    monkeypatch.setattr("app.contact.admin_router.send_email", fake_send)
    return sent


async def test_contact_message_is_emailed(
    client: httpx.AsyncClient, contact_outbox: list[Sent]
) -> None:
    response = await client.post("/api/v1/contact", json=VALID)
    assert response.status_code == 202
    assert response.json() == {"received": True}
    assert len(contact_outbox) == 2
    mail, ack = contact_outbox
    assert mail.to == "contact@aap.example.com"
    assert "sales" in mail.subject and "Salma Idrissi" in mail.subject
    assert "salma@company.example.com" in mail.body and VALID["message"] in mail.body
    # The sender's acknowledgment is fixed text: nothing they typed is echoed back.
    assert ack.to == "salma@company.example.com"
    assert VALID["message"] not in ack.body and "Salma" not in ack.body


async def test_honeypot_is_accepted_but_not_sent(
    client: httpx.AsyncClient, contact_outbox: list[Sent]
) -> None:
    response = await client.post("/api/v1/contact", json={**VALID, "website": "http://spam"})
    assert response.status_code == 202
    assert contact_outbox == []


@pytest.mark.parametrize(
    "override",
    [
        {"name": "Evil\r\nBcc: victim@example.com"},
        {"company": "Acme\nX-Header: 1"},
        {"email": "not-an-email"},
        {"topic": "hacking"},
        {"message": "short"},
        {"message": "x" * 5001},
    ],
)
async def test_invalid_payloads_are_rejected(
    client: httpx.AsyncClient, contact_outbox: list[Sent], override: dict[str, str]
) -> None:
    response = await client.post("/api/v1/contact", json={**VALID, **override})
    assert response.status_code == 422
    assert contact_outbox == []


async def test_contact_is_rate_limited_per_ip(
    client: httpx.AsyncClient, contact_outbox: list[Sent]
) -> None:
    for _ in range(5):
        assert (await client.post("/api/v1/contact", json=VALID)).status_code == 202
    response = await client.post("/api/v1/contact", json=VALID)
    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert len(contact_outbox) == 10  # notification + acknowledgment each


async def _staff(client: httpx.AsyncClient) -> dict[str, dict[str, str]]:
    from app.permissions.platform import PlatformRole
    from tests.test_platform_admin import make_staff

    return {
        "super": await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN),
        "dev": await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER),
    }


async def test_inbox_lists_stats_and_replies_by_email(
    client: httpx.AsyncClient, contact_outbox: list[Sent]
) -> None:
    staff = await _staff(client)
    assert (await client.post("/api/v1/contact", json=VALID)).status_code == 202
    support = {**VALID, "topic": "support", "email": "omar@shop.example.com", "name": "Omar"}
    assert (await client.post("/api/v1/contact", json=support)).status_code == 202

    page = (await client.get("/api/v1/admin/contact-messages", headers=staff["super"])).json()
    assert page["total"] == 2
    first = page["items"][0]  # newest first
    assert first["email"] == "omar@shop.example.com" and first["status"] == "new"
    assert first["read_at"] is None and first["message"] == VALID["message"]

    filtered = await client.get(
        "/api/v1/admin/contact-messages", params={"topic": "sales"}, headers=staff["super"]
    )
    assert [i["name"] for i in filtered.json()["items"]] == ["Salma Idrissi"]
    searched = await client.get(
        "/api/v1/admin/contact-messages", params={"search": "shop.example"}, headers=staff["super"]
    )
    assert searched.json()["total"] == 1

    stats = (
        await client.get("/api/v1/admin/contact-messages/stats", headers=staff["super"])
    ).json()
    assert stats["unread"] == 2 and stats["open"] == 2
    assert sum(d["count"] for d in stats["received"]) == 2
    assert {t["name"] for t in stats["by_topic"]} == {"sales", "support"}

    detail = (
        await client.get(f"/api/v1/admin/contact-messages/{first['id']}", headers=staff["super"])
    ).json()
    assert detail["read_at"] is not None and detail["replies"] == []

    contact_outbox.clear()
    r = await client.post(
        f"/api/v1/admin/contact-messages/{first['id']}/reply",
        json={"body": "Thanks Omar, we will set up a demo next week."},
        headers=staff["super"],
    )
    assert r.status_code == 200, r.text
    replied = r.json()
    assert replied["status"] == "replied" and replied["replied_at"] is not None
    assert replied["replies"][0]["body"].startswith("Thanks Omar")
    assert replied["replies"][0]["delivered"] is True
    assert replied["replies"][0]["author_name"] == "superadmin"
    (email,) = contact_outbox
    assert email.to == "omar@shop.example.com" and email.subject == "Re: your message to AAP"
    assert "Thanks Omar" in email.body and f"> {VALID['message']}" in email.body

    stats = (
        await client.get("/api/v1/admin/contact-messages/stats", headers=staff["super"])
    ).json()
    assert stats["open"] == 1 and stats["avg_first_reply_hours"] is not None

    archived = await client.patch(
        f"/api/v1/admin/contact-messages/{first['id']}",
        json={"status": "archived"},
        headers=staff["super"],
    )
    assert archived.json()["status"] == "archived"


async def test_inbox_is_super_admin_only(
    client: httpx.AsyncClient, contact_outbox: list[Sent]
) -> None:
    from tests.conftest import signup

    staff = await _staff(client)
    customer = await signup(client, "owner@acme.example.com")
    for headers, expected in ((staff["dev"], 403), (customer, 403), ({}, 401)):
        r = await client.get("/api/v1/admin/contact-messages", headers=headers)
        assert r.status_code == expected
        r = await client.get("/api/v1/admin/contact-messages/stats", headers=headers)
        assert r.status_code == expected
