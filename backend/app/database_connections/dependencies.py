import uuid
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.database_connections.models import DatabaseConnection
from app.projects.dependencies import ProjectContext, load_project_context


@dataclass(frozen=True)
class ConnectionContext:
    project: ProjectContext
    connection: DatabaseConnection


async def get_connection_context(
    connection_id: uuid.UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConnectionContext:
    connection = await db.get(DatabaseConnection, connection_id)
    if connection is None:
        raise NotFoundError("Connection not found.")
    try:
        project = await load_project_context(db, current, connection.project_id)
    except NotFoundError:
        raise NotFoundError("Connection not found.") from None
    return ConnectionContext(project=project, connection=connection)
