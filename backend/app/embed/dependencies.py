"""Resolve an embedded visitor to a ``DataContext``.

The embed session token names the embed key, the external visitor and the resources
it may reach. Every request re-checks the key (revocation is immediate), the
organization (suspension), and that the resource is one of the token's resources and
still enabled. Access is then computed by the normal permission engine with the key's
role, so an embedded visitor can never do more than that role inside AAP.
"""

import uuid
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import ActorType
from app.core.database import get_db
from app.core.exceptions import AuthenticationError, NotFoundError, PermissionDeniedError
from app.embed import tokens
from app.embed.models import EmbedKey
from app.organizations.models import Organization, OrganizationStatus
from app.permissions.engine import resolve_access
from app.projects.models import Project
from app.records.context import DataContext
from app.resources.service import get_resource

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class EmbedSession:
    claims: tokens.EmbedClaims
    key: EmbedKey
    organization: Organization


async def get_embed_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> EmbedSession:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError()
    claims = tokens.decode(credentials.credentials, tokens.SESSION)
    if claims is None:
        raise AuthenticationError("Invalid or expired embed session.", code="INVALID_TOKEN")
    key = await db.get(EmbedKey, claims.key_id)
    if key is None or key.revoked_at is not None or key.organization_id != claims.organization_id:
        raise AuthenticationError("This embed key was revoked.", code="EMBED_KEY_REVOKED")
    organization = await db.get(Organization, key.organization_id)
    if organization is None or organization.status is OrganizationStatus.SUSPENDED:
        raise PermissionDeniedError(
            "This organization is suspended.", code="ORGANIZATION_SUSPENDED"
        )
    return EmbedSession(claims=claims, key=key, organization=organization)


def allowed_resource_ids(session: EmbedSession) -> set[uuid.UUID]:
    # Both the token and the key must still include the resource (keys can be narrowed).
    return set(session.claims.resource_ids) & set(session.key.resource_ids)


async def get_embed_data_context(
    resource_id: uuid.UUID,
    session: EmbedSession = Depends(get_embed_session),
    db: AsyncSession = Depends(get_db),
) -> DataContext:
    if resource_id not in allowed_resource_ids(session):
        raise NotFoundError("Resource not found.")
    resource = await get_resource(db, resource_id)
    project = await db.get(Project, resource.project_id) if resource else None
    if (
        resource is None
        or project is None
        or project.organization_id != session.organization.id
        or not resource.enabled
    ):
        raise NotFoundError("Resource not found.")
    claims = session.claims
    return DataContext(
        resource=resource,
        access=resolve_access(session.key.role, resource),
        organization_id=session.organization.id,
        project_id=project.id,
        actor_user_id=None,
        actor_type=ActorType.API_KEY,
        actor_key=f"embed:{session.key.id}:{claims.external_user_id}",
        actor_details={
            "embed_key_id": str(session.key.id),
            "external_user_id": claims.external_user_id,
            "external_user_name": claims.external_user_name,
        },
    )
