import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class DatabaseEngine(enum.StrEnum):
    # The enum is the extension point for adapters. MySQL also covers MariaDB.
    # SQL Server and MongoDB are not implemented ("coming soon" in the UI).
    POSTGRESQL = "postgresql"
    MYSQL = "mysql"


class ConnectionStatus(enum.StrEnum):
    UNTESTED = "untested"
    HEALTHY = "healthy"
    UNREACHABLE = "unreachable"
    AUTH_FAILED = "auth_failed"
    ERROR = "error"


class DatabaseConnection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A customer database connection.

    The password is encrypted at rest (see ``app.core.crypto``) and is never
    returned by the API, sent to the frontend, included in LLM prompts, or logged.
    """

    __tablename__ = "database_connections"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    engine: Mapped[DatabaseEngine] = mapped_column(
        Enum(DatabaseEngine, name="database_engine", values_callable=lambda e: [m.value for m in e])
    )
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer)
    database: Mapped[str] = mapped_column(String(128))
    username: Mapped[str] = mapped_column(String(128))
    encrypted_password: Mapped[str] = mapped_column(Text)
    ssl_mode: Mapped[str] = mapped_column(String(16), default="prefer", server_default="prefer")
    status: Mapped[ConnectionStatus] = mapped_column(
        Enum(
            ConnectionStatus,
            name="connection_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        default=ConnectionStatus.UNTESTED,
        server_default=ConnectionStatus.UNTESTED.value,
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Sanitized, credential-free error summary from the last health check.
    last_error: Mapped[str | None] = mapped_column(String(500))
