"""Who is touching customer data, on which resource, with which access.

Both organization members (``get_data_context``) and embedded visitors
(``app.embed.dependencies``) resolve to a ``DataContext``, so the records, export
and AI endpoints are written once and always go through the same permission engine.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import Depends

from app.audit.models import ActorType
from app.permissions.engine import ResourceAccess
from app.permissions.roles import ROLES_EXPORTING
from app.resources.dependencies import ResourceContext, get_resource_context
from app.resources.models import Resource


@dataclass(frozen=True)
class DataContext:
    resource: Resource
    access: ResourceAccess
    organization_id: uuid.UUID
    project_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_type: ActorType
    # Rate-limit identity: a user, or an embed key + external user.
    actor_key: str
    # Extra audit details identifying a non-user actor (never secrets).
    actor_details: dict[str, Any] = field(default_factory=dict)

    @property
    def can_export(self) -> bool:
        return self.access.role in ROLES_EXPORTING


async def get_data_context(ctx: ResourceContext = Depends(get_resource_context)) -> DataContext:
    user_id = ctx.project.org.current.user.id
    return DataContext(
        resource=ctx.resource,
        access=ctx.access,
        organization_id=ctx.project.project.organization_id,
        project_id=ctx.project.project.id,
        actor_user_id=user_id,
        actor_type=ActorType.USER,
        actor_key=f"user:{user_id}",
    )
