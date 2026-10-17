"""Shared query vocabulary: filter operators and column type categories.

Used by the records API, the query planner and the AI intent contract, so a filter
means exactly the same thing whether a person or the model produced it.
"""

import enum
import re
import uuid
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any


class FilterOperator(enum.StrEnum):
    EQ = "eq"
    NEQ = "neq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    CONTAINS = "contains"
    STARTS_WITH = "starts_with"
    IN = "in"
    IS_NULL = "is_null"
    NOT_NULL = "not_null"


class TypeCategory(enum.StrEnum):
    INTEGER = "integer"
    DECIMAL = "decimal"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    TIME = "time"
    UUID = "uuid"
    TEXT = "text"
    JSON = "json"
    OTHER = "other"


_PREFIXES: list[tuple[tuple[str, ...], TypeCategory]] = [
    # PostgreSQL format_type names, then MySQL / MariaDB COLUMN_TYPE names.
    (("smallint", "integer", "bigint"), TypeCategory.INTEGER),
    (("tinyint", "mediumint", "int", "year"), TypeCategory.INTEGER),
    (("numeric", "decimal", "money"), TypeCategory.DECIMAL),
    (("real", "double precision", "double", "float"), TypeCategory.FLOAT),
    (("boolean", "bool"), TypeCategory.BOOLEAN),
    (("timestamp", "datetime"), TypeCategory.DATETIME),
    (("date",), TypeCategory.DATE),
    (("time",), TypeCategory.TIME),
    (("uuid",), TypeCategory.UUID),
    (("text", "character varying", "character", "citext", "name"), TypeCategory.TEXT),
    (
        ("varchar", "char", "tinytext", "mediumtext", "longtext", "enum", "set"),
        TypeCategory.TEXT,
    ),
    (("json", "jsonb"), TypeCategory.JSON),
]
# MySQL has no boolean type: BOOLEAN columns are tinyint(1) (and bit(1) is used too).
_MYSQL_BOOLEAN = re.compile(r"^(tinyint\(1\)|bit\(1\))( unsigned)?$")


def type_category(data_type: str) -> TypeCategory:
    """Map a PostgreSQL ``format_type`` string (e.g. ``numeric(10,2)``) or a MySQL
    ``COLUMN_TYPE`` (e.g. ``int(11) unsigned``) to a category."""
    normalized = data_type.lower().strip()
    if _MYSQL_BOOLEAN.match(normalized):
        return TypeCategory.BOOLEAN
    if normalized.endswith("[]"):
        return TypeCategory.OTHER
    base = re.split(r"[(\s]", normalized, maxsplit=1)[0] if normalized else ""
    for names, category in _PREFIXES:
        for name in names:
            if (
                normalized == name
                or normalized.startswith(name + "(")
                or normalized.startswith(name + " ")
            ):
                return category
            if base == name and " " not in name:
                return category
    return TypeCategory.OTHER


TEXT_LIKE = frozenset({TypeCategory.TEXT})
ORDERED = frozenset(
    {
        TypeCategory.INTEGER,
        TypeCategory.DECIMAL,
        TypeCategory.FLOAT,
        TypeCategory.DATE,
        TypeCategory.DATETIME,
        TypeCategory.TIME,
        TypeCategory.TEXT,
    }
)


def operators_for(category: TypeCategory) -> frozenset[FilterOperator]:
    base = {
        FilterOperator.EQ,
        FilterOperator.NEQ,
        FilterOperator.IN,
        FilterOperator.IS_NULL,
        FilterOperator.NOT_NULL,
    }
    if category in ORDERED:
        base |= {FilterOperator.GT, FilterOperator.GTE, FilterOperator.LT, FilterOperator.LTE}
    if category in TEXT_LIKE:
        base |= {FilterOperator.CONTAINS, FilterOperator.STARTS_WITH}
    if category is TypeCategory.BOOLEAN:
        base = {
            FilterOperator.EQ,
            FilterOperator.NEQ,
            FilterOperator.IS_NULL,
            FilterOperator.NOT_NULL,
        }
    if category is TypeCategory.JSON:
        base = {FilterOperator.IS_NULL, FilterOperator.NOT_NULL}
    return frozenset(base)


class ValueCoercionError(ValueError):
    pass


_TRUE = {"true", "1", "yes", "t"}
_FALSE = {"false", "0", "no", "f"}


def coerce_value(category: TypeCategory, value: Any) -> Any:
    """Convert an untrusted JSON/query-string value to the Python type the column needs.

    Values are always sent to the database as bound parameters; coercion only makes
    them the right type and rejects garbage early with a clear error.
    """
    if value is None:
        return None
    try:
        match category:
            case TypeCategory.INTEGER:
                if isinstance(value, bool):
                    raise ValueCoercionError
                if isinstance(value, float) and not value.is_integer():
                    raise ValueCoercionError
                result = int(value)
                if not -(2**63) <= result < 2**63:
                    raise ValueCoercionError
                return result
            case TypeCategory.DECIMAL:
                if isinstance(value, bool):
                    raise ValueCoercionError
                number = Decimal(str(value))
                if not number.is_finite():
                    raise ValueCoercionError
                return number
            case TypeCategory.FLOAT:
                if isinstance(value, bool):
                    raise ValueCoercionError
                return float(value)
            case TypeCategory.BOOLEAN:
                if isinstance(value, bool):
                    return value
                text = str(value).strip().lower()
                if text in _TRUE:
                    return True
                if text in _FALSE:
                    return False
                raise ValueCoercionError
            case TypeCategory.DATE:
                return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
            case TypeCategory.DATETIME:
                if isinstance(value, datetime):
                    return value
                parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                return parsed
            case TypeCategory.TIME:
                return value if isinstance(value, time) else time.fromisoformat(str(value))
            case TypeCategory.UUID:
                return uuid.UUID(str(value))
            case TypeCategory.JSON:
                return value
            case _:
                if isinstance(value, dict | list):
                    raise ValueCoercionError
                return str(value)
    except (ValueError, TypeError, ArithmeticError, InvalidOperation) as exc:
        raise ValueCoercionError(f"Expected a {category.value} value") from exc


def to_json_value(value: Any) -> Any:
    """Serialize a database value for the API without losing precision."""
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, bytes | memoryview):
        return "<binary>"
    if isinstance(value, dict | list):
        return value
    return str(value)


def mask_value(value: Any) -> str | None:
    """Mask a sensitive value for roles that may not see it (``j***@example.com``)."""
    if value is None:
        return None
    text = str(to_json_value(value))
    if "@" in text:
        local, _, domain = text.partition("@")
        return f"{local[:1]}***@{domain}"
    if len(text) <= 2:
        return "***"
    return f"{text[:1]}***"
