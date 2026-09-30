"""Application settings, loaded from environment variables.

Secrets are never hardcoded for production: the validator below refuses to start
a production deployment with the insecure development defaults.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Development-only placeholder values. They are safe to commit precisely because
# production startup rejects them.
INSECURE_DEV_SECRET_KEY = "dev-insecure-secret-key-change-me-0123456789abcdef"  # noqa: S105
INSECURE_DEV_ENCRYPTION_KEY = "ZGV2LWluc2VjdXJlLWVuY3J5cHRpb24ta2V5LTEyMzQ="


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "AAP"
    log_level: str = "INFO"

    # AAP's own metadata database (never a customer database).
    database_url: str = "postgresql+asyncpg://aap:aap@localhost:5432/aap"
    database_pool_size: int = 10
    database_max_overflow: int = 10

    redis_url: str = "redis://localhost:6379/0"

    # Auth
    secret_key: str = Field(default=INSECURE_DEV_SECRET_KEY, min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_ttl_days: int = Field(default=14, ge=1, le=90)
    email_token_ttl_hours: int = Field(default=24, ge=1, le=72)
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=240)
    require_verified_email: bool = False
    cookie_secure: bool = False
    refresh_cookie_name: str = "aap_refresh"

    # Comma-separated Fernet keys. The first key encrypts; all keys decrypt (rotation).
    credentials_encryption_keys: str = INSECURE_DEV_ENCRYPTION_KEY

    cors_origins: str = "http://localhost:5173"
    frontend_url: str = "http://localhost:5173"

    # Email
    email_backend: Literal["smtp", "disabled"] = "smtp"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False
    email_from: str = "AAP <no-reply@aap.local>"

    # AI
    llm_provider: Literal["ollama"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: float = Field(default=60.0, gt=0, le=600)

    # Rate limits (requests per window)
    rate_limit_login_per_minute: int = 5
    rate_limit_api_per_minute: int = 100
    rate_limit_ai_per_minute: int = 20
    rate_limit_exports_per_hour: int = 10

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, value: str) -> str:
        return ",".join(o.strip() for o in value.split(",") if o.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [o for o in self.cors_origins.split(",") if o]

    @property
    def encryption_key_list(self) -> list[str]:
        return [k.strip() for k in self.credentials_encryption_keys.split(",") if k.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _reject_insecure_production(self) -> "Settings":
        if not self.is_production:
            return self
        problems = []
        if self.secret_key == INSECURE_DEV_SECRET_KEY:
            problems.append("SECRET_KEY uses the development default")
        if INSECURE_DEV_ENCRYPTION_KEY in self.encryption_key_list:
            problems.append("CREDENTIALS_ENCRYPTION_KEYS uses the development default")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        if problems:
            raise ValueError("Insecure production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
