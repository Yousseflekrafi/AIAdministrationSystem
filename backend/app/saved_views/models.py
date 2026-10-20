import uuid
from typing import Any

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SavedView(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A named table setup: filters, sort, search and hidden columns.

    Personal, or shared with every member who can read the table. Applying a view never
    widens access: its filters run with the viewer's own permissions, and a view whose
    filters use a column the viewer can't see simply doesn't load for them.
    """

    __tablename__ = "saved_views"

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
    # {"filters": [...], "sort": {...} | null, "search": "", "hidden_columns": [...]}
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Shown on the Overview for everyone who can see the view.
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
