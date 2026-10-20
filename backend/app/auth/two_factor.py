"""Two-factor authentication: setup, enable/disable, recovery codes, second step of login.

The TOTP secret is encrypted at rest with the credentials key and never returned after
setup. Recovery codes are shown once and stored as SHA-256 digests; each works once.
"""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.auth import totp
from app.auth.models import RecoveryCode
from app.core.client_info import ClientInfo
from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.database import utcnow
from app.core.exceptions import AppError, AuthenticationError, ConflictError
from app.core.security import hash_token, verify_password
from app.users.models import User

RECOVERY_CODE_COUNT = 10
CHALLENGE_TTL = timedelta(minutes=5)
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alikes (0/o, 1/l/i)


class InvalidCodeError(AuthenticationError):
    code = "INVALID_2FA_CODE"
    message = "This code is not valid. Check your authenticator app and try again."


def _new_recovery_code() -> str:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def _normalize_recovery(code: str) -> str:
    return code.strip().lower().replace(" ", "")


async def _replace_recovery_codes(db: AsyncSession, user: User) -> list[str]:
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    codes = [_new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    db.add_all(
        RecoveryCode(user_id=user.id, code_hash=hash_token(_normalize_recovery(c))) for c in codes
    )
    return codes


async def start_setup(db: AsyncSession, user: User) -> tuple[str, str]:
    """Create a new (not yet active) secret; returns (secret, otpauth URI)."""
    if user.two_factor_enabled:
        raise ConflictError("Two-factor authentication is already on.", code="2FA_ALREADY_ENABLED")
    secret = totp.generate_secret()
    user.totp_secret_encrypted = encrypt_secret(secret)
    user.totp_last_step = None
    await db.commit()
    return secret, totp.provisioning_uri(secret, user.email, get_settings().app_name)


async def check_code(db: AsyncSession, user: User, code: str) -> bool:
    """Accept a current authenticator code (once) or an unused recovery code."""
    if not user.totp_secret_encrypted:
        return False
    digits = code.strip().replace(" ", "")
    if digits.isdigit():
        step = totp.verify(
            decrypt_secret(user.totp_secret_encrypted), digits, last_step=user.totp_last_step
        )
        if step is None:
            return False
        user.totp_last_step = step
        return True
    if not user.two_factor_enabled:
        return False
    row = await db.scalar(
        select(RecoveryCode).where(
            RecoveryCode.user_id == user.id,
            RecoveryCode.code_hash == hash_token(_normalize_recovery(code)),
            RecoveryCode.used_at.is_(None),
        )
    )
    if row is None:
        return False
    row.used_at = utcnow()
    return True


async def enable(db: AsyncSession, user: User, code: str, *, client: ClientInfo) -> list[str]:
    if user.two_factor_enabled:
        raise ConflictError("Two-factor authentication is already on.", code="2FA_ALREADY_ENABLED")
    if not user.totp_secret_encrypted:
        raise AppError("Start the setup first.", code="2FA_SETUP_REQUIRED")
    if not await check_code(db, user, code):
        raise InvalidCodeError()
    user.totp_enabled_at = utcnow()
    codes = await _replace_recovery_codes(db, user)
    record_audit(
        db,
        action="auth.2fa_enabled",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()
    return codes


async def disable(
    db: AsyncSession, user: User, *, password: str, code: str, client: ClientInfo
) -> None:
    if not user.two_factor_enabled:
        raise ConflictError("Two-factor authentication is not on.", code="2FA_NOT_ENABLED")
    if not verify_password(password, user.password_hash) or not await check_code(db, user, code):
        await record_audit_now(
            db,
            action="auth.2fa_disabled",
            status=AuditStatus.DENIED,
            actor_user_id=user.id,
            client=client,
        )
        raise InvalidCodeError("The password or the code is not valid.")
    user.totp_enabled_at = None
    user.totp_secret_encrypted = None
    user.totp_last_step = None
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    record_audit(
        db,
        action="auth.2fa_disabled",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()


async def regenerate_recovery_codes(
    db: AsyncSession, user: User, code: str, *, client: ClientInfo
) -> list[str]:
    if not user.two_factor_enabled:
        raise ConflictError("Two-factor authentication is not on.", code="2FA_NOT_ENABLED")
    if not await check_code(db, user, code):
        raise InvalidCodeError()
    codes = await _replace_recovery_codes(db, user)
    record_audit(
        db,
        action="auth.2fa_recovery_codes",
        status=AuditStatus.SUCCESS,
        actor_user_id=user.id,
        client=client,
    )
    await db.commit()
    return codes


async def remaining_recovery_codes(db: AsyncSession, user: User) -> int:
    rows = await db.scalars(
        select(RecoveryCode.id).where(
            RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)
        )
    )
    return len(rows.all())


# Login challenge: after a correct password, a short-lived signed token proves the first
# step; the session is only issued once the second factor is checked.


def create_challenge(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.id),
        "typ": "mfa",
        "iat": int(now.timestamp()),
        "exp": int((now + CHALLENGE_TTL).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def read_challenge(token: str) -> uuid.UUID:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "typ"]},
        )
        if payload.get("typ") != "mfa":
            raise ValueError("wrong token type")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise AuthenticationError(
            "This sign-in attempt expired. Please sign in again.", code="2FA_CHALLENGE_EXPIRED"
        ) from exc
