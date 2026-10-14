import uuid
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.permissions.engine import ResourceAccess, resolve_access
from app.permissions.roles import Permission, has_permission
from app.projects.dependencies import ProjectContext, load_project_context
from app.resources.models import Resource
from app.resources.service import get_resource


@dataclass(frozen=True)
class ResourceContext:
    project: ProjectContext
    resource: Resource
    access: ResourceAccess

    @property
    def can_configure(self) -> bool:
        return has_permission(self.project.org.role, Permission.RESOURCE_CONFIGURE)


async def get_resource_context(
    resource_id: uuid.UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResourceContext:
    resource = await get_resource(db, resource_id)
    if resource is None:
        raise NotFoundError("Resource not found.")
    try:
        project = await load_project_context(db, current, resource.project_id)
    except NotFoundError:
        raise NotFoundError("Resource not found.") from None
    ctx = ResourceContext(
        project=project, resource=resource, access=resolve_access(project.org.role, resource)
    )
    if not resource.enabled and not ctx.can_configure:
        raise NotFoundError("Resource not found.")
    return ctx
