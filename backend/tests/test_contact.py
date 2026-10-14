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
    return sent


async def test_contact_message_is_emailed(
    client: httpx.AsyncClient, contact_outbox: list[Sent]
) -> None:
    response = await client.post("/api/v1/contact", json=VALID)
    assert response.status_code == 202
    assert response.json() == {"received": True}
    assert len(contact_outbox) == 1
    mail = contact_outbox[0]
    assert mail.to == "contact@aap.example.com"
    assert "sales" in mail.subject and "Salma Idrissi" in mail.subject
    assert "salma@company.example.com" in mail.body and VALID["message"] in mail.body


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
    assert len(contact_outbox) == 5
