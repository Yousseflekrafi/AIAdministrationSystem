import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser, get_current_user
from app.core.client_info import get_client_info
from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.core.text import slugify
from app.organizations.dependencies import load_org_context
from app.organizations.models import Organization, OrganizationMember, OrganizationStatus
from app.permissions.roles import Permission
from app.plans import service as plans
from app.projects.dependencies import (
    ProjectContext,
    get_project_context,
    require_project_permission,
)
from app.projects.models import Project
from app.projects.schemas import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    organization_id: uuid.UUID | None = Query(default=None),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectOut]:
    # Scoped by membership in the query itself: a user only ever sees projects of
    # organizations they belong to and may currently use (same rules as
    # load_org_context: not suspended, two-factor authentication when required).
    stmt = (
        select(Project)
        .join(OrganizationMember, OrganizationMember.organization_id == Project.organization_id)
        .join(Organization, Organization.id == Project.organization_id)
        .where(
            OrganizationMember.user_id == current.user.id,
            Organization.status != OrganizationStatus.SUSPENDED,
        )
        .order_by(Project.name)
    )
    if not current.user.two_factor_enabled:
        stmt = stmt.where(Organization.require_two_factor.is_(False))
    if organization_id is not None:
        stmt = stmt.where(Project.organization_id == organization_id)
    return [ProjectOut.model_validate(p) for p in await db.scalars(stmt)]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    org = await load_org_context(db, current, body.organization_id)
    org.require(Permission.PROJECT_CREATE)
    await plans.enforce(db, org.organization, "projects")
    slug = body.slug or slugify(body.name)
    project = Project(
        organization_id=org.organization.id, name=body.name, slug=slug, description=body.description
    )
    db.add(project)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("A project with this slug already exists.", code="SLUG_TAKEN") from exc
    record_audit(
        db,
        action="project.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=org.organization.id,
        project_id=project.id,
        resource_type="project",
        resource_id=project.id,
        client=get_client_info(request),
    )
    await db.commit()
    return ProjectOut.model_validate(project)


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(ctx: ProjectContext = Depends(get_project_context)) -> ProjectOut:
    return ProjectOut.model_validate(ctx.project)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    body: ProjectUpdate,
    request: Request,
    ctx: ProjectContext = Depends(require_project_permission(Permission.PROJECT_UPDATE)),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is None:
        changes.pop("name")
    for key, value in changes.items():
        setattr(ctx.project, key, value)
    record_audit(
        db,
        action="project.update",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        project_id=ctx.project.id,
        resource_type="project",
        resource_id=ctx.project.id,
        client=get_client_info(request),
        details={"fields": sorted(changes)},
    )
    await db.commit()
    await db.refresh(ctx.project)
    return ProjectOut.model_validate(ctx.project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    request: Request,
    ctx: ProjectContext = Depends(require_project_permission(Permission.PROJECT_DELETE)),
    db: AsyncSession = Depends(get_db),
) -> None:
    record_audit(
        db,
        action="project.delete",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        resource_type="project",
        resource_id=ctx.project.id,
        client=get_client_info(request),
        details={"name": ctx.project.name},
    )
    await db.delete(ctx.project)
    await db.commit()
