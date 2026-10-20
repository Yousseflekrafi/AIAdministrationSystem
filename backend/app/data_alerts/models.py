import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class DataAlert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """ "Tell me when…": the number of rows of a table matching filters crosses a threshold.

    Checked by the worker as the person who created it, through the permission engine,
    so it never sees more than they can. Triggers once when the condition becomes true
    and re-arms when it becomes false again. Stores counts only, never row values.
    """

    __tablename__ = "data_alerts"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # QueryFilter dicts: {field, operator, value}; validated against the creator's access.
    filters: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    comparison: Mapped[str] = mapped_column(String(3))  # gt, gte, lt, lte, eq
    threshold: Mapped[int] = mapped_column(Integer)
    check_every_minutes: Mapped[int] = mapped_column(Integer, default=60)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    triggered: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_value: Mapped[int | None] = mapped_column(Integer)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why the last check could not run (access lost, connection down…), never data.
    last_error: Mapped[str | None] = mapped_column(String(300))
