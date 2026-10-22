import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.text import SLUG_PATTERN
from app.queries.types import FilterOperator, TypeCategory
from app.resources.models import FieldAccess, FieldVisibility, Operation

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
PgIdentifier = Annotated[str, StringConstraints(min_length=1, max_length=63)]


class SortSetting(BaseModel):
    field: PgIdentifier
    direction: Literal["asc", "desc"] = "asc"


class ResourceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_sort: SortSetting | None = None
    page_size: int = Field(default=25, ge=5, le=100)
    # Changes by roles below admin wait for an owner or admin to approve them.
    require_approval: bool = False


class FieldConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    column_name: PgIdentifier
    label: Label | None = None
    visibility: FieldVisibility = FieldVisibility.VISIBLE
    access: FieldAccess = FieldAccess.READ_ONLY
    sensitive: bool = False
    filterable: bool = False
    sortable: bool = False
    searchable: bool = False


def _unique_operations(value: list[Operation]) -> list[Operation]:
    if len(set(value)) != len(value):
        raise ValueError("Operations must be unique")
    if Operation.GET not in value:
        raise ValueError("GET is required: a resource that cannot be read cannot be administered")
    return [op for op in Operation if op in value]


class ResourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: uuid.UUID
    schema_name: PgIdentifier = "public"
    table_name: PgIdentifier
    slug: Annotated[str, Field(pattern=SLUG_PATTERN, max_length=64)] | None = None
    label: Label | None = None
    allowed_operations: list[Operation] = Field(default_factory=lambda: [Operation.GET])
    enabled: bool = True
    fields: list[FieldConfig] = Field(min_length=1, max_length=500)
    settings: ResourceSettings = Field(default_factory=ResourceSettings)

    _ops = field_validator("allowed_operations")(_unique_operations)


class ResourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: Label | None = None
    allowed_operations: list[Operation] | None = None
    enabled: bool | None = None
    fields: list[FieldConfig] | None = Field(default=None, min_length=1, max_length=500)
    settings: ResourceSettings | None = None

    @field_validator("allowed_operations")
    @classmethod
    def _ops(cls, value: list[Operation] | None) -> list[Operation] | None:
        return None if value is None else _unique_operations(value)


class FieldConfigOut(FieldConfig):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    label: str
    data_type: str
    category: TypeCategory
    nullable: bool
    position: int


class ResourceConfigOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    connection_id: uuid.UUID
    slug: str
    label: str
    schema_name: str
    table_name: str
    primary_key: list[str]
    allowed_operations: list[Operation]
    enabled: bool
    settings: ResourceSettings
    fields: list[FieldConfigOut]
    created_at: datetime
    updated_at: datetime


class FieldView(BaseModel):
    """A field as the current user may use it. Hidden fields never appear."""

    name: str
    label: str
    data_type: str
    category: TypeCategory
    nullable: bool
    editable: bool
    masked: bool
    filterable: bool
    sortable: bool
    searchable: bool
    operators: list[FilterOperator]


class ResourceSummary(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    slug: str
    label: str
    enabled: bool
    operations: list[Operation]


class ResourceView(ResourceSummary):
    primary_key: str | None
    fields: list[FieldView]
    settings: ResourceSettings
