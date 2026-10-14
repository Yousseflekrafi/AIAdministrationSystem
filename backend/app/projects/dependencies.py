import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.organizations.dependencies import OrgContext, load_org_context
from app.permissions.roles import Permission
from app.projects.models import Project


@dataclass(frozen=True)
class ProjectContext:
    org: OrgContext
    project: Project


async def get_project_context(
    project_id: uuid.UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectContext:
    return await load_project_context(db, current, project_id)


async def load_project_context(
    db: AsyncSession, current: CurrentUser, project_id: uuid.UUID
) -> ProjectContext:
    project = await db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    try:
        org = await load_org_context(db, current, project.organization_id)
    except NotFoundError:
        # Same response as a missing project: never confirm other tenants' IDs.
        raise NotFoundError("Project not found.") from None
    org.require(Permission.PROJECT_READ)
    return ProjectContext(org=org, project=project)


def require_project_permission(permission: Permission) -> Callable[..., Awaitable[ProjectContext]]:
    async def dependency(ctx: ProjectContext = Depends(get_project_context)) -> ProjectContext:
        ctx.org.require(permission)
        return ctx

    return dependency
