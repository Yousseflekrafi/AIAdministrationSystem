import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ContactStatus(enum.StrEnum):
    NEW = "new"
    REPLIED = "replied"
    ARCHIVED = "archived"


class ContactMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A message from the public contact form. Visible to the super admin only."""

    __tablename__ = "contact_messages"
    __table_args__ = (Index("ix_contact_messages_status_created", "status", "created_at"),)

    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320), index=True)
    company: Mapped[str] = mapped_column(String(120), default="", server_default="")
    topic: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[ContactStatus] = mapped_column(
        Enum(ContactStatus, name="contact_status", values_callable=lambda e: [m.value for m in e]),
        default=ContactStatus.NEW,
        server_default=ContactStatus.NEW.value,
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    replies: Mapped[list["ContactReply"]] = relationship(
        back_populates="contact_message",
        cascade="all, delete-orphan",
        order_by="ContactReply.created_at",
    )


class ContactReply(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "contact_replies"

    contact_message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contact_messages.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    # False when the email could not be delivered (the reply is still kept).
    delivered: Mapped[bool] = mapped_column(default=False, server_default="false")

    contact_message: Mapped[ContactMessage] = relationship(back_populates="replies")
