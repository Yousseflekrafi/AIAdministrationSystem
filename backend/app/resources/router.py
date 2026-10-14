from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_info import get_client_info
from app.core.database import get_db
from app.core.exceptions import PermissionDeniedError
from app.permissions.engine import ResourceAccess, resolve_access
from app.permissions.roles import Permission, has_permission
from app.projects.dependencies import (
    ProjectContext,
    get_project_context,
    require_project_permission,
)
from app.queries.types import type_category
from app.resources import service
from app.resources.dependencies import ResourceContext, get_resource_context
from app.resources.models import Operation, Resource
from app.resources.schemas import (
    FieldConfigOut,
    FieldView,
    ResourceConfigOut,
    ResourceCreate,
    ResourceSettings,
    ResourceSummary,
    ResourceUpdate,
    ResourceView,
)

router = APIRouter(tags=["resources"])


def _ops(access: ResourceAccess) -> list[Operation]:
    return [op for op in Operation if op in access.operations]


def summary(resource: Resource, access: ResourceAccess) -> ResourceSummary:
    return ResourceSummary(
        id=resource.id,
        project_id=resource.project_id,
        slug=resource.slug,
        label=resource.label,
        enabled=resource.enabled,
        operations=_ops(access),
    )


def view(resource: Resource, access: ResourceAccess) -> ResourceView:
    return ResourceView(
        **summary(resource, access).model_dump(),
        primary_key=access.single_primary_key,
        settings=ResourceSettings.model_validate(resource.settings or {}),
        fields=[
            FieldView(
                name=f.name,
                label=f.field.label,
                data_type=f.field.data_type,
                category=f.category,
                nullable=f.field.nullable,
                editable=f.editable,
                masked=f.masked,
                filterable=f.filterable,
                sortable=f.sortable,
                searchable=f.searchable,
                operators=sorted(f.operators),
            )
            for f in access.fields.values()
        ],
    )


def config(resource: Resource) -> ResourceConfigOut:
    return ResourceConfigOut(
        id=resource.id,
        project_id=resource.project_id,
        connection_id=resource.connection_id,
        slug=resource.slug,
        label=resource.label,
        schema_name=resource.schema_name,
        table_name=resource.table_name,
        primary_key=list(resource.primary_key),
        allowed_operations=[Operation(op) for op in resource.allowed_operations],
        enabled=resource.enabled,
        settings=ResourceSettings.model_validate(resource.settings or {}),
        fields=[
            FieldConfigOut.model_validate(
                {
                    **{k: getattr(f, k) for k in FieldConfigOut.model_fields if k != "category"},
                    "category": type_category(f.data_type),
                }
            )
            for f in sorted(resource.fields, key=lambda x: x.position)
        ],
        created_at=resource.created_at,
        updated_at=resource.updated_at,
    )


@router.get("/projects/{project_id}/resources", response_model=list[ResourceSummary])
async def list_resources(
    ctx: ProjectContext = Depends(get_project_context), db: AsyncSession = Depends(get_db)
) -> list[ResourceSummary]:
    can_configure = has_permission(ctx.org.role, Permission.RESOURCE_CONFIGURE)
    result = []
    for resource in await service.list_resources(db, ctx.project.id):
        if resource.enabled or can_configure:
            result.append(summary(resource, resolve_access(ctx.org.role, resource)))
    return result


@router.post(
    "/projects/{project_id}/resources",
    response_model=ResourceConfigOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_resource(
    body: ResourceCreate,
    request: Request,
    ctx: ProjectContext = Depends(require_project_permission(Permission.RESOURCE_CONFIGURE)),
    db: AsyncSession = Depends(get_db),
) -> ResourceConfigOut:
    resource = await service.create_resource(db, ctx, body, client=get_client_info(request))
    loaded = await service.get_resource(db, resource.id)
    assert loaded is not None  # noqa: S101
    return config(loaded)


@router.get("/resources/{resource_id}", response_model=ResourceView)
async def get_resource_view(ctx: ResourceContext = Depends(get_resource_context)) -> ResourceView:
    return view(ctx.resource, ctx.access)


def _configurator(ctx: ResourceContext) -> None:
    if not ctx.can_configure:
        raise PermissionDeniedError()


@router.get("/resources/{resource_id}/config", response_model=ResourceConfigOut)
async def get_resource_config(
    ctx: ResourceContext = Depends(get_resource_context),
) -> ResourceConfigOut:
    _configurator(ctx)
    return config(ctx.resource)


@router.patch("/resources/{resource_id}", response_model=ResourceConfigOut)
async def update_resource(
    body: ResourceUpdate,
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> ResourceConfigOut:
    _configurator(ctx)
    resource = await service.update_resource(
        db, ctx.project, ctx.resource, body, client=get_client_info(request)
    )
    return config(resource)


@router.delete("/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resource(
    request: Request,
    ctx: ResourceContext = Depends(get_resource_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    _configurator(ctx)
    await service.delete_resource(db, ctx.project, ctx.resource, client=get_client_info(request))
