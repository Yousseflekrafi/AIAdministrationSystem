import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ScheduledReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A table export emailed on a schedule (daily, weekly or monthly, hour in UTC).

    Each recipient is an organization member whose role may export; each gets a file
    built with their own access (masked columns stay masked for them), and every send
    is audited. Stores the filters and schedule, never row values.
    """

    __tablename__ = "scheduled_reports"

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
    # {filters, sort, search}: validated against the creator's access.
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    format: Mapped[str] = mapped_column(String(4))  # csv, xlsx
    frequency: Mapped[str] = mapped_column(String(8))  # daily, weekly, monthly
    weekday: Mapped[int | None] = mapped_column(SmallInteger)  # 0 = Monday
    day_of_month: Mapped[int | None] = mapped_column(SmallInteger)  # 1-28
    hour: Mapped[int] = mapped_column(SmallInteger)  # UTC
    # Member user ids (strings); checked again at every send.
    recipient_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sent: Mapped[int | None] = mapped_column(Integer)
    # Why some or all recipients got nothing (access lost, connection down…), never data.
    last_error: Mapped[str | None] = mapped_column(String(500))
