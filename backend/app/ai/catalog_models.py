from decimal import Decimal

from sqlalchemy import Boolean, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin

PROVIDERS = ("groq", "anthropic", "openai", "ollama")


class AIModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A model companies can choose for Ask AI, with its price.

    Managed by platform staff. API keys stay in the environment (one per provider),
    never in the database. Prices are USD per million tokens and drive the cost shown
    to companies and the platform's AI budget; local (Ollama) models cost nothing.
    """

    __tablename__ = "ai_models"

    label: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(300))
    provider: Mapped[str] = mapped_column(String(20))  # groq, anthropic, openai, ollama
    model: Mapped[str] = mapped_column(String(200))  # the provider's model id
    price_input_per_mtok: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), default=0, server_default="0"
    )
    price_output_per_mtok: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), default=0, server_default="0"
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    @property
    def hosted(self) -> bool:
        return self.provider != "ollama"
