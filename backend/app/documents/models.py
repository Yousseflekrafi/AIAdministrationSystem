import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.core.database import Base, UUIDPrimaryKeyMixin, utcnow


class DocumentScope(enum.StrEnum):
    ORGANIZATION = "organization"  # a company's shared documents
    PLATFORM = "platform"  # the AAP team's archive (contracts, invoices, reports)


def _values(e: type[enum.Enum]) -> list[str]:
    return [str(m.value) for m in e]


class Document(UUIDPrimaryKeyMixin, Base):
    """A stored file (GED). Company documents belong to one organization and are only
    reachable through its tenant check; platform documents are super-admin only and
    may be linked to a company (``organization_id``) for reference.

    The bytes live in PostgreSQL (``content``, loaded only for downloads) so they are
    transactional and backed up with everything else. Size and type are limited at
    upload; files are always served as attachments.
    """

    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_scope_org_folder", "scope", "organization_id", "folder"),)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )
    scope: Mapped[DocumentScope] = mapped_column(
        Enum(DocumentScope, name="document_scope", values_callable=_values)
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    folder: Mapped[str] = mapped_column(String(320), default="", server_default="")
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(127))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes] = deferred(mapped_column(LargeBinary))
    source: Mapped[str] = mapped_column(String(30), default="upload", server_default="upload")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
