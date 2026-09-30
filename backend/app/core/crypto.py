"""Encryption at rest for customer database credentials.

Uses Fernet (AES-128-CBC + HMAC-SHA256) with MultiFernet so keys can be rotated:
the first configured key encrypts, every configured key can decrypt. In production,
the key material should come from a secret manager / KMS rather than a plain env file.
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings


class DecryptionError(Exception):
    pass


@lru_cache
def _cipher() -> MultiFernet:
    keys = get_settings().encryption_key_list
    if not keys:
        raise RuntimeError("CREDENTIALS_ENCRYPTION_KEYS is not configured")
    return MultiFernet([Fernet(k.encode()) for k in keys])


def encrypt_secret(plaintext: str) -> str:
    return _cipher().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _cipher().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise DecryptionError("Unable to decrypt secret") from exc


def rotate_secret(ciphertext: str) -> str:
    """Re-encrypt with the current primary key."""
    return _cipher().rotate(ciphertext.encode()).decode()
