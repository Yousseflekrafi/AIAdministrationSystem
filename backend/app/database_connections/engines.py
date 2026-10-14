"""Pooled SQLAlchemy engines for customer databases.

One small pool per connection, keyed by the connection's last update, so editing a
connection's credentials transparently replaces its pool. Credentials are decrypted
only here, in memory, at engine creation; they never leave this module.
"""

import uuid
from datetime import datetime

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.database_connections.models import DatabaseConnection

_engines: dict[uuid.UUID, tuple[datetime, AsyncEngine]] = {}


def _build_engine(connection: DatabaseConnection) -> AsyncEngine:
    settings = get_settings()
    # URL.create escapes every component: no string interpolation of credentials.
    url = URL.create(
        "postgresql+asyncpg",
        username=connection.username,
        password=decrypt_secret(connection.encrypted_password),
        host=connection.host,
        port=connection.port,
        database=connection.database,
    )
    return create_async_engine(
        url,
        pool_size=settings.customer_pool_size,
        max_overflow=0,
        pool_pre_ping=True,
        pool_recycle=1800,
        hide_parameters=True,  # never echo bound values in errors or logs
        connect_args={
            "timeout": settings.customer_connect_timeout_seconds,
            "command_timeout": settings.customer_statement_timeout_ms / 1000 + 5,
            "ssl": connection.ssl_mode,
            "server_settings": {
                "application_name": "aap",
                "statement_timeout": str(settings.customer_statement_timeout_ms),
                "idle_in_transaction_session_timeout": "30000",
            },
        },
    )


def get_customer_engine(connection: DatabaseConnection) -> AsyncEngine:
    cached = _engines.get(connection.id)
    if cached and cached[0] == connection.updated_at:
        return cached[1]
    engine = _build_engine(connection)
    _engines[connection.id] = (connection.updated_at, engine)
    if cached:
        # Old pool: let in-flight work finish; connections close as they are returned.
        cached[1].sync_engine.dispose(close=False)
    return engine


async def dispose_customer_engine(connection_id: uuid.UUID) -> None:
    cached = _engines.pop(connection_id, None)
    if cached:
        await cached[1].dispose()


async def dispose_all_customer_engines() -> None:
    for connection_id in list(_engines):
        await dispose_customer_engine(connection_id)


def build_test_engine(connection: DatabaseConnection) -> AsyncEngine:
    """A throwaway engine (no pooling) for testing unsaved or edited credentials."""
    engine = _build_engine(connection)
    return engine
