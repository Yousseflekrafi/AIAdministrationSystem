from pydantic import BaseModel, Field

from app.queries.types import TypeCategory


class ColumnInfo(BaseModel):
    name: str
    data_type: str
    category: TypeCategory
    nullable: bool
    has_default: bool
    is_identity: bool
    is_generated: bool
    position: int


class ForeignKeyInfo(BaseModel):
    name: str
    columns: list[str]
    ref_schema: str
    ref_table: str
    ref_columns: list[str]


class ConstraintInfo(BaseModel):
    name: str
    columns: list[str] = Field(default_factory=list)
    definition: str | None = None


class IndexInfo(BaseModel):
    name: str
    unique: bool
    primary: bool
    definition: str


class TablePrivileges(BaseModel):
    select: bool
    insert: bool
    update: bool
    delete: bool


class TableInfo(BaseModel):
    schema_name: str
    name: str
    kind: str  # table | partitioned_table | view | materialized_view
    estimated_rows: int | None
    privileges: TablePrivileges
    columns: list[ColumnInfo]
    primary_key: list[str]
    foreign_keys: list[ForeignKeyInfo]
    unique_constraints: list[ConstraintInfo]
    check_constraints: list[ConstraintInfo]
    indexes: list[IndexInfo]


class SchemaInfo(BaseModel):
    schemas: list[str]
    tables: list[TableInfo]
