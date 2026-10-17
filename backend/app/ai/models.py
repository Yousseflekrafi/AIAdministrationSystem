import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, DateTime, Enum, Float, ForeignKey, Index, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.ai.safety import Severity
from app.audit.models import ActorType, AuditStatus
from app.core.database import Base, UUIDPrimaryKeyMixin, utcnow


class ReviewStatus(enum.StrEnum):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"
    ESCALATED = "escalated"


def _values(e: type[enum.Enum]) -> list[str]:
    return [str(m.value) for m in e]


class AIInteraction(UUIDPrimaryKeyMixin, Base):
    """One question asked to the AI and what came of it.

    Stores the question, the interpreted intent and a summary of the outcome — never
    the customer rows that were returned (platform staff never see customer data).
    Flagged questions carry a review status for the super admin. Rows older than
    ``AI_HISTORY_RETENTION_DAYS`` are purged.
    """

    __tablename__ = "ai_interactions"
    __table_args__ = (
        Index("ix_ai_interactions_actor_resource", "actor_key", "resource_id", "created_at"),
        Index("ix_ai_interactions_severity_created", "severity", "created_at"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resources.id", ondelete="SET NULL")
    )
    resource_label: Mapped[str] = mapped_column(String(120))
    conversation_id: Mapped[uuid.UUID] = mapped_column(Uuid(), index=True)
    actor_type: Mapped[ActorType] = mapped_column(
        Enum(ActorType, name="audit_actor_type", values_callable=_values)
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Who asked, for "my history": a user, or an embed key + external visitor.
    actor_key: Mapped[str] = mapped_column(String(200))
    external_user_name: Mapped[str | None] = mapped_column(String(120))
    question: Mapped[str] = mapped_column(Text)
    intent: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result_kind: Mapped[str] = mapped_column(String(20))
    result_summary: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[AuditStatus] = mapped_column(
        Enum(AuditStatus, name="audit_status", values_callable=_values)
    )
    model: Mapped[str | None] = mapped_column(String(100))
    latency_ms: Mapped[float | None] = mapped_column(Float)
    flags: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    severity: Mapped[Severity] = mapped_column(
        Enum(Severity, name="ai_severity", values_callable=_values), default=Severity.NONE
    )
    review_status: Mapped[ReviewStatus | None] = mapped_column(
        Enum(ReviewStatus, name="ai_review_status", values_callable=_values), index=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
