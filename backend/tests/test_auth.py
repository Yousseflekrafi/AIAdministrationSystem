import httpx
import pytest
from sqlalchemy import select

from app.audit.models import AuditLog, AuditStatus
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from tests.conftest import DEFAULT_PASSWORD, SentEmail, login, register, signup

COOKIE = get_settings().refresh_cookie_name


async def audit_actions() -> list[tuple[str, AuditStatus]]:
    async with get_sessionmaker()() as db:
        rows = await db.scalars(select(AuditLog).order_by(AuditLog.created_at))
        return [(r.action, r.status) for r in rows]


async def test_register_normalizes_email_and_hides_password(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    user = await register(client, "  Alice@Example.COM ")
    assert user["email"] == "alice@example.com"
    assert user["email_verified"] is False
    assert "password" not in str(user) and "password_hash" not in user
    assert len(outbox) == 1 and outbox[0].to == "alice@example.com"


async def test_register_rejects_duplicates_and_weak_passwords(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "bob@example.com")
    dup = await client.post(
        "/api/v1/auth/register",
        json={"email": "BOB@example.com", "full_name": "Bob", "password": DEFAULT_PASSWORD},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_TAKEN"

    weak = await client.post(
        "/api/v1/auth/register",
        json={"email": "c@example.com", "full_name": "C", "password": "short"},
    )
    assert weak.status_code == 422


async def test_login_sets_httponly_refresh_cookie(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "a@example.com")
    response = await client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "a@example.com"
    cookie = response.headers["set-cookie"]
    assert f"{COOKIE}=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api/v1/auth" in cookie
    assert body["access_token"] not in cookie


async def test_login_failures_are_uniform_and_audited(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "a@example.com")
    wrong_pw = await client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": "nope-nope-nope"}
    )
    unknown = await client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"}
    )
    assert wrong_pw.status_code == unknown.status_code == 401
    assert (
        wrong_pw.json()["error"]["code"] == unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    )
    assert wrong_pw.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert (await audit_actions()).count(("auth.login", AuditStatus.FAILURE)) == 2


async def test_login_is_rate_limited_per_ip(client: httpx.AsyncClient) -> None:
    limit = get_settings().rate_limit_login_per_minute
    for _ in range(limit):
        r = await client.post(
            "/api/v1/auth/login", json={"email": "x@example.com", "password": "whatever-123"}
        )
        assert r.status_code == 401
    blocked = await client.post(
        "/api/v1/auth/login", json={"email": "x@example.com", "password": "whatever-123"}
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert int(blocked.headers["retry-after"]) >= 1


async def test_me_requires_valid_token(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (
        await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    ).status_code == 401
    headers = await signup(client, "a@example.com")
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "a@example.com"


async def test_refresh_rotates_token_and_detects_reuse(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "a@example.com")
    await login(client, "a@example.com")
    first_cookie = client.cookies.get(COOKIE, path="/api/v1/auth")
    assert first_cookie

    refreshed = await client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    second_cookie = client.cookies.get(COOKIE, path="/api/v1/auth")
    assert second_cookie and second_cookie != first_cookie
    new_headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200

    # Replaying the rotated-out token (as an attacker would) revokes the session.
    client.cookies.clear()
    client.cookies.set(COOKIE, first_cookie, path="/api/v1/auth")
    replay = await client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 401
    client.cookies.clear()
    client.cookies.set(COOKIE, second_cookie, path="/api/v1/auth")
    legit = await client.post("/api/v1/auth/refresh")
    assert legit.status_code == 401
    assert ("auth.refresh_token_reuse", AuditStatus.DENIED) in await audit_actions()


async def test_refresh_without_cookie_fails(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_EXPIRED"


async def test_logout_revokes_session(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    headers = await signup(client, "a@example.com")
    response = await client.post("/api/v1/auth/logout")
    assert response.status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_sessions_can_be_listed_and_revoked(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "a@example.com")
    headers_a = await login(client, "a@example.com")
    headers_b = await login(client, "a@example.com")
    sessions = (await client.get("/api/v1/auth/sessions", headers=headers_b)).json()
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])
    assert (
        await client.delete(f"/api/v1/auth/sessions/{other['id']}", headers=headers_b)
    ).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers_a)).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=headers_b)).status_code == 200


async def test_cannot_revoke_another_users_session(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    headers_a = await signup(client, "a@example.com")
    headers_b = await signup(client, "b@example.com")
    session_a = (await client.get("/api/v1/auth/sessions", headers=headers_a)).json()[0]["id"]
    response = await client.delete(f"/api/v1/auth/sessions/{session_a}", headers=headers_b)
    assert response.status_code == 404
    assert (await client.get("/api/v1/auth/me", headers=headers_a)).status_code == 200


async def test_email_verification_flow(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    await register(client, "a@example.com")
    token = outbox[-1].token()
    response = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert response.status_code == 200
    headers = await login(client, "a@example.com")
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["email_verified"] is True
    # Single use
    again = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "INVALID_TOKEN"


async def test_resend_verification_invalidates_previous_token(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "a@example.com")
    old = outbox[-1].token()
    assert (
        await client.post("/api/v1/auth/resend-verification", json={"email": "a@example.com"})
    ).status_code == 202
    new = outbox[-1].token()
    assert (await client.post("/api/v1/auth/verify-email", json={"token": old})).status_code == 400
    assert (await client.post("/api/v1/auth/verify-email", json={"token": new})).status_code == 200


async def test_password_reset_flow(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    headers = await signup(client, "a@example.com")
    known = await client.post("/api/v1/auth/forgot-password", json={"email": "a@example.com"})
    unknown = await client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()  # no account enumeration
    assert [m.to for m in outbox].count("ghost@example.com") == 0

    token = outbox[-1].token()
    reset = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "a-brand-new-password"}
    )
    assert reset.status_code == 200
    assert (
        await client.get("/api/v1/auth/me", headers=headers)
    ).status_code == 401  # sessions revoked
    old = await client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": DEFAULT_PASSWORD}
    )
    assert old.status_code == 401
    await login(client, "a@example.com", "a-brand-new-password")
    reuse = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "another-password-1"}
    )
    assert reuse.status_code == 400


@pytest.mark.parametrize("token", ["x" * 16, "definitely-not-a-real-token-value"])
async def test_reset_password_rejects_unknown_tokens(client: httpx.AsyncClient, token: str) -> None:
    response = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "a-brand-new-password"}
    )
    assert response.status_code == 400


async def test_change_password_revokes_other_sessions(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    await register(client, "a@example.com")
    other = await login(client, "a@example.com")
    current = await login(client, "a@example.com")
    bad = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong-password", "new_password": "a-brand-new-password"},
        headers=current,
    )
    assert bad.status_code == 401
    ok = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": DEFAULT_PASSWORD, "new_password": "a-brand-new-password"},
        headers=current,
    )
    assert ok.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=current)).status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=other)).status_code == 401


async def test_require_verified_email(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "require_verified_email", True)
    await register(client, "a@example.com")
    response = await client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"
