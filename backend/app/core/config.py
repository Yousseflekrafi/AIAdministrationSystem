"""Application settings, loaded from environment variables.

Secrets are never hardcoded for production: the validator below refuses to start
a production deployment with the insecure development defaults.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Development-only placeholder values. They are safe to commit precisely because
# production startup rejects them.
INSECURE_DEV_SECRET_KEY = "dev-insecure-secret-key-change-me-0123456789abcdef"  # noqa: S105
INSECURE_DEV_ENCRYPTION_KEY = "ZGV2LWluc2VjdXJlLWVuY3J5cHRpb24ta2V5LTEyMzQ="

# Hosted AI providers: (API base URL, default model). Override with LLM_BASE_URL / LLM_MODEL;
# model names change over time, so check the provider's model list.
HOSTED_AI_DEFAULTS: dict[str, tuple[str, str]] = {
    # Groq retired llama-3.3-70b-versatile on 2026-08-16 (free and developer tiers).
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "anthropic": ("https://api.anthropic.com", "claude-haiku-5-5"),
}


REPO_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    # The repository's .env (what .env.example describes) and, overriding it, a .env in
    # the current directory: the backend reads the same file whether it is started from
    # the repository root or from backend/. Real environment variables win over both.
    model_config = SettingsConfigDict(
        env_file=(REPO_ENV_FILE, ".env"), env_file_encoding="utf-8", extra="ignore"
    )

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
    # Sign out after this many minutes without real use (mouse, keyboard, touch). The
    # browser reports idle time on refresh; 0 disables the limit.
    session_idle_timeout_minutes: int = Field(default=30, ge=0, le=24 * 60)
    # Plan given to new organizations, and whether plan limits are enforced (off = no limits,
    # e.g. a private installation for a single company).
    default_plan: Literal["starter", "team", "enterprise"] = "starter"
    plans_enforced: bool = True
    # Platform staff (super admin, platform developer) must use two-factor authentication.
    platform_require_two_factor: bool = False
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
    # Inbox that receives messages from the public contact form.
    contact_email: str = "contact@aap.example.com"

    # AI. "ollama" runs a local model; the others are hosted APIs that need LLM_API_KEY.
    # "openai" means any OpenAI-compatible API (OpenAI, Mistral, OpenRouter…) via LLM_BASE_URL.
    llm_provider: Literal["ollama", "groq", "openai", "anthropic"] = "ollama"
    llm_api_key: SecretStr | None = None
    # One key per hosted provider, for the model catalog (Groq and Anthropic side by
    # side). LLM_API_KEY is used for LLM_PROVIDER when its own key is empty.
    groq_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    # Empty = the provider's default (see ``ai_base_url`` / ``ai_model``).
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    # Your provider's price in USD per million tokens, to estimate AI cost per company
    # (0 = not shown). Check the provider's pricing page.
    llm_price_input_per_mtok: float = Field(default=0.0, ge=0)
    llm_price_output_per_mtok: float = Field(default=0.0, ge=0)
    ollama_base_url: str = "http://localhost:11434"
    # Apache-2.0 licensed (free for commercial use). Note: qwen2.5:3b uses a research license.
    ollama_model: str = "qwen2.5:7b"
    # CPU-only machines need time for a 7B model's first answer.
    ollama_timeout_seconds: float = Field(default=120.0, gt=0, le=600)
    ollama_keep_alive: str = "30m"
    ollama_num_ctx: int = Field(default=8192, ge=2048, le=131072)

    # Customer database connections
    customer_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    customer_statement_timeout_ms: int = Field(default=15_000, ge=100, le=300_000)
    customer_pool_size: int = Field(default=5, ge=1, le=50)
    # Loopback hosts (localhost/127.0.0.1) point at AAP's own server, so they are
    # refused in production. None = allowed everywhere except production.
    allow_loopback_connections: bool | None = None
    max_page_size: int = Field(default=100, ge=10, le=1000)
    max_bulk_delete: int = Field(default=100, ge=1, le=10_000)
    # Embedding: one-time init tokens minted by the customer's server, then a short
    # embed session inside the iframe.
    embed_init_token_max_seconds: int = Field(default=600, ge=30, le=3600)
    embed_session_minutes: int = Field(default=60, ge=5, le=720)
    max_export_rows: int = Field(default=10_000, ge=100, le=100_000)

    # Rate limits (requests per window)
    rate_limit_login_per_minute: int = 5
    rate_limit_api_per_minute: int = 100
    rate_limit_ai_per_minute: int = 20
    # AI spending guard (see app/ai/budget.py). Per company, whatever its plan:
    rate_limit_ai_org_per_minute: int = Field(default=60, ge=1)
    ai_org_questions_per_day: int = Field(default=500, ge=1)
    ai_org_tokens_per_day: int = Field(default=2_000_000, ge=1)
    # The whole platform (hosted providers only): the assistant pauses for everyone
    # when one is reached, so the provider's bill can't run away.
    ai_platform_tokens_per_day: int = Field(default=10_000_000, ge=1)
    ai_platform_tokens_per_month: int = Field(default=100_000_000, ge=1)
    ai_platform_budget_usd_per_day: float = Field(default=10.0, gt=0)
    ai_platform_budget_usd_per_month: float = Field(default=100.0, gt=0)
    # Warned by email at 80% and when reached; defaults to CONTACT_EMAIL.
    ai_budget_alert_email: str | None = None
    # AI questions are kept this long for the user's history and safety review.
    ai_history_retention_days: int = Field(default=90, ge=1, le=3650)
    # Reuse a saved answer when the same question is asked again on the same table with
    # the same access, for this many days (0 = always ask the model). Answers whose
    # filters contain dates are only reused the same day.
    ai_answer_cache_days: int = Field(default=30, ge=0, le=365)
    # Critical AI safety flags (self-harm) are emailed here; defaults to CONTACT_EMAIL.
    safety_alert_email: str | None = None
    # New embed keys (billable) are announced here; defaults to CONTACT_EMAIL.
    billing_email: str | None = None
    # Documents (GED): per-file size limit.
    document_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    rate_limit_uploads_per_hour: int = 60
    rate_limit_exports_per_hour: int = 10
    rate_limit_contact_per_hour: int = 5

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

    def api_key_for(self, provider: str) -> str | None:
        own = getattr(self, f"{provider}_api_key", None)
        key = own or (self.llm_api_key if provider == self.llm_provider else None)
        return key.get_secret_value() if key else None

    @property
    def ai_hosted(self) -> bool:
        return self.llm_provider != "ollama"

    @property
    def ai_base_url(self) -> str:
        if not self.ai_hosted:
            return self.ollama_base_url
        return self.llm_base_url or HOSTED_AI_DEFAULTS[self.llm_provider][0]

    @property
    def ai_model(self) -> str:
        if not self.ai_hosted:
            return self.ollama_model
        return self.llm_model or HOSTED_AI_DEFAULTS[self.llm_provider][1]

    @property
    def ai_timeout_seconds(self) -> float:
        return self.llm_timeout_seconds if self.ai_hosted else self.ollama_timeout_seconds

    @property
    def loopback_connections_allowed(self) -> bool:
        if self.allow_loopback_connections is not None:
            return self.allow_loopback_connections
        return not self.is_production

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
        if self.ai_hosted and not self.llm_api_key:
            problems.append(f"LLM_API_KEY is required for LLM_PROVIDER={self.llm_provider}")
        if self.ai_hosted and not (
            self.llm_price_input_per_mtok and self.llm_price_output_per_mtok
        ):
            # Without prices the cost is counted as zero and the dollar budget can't work.
            problems.append("LLM_PRICE_INPUT_PER_MTOK and LLM_PRICE_OUTPUT_PER_MTOK must be set")
        if problems:
            raise ValueError("Insecure production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
