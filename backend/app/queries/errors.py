"""Map customer-database errors to safe API errors.

Driver messages can echo values from the customer's data, so they are never
forwarded; only fixed messages chosen by SQLSTATE are.
"""

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.database_connections.errors import _chain, classify_connection_error, sqlstate_of

logger = get_logger(__name__)


def _err(status: int, code: str, message: str) -> AppError:
    error = AppError(message, code=code)
    error.status_code = status
    return error


def translate_database_error(exc: BaseException) -> AppError:
    state = sqlstate_of(exc)
    logger.info("customer_db_error", sqlstate=state, exc_type=type(exc).__name__)
    if state == "23505":
        return _err(409, "DUPLICATE_VALUE", "A record with the same unique value already exists.")
    if state == "23503":
        return _err(409, "RELATED_RECORDS", "This change conflicts with related records.")
    if state == "23502":
        return _err(422, "MISSING_REQUIRED_VALUE", "A required value is missing.")
    if state == "23514":
        return _err(422, "CHECK_VIOLATION", "A value does not satisfy the table's rules.")
    if state and state.startswith("22"):
        return _err(422, "INVALID_VALUE", "A value has the wrong format for its column.")
    if state == "57014":
        return _err(504, "QUERY_TIMEOUT", "The query took too long and was cancelled.")
    if state == "42501":
        return _err(
            403,
            "DATABASE_PERMISSION_DENIED",
            "The database user is not allowed to perform this operation.",
        )
    if state == "25006":
        return _err(
            403,
            "READ_ONLY_TRANSACTION",
            "This operation is not allowed in a read-only transaction.",
        )
    if any(type(e).__name__ == "DataError" for e in _chain(exc)):
        return _err(422, "INVALID_VALUE", "A value has the wrong type for its column.")
    if state is None or state.startswith("08") or state.startswith("28") or state == "3D000":
        classified = classify_connection_error(exc)
        return _err(503, "DATABASE_UNAVAILABLE", classified.message)
    return _err(502, "DATABASE_ERROR", "The database returned an error.")
