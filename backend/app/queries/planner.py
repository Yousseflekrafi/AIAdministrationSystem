"""Build parameterized SQLAlchemy Core statements from a permission-checked request.

Identifiers come only from the stored resource configuration (validated against the
live schema) and are quoted by SQLAlchemy. Every user-supplied value becomes a bound
parameter after type coercion. No SQL text is ever assembled from request data.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import (
    ColumnClause,
    ColumnElement,
    Select,
    TableClause,
    and_,
    column,
    delete,
    func,
    insert,
    or_,
    select,
    table,
    true,
    update,
)
from sqlalchemy.ext.compiler import compiles

from app.core.exceptions import AppError
from app.permissions.engine import FieldAccessInfo, FieldNotAllowedError, ResourceAccess
from app.queries.schemas import QueryFilter, QuerySort
from app.queries.types import (
    FilterOperator,
    TypeCategory,
    ValueCoercionError,
    coerce_value,
    type_category,
)

MAX_OFFSET = 1_000_000


class DateBucket(ColumnElement[Any]):
    """Start of the day / week / month containing a date — ``date_trunc`` on PostgreSQL,
    equivalent date arithmetic on MySQL. ``bucket`` is one of three fixed literals."""

    inherit_cache = True

    def __init__(self, bucket: str, expr: ColumnElement[Any]) -> None:
        if bucket not in ("day", "week", "month"):
            raise InvalidValueError("Unknown time bucket.")
        self.bucket = bucket
        self.expr = expr
        self.type = expr.type


@compiles(DateBucket)
def _date_bucket_default(element: DateBucket, compiler: Any, **kw: Any) -> str:
    return f"date_trunc('{element.bucket}', {compiler.process(element.expr, **kw)})"


@compiles(DateBucket, "mysql")
def _date_bucket_mysql(element: DateBucket, compiler: Any, **kw: Any) -> str:
    inner = compiler.process(element.expr, **kw)
    if element.bucket == "day":
        return f"DATE({inner})"
    if element.bucket == "week":  # ISO weeks start on Monday, like date_trunc('week')
        return f"DATE_SUB(DATE({inner}), INTERVAL WEEKDAY({inner}) DAY)"
    # No DATE_FORMAT: a literal "%" would clash with the driver's %s parameters.
    return f"DATE_SUB(DATE({inner}), INTERVAL DAYOFMONTH({inner}) - 1 DAY)"


class InvalidValueError(AppError):
    status_code = 422
    code = "INVALID_VALUE"


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def resource_table(access: ResourceAccess) -> TableClause:
    """The table as this user may address it: visible columns plus the primary key.

    Hidden columns are not even part of the table object, so no statement built from
    it can reference them.
    """
    resource = access.resource
    return table(
        resource.table_name,
        *[column(name) for name in selected_columns(access)],
        schema=resource.schema_name,
    )


def _col(t: TableClause, name: str) -> ColumnClause[Any]:
    return t.c[name]


def coerce(info_name: str, data_type: str, value: Any) -> Any:
    try:
        return coerce_value(type_category(data_type), value)
    except ValueCoercionError as exc:
        raise InvalidValueError(f"Invalid value for '{info_name}': {exc}") from exc


def _filter_clause(t: TableClause, info: FieldAccessInfo, f: QueryFilter) -> ColumnElement[bool]:
    col = _col(t, info.name)
    op = f.operator
    if op is FilterOperator.IS_NULL:
        return col.is_(None)
    if op is FilterOperator.NOT_NULL:
        return col.is_not(None)
    if op is FilterOperator.IN:
        values = f.value if isinstance(f.value, list) else [f.value]
        return col.in_([coerce(info.name, info.field.data_type, v) for v in values])
    value = coerce(info.name, info.field.data_type, f.value)
    match op:
        case FilterOperator.EQ:
            return col == value
        case FilterOperator.NEQ:
            return col != value
        case FilterOperator.GT:
            return col > value
        case FilterOperator.GTE:
            return col >= value
        case FilterOperator.LT:
            return col < value
        case FilterOperator.LTE:
            return col <= value
        case FilterOperator.CONTAINS:
            return col.ilike(f"%{_escape_like(str(value))}%", escape="\\")
        case FilterOperator.STARTS_WITH:
            return col.ilike(f"{_escape_like(str(value))}%", escape="\\")
    raise InvalidValueError(f"Unsupported operator '{op}'.")  # pragma: no cover


def where_clause(
    access: ResourceAccess, t: TableClause, filters: Sequence[QueryFilter], search: str | None
) -> ColumnElement[bool]:
    clauses: list[ColumnElement[bool]] = [
        _filter_clause(t, access.filterable(f.field, f.operator), f) for f in filters
    ]
    if search and search.strip():
        searchable = access.searchable_fields
        if not searchable:
            raise InvalidValueError("Search is not available for this resource.")
        pattern = f"%{_escape_like(search.strip())}%"
        clauses.append(or_(*[_col(t, f.name).ilike(pattern, escape="\\") for f in searchable]))
    return and_(true(), *clauses)


def selected_columns(access: ResourceAccess) -> list[str]:
    names = list(access.fields)
    pk = access.single_primary_key
    if pk and pk not in names:
        names.append(pk)
    return names


def build_select(
    access: ResourceAccess,
    *,
    filters: Sequence[QueryFilter],
    search: str | None,
    sort: Sequence[QuerySort],
    page: int,
    page_size: int,
) -> tuple[Select[Any], Select[Any]]:
    t = resource_table(access)
    where = where_clause(access, t, filters, search)
    order = [
        (_col(t, s.field).desc() if s.direction == "desc" else _col(t, s.field).asc())
        for s in sort
        if access.sortable(s.field)
    ]
    if not order:
        default = access.resource.settings.get("default_sort") if access.resource.settings else None
        if (
            default
            and default.get("field") in access.fields
            and access.fields[default["field"]].sortable
        ):
            c = _col(t, default["field"])
            order.append(c.desc() if default.get("direction") == "desc" else c.asc())
    for key in access.resource.primary_key:  # deterministic paging
        order.append(_col(t, key).asc())
    offset = (page - 1) * page_size
    if offset > MAX_OFFSET:
        raise InvalidValueError("Page is too far; narrow the results with filters.")
    rows = (
        select(*[_col(t, n) for n in selected_columns(access)])
        .where(where)
        .order_by(*order)
        .limit(page_size)
        .offset(offset)
    )
    count = select(func.count()).select_from(t).where(where)
    return count, rows


def pk_condition(access: ResourceAccess, t: TableClause, record_id: Any) -> ColumnElement[bool]:
    pk = access.single_primary_key
    if pk is None:
        raise InvalidValueError("This resource has no single-column primary key.")
    data_type = next(f.data_type for f in access.resource.fields if f.column_name == pk)
    return _col(t, pk) == coerce(pk, data_type, record_id)


def build_get_one(access: ResourceAccess, record_id: Any) -> Select[Any]:
    t = resource_table(access)
    return (
        select(*[_col(t, n) for n in selected_columns(access)])
        .where(pk_condition(access, t, record_id))
        .limit(1)
    )


def _coerced_values(access: ResourceAccess, values: dict[str, Any]) -> dict[str, Any]:
    infos = access.writable(values)
    result = {}
    for info in infos:
        raw = values[info.name]
        if isinstance(raw, str) and len(raw) > 10_000:
            raise InvalidValueError(f"Value for '{info.name}' is too long.")
        result[info.name] = coerce(info.name, info.field.data_type, raw)
    return result


def check_values(access: ResourceAccess, values: dict[str, Any]) -> None:
    """Validate that values are writable by this role and coerce to their types."""
    _coerced_values(access, values)


def build_insert(access: ResourceAccess, values: dict[str, Any]) -> Any:
    t = resource_table(access)
    return (
        insert(t)
        .values(_coerced_values(access, values))
        .returning(*[_col(t, n) for n in selected_columns(access)])
        # Databases without RETURNING (MySQL) re-read the row by this key.
        .execution_options(aap_pk=access.single_primary_key)
    )


def build_update(access: ResourceAccess, record_id: Any, values: dict[str, Any]) -> Any:
    t = resource_table(access)
    return (
        update(t)
        .where(pk_condition(access, t, record_id))
        .values(_coerced_values(access, values))
        .returning(*[_col(t, n) for n in selected_columns(access)])
        .execution_options(aap_pk=access.single_primary_key)
    )


def build_delete(access: ResourceAccess, record_ids: Sequence[Any]) -> Any:
    t = resource_table(access)
    pk = access.single_primary_key
    if pk is None:
        raise InvalidValueError("This resource has no single-column primary key.")
    data_type = next(f.data_type for f in access.resource.fields if f.column_name == pk)
    ids = [coerce(pk, data_type, rid) for rid in record_ids]
    return delete(t).where(_col(t, pk).in_(ids)).returning(_col(t, pk)).execution_options(aap_pk=pk)


def build_count_ids(access: ResourceAccess, record_ids: Sequence[Any]) -> Select[Any]:
    t = resource_table(access)
    pk = access.single_primary_key
    if pk is None:
        raise InvalidValueError("This resource has no single-column primary key.")
    data_type = next(f.data_type for f in access.resource.fields if f.column_name == pk)
    ids = [coerce(pk, data_type, rid) for rid in record_ids]
    return select(func.count()).select_from(t).where(_col(t, pk).in_(ids))


TIME_CATEGORIES = (TypeCategory.DATE, TypeCategory.DATETIME)
GROUPABLE = (
    TypeCategory.TEXT,
    TypeCategory.BOOLEAN,
    TypeCategory.INTEGER,
    TypeCategory.UUID,
    TypeCategory.OTHER,
)
MAX_CATEGORY_BUCKETS = 12
MAX_TIME_BUCKETS = 400
NUMERIC = (TypeCategory.INTEGER, TypeCategory.DECIMAL, TypeCategory.FLOAT)
METRICS = ("sum", "avg", "min", "max")


def _metric_column(
    access: ResourceAccess, t: TableClause, metric: str, value_field: str | None
) -> ColumnElement[Any] | None:
    """sum/avg/min/max of a numeric column the role can see unmasked (None = count only)."""
    if metric == "count":
        return None
    if metric not in METRICS or not value_field:
        raise InvalidValueError("Choose a numeric field for this measure.")
    info = access.readable(value_field)
    if info.masked:
        # A masked column's values must not leak through arithmetic either.
        raise FieldNotAllowedError(f"Measuring '{value_field}' is not allowed.")
    if info.category not in NUMERIC:
        raise InvalidValueError(f"'{value_field}' is not a number.")
    target = _col(t, value_field)
    measure = {
        "sum": func.sum(target),
        "avg": func.avg(target),
        "min": func.min(target),
        "max": func.max(target),
    }[metric]
    return measure.label("value")


def build_aggregate(
    access: ResourceAccess,
    *,
    field: str,
    bucket: str,
    filters: Sequence[QueryFilter],
    search: str | None,
    metric: str = "count",
    value_field: str | None = None,
) -> tuple[Select[Any], Select[Any], str]:
    """Count (and optionally sum/avg/min/max a numeric field) per category or time bucket.

    Grouping reveals the distribution of a column, so it is only allowed on fields
    the role may filter on (never hidden or masked columns).
    """
    info = access.readable(field)
    if not info.filterable:
        raise FieldNotAllowedError(f"Charting by '{field}' is not allowed.")
    t = resource_table(access)
    where = where_clause(access, t, filters, search)
    col = _col(t, field)
    value = _metric_column(access, t, metric, value_field)
    measures: list[Any] = [func.count().label("count")]
    if value is not None:
        measures.append(value)
    count = select(func.count()).select_from(t).where(where)
    if info.category in TIME_CATEGORIES:
        key = DateBucket(bucket, col).label("key")
        stmt = (
            select(key, *measures)
            .where(where, col.is_not(None))
            .group_by(key)
            .order_by(key)
            .limit(MAX_TIME_BUCKETS)
        )
        return count, stmt, "time"
    if info.category not in GROUPABLE:
        raise InvalidValueError(f"'{field}' cannot be charted.")
    # "NULLS LAST" spelled portably: MySQL has no NULLS LAST clause.
    order = [value.is_(None), value.desc()] if value is not None else [func.count().desc()]
    stmt = (
        select(col.label("key"), *measures)
        .where(where)
        .group_by(col)
        .order_by(*order, col)
        .limit(MAX_CATEGORY_BUCKETS)
    )
    return count, stmt, "category"
