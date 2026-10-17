import uuid
from datetime import datetime

from sqlalchemy import ARRAY, DateTime, Enum, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.permissions.roles import OrgRole


class EmbedKey(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A server-side credential a company uses to embed AAP resources in its own app.

    Only the SHA-256 of the secret is stored. The key fixes the maximum role and the
    exact resources an embedded visitor can reach, and the parent pages (origins)
    allowed to host the embed.
    """

    __tablename__ = "embed_keys"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    key_prefix: Mapped[str] = mapped_column(String(16), unique=True)
    key_hash: Mapped[str] = mapped_column(String(64))
    role: Mapped[OrgRole] = mapped_column(
        # Shares the organization members' role type (created in migration 0001).
        Enum(OrgRole, name="org_role", values_callable=lambda e: [m.value for m in e])
    )
    resource_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()), default=list)
    allowed_origins: Mapped[list[str]] = mapped_column(ARRAY(String(255)), default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
