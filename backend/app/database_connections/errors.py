"""Translate driver exceptions into safe, credential-free messages and statuses.

Driver messages can contain hostnames, usernames or values, so they are never
returned or stored verbatim; only these fixed messages are.
"""

from dataclasses import dataclass

from app.database_connections.models import ConnectionStatus


@dataclass(frozen=True)
class ClassifiedError:
    status: ConnectionStatus
    message: str


def _chain(exc: BaseException) -> list[BaseException]:
    seen: list[BaseException] = []
    stack: list[BaseException | None] = [exc]
    while stack:
        current = stack.pop()
        if current is None or current in seen:
            continue
        seen.append(current)
        stack.extend([current.__cause__, current.__context__, getattr(current, "orig", None)])
    return seen


def sqlstate_of(exc: BaseException) -> str | None:
    for item in _chain(exc):
        code = getattr(item, "sqlstate", None) or getattr(item, "pgcode", None)
        if isinstance(code, str) and len(code) == 5:
            return code
    return None


def classify_connection_error(exc: BaseException) -> ClassifiedError:
    code = sqlstate_of(exc)
    if code in {"28P01", "28000"}:
        return ClassifiedError(
            ConnectionStatus.AUTH_FAILED, "Authentication failed: check the username and password."
        )
    if code == "3D000":
        return ClassifiedError(ConnectionStatus.ERROR, "The database does not exist.")
    if code == "53300":
        return ClassifiedError(
            ConnectionStatus.ERROR, "The database server has too many connections."
        )
    if code is not None and code.startswith("08"):
        return ClassifiedError(
            ConnectionStatus.UNREACHABLE, "The database server refused or dropped the connection."
        )
    for item in _chain(exc):
        if isinstance(item, TimeoutError):
            return ClassifiedError(ConnectionStatus.UNREACHABLE, "The connection timed out.")
        if isinstance(item, ConnectionRefusedError):
            return ClassifiedError(
                ConnectionStatus.UNREACHABLE, "The connection was refused (is the port correct?)."
            )
        if isinstance(item, OSError):
            return ClassifiedError(
                ConnectionStatus.UNREACHABLE, "The database server could not be reached."
            )
        name = type(item).__name__.lower()
        if "ssl" in name:
            return ClassifiedError(
                ConnectionStatus.ERROR, "The SSL/TLS negotiation failed (check the SSL mode)."
            )
    return ClassifiedError(ConnectionStatus.ERROR, "The connection failed.")
