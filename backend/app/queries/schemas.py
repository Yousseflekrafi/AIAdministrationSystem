from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.queries.types import FilterOperator

FieldName = Annotated[str, Field(min_length=1, max_length=63)]
Scalar = str | int | float | bool | None


class QueryFilter(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    field: FieldName
    operator: FilterOperator
    value: Scalar | list[Scalar] = None

    @model_validator(mode="after")
    def _check(self) -> "QueryFilter":
        if self.operator in (FilterOperator.IS_NULL, FilterOperator.NOT_NULL):
            if self.value is not None:
                raise ValueError(f"'{self.operator}' takes no value")
        elif self.operator is FilterOperator.IN:
            if not isinstance(self.value, list) or not 1 <= len(self.value) <= 100:
                raise ValueError("'in' requires a list of 1 to 100 values")
        elif isinstance(self.value, list) or self.value is None:
            raise ValueError(f"'{self.operator}' requires a single non-null value")
        values = self.value if isinstance(self.value, list) else [self.value]
        if any(isinstance(v, str) and len(v) > 500 for v in values):
            raise ValueError("Filter values are limited to 500 characters")
        return self


class QuerySort(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    field: FieldName
    direction: Literal["asc", "desc"] = "asc"


class RecordQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1, le=100_000)
    page_size: int | None = Field(default=None, ge=1, le=1000)
    search: Annotated[str, Field(max_length=200)] | None = None
    filters: list[QueryFilter] = Field(default_factory=list, max_length=20)
    sort: list[QuerySort] = Field(default_factory=list, max_length=3)


class RecordValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: dict[FieldName, Any] = Field(min_length=1, max_length=200)


class RecordOut(BaseModel):
    id: str | None
    values: dict[str, Any]


class RecordPage(BaseModel):
    items: list[RecordOut]
    total: int
    page: int
    page_size: int


class BulkDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str | int] = Field(min_length=1)
    # Must be exactly "DELETE" to execute; omit to only preview.
    confirm: str | None = None


class BulkDeleteResult(BaseModel):
    matched: int
    deleted: int
    executed: bool


class AggregateBucket(BaseModel):
    key: Any
    count: int
    # The measure for sum/avg/min/max (None for plain counts or empty groups).
    value: float | None = None


class AggregateResult(BaseModel):
    field: str
    kind: Literal["category", "time"]
    bucket: str | None
    metric: Literal["count", "sum", "avg", "min", "max"] = "count"
    value_field: str | None = None
    buckets: list[AggregateBucket]
    total: int
