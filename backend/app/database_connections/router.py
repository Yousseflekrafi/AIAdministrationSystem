from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.database import get_db
from app.database_connections import service
from app.database_connections.dependencies import ConnectionContext, get_connection_context
from app.database_connections.schemas import (
    ConnectionCreate,
    ConnectionOut,
    ConnectionTestResult,
    ConnectionUpdate,
)
from app.permissions.roles import Permission
from app.projects.dependencies import ProjectContext, require_project_permission
from app.resources.service import read_schema
from app.schema_introspection.schemas import SchemaInfo

router = APIRouter(tags=["connections"])


class ConnectionCreated(ConnectionOut):
    test: ConnectionTestResult


class ConnectionUpdated(ConnectionOut):
    test: ConnectionTestResult | None


@router.get("/projects/{project_id}/connections", response_model=list[ConnectionOut])
async def list_connections(
    ctx: ProjectContext = Depends(require_project_permission(Permission.CONNECTION_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> list[ConnectionOut]:
    return [
        ConnectionOut.model_validate(c) for c in await service.list_connections(db, ctx.project.id)
    ]


@router.post(
    "/projects/{project_id}/connections",
    response_model=ConnectionCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_connection(
    body: ConnectionCreate,
    request: Request,
    ctx: ProjectContext = Depends(require_project_permission(Permission.CONNECTION_MANAGE)),
    db: AsyncSession = Depends(get_db),
) -> ConnectionCreated:
    connection, result = await service.create_connection(
        db, ctx, body, client=get_client_info(request)
    )
    return ConnectionCreated(**ConnectionOut.model_validate(connection).model_dump(), test=result)


def _require(ctx: ConnectionContext, permission: Permission) -> ConnectionContext:
    ctx.project.org.require(permission)
    return ctx


@router.get("/connections/{connection_id}", response_model=ConnectionOut)
async def get_connection(ctx: ConnectionContext = Depends(get_connection_context)) -> ConnectionOut:
    _require(ctx, Permission.CONNECTION_MANAGE)
    return ConnectionOut.model_validate(ctx.connection)


@router.patch("/connections/{connection_id}", response_model=ConnectionUpdated)
async def update_connection(
    body: ConnectionUpdate,
    request: Request,
    ctx: ConnectionContext = Depends(get_connection_context),
    db: AsyncSession = Depends(get_db),
) -> ConnectionUpdated:
    _require(ctx, Permission.CONNECTION_MANAGE)
    connection, result = await service.update_connection(
        db, ctx.project, ctx.connection, body, client=get_client_info(request)
    )
    return ConnectionUpdated(**ConnectionOut.model_validate(connection).model_dump(), test=result)


@router.delete("/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connection(
    request: Request,
    ctx: ConnectionContext = Depends(get_connection_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    _require(ctx, Permission.CONNECTION_MANAGE)
    await service.delete_connection(
        db, ctx.project, ctx.connection, client=get_client_info(request)
    )


@router.post("/connections/{connection_id}/test", response_model=ConnectionTestResult)
async def test_connection(
    request: Request,
    ctx: ConnectionContext = Depends(get_connection_context),
    db: AsyncSession = Depends(get_db),
) -> ConnectionTestResult:
    _require(ctx, Permission.CONNECTION_MANAGE)
    result = await service.run_health_check(db, ctx.connection)
    record_audit(
        db,
        action="connection.test",
        status=AuditStatus.SUCCESS if result.status.value == "healthy" else AuditStatus.FAILURE,
        actor_user_id=ctx.project.org.current.user.id,
        organization_id=ctx.project.project.organization_id,
        project_id=ctx.project.project.id,
        resource_type="database_connection",
        resource_id=ctx.connection.id,
        client=get_client_info(request),
        details={"status": result.status.value},
    )
    await db.commit()
    return result


@router.get("/connections/{connection_id}/schema", response_model=SchemaInfo)
async def get_schema(
    schema: str | None = Query(default=None, max_length=63),
    ctx: ConnectionContext = Depends(get_connection_context),
) -> SchemaInfo:
    _require(ctx, Permission.RESOURCE_CONFIGURE)
    return await read_schema(ctx.connection, schema=schema)
