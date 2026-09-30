import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import ActorType, AuditLog, AuditStatus
from app.core.client_info import ClientInfo
from app.core.request_context import get_request_id


def record_audit(
    db: AsyncSession,
    *,
    action: str,
    status: AuditStatus,
    actor_user_id: uuid.UUID | None = None,
    actor_type: ActorType | None = None,
    organization_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | uuid.UUID | None = None,
    operation: str | None = None,
    affected_count: int | None = None,
    client: ClientInfo | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Add an audit entry to the session; it commits with the surrounding transaction.

    Callers that must audit a failure which rolls back their work should commit the
    audit entry in its own transaction (see ``record_audit_now``).
    """
    entry = AuditLog(
        action=action,
        status=status,
        actor_type=actor_type or (ActorType.USER if actor_user_id else ActorType.ANONYMOUS),
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        project_id=project_id,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        operation=operation,
        affected_count=affected_count,
        ip_address=client.ip if client else None,
        user_agent=client.user_agent if client else None,
        request_id=get_request_id(),
        details=details or {},
    )
    db.add(entry)
    return entry


async def record_audit_now(db: AsyncSession, **kwargs: Any) -> None:
    """Record and commit immediately (for failures/denials that raise afterwards)."""
    record_audit(db, **kwargs)
    await db.commit()
