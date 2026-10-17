"""The structured intent contract between the LLM and AAP.

The model's only job is to translate natural language into this structure. The
structure is untrusted: it is validated here for shape, then checked by the
permission engine (resources, fields, operations, RBAC/ABAC) before any query is
planned. Nothing in this module grants access to anything.
"""

import enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.queries.types import FilterOperator
from app.resources.models import Operation

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")]
ScalarValue = str | int | float | bool | None

MAX_LIMIT = 1000
MAX_FILTERS = 20
MAX_FIELDS = 50
MAX_STRING_VALUE = 500


class IntentType(enum.StrEnum):
    QUERY = "query"
    MUTATION = "mutation"
    # The model could not map the request onto the allowed resources/operations.
    UNSUPPORTED = "unsupported"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _check_scalar(value: Any) -> None:
    if isinstance(value, str) and len(value) > MAX_STRING_VALUE:
        raise ValueError(f"String values are limited to {MAX_STRING_VALUE} characters")


class IntentFilter(_Strict):
    field: Identifier
    operator: FilterOperator
    value: ScalarValue | list[ScalarValue] = None

    @model_validator(mode="after")
    def _check_value(self) -> "IntentFilter":
        if self.operator in (FilterOperator.IS_NULL, FilterOperator.NOT_NULL):
            if self.value is not None:
                raise ValueError(f"'{self.operator}' takes no value")
        elif self.operator is FilterOperator.IN:
            if not isinstance(self.value, list) or not 1 <= len(self.value) <= 100:
                raise ValueError("'in' requires a list of 1 to 100 values")
            for v in self.value:
                _check_scalar(v)
        else:
            if isinstance(self.value, list) or self.value is None:
                raise ValueError(f"'{self.operator}' requires a single non-null value")
            _check_scalar(self.value)
        return self


class IntentSort(_Strict):
    field: Identifier
    direction: Literal["asc", "desc"] = "asc"


class StructuredIntent(_Strict):
    intent: IntentType
    resource: Identifier | None = None
    operation: Operation | None = None
    fields: list[Identifier] = Field(default_factory=list, max_length=MAX_FIELDS)
    filters: list[IntentFilter] = Field(default_factory=list, max_length=MAX_FILTERS)
    sort: list[IntentSort] = Field(default_factory=list, max_length=5)
    limit: int = Field(default=100, ge=1, le=MAX_LIMIT)
    # Column values for POST/PUT.
    values: dict[Identifier, ScalarValue] = Field(default_factory=dict, max_length=MAX_FIELDS)
    # Queries only: summarize instead of listing ("how many orders per status").
    group_by: Identifier | None = None
    bucket: Literal["day", "week", "month"] | None = None
    metric: Literal["count", "sum", "avg", "min", "max"] = "count"
    value_field: Identifier | None = None
    # Short, user-facing explanation when intent is "unsupported".
    reason: Annotated[str, Field(max_length=300)] | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "StructuredIntent":
        if self.intent is IntentType.UNSUPPORTED:
            return self
        if self.resource is None or self.operation is None:
            raise ValueError("resource and operation are required")
        if self.intent is IntentType.QUERY and self.operation is not Operation.GET:
            raise ValueError("a query must use the GET operation")
        if self.intent is IntentType.MUTATION and self.operation is Operation.GET:
            raise ValueError("a mutation must use POST, PUT or DELETE")
        if self.operation in (Operation.POST, Operation.PUT) and not self.values:
            raise ValueError(f"{self.operation} requires values")
        if self.operation in (Operation.GET, Operation.DELETE) and self.values:
            raise ValueError(f"{self.operation} does not take values")
        if self.intent is not IntentType.QUERY and (self.group_by or self.metric != "count"):
            raise ValueError("only queries can be summarized")
        if self.metric != "count" and (self.group_by is None or self.value_field is None):
            raise ValueError(f"metric '{self.metric}' needs group_by and value_field")
        if self.operation in (Operation.PUT, Operation.DELETE) and not self.filters:
            # Refuse table-wide updates/deletes at the contract level.
            raise ValueError(f"{self.operation} requires at least one filter")
        for v in self.values.values():
            _check_scalar(v)
        return self


# Constraints the parser enforces anyway. Left in the decoding grammar they make it huge
# (every ``{0,62}`` repetition is expanded by llama.cpp), which makes local models crawl
# on CPU; ``patternProperties`` is not understood by the grammar converter at all.
_GRAMMAR_ONLY_STRICTNESS = {
    "pattern",
    "maxItems",
    "maxLength",
    "maxProperties",
    "minimum",
    "maximum",
    "title",
    "default",
}
_SCALAR = {"anyOf": [{"type": t} for t in ("string", "integer", "number", "boolean", "null")]}


def _loosen(node: Any) -> Any:
    if isinstance(node, list):
        return [_loosen(n) for n in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _GRAMMAR_ONLY_STRICTNESS:
            continue
        if key == "patternProperties":
            out["additionalProperties"] = _SCALAR
            continue
        out[key] = _loosen(value)
    return out


def intent_json_schema() -> dict[str, Any]:
    """JSON schema handed to the provider for constrained decoding.

    Deliberately looser than the contract: it fixes the shape (keys, enums, types) so
    decoding stays fast, and ``parse_intent`` then validates every limit and pattern.
    """
    return _loosen(StructuredIntent.model_json_schema())  # type: ignore[no-any-return]
