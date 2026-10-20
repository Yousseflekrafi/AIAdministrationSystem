import time
import uuid
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.service import on_connection_health
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import ClientInfo
from app.core.crypto import encrypt_secret
from app.core.database import utcnow
from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.database_connections.engines import build_test_engine, dispose_customer_engine
from app.database_connections.errors import classify_connection_error
from app.database_connections.models import ConnectionStatus, DatabaseConnection, DatabaseEngine
from app.database_connections.network import HostNotAllowedError, validate_host
from app.database_connections.schemas import (
    ConnectionCreate,
    ConnectionTestResult,
    ConnectionUpdate,
)
from app.plans import service as plans
from app.projects.dependencies import ProjectContext

logger = get_logger(__name__)

_PROBE = text(
    "SELECT current_setting('server_version') AS version, "
    "(SELECT rolsuper FROM pg_roles WHERE rolname = current_user) AS superuser, "
    "(SELECT rolcreaterole OR rolcreatedb FROM pg_roles WHERE rolname = current_user) "
    "AS admin_rights"
)


async def _probe_mysql(conn: Any) -> tuple[str, bool, bool]:
    """Version and whether the user holds global admin privileges (from SHOW GRANTS)."""
    version = (await conn.execute(text("SELECT VERSION()"))).scalar_one()
    grants = [str(r[0]).upper() for r in (await conn.execute(text("SHOW GRANTS"))).all()]
    global_grants = [g for g in grants if " ON *.* " in g]
    superuser = any("ALL PRIVILEGES" in g or " SUPER" in g for g in global_grants)
    admin = any("CREATE USER" in g or "WITH GRANT OPTION" in g for g in global_grants)
    return str(version), superuser, admin


async def list_connections(db: AsyncSession, project_id: uuid.UUID) -> list[DatabaseConnection]:
    rows = await db.scalars(
        select(DatabaseConnection)
        .where(DatabaseConnection.project_id == project_id)
        .order_by(DatabaseConnection.name)
    )
    return list(rows)


async def probe(connection: DatabaseConnection) -> ConnectionTestResult:
    """Connect with the stored credentials and report health. Never raises driver errors."""
    try:
        await validate_host(connection.host, connection.port)
    except HostNotAllowedError as exc:
        return ConnectionTestResult(status=ConnectionStatus.ERROR, message=exc.message)
    except Exception as exc:
        message = getattr(exc, "message", "The database host could not be resolved.")
        return ConnectionTestResult(status=ConnectionStatus.UNREACHABLE, message=message)

    engine = build_test_engine(connection)
    start = time.perf_counter()
    try:
        async with engine.connect() as conn:
            if connection.engine is DatabaseEngine.MYSQL:
                version, superuser, admin_rights = await _probe_mysql(conn)
            else:
                row = (await conn.execute(_PROBE)).one()
                version, superuser, admin_rights = row.version, row.superuser, row.admin_rights
        latency = round((time.perf_counter() - start) * 1000, 1)
    except Exception as exc:
        classified = classify_connection_error(exc)
        logger.info(
            "connection_test_failed",
            connection_id=str(connection.id),
            status=classified.status.value,
        )
        return ConnectionTestResult(status=classified.status, message=classified.message)
    finally:
        await engine.dispose()

    warnings = []
    if superuser:
        warnings.append(
            "This user is a database superuser. "
            "Create a dedicated user with only the privileges AAP needs."
        )
    elif admin_rights:
        warnings.append(
            "This user can create roles or databases. A least-privilege user is recommended."
        )
    return ConnectionTestResult(
        status=ConnectionStatus.HEALTHY,
        message="Connected successfully.",
        latency_ms=latency,
        server_version=str(version),
        warnings=warnings,
    )


async def run_health_check(
    db: AsyncSession, connection: DatabaseConnection
) -> ConnectionTestResult:
    previous = connection.status
    result = await probe(connection)
    connection.status = result.status
    connection.last_checked_at = utcnow()
    connection.last_error = None if result.status is ConnectionStatus.HEALTHY else result.message
    await on_connection_health(db, connection, previous)
    return result


async def create_connection(
    db: AsyncSession, ctx: ProjectContext, body: ConnectionCreate, *, client: ClientInfo
) -> tuple[DatabaseConnection, ConnectionTestResult]:
    await plans.enforce(db, ctx.org.organization, "connections")
    await validate_host(body.host, body.port)
    connection = DatabaseConnection(
        id=uuid.uuid4(),
        project_id=ctx.project.id,
        name=body.name,
        engine=body.engine,
        host=body.host,
        port=body.port,
        database=body.database,
        username=body.username,
        encrypted_password=encrypt_secret(body.password),
        ssl_mode=body.ssl_mode,
        updated_at=utcnow(),
    )
    db.add(connection)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A connection with this name already exists.", code="NAME_TAKEN"
        ) from exc
    result = await run_health_check(db, connection)
    record_audit(
        db,
        action="connection.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        project_id=ctx.project.id,
        resource_type="database_connection",
        resource_id=connection.id,
        client=client,
        details={"name": connection.name, "status": result.status.value},
    )
    await db.commit()
    return connection, result


async def update_connection(
    db: AsyncSession,
    ctx: ProjectContext,
    connection: DatabaseConnection,
    body: ConnectionUpdate,
    *,
    client: ClientInfo,
) -> tuple[DatabaseConnection, ConnectionTestResult | None]:
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    password = changes.pop("password", None)
    if "host" in changes or "port" in changes:
        await validate_host(
            changes.get("host", connection.host), changes.get("port", connection.port)
        )
    for key, value in changes.items():
        setattr(connection, key, value)
    if password is not None:
        connection.encrypted_password = encrypt_secret(password)
    connection.updated_at = utcnow()
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "A connection with this name already exists.", code="NAME_TAKEN"
        ) from exc
    await dispose_customer_engine(connection.id)
    result = None
    if changes.keys() - {"name"} or password is not None:
        result = await run_health_check(db, connection)
    record_audit(
        db,
        action="connection.update",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        project_id=ctx.project.id,
        resource_type="database_connection",
        resource_id=connection.id,
        client=client,
        # Field names only; "password" appears as a name, never a value.
        details={"fields": sorted([*changes, *(["password"] if password is not None else [])])},
    )
    await db.commit()
    await db.refresh(connection)
    return connection, result


async def delete_connection(
    db: AsyncSession, ctx: ProjectContext, connection: DatabaseConnection, *, client: ClientInfo
) -> None:
    record_audit(
        db,
        action="connection.delete",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.org.current.user.id,
        organization_id=ctx.project.organization_id,
        project_id=ctx.project.id,
        resource_type="database_connection",
        resource_id=connection.id,
        client=client,
        details={"name": connection.name},
    )
    await db.delete(connection)
    await db.commit()
    await dispose_customer_engine(connection.id)
