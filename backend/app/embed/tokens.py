"""Embed key secrets and embed tokens.

Embed tokens are signed with a key derived from ``SECRET_KEY`` and carry their own
``typ``, so they can never be accepted as user access tokens (which also require a
session id) and user tokens can never be accepted here.
"""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, Literal
from urllib.parse import urlsplit

import jwt

from app.core.config import get_settings
from app.core.security import hash_token

KEY_PREFIX = "aapk"
TokenType = Literal["embed_init", "embed_session"]
INIT: Final[TokenType] = "embed_init"
SESSION: Final[TokenType] = "embed_session"


def _signing_key() -> str:
    secret = get_settings().secret_key.encode()
    return hmac.new(secret, b"aap-embed-tokens-v1", hashlib.sha256).hexdigest()


def new_key_secret() -> tuple[str, str, str]:
    """Returns (full secret shown once, public prefix, stored hash)."""
    prefix = secrets.token_hex(6)
    secret = f"{KEY_PREFIX}_{prefix}_{secrets.token_urlsafe(32)}"
    return secret, prefix, hash_token(secret)


def split_key_secret(secret: str) -> str | None:
    """The prefix of a well-formed secret, else None."""
    parts = secret.split("_", 2)
    if len(parts) != 3 or parts[0] != KEY_PREFIX or len(parts[1]) != 12:
        return None
    return parts[1]


def normalize_origin(value: str) -> str | None:
    """``https://app.example.com[:port]`` only: scheme + host (+ port), lowercase."""
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if parts.path not in ("", "/") or parts.query or parts.fragment or parts.username:
        return None
    host = parts.hostname.lower()
    default = {"http": 80, "https": 443}[parts.scheme]
    port = f":{parts.port}" if parts.port and parts.port != default else ""
    return f"{parts.scheme}://{host}{port}"


@dataclass(frozen=True)
class EmbedClaims:
    typ: Literal["embed_init", "embed_session"]
    key_id: uuid.UUID
    organization_id: uuid.UUID
    external_user_id: str
    external_user_name: str
    resource_ids: tuple[uuid.UUID, ...]
    jti: str
    expires_at: datetime
    origin: str | None = None
    # Minted by an owner/admin inside AAP to preview the panel on AAP's own origin.
    preview: bool = False


def encode(
    typ: Literal["embed_init", "embed_session"],
    *,
    key_id: uuid.UUID,
    organization_id: uuid.UUID,
    external_user_id: str,
    external_user_name: str,
    resource_ids: list[uuid.UUID],
    ttl_seconds: int,
    origin: str | None = None,
    preview: bool = False,
) -> tuple[str, datetime]:
    now = datetime.now(UTC)
    expires = now + timedelta(seconds=ttl_seconds)
    payload = {
        "typ": typ,
        "kid": str(key_id),
        "org": str(organization_id),
        "sub": external_user_id,
        "name": external_user_name,
        "res": [str(r) for r in resource_ids],
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_hex(12),
    }
    if origin:
        payload["origin"] = origin
    if preview:
        payload["preview"] = True
    return jwt.encode(payload, _signing_key(), algorithm="HS256"), expires


def decode(token: str, typ: Literal["embed_init", "embed_session"]) -> EmbedClaims | None:
    try:
        payload = jwt.decode(
            token,
            _signing_key(),
            algorithms=["HS256"],
            options={"require": ["typ", "kid", "org", "sub", "res", "exp", "jti"]},
        )
        if payload["typ"] != typ:
            return None
        return EmbedClaims(
            typ=typ,
            key_id=uuid.UUID(payload["kid"]),
            organization_id=uuid.UUID(payload["org"]),
            external_user_id=str(payload["sub"]),
            external_user_name=str(payload.get("name") or ""),
            resource_ids=tuple(uuid.UUID(r) for r in payload["res"]),
            jti=str(payload["jti"]),
            expires_at=datetime.fromtimestamp(payload["exp"], UTC),
            origin=payload.get("origin"),
            preview=payload.get("preview") is True,
        )
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        return None
