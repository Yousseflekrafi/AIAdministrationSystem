"""Execute validated statements against a customer database.

Reads run in READ ONLY transactions. Writes run in a transaction that is rolled back
if the number of affected rows differs from what was expected. Statement timeouts are
enforced by the connection settings (see database_connections.engines).
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Executable, text
from sqlalchemy.engine import Row
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.exceptions import AppError
from app.queries.errors import translate_database_error

# Only database/driver failures are translated; programming errors still surface as 500s.
_DB_ERRORS = (DBAPIError, OSError, TimeoutError)


class UnexpectedRowCountError(AppError):
    status_code = 409
    code = "UNEXPECTED_ROW_COUNT"
    message = "The operation would affect an unexpected number of records and was cancelled."


async def run_read(
    engine: AsyncEngine, count: Executable | None, rows: Executable
) -> tuple[int | None, Sequence[Row[Any]]]:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            total = (await conn.execute(count)).scalar_one() if count is not None else None
            result = (await conn.execute(rows)).fetchall()
            await conn.rollback()
            return total, result
    except _DB_ERRORS as exc:
        raise translate_database_error(exc) from exc


async def run_scalar(engine: AsyncEngine, statement: Executable) -> Any:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            value: Any = (await conn.execute(statement)).scalar_one()
            await conn.rollback()
            return value
    except _DB_ERRORS as exc:
        raise translate_database_error(exc) from exc


async def run_write(
    engine: AsyncEngine, statement: Executable, *, expected: int | None
) -> Sequence[Row[Any]]:
    try:
        async with engine.connect() as conn:
            async with conn.begin() as tx:
                result = (await conn.execute(statement)).fetchall()
                if expected is not None and len(result) != expected:
                    await tx.rollback()
                    raise UnexpectedRowCountError()
            return result
    except _DB_ERRORS as exc:
        raise translate_database_error(exc) from exc
