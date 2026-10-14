"""Authentication dependencies. Every authenticated request resolves a live session."""

from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import AuthSession
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.exceptions import AuthenticationError
from app.core.rate_limit import enforce_rate_limit
from app.core.security import decode_access_token
from app.users.models import User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    user: User
    session: AuthSession


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError()
    claims = decode_access_token(credentials.credentials)
    if claims is None:
        raise AuthenticationError("Invalid or expired access token.", code="INVALID_TOKEN")
    row = (
        await db.execute(
            select(User, AuthSession)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(User.id == claims.user_id, AuthSession.id == claims.session_id)
        )
    ).first()
    if row is None:
        raise AuthenticationError("Invalid or expired access token.", code="INVALID_TOKEN")
    user, session = row
    if (
        not user.is_active
        or user.deleted_at is not None
        or session.revoked_at is not None
        or session.expires_at <= utcnow()
    ):
        raise AuthenticationError("Session expired. Please sign in again.", code="SESSION_EXPIRED")
    await enforce_rate_limit("api", str(user.id), get_settings().rate_limit_api_per_minute, 60)
    return CurrentUser(user=user, session=session)
