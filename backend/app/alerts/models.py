import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UUIDPrimaryKeyMixin, utcnow
from app.permissions.roles import OrgRole


class AlertSeverity(enum.StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertAudience(enum.StrEnum):
    OWNERS = "owners"  # the company owner(s)
    TECHNICAL = "technical"  # owners, admins and developers: the people who can fix it
    ALL = "all"  # every member of the company


AUDIENCE_ROLES: dict[AlertAudience, frozenset[OrgRole]] = {
    AlertAudience.OWNERS: frozenset({OrgRole.OWNER}),
    AlertAudience.TECHNICAL: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    AlertAudience.ALL: frozenset(OrgRole),
}


def _values(e: type[enum.Enum]) -> list[str]:
    return [str(m.value) for m in e]


class OrganizationAlert(UUIDPrimaryKeyMixin, Base):
    """A problem notice for a company: emailed to its audience and shown as a banner
    in the app until resolved.

    Created by a super admin, or automatically when a connection that was healthy
    starts failing (``created_by`` is then NULL); resolved by staff or automatically
    when the connection recovers.
    """

    __tablename__ = "organization_alerts"
    __table_args__ = (Index("ix_organization_alerts_org_active", "organization_id", "resolved_at"),)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    connection_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("database_connections.id", ondelete="SET NULL"), index=True
    )
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity, name="alert_severity", values_callable=_values)
    )
    audience: Mapped[AlertAudience] = mapped_column(
        Enum(AlertAudience, name="alert_audience", values_callable=_values)
    )
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    emailed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
