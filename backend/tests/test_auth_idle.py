"""Inactivity sign-out: a session idle longer than the limit is not renewed."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app.audit.models import AuditLog
from app.auth.models import AuthSession
from app.core.config import get_settings
from app.core.database import get_sessionmaker, utcnow
from tests.conftest import SentEmail, signup


async def _set_last_used(minutes_ago: int) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(
            update(AuthSession).values(last_used_at=utcnow() - timedelta(minutes=minutes_ago))
        )
        await db.commit()


async def _session() -> AuthSession:
    async with get_sessionmaker()() as db:
        row = await db.scalar(select(AuthSession))
        assert row is not None
        return row


async def test_token_responses_announce_the_idle_limit(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await signup(client, "a@example.com")
    refreshed = await client.post("/api/v1/auth/refresh", json={"idle_seconds": 0})
    assert refreshed.status_code == 200
    assert refreshed.json()["idle_timeout_seconds"] == 30 * 60


async def test_background_refresh_does_not_count_as_activity(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await signup(client, "a@example.com")
    # Last real use 20 minutes ago; the tab polls meanwhile: idle time reported, not reset.
    await _set_last_used(20)
    ok = await client.post("/api/v1/auth/refresh", json={"idle_seconds": 20 * 60})
    assert ok.status_code == 200
    last_used = (await _session()).last_used_at
    assert last_used is not None
    assert utcnow() - last_used >= timedelta(minutes=19)

    # Still away 11 minutes later: past the 30-minute limit, the session ends.
    await _set_last_used(31)
    idle = await client.post("/api/v1/auth/refresh", json={"idle_seconds": 31 * 60})
    assert idle.status_code == 401
    assert idle.json()["error"]["code"] == "SESSION_IDLE"
    assert (await _session()).revoked_at is not None
    # The access token issued earlier is now refused too.
    headers = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    async with get_sessionmaker()() as db:
        actions = [a.action for a in await db.scalars(select(AuditLog))]
    assert "auth.session_idle_timeout" in actions


async def test_activity_keeps_the_session_alive(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await signup(client, "a@example.com")
    await _set_last_used(25)
    # The person used the app a minute ago: last activity moves forward.
    response = await client.post("/api/v1/auth/refresh", json={"idle_seconds": 60})
    assert response.status_code == 200
    last_used = (await _session()).last_used_at
    assert last_used is not None and utcnow() - last_used < timedelta(minutes=2)


async def test_reported_idle_time_never_moves_activity_backwards(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await signup(client, "a@example.com")
    before = (await _session()).last_used_at
    # Another tab reports an older activity time: the newer one is kept.
    assert (
        await client.post("/api/v1/auth/refresh", json={"idle_seconds": 10 * 60})
    ).status_code == 200
    assert (await _session()).last_used_at == before


async def test_session_idle_past_the_limit_is_refused_without_a_body(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await signup(client, "a@example.com")
    await _set_last_used(45)
    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_IDLE"


async def test_limit_can_be_disabled(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "session_idle_timeout_minutes", 0)
    await signup(client, "a@example.com")
    await _set_last_used(600)
    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    assert response.json()["idle_timeout_seconds"] == 0


async def test_idle_seconds_is_validated(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await signup(client, "a@example.com")
    response = await client.post("/api/v1/auth/refresh", json={"idle_seconds": -5})
    assert response.status_code == 422
