"""Resource configuration use cases.

Every configuration is validated against the live database schema: the client can
choose *which* tables and columns to expose and how, but data types, primary keys
and nullability always come from introspection, never from the request.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import ClientInfo
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.text import slugify
from app.database_connections.engines import get_customer_engine
from app.database_connections.errors import classify_connection_error
from app.database_connections.models import DatabaseConnection
from app.database_connections.network import validate_host
from app.plans import service as plans
from app.projects.dependencies import ProjectContext
from app.projects.models import Project
from app.queries.types import TypeCategory
from app.resources.models import FieldAccess, FieldVisibility, Operation, Resource, ResourceField
from app.resources.schemas import FieldConfig, ResourceCreate, ResourceSettings, ResourceUpdate
from app.schema_introspection.schemas import SchemaInfo, TableInfo
from app.schema_introspection.service import introspect


class InvalidConfigurationError(AppError):
    status_code = 422
    code = "INVALID_CONFIGURATION"


class DatabaseUnavailableError(AppError):
    status_code = 503
    code = "DATABASE_UNAVAILABLE"


async def read_schema(
    connection: DatabaseConnection, *, schema: str | None = None, table: str | None = None
) -> SchemaInfo:
    await validate_host(connection.host, connection.port)
    try:
        return await introspect(get_customer_engine(connection), schema=schema, table=table)
    except (DBAPIError, OSError, TimeoutError) as exc:
        raise DatabaseUnavailableError(classify_connection_error(exc).message) from exc


async def load_table(
    connection: DatabaseConnection, schema_name: str, table_name: str
) -> TableInfo:
    info = await read_schema(connection, schema=schema_name, table=table_name)
    if not info.tables:
        raise InvalidConfigurationError(f"Table {schema_name}.{table_name} was not found.")
    return info.tables[0]


def build_fields(
    table: TableInfo, configs: list[FieldConfig], operations: list[Operation]
) -> tuple[list[ResourceField], list[str]]:
    columns = {c.name: c for c in table.columns}
    names = [c.column_name for c in configs]
    if len(set(names)) != len(names):
        raise InvalidConfigurationError("Each column can only be configured once.")
    unknown = [n for n in names if n not in columns]
    if unknown:
        raise InvalidConfigurationError(f"Unknown columns: {', '.join(unknown)}.")

    pk = table.primary_key
    writes = {Operation.POST, Operation.PUT, Operation.DELETE} & set(operations)
    if writes and len(pk) != 1:
        raise InvalidConfigurationError(
            "Create, update and delete require a table with a single-column primary key."
        )
    privileges = table.privileges
    missing_priv = [
        op.value
        for op, allowed in (
            (Operation.GET, privileges.select),
            (Operation.POST, privileges.insert),
            (Operation.PUT, privileges.update),
            (Operation.DELETE, privileges.delete),
        )
        if op in operations and not allowed
    ]
    if missing_priv:
        raise InvalidConfigurationError(
            f"The database user lacks the privileges for: {', '.join(missing_priv)}."
        )

    by_name = {c.column_name: c for c in configs}
    # The primary key is always known to AAP (hidden if not chosen), so rows can be addressed.
    for key in pk:
        if key not in by_name:
            by_name[key] = FieldConfig(column_name=key, visibility=FieldVisibility.HIDDEN)

    fields = []
    for name, cfg in by_name.items():
        column = columns[name]
        editable = cfg.access is FieldAccess.EDITABLE
        if editable and (name in pk or column.is_generated or column.is_identity):
            raise InvalidConfigurationError(
                f"Column '{name}' is generated or a primary key and cannot be editable."
            )
        if editable and cfg.visibility is FieldVisibility.HIDDEN:
            raise InvalidConfigurationError(f"Hidden column '{name}' cannot be editable.")
        if cfg.searchable and column.category is not TypeCategory.TEXT:
            raise InvalidConfigurationError(f"Only text columns can be searchable ('{name}').")
        if cfg.sortable and column.category in (TypeCategory.JSON, TypeCategory.OTHER):
            raise InvalidConfigurationError(f"Column '{name}' cannot be sorted.")
        fields.append(
            ResourceField(
                column_name=name,
                label=cfg.label or name.replace("_", " ").capitalize(),
                data_type=column.data_type,
                nullable=column.nullable,
                visibility=cfg.visibility,
                access=cfg.access,
                sensitive=cfg.sensitive,
                filterable=cfg.filterable,
                sortable=cfg.sortable,
                searchable=cfg.searchable,
                position=column.position,
            )
        )

    if Operation.POST in operations:
        required = [
            c.name
            for c in table.columns
            if not c.nullable and not c.has_default and not c.is_identity and not c.is_generated
        ]
        not_editable = [
            n for n in required if n not in by_name or by_name[n].access is not FieldAccess.EDITABLE
        ]
        if not_editable:
            raise InvalidConfigurationError(
                "To allow creating records, these required columns must be editable: "
                f"{', '.join(not_editable)}."
            )
    if not any(f.visibility is FieldVisibility.VISIBLE for f in fields):
        raise InvalidConfigurationError("At least one column must be visible.")
    return fields, pk


def validate_settings(settings: ResourceSettings, fields: list[ResourceField]) -> None:
    if settings.default_sort:
        f = next((x for x in fields if x.column_name == settings.default_sort.field), None)
        if f is None or not f.sortable or f.visibility is not FieldVisibility.VISIBLE:
            raise InvalidConfigurationError("The default sort must use a visible, sortable column.")


async def get_resource(db: AsyncSession, resource_id: uuid.UUID) -> Resource | None:
    return await db.scalar(
        select(Resource).where(Resource.id == resource_id).options(selectinload(Resource.fields))
    )


async def list_resources(db: AsyncSession, project_id: uuid.UUID) -> list[Resource]:
    rows = await db.scalars(
        select(Resource)
        .where(Resource.project_id == project_id)
        .options(selectinload(Resource.fields))
        .order_by(Resource.label)
    )
    return list(rows)


async def create_resource(
    db: AsyncSession, ctx: ProjectContext, body: ResourceCreate, *, client: ClientInfo | None
) -> Resource:
    await plans.enforce(db, ctx.org.organization, "resources")
    return await create_resource_for_project(
        db, ctx.project, ctx.org.current.user.id, body, client=client
    )


async def create_resource_for_project(
    db: AsyncSession,
    project: Project,
    actor_user_id: uuid.UUID,
    body: ResourceCreate,
    *,
    client: ClientInfo | None,
) -> Resource:
    connection = await db.get(DatabaseConnection, body.connection_id)
    if connection is None or connection.project_id != project.id:
        raise NotFoundError("Connection not found.")
    table = await load_table(connection, body.schema_name, body.table_name)
    fields, pk = build_fields(table, body.fields, body.allowed_operations)
    validate_settings(body.settings, fields)
    resource = Resource(
        project_id=project.id,
        connection_id=connection.id,
        slug=body.slug or slugify(body.table_name),
        label=body.label or body.table_name.replace("_", " ").capitalize(),
        schema_name=table.schema_name,
        table_name=table.name,
        primary_key=pk,
        allowed_operations=[op.value for op in body.allowed_operations],
        enabled=body.enabled,
        settings=body.settings.model_dump(),
        fields=fields,
    )
    db.add(resource)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "This table or slug is already configured in this project.", code="RESOURCE_EXISTS"
        ) from exc
    record_audit(
        db,
        action="resource.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=actor_user_id,
        organization_id=project.organization_id,
        project_id=project.id,
        resource_type="resource",
        resource_id=resource.id,
        client=client,
        details={
            "table": f"{table.schema_name}.{table.name}",
            "operations": resource.allowed_operations,
            "fields": sorted(f.column_name for f in fields),
        },
    )
    await db.commit()
    return resource


async def update_resource(
    db: AsyncSession,
    ctx: ProjectContext,
    resource: Resource,
    body: ResourceUpdate,
    *,
    client: ClientInfo,
) -> Resource:
    operations = body.allowed_operations or [Operation(op) for op in resource.allowed_operations]
    settings = body.settings or ResourceSettings.model_validate(resource.settings)
    if body.fields is not None or body.allowed_operations is not None:
        connection = await db.get(DatabaseConnection, resource.connection_id)
        if connection is None:
            raise NotFoundError("Connection not found.")
        table = await load_table(connection, resource.schema_name, resource.table_name)
        configs = body.fields or [
            FieldConfig.model_validate(f, from_attributes=True) for f in resource.fields
        ]
        fields, pk = build_fields(table, configs, operations)
        validate_settings(settings, fields)
        resource.fields.clear()
        await db.flush()
        resource.fields.extend(fields)
        resource.primary_key = pk
    else:
        validate_settings(settings, list(resource.fields))
    if body.label is not None:
        resource.label = body.label
    if body.enabled is not None:
        resource.enabled = body.enabled
    resource.allowed_operations = [op.value for op in operations]
    resource.settings = settings.model_dump()
    record_audit(
        db,
        action="resource.update",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        project_id=ctx.project.id,
        resource_type="resource",
        resource_id=resource.id,
        client=client,
        details={
            "changed": sorted(body.model_dump(exclude_unset=True)),
            "operations": resource.allowed_operations,
        },
    )
    await db.commit()
    refreshed = await get_resource(db, resource.id)
    assert refreshed is not None  # noqa: S101 - just committed
    return refreshed


async def delete_resource(
    db: AsyncSession, ctx: ProjectContext, resource: Resource, *, client: ClientInfo
) -> None:
    record_audit(
        db,
        action="resource.delete",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        project_id=ctx.project.id,
        resource_type="resource",
        resource_id=resource.id,
        client=client,
        details={"table": f"{resource.schema_name}.{resource.table_name}"},
    )
    await db.delete(resource)
    await db.commit()
