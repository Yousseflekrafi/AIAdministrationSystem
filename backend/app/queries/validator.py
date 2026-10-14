"""SQL validation: a final, independent check of every statement before execution.

The planner only builds statements from permission-checked input, so this should
never fail. It exists as defense in depth (spec §9): it walks the statement tree and
rejects it if it touches any table other than the resource's own, references columns
outside the configuration, has the wrong statement type, lacks a row limit on reads,
or lacks a primary-key predicate on writes.
"""

from typing import Any

from sqlalchemy import ColumnClause, Delete, Insert, Select, TableClause, Update
from sqlalchemy.sql import visitors
from sqlalchemy.sql.dml import ValuesBase

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.permissions.engine import ResourceAccess
from app.resources.models import Operation

logger = get_logger(__name__)

_STATEMENT_TYPES: dict[Operation, type] = {
    Operation.GET: Select,
    Operation.POST: Insert,
    Operation.PUT: Update,
    Operation.DELETE: Delete,
}


class StatementRejectedError(AppError):
    status_code = 403
    code = "STATEMENT_REJECTED"
    message = "The query was rejected by the SQL validator."


def _reject(reason: str) -> None:
    logger.warning("sql_validator_rejected", reason=reason)
    raise StatementRejectedError()


def validate_statement(
    statement: Any, access: ResourceAccess, operation: Operation, *, max_rows: int
) -> None:
    expected = _STATEMENT_TYPES[operation]
    if not isinstance(statement, expected):
        _reject(f"statement type {type(statement).__name__} does not match {operation}")
    if operation not in access.operations:
        _reject("operation not permitted")

    resource = access.resource
    configured = {f.column_name for f in resource.fields}
    visible = set(access.fields) | set(resource.primary_key)

    for element in visitors.iterate(statement):
        if isinstance(element, TableClause) and not isinstance(element, ColumnClause):
            if (element.schema, element.name) != (resource.schema_name, resource.table_name):
                _reject(f"foreign table {element.schema}.{element.name}")
        elif isinstance(element, ColumnClause):
            if element.is_literal and element.name == "*" and element.table is None:
                continue  # COUNT(*)
            if element.table is None:
                _reject(f"unbound column {element.name}")
            if element.name not in configured:
                _reject(f"unconfigured column {element.name}")
            if element.name not in visible:
                _reject(f"hidden column {element.name}")

    if isinstance(statement, Select):
        is_count = (
            statement._limit_clause is None
            and len(statement.selected_columns) == 1
            and not any(isinstance(c, ColumnClause) for c in statement.selected_columns)
        )
        if not is_count:
            limit = statement._limit
            if limit is None or limit > max_rows:
                _reject("read without a bounded LIMIT")

    if isinstance(statement, ValuesBase) and not isinstance(statement, Delete):
        params: dict[Any, Any] = dict(statement._values or {})
        names = {getattr(k, "name", k) for k in params}
        editable = {n for n, f in access.fields.items() if f.editable}
        if not names or not names <= editable:
            _reject("write to non-editable column")

    if isinstance(statement, Update | Delete):
        where = statement.whereclause
        if where is None:
            _reject("write without WHERE")
        pk = set(resource.primary_key)
        referenced = {c.name for c in visitors.iterate(where) if isinstance(c, ColumnClause)}
        if not referenced or not referenced <= pk:
            _reject("write not addressed by primary key")
