"""Two-factor authentication: TOTP, recovery codes, two-step sign-in and policies."""

import httpx
import pytest
from sqlalchemy import select

from app.audit.models import AuditLog, AuditStatus
from app.auth import totp
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.permissions.platform import PlatformRole
from app.users.models import User
from tests.conftest import DEFAULT_PASSWORD, SentEmail, create_org, login, signup
from tests.test_platform_admin import make_staff

# RFC 6238 appendix B: ASCII "12345678901234567890", T=59s -> 94287082 (8 digits).
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_rfc6238_vector_and_window() -> None:
    assert totp.code_at(RFC_SECRET, 59 // 30) == "287082"
    assert totp.verify(RFC_SECRET, "287082", last_step=None, now=59) == 1
    # One step of drift either side, not more.
    assert totp.verify(RFC_SECRET, "287082", last_step=None, now=59 + 30) == 1
    assert totp.verify(RFC_SECRET, "287082", last_step=None, now=59 + 90) is None
    # A code is never accepted twice.
    assert totp.verify(RFC_SECRET, "287082", last_step=1, now=59) is None
    assert totp.verify(RFC_SECRET, "abcdef", last_step=None, now=59) is None


def test_provisioning_uri() -> None:
    uri = totp.provisioning_uri("ABC", "a@example.com", "AAP")
    assert uri.startswith("otpauth://totp/AAP%3Aa%40example.com?secret=ABC")
    assert "issuer=AAP" in uri and "digits=6" in uri


def next_code(secret: str, offset: int = 0) -> str:
    return totp.code_at(secret, totp.current_step() + offset)


async def enable_2fa(client: httpx.AsyncClient, headers: dict[str, str]) -> tuple[str, list[str]]:
    setup = await client.post("/api/v1/auth/2fa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")
    enabled = await client.post(
        "/api/v1/auth/2fa/enable", headers=headers, json={"code": next_code(secret)}
    )
    assert enabled.status_code == 200, enabled.text
    codes = enabled.json()["codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    return secret, codes


async def start_login(client: httpx.AsyncClient, email: str) -> str:
    client.cookies.clear()
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["two_factor_required"] is True and "access_token" not in body
    # No session cookie before the second factor.
    assert not client.cookies.get(get_settings().refresh_cookie_name, path="/api/v1/auth")
    return str(body["challenge"])


async def test_full_two_factor_flow(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    headers = await signup(client, "a@example.com")
    secret, recovery = await enable_2fa(client, headers)
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["two_factor_enabled"] is True
    assert "totp" not in str(me).lower().replace("two_factor", "")
    status = (await client.get("/api/v1/auth/2fa", headers=headers)).json()
    assert status == {"enabled": True, "recovery_codes_left": 10}

    # The secret is stored encrypted, never in clear.
    async with get_sessionmaker()() as db:
        user = await db.scalar(select(User).where(User.email == "a@example.com"))
        assert user and user.totp_secret_encrypted and secret not in user.totp_secret_encrypted

    challenge = await start_login(client, "a@example.com")
    # The code used to turn 2FA on cannot be replayed.
    replay = await client.post(
        "/api/v1/auth/login/2fa", json={"challenge": challenge, "code": next_code(secret)}
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "INVALID_2FA_CODE"
    ok = await client.post(
        "/api/v1/auth/login/2fa", json={"challenge": challenge, "code": next_code(secret, 1)}
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["access_token"]
    assert client.cookies.get(get_settings().refresh_cookie_name, path="/api/v1/auth")

    # A recovery code works once.
    challenge = await start_login(client, "a@example.com")
    first = await client.post(
        "/api/v1/auth/login/2fa", json={"challenge": challenge, "code": recovery[0].upper()}
    )
    assert first.status_code == 200
    challenge = await start_login(client, "a@example.com")
    again = await client.post(
        "/api/v1/auth/login/2fa", json={"challenge": challenge, "code": recovery[0]}
    )
    assert again.status_code == 401
    new_headers = {"Authorization": f"Bearer {first.json()['access_token']}"}
    status = (await client.get("/api/v1/auth/2fa", headers=new_headers)).json()
    assert status["recovery_codes_left"] == 9

    async with get_sessionmaker()() as db:
        rows = (await db.scalars(select(AuditLog).where(AuditLog.action == "auth.login"))).all()
    assert any(
        r.status is AuditStatus.FAILURE and r.details.get("reason") == "invalid_2fa_code"
        for r in rows
    )
    assert any(r.details.get("two_factor") for r in rows)


async def test_challenge_is_not_an_access_token(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    headers = await signup(client, "a@example.com")
    await enable_2fa(client, headers)
    challenge = await start_login(client, "a@example.com")
    as_access = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {challenge}"}
    )
    assert as_access.status_code == 401
    # And an access token is not a challenge.
    token = headers["Authorization"].split()[1]
    bad = await client.post("/api/v1/auth/login/2fa", json={"challenge": token, "code": "123456"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "2FA_CHALLENGE_EXPIRED"


async def test_second_step_is_rate_limited(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_login_per_minute", 100)
    headers = await signup(client, "a@example.com")
    await enable_2fa(client, headers)
    challenge = await start_login(client, "a@example.com")
    statuses = [
        (
            await client.post(
                "/api/v1/auth/login/2fa", json={"challenge": challenge, "code": "000000"}
            )
        ).status_code
        for _ in range(7)
    ]
    assert statuses[:5] == [401] * 5 and 429 in statuses[5:]


async def test_disable_and_regenerate_require_proof(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    headers = await signup(client, "a@example.com")
    secret, _ = await enable_2fa(client, headers)
    # Wrong password: refused, even with a good code.
    bad = await client.post(
        "/api/v1/auth/2fa/disable",
        headers=headers,
        json={"password": "wrong-password", "code": next_code(secret, 1)},
    )
    assert bad.status_code == 401
    regenerated = await client.post(
        "/api/v1/auth/2fa/recovery-codes", headers=headers, json={"code": next_code(secret, 1)}
    )
    assert regenerated.status_code == 200 and len(regenerated.json()["codes"]) == 10
    off = await client.post(
        "/api/v1/auth/2fa/disable",
        headers=headers,
        json={"password": DEFAULT_PASSWORD, "code": regenerated.json()["codes"][0]},
    )
    assert off.status_code == 204
    assert (await client.get("/api/v1/auth/2fa", headers=headers)).json() == {
        "enabled": False,
        "recovery_codes_left": 0,
    }
    # Signing in no longer asks for a code.
    client.cookies.clear()
    plain = await client.post(
        "/api/v1/auth/login", json={"email": "a@example.com", "password": DEFAULT_PASSWORD}
    )
    assert plain.json()["access_token"]


async def test_enable_needs_setup_and_a_valid_code(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    headers = await signup(client, "a@example.com")
    no_setup = await client.post(
        "/api/v1/auth/2fa/enable", headers=headers, json={"code": "123456"}
    )
    assert no_setup.json()["error"]["code"] == "2FA_SETUP_REQUIRED"
    await client.post("/api/v1/auth/2fa/setup", headers=headers)
    wrong = await client.post("/api/v1/auth/2fa/enable", headers=headers, json={"code": "000000"})
    assert wrong.status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()[
        "two_factor_enabled"
    ] is False


async def test_organization_can_require_two_factor(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    owner = await signup(client, "owner@example.com")
    org = await create_org(client, owner)
    org_id = org["id"]
    created = await client.post(
        "/api/v1/projects", headers=owner, json={"organization_id": org_id, "name": "Shop"}
    )
    assert created.status_code == 201
    await signup(client, "member@example.com")
    owner = await login(client, "owner@example.com")
    added = await client.post(
        f"/api/v1/organizations/{org_id}/members",
        headers=owner,
        json={"email": "member@example.com", "role": "viewer"},
    )
    assert added.status_code == 201

    # The owner must protect their own account first, or they'd lock themselves out.
    refused = await client.put(
        f"/api/v1/organizations/{org_id}/security", headers=owner, json={"require_two_factor": True}
    )
    assert refused.status_code == 409
    await enable_2fa(client, owner)
    turned_on = await client.put(
        f"/api/v1/organizations/{org_id}/security", headers=owner, json={"require_two_factor": True}
    )
    assert turned_on.status_code == 200 and turned_on.json()["require_two_factor"] is True

    member = await login(client, "member@example.com")
    # The member still sees the organization (to be told what to do) but can't use it.
    listed = (await client.get("/api/v1/organizations", headers=member)).json()
    assert listed[0]["require_two_factor"] is True
    blocked = await client.get(f"/api/v1/organizations/{org_id}/members", headers=member)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "TWO_FACTOR_REQUIRED"
    projects = await client.get(
        "/api/v1/projects", headers=member, params={"organization_id": org_id}
    )
    assert projects.status_code == 200 and projects.json() == []
    await enable_2fa(client, member)
    allowed = await client.get(f"/api/v1/organizations/{org_id}/members", headers=member)
    assert allowed.status_code == 200
    projects = await client.get(
        "/api/v1/projects", headers=member, params={"organization_id": org_id}
    )
    assert [p["name"] for p in projects.json()] == ["Shop"]


async def test_platform_can_require_two_factor_for_staff(
    client: httpx.AsyncClient, outbox: list[SentEmail], monkeypatch: pytest.MonkeyPatch
) -> None:
    staff = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    assert (await client.get("/api/v1/admin/overview", headers=staff)).status_code == 200
    monkeypatch.setattr(get_settings(), "platform_require_two_factor", True)
    blocked = await client.get("/api/v1/admin/overview", headers=staff)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "TWO_FACTOR_REQUIRED"
    await enable_2fa(client, staff)
    assert (await client.get("/api/v1/admin/overview", headers=staff)).status_code == 200
