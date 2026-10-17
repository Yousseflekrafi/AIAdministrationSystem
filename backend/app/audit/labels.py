"""Human names for audit targets: "Demo database (db:5432/shop)" instead of a UUID.

Used by drill-downs so people see what an event was about. Only names and connection
coordinates are returned — never credentials.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import OrganizationAlert
from app.audit.models import AuditLog
from app.database_connections.models import DatabaseConnection
from app.embed.models import EmbedKey
from app.organizations.models import Organization
from app.projects.models import Project
from app.resources.models import Resource
from app.users.models import User


def _uuid(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


async def target_labels(db: AsyncSession, logs: Iterable[AuditLog]) -> dict[uuid.UUID, str]:
    """Map audit log id -> a readable name of its target, where one can be found."""
    wanted: dict[str, set[uuid.UUID]] = defaultdict(set)
    logs = list(logs)
    for log in logs:
        target = _uuid(log.resource_id)
        if target and log.resource_type:
            wanted[log.resource_type].add(target)

    names: dict[tuple[str, uuid.UUID], str] = {}
    if ids := wanted.get("database_connection"):
        for c in await db.scalars(select(DatabaseConnection).where(DatabaseConnection.id.in_(ids))):
            names["database_connection", c.id] = f"{c.name} ({c.host}:{c.port}/{c.database})"
    if ids := wanted.get("resource"):
        for r_id, label in await db.execute(
            select(Resource.id, Resource.label).where(Resource.id.in_(ids))
        ):
            names["resource", r_id] = label
    if ids := wanted.get("user"):
        for u_id, name, email in await db.execute(
            select(User.id, User.full_name, User.email).where(User.id.in_(ids))
        ):
            names["user", u_id] = f"{name} <{email}>"
    if ids := wanted.get("project"):
        for p_id, name in await db.execute(
            select(Project.id, Project.name).where(Project.id.in_(ids))
        ):
            names["project", p_id] = name
    if ids := wanted.get("organization"):
        for o_id, name in await db.execute(
            select(Organization.id, Organization.name).where(Organization.id.in_(ids))
        ):
            names["organization", o_id] = name
    if ids := wanted.get("embed_key"):
        for k_id, name in await db.execute(
            select(EmbedKey.id, EmbedKey.name).where(EmbedKey.id.in_(ids))
        ):
            names["embed_key", k_id] = name
    if ids := wanted.get("organization_alert"):
        for a_id, title in await db.execute(
            select(OrganizationAlert.id, OrganizationAlert.title).where(
                OrganizationAlert.id.in_(ids)
            )
        ):
            names["organization_alert", a_id] = title

    result: dict[uuid.UUID, str] = {}
    for log in logs:
        target = _uuid(log.resource_id)
        found: str | None = names.get((log.resource_type or "", target)) if target else None
        fallback = (log.details or {}).get("resource")
        if found is None and isinstance(fallback, str):
            found = fallback
        if found:
            result[log.id] = found
    return result
