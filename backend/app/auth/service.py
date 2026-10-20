"""Authentication use cases: registration, login, token rotation, email flows."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.auth import two_factor
from app.auth.models import AuthSession, AuthToken, AuthTokenPurpose
from app.core.client_info import ClientInfo
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.email import send_email
from app.core.exceptions import AppError, AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.users.models import User


class InvalidCredentialsError(AuthenticationError):
    code = "INVALID_CREDENTIALS"
    message = "Invalid email or password."


class InvalidTokenError(AppError):
    code = "INVALID_TOKEN"
    message = "This link is invalid or has expired."


@dataclass(frozen=True)
class TwoFactorChallenge:
    """Password accepted; the session is issued after the second factor."""

    token: str


@dataclass(frozen=True)
class IssuedTokens:
    user: User
    session: AuthSession
    access_token: str
    access_expires_at: datetime
    refresh_token: str


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == email.lower()))


async def register_user(
    db: AsyncSession, *, email: str, full_name: str, password: str, client: ClientInfo
) -> User:
    if await get_user_by_email(db, email):
        raise ConflictError("An account with this email already exists.", code="EMAIL_TAKEN")
    user = User(email=email.lower(), full_name=full_name, password_hash=hash_password(password))
    db.add(user)
    await db.flush()
    record_audit(
        db, action="auth.register", status=AuditStatus.SUCCESS, actor_user_id=user.id, client=client
    )
    raw = await _create_auth_token(db, user, AuthTokenPurpose.EMAIL_VERIFICATION)
    await db.commit()
    await _send_verification_email(user, raw)
    return user


async def authenticate(
    db: AsyncSession, *, email: str, password: str, client: ClientInfo
) -> IssuedTokens | TwoFactorChallenge:
    settings = get_settings()
    user = await get_user_by_email(db, email)
    # verify_password runs a full Argon2 verification even for unknown users,
    # so response timing does not reveal whether the account exists.
    valid = verify_password(password, user.password_hash if user else None)
    if not user or not valid or not user.is_active or user.deleted_at is not None:
        await record_audit_now(
            db,
            action="auth.login",
            status=AuditStatus.FAILURE,
            actor_user_id=user.id if user else None,
            client=client,
            details={"reason": "invalid_credentials" if not user or not valid else "inactive"},
        )
        raise InvalidCredentialsError()
    if settings.require_verified_email and not user.email_verified:
        raise AuthenticationError(
            "Please verify your email address first.", code="EMAIL_NOT_VERIFIED"
        )

    if user.password_hash and password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    if user.two_factor_enabled:
        await db.commit()
        return TwoFactorChallenge(two_factor.create_challenge(user))
    user.last_login_at = utcnow()
    tokens = _issue_session(db, user, client)
    record_audit(
        db, action="auth.login", status=AuditStatus.SUCCESS, actor_user_id=user.id, client=client
    )
    await db.commit()
    return tokens


async def complete_two_factor_login(
    db: AsyncSession, *, challenge: str, code: str, client: ClientInfo
) -> IssuedTokens:
    """Second step of sign-in: an authenticator code or a recovery code."""
    user = await db.get(User, two_factor.read_challenge(challenge))
    if user is None or not user.is_active or user.deleted_at is not None:
        raise InvalidCredentialsError()
    if not user.two_factor_enabled or not await two_factor.check_code(db, user, code):
        await record_audit_now(
            db,
            action="auth.login",
            status=AuditStatus.FAILURE,
            actor_user_id=user.id,
            client=client,
            details={"reason": "invalid_2fa_code"},
        )
        raise two_factor.InvalidCodeError()
    user.last_login_at = utcnow()
    tokens = _issue_session(db, user, client)
    record_audit(
        db,
        action="auth.login",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
        details={"two_factor": True},
    )
    await db.commit()
    return tokens


def _issue_session(db: AsyncSession, user: User, client: ClientInfo) -> IssuedTokens:
    settings = get_settings()
    refresh_token = generate_token()
    session = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_ttl_days),
        last_used_at=utcnow(),
        ip_address=client.ip,
        user_agent=client.user_agent,
    )
    db.add(session)
    access_token, access_expires_at = create_access_token(user.id, session.id)
    return IssuedTokens(user, session, access_token, access_expires_at, refresh_token)


async def refresh_session(
    db: AsyncSession, *, refresh_token: str, client: ClientInfo, idle_seconds: int | None = None
) -> IssuedTokens:
    """Rotate a refresh token. Presenting an already-rotated token revokes the session.

    ``idle_seconds`` is how long ago the person last used the app (reported by the
    browser, so background polling doesn't count as use; ``None`` = unknown, not use).
    ``last_used_at`` is the last real activity; a session idle longer than the limit is
    revoked instead of renewed.
    """
    digest = hash_token(refresh_token)
    session = await db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == digest))
    if session is None:
        reused = await db.scalar(
            select(AuthSession).where(AuthSession.previous_token_hash == digest)
        )
        if reused is not None and reused.revoked_at is None:
            reused.revoked_at = utcnow()
            await record_audit_now(
                db,
                action="auth.refresh_token_reuse",
                status=AuditStatus.DENIED,
                actor_user_id=reused.user_id,
                client=client,
                details={"session_id": str(reused.id)},
            )
        raise AuthenticationError("Session expired. Please sign in again.", code="SESSION_EXPIRED")

    now = utcnow()
    if session.revoked_at is not None or session.expires_at <= now:
        raise AuthenticationError("Session expired. Please sign in again.", code="SESSION_EXPIRED")
    user = await db.get(User, session.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AuthenticationError("Session expired. Please sign in again.", code="SESSION_EXPIRED")

    if idle_seconds is not None:
        last_active = now - timedelta(seconds=idle_seconds)
        if session.last_used_at is None or last_active > session.last_used_at:
            session.last_used_at = last_active
    elif session.last_used_at is None:
        session.last_used_at = session.created_at
    idle_limit = get_settings().session_idle_timeout_minutes
    if idle_limit and now - session.last_used_at > timedelta(minutes=idle_limit):
        session.revoked_at = now
        await record_audit_now(
            db,
            action="auth.session_idle_timeout",
            status=AuditStatus.SUCCESS,
            actor_user_id=user.id,
            client=client,
            details={"session_id": str(session.id), "idle_minutes": idle_limit},
        )
        raise AuthenticationError(
            "You were signed out after a period of inactivity.", code="SESSION_IDLE"
        )

    new_refresh = generate_token()
    session.previous_token_hash = session.refresh_token_hash
    session.refresh_token_hash = hash_token(new_refresh)
    session.ip_address = client.ip
    session.user_agent = client.user_agent
    access_token, access_expires_at = create_access_token(user.id, session.id)
    await db.commit()
    return IssuedTokens(user, session, access_token, access_expires_at, new_refresh)


async def revoke_session(
    db: AsyncSession, session: AuthSession, *, client: ClientInfo, action: str
) -> None:
    if session.revoked_at is None:
        session.revoked_at = utcnow()
    record_audit(
        db, action=action, status=AuditStatus.SUCCESS, actor_user_id=session.user_id, client=client
    )
    await db.commit()


async def revoke_all_sessions(
    db: AsyncSession, user_id: uuid.UUID, *, except_id: uuid.UUID | None = None
) -> None:
    stmt = (
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    if except_id is not None:
        stmt = stmt.where(AuthSession.id != except_id)
    await db.execute(stmt)


async def list_active_sessions(db: AsyncSession, user_id: uuid.UUID) -> list[AuthSession]:
    result = await db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utcnow(),
        )
        .order_by(AuthSession.last_used_at.desc())
    )
    return list(result)


# --- Email verification & password reset -------------------------------------------------


async def _create_auth_token(db: AsyncSession, user: User, purpose: AuthTokenPurpose) -> str:
    settings = get_settings()
    ttl = (
        timedelta(hours=settings.email_token_ttl_hours)
        if purpose is AuthTokenPurpose.EMAIL_VERIFICATION
        else timedelta(minutes=settings.password_reset_ttl_minutes)
    )
    # Only the newest token of each purpose stays valid.
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None)
        )
        .values(used_at=utcnow())
    )
    raw = generate_token()
    db.add(
        AuthToken(
            user_id=user.id, purpose=purpose, token_hash=hash_token(raw), expires_at=utcnow() + ttl
        )
    )
    return raw


async def _consume_auth_token(db: AsyncSession, raw: str, purpose: AuthTokenPurpose) -> User:
    token = await db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == hash_token(raw), AuthToken.purpose == purpose)
        .with_for_update()
    )
    if token is None or token.used_at is not None or token.expires_at <= utcnow():
        raise InvalidTokenError()
    user = await db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()
    token.used_at = utcnow()
    return user


async def _send_verification_email(user: User, raw: str) -> None:
    link = f"{get_settings().frontend_url}/auth/verify-email?token={raw}"
    await send_email(
        user.email,
        "Verify your AAP email address",
        f"Hello {user.full_name},\n\nConfirm your email address by opening this link:\n{link}\n\n"
        "If you did not create an AAP account, you can ignore this email.",
    )


async def resend_verification(db: AsyncSession, email: str) -> None:
    user = await get_user_by_email(db, email)
    if user is None or user.email_verified or not user.is_active:
        return  # Same response either way: no account enumeration.
    raw = await _create_auth_token(db, user, AuthTokenPurpose.EMAIL_VERIFICATION)
    await db.commit()
    await _send_verification_email(user, raw)


async def verify_email(db: AsyncSession, raw: str, *, client: ClientInfo) -> None:
    user = await _consume_auth_token(db, raw, AuthTokenPurpose.EMAIL_VERIFICATION)
    user.email_verified_at = user.email_verified_at or utcnow()
    record_audit(
        db,
        action="auth.verify_email",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()


async def request_password_reset(db: AsyncSession, email: str, *, client: ClientInfo) -> None:
    user = await get_user_by_email(db, email)
    if user is None or not user.is_active:
        return  # Same response either way: no account enumeration.
    raw = await _create_auth_token(db, user, AuthTokenPurpose.PASSWORD_RESET)
    record_audit(
        db,
        action="auth.password_reset_requested",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()
    link = f"{get_settings().frontend_url}/auth/reset-password?token={raw}"
    await send_email(
        user.email,
        "Reset your AAP password",
        f"Hello {user.full_name},\n\nReset your password with this link (valid for "
        f"{get_settings().password_reset_ttl_minutes} minutes):\n{link}\n\n"
        "If you did not request this, you can ignore this email.",
    )


async def reset_password(
    db: AsyncSession, raw: str, new_password: str, *, client: ClientInfo
) -> None:
    user = await _consume_auth_token(db, raw, AuthTokenPurpose.PASSWORD_RESET)
    user.password_hash = hash_password(new_password)
    # Receiving the reset email proves mailbox ownership.
    user.email_verified_at = user.email_verified_at or utcnow()
    await revoke_all_sessions(db, user.id)
    record_audit(
        db,
        action="auth.password_reset",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()


async def change_password(
    db: AsyncSession,
    user: User,
    session_id: uuid.UUID,
    current: str,
    new: str,
    *,
    client: ClientInfo,
) -> None:
    if not verify_password(current, user.password_hash):
        await record_audit_now(
            db,
            action="auth.change_password",
            status=AuditStatus.FAILURE,
            actor_user_id=user.id,
            client=client,
        )
        raise InvalidCredentialsError("Current password is incorrect.")
    user.password_hash = hash_password(new)
    await revoke_all_sessions(db, user.id, except_id=session_id)
    record_audit(
        db,
        action="auth.change_password",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()
