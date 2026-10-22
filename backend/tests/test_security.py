import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.fernet import Fernet

from app.core import crypto
from app.core.config import (
    INSECURE_DEV_ENCRYPTION_KEY,
    INSECURE_DEV_SECRET_KEY,
    Settings,
    get_settings,
)
from app.core.logging import REDACTED, redact_processor
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_passwords_use_argon2id() -> None:
    hashed = hash_password("a-long-password-123")
    assert hashed.startswith("$argon2id$")
    assert verify_password("a-long-password-123", hashed)
    assert not verify_password("wrong-password-123", hashed)


def test_verify_password_handles_missing_and_corrupt_hashes() -> None:
    assert not verify_password("anything", None)
    assert not verify_password("anything", "not-a-hash")


def test_token_hash_is_deterministic_and_not_plaintext() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != "abc"
    assert len(hash_token("abc")) == 64


def test_access_token_roundtrip() -> None:
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    token, expires_at = create_access_token(user_id, session_id)
    claims = decode_access_token(token)
    assert claims is not None
    assert claims.user_id == user_id
    assert claims.session_id == session_id
    assert expires_at > datetime.now(UTC)


def test_access_token_rejects_tampering_expiry_and_wrong_type() -> None:
    settings = get_settings()
    token, _ = create_access_token(uuid.uuid4(), uuid.uuid4())
    assert decode_access_token(token[:-2] + "xx") is None

    now = datetime.now(UTC)
    base = {"sub": str(uuid.uuid4()), "sid": str(uuid.uuid4()), "iat": int(now.timestamp())}
    expired = jwt.encode(
        {**base, "typ": "access", "exp": int((now - timedelta(minutes=1)).timestamp())},
        settings.secret_key,
    )
    assert decode_access_token(expired) is None

    wrong_type = jwt.encode(
        {**base, "typ": "refresh", "exp": int((now + timedelta(minutes=5)).timestamp())},
        settings.secret_key,
    )
    assert decode_access_token(wrong_type) is None

    wrong_key = jwt.encode(
        {**base, "typ": "access", "exp": int((now + timedelta(minutes=5)).timestamp())}, "x" * 40
    )
    assert decode_access_token(wrong_key) is None

    none_alg = jwt.encode(
        {**base, "typ": "access", "exp": int((now + timedelta(minutes=5)).timestamp())},
        None,
        algorithm="none",
    )
    assert decode_access_token(none_alg) is None


def test_credentials_encryption_roundtrip_and_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    ciphertext = crypto.encrypt_secret("db-password")
    assert "db-password" not in ciphertext
    assert crypto.decrypt_secret(ciphertext) == "db-password"

    new_key = Fernet.generate_key().decode()
    settings = get_settings()
    monkeypatch.setattr(
        settings, "credentials_encryption_keys", f"{new_key},{INSECURE_DEV_ENCRYPTION_KEY}"
    )
    crypto._cipher.cache_clear()
    try:
        assert crypto.decrypt_secret(ciphertext) == "db-password"  # old key still decrypts
        rotated = crypto.rotate_secret(ciphertext)
        monkeypatch.setattr(settings, "credentials_encryption_keys", new_key)
        crypto._cipher.cache_clear()
        assert crypto.decrypt_secret(rotated) == "db-password"
        with pytest.raises(crypto.DecryptionError):
            crypto.decrypt_secret(ciphertext)  # old key retired
    finally:
        crypto._cipher.cache_clear()


def test_log_redaction() -> None:
    event = {
        "event": "x",
        "password": "p",
        "db": {"api_key": "k", "host": "h"},
        "items": [{"refresh_token": "t"}],
        "Authorization": "Bearer abc",
    }
    redacted = redact_processor(None, "info", event)
    assert redacted["password"] == REDACTED
    assert redacted["db"] == {"api_key": REDACTED, "host": "h"}
    assert redacted["items"][0]["refresh_token"] == REDACTED
    assert redacted["Authorization"] == REDACTED


def test_production_rejects_insecure_defaults() -> None:
    with pytest.raises(ValueError, match="Insecure production configuration"):
        Settings(environment="production")
    ok = Settings(
        environment="production",
        secret_key="s" * 48,
        credentials_encryption_keys=Fernet.generate_key().decode(),
        cookie_secure=True,
    )
    assert ok.secret_key != INSECURE_DEV_SECRET_KEY


@pytest.mark.parametrize(
    "given",
    [
        "postgres://u:p@h:5432/db",
        "postgresql://u:p@h:5432/db",
        "postgresql+asyncpg://u:p@h:5432/db",
    ],
)
def test_database_url_uses_asyncpg(given: str) -> None:
    # Railway/Render/Neon hand out plain postgres URLs.
    assert Settings(database_url=given).database_url == "postgresql+asyncpg://u:p@h:5432/db"
