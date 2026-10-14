"""Unit tests for the permission engine and the SQL validator (no database)."""

import uuid

import pytest
from sqlalchemy import column, delete, literal_column, select, table, update

from app.core.exceptions import PermissionDeniedError
from app.permissions.engine import FieldNotAllowedError, resolve_access
from app.permissions.roles import OrgRole
from app.queries import planner
from app.queries.schemas import QueryFilter
from app.queries.types import FilterOperator, mask_value
from app.queries.validator import StatementRejectedError, validate_statement
from app.resources.models import FieldAccess, FieldVisibility, Operation, Resource, ResourceField


def make_resource(ops: list[str], *, enabled: bool = True) -> Resource:
    fields = [
        ResourceField(
            column_name="id",
            label="Id",
            data_type="bigint",
            nullable=False,
            visibility=FieldVisibility.VISIBLE,
            access=FieldAccess.READ_ONLY,
            sensitive=False,
            filterable=True,
            sortable=True,
            searchable=False,
            position=1,
        ),
        ResourceField(
            column_name="name",
            label="Name",
            data_type="text",
            nullable=False,
            visibility=FieldVisibility.VISIBLE,
            access=FieldAccess.EDITABLE,
            sensitive=False,
            filterable=True,
            sortable=True,
            searchable=True,
            position=2,
        ),
        ResourceField(
            column_name="email",
            label="Email",
            data_type="text",
            nullable=False,
            visibility=FieldVisibility.VISIBLE,
            access=FieldAccess.EDITABLE,
            sensitive=True,
            filterable=True,
            sortable=True,
            searchable=True,
            position=3,
        ),
        ResourceField(
            column_name="secret",
            label="Secret",
            data_type="text",
            nullable=True,
            visibility=FieldVisibility.HIDDEN,
            access=FieldAccess.READ_ONLY,
            sensitive=False,
            filterable=True,
            sortable=True,
            searchable=False,
            position=4,
        ),
    ]
    return Resource(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        connection_id=uuid.uuid4(),
        slug="users",
        label="Users",
        schema_name="public",
        table_name="users",
        primary_key=["id"],
        allowed_operations=ops,
        enabled=enabled,
        settings={},
        fields=fields,
    )


ALL = ["GET", "POST", "PUT", "DELETE"]


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (OrgRole.OWNER, set(Operation)),
        (OrgRole.ADMIN, set(Operation)),
        (OrgRole.DEVELOPER, {Operation.GET, Operation.POST, Operation.PUT}),
        (OrgRole.ANALYST, {Operation.GET}),
        (OrgRole.VIEWER, {Operation.GET}),
    ],
)
def test_role_operations(role: OrgRole, expected: set[Operation]) -> None:
    assert resolve_access(role, make_resource(ALL)).operations == expected


def test_configuration_caps_every_role() -> None:
    for role in OrgRole:
        access = resolve_access(role, make_resource(["GET", "PUT"]))
        assert Operation.DELETE not in access.operations
        with pytest.raises(PermissionDeniedError) as exc:
            access.require(Operation.DELETE)
        assert exc.value.code == "OPERATION_NOT_ALLOWED"


def test_disabled_resource_grants_nothing() -> None:
    assert (
        resolve_access(OrgRole.OWNER, make_resource(ALL, enabled=False)).operations == frozenset()
    )


def test_hidden_fields_are_absent_and_sensitive_masked() -> None:
    owner = resolve_access(OrgRole.OWNER, make_resource(ALL))
    viewer = resolve_access(OrgRole.VIEWER, make_resource(ALL))
    assert "secret" not in owner.fields
    assert owner.fields["email"].masked is False and viewer.fields["email"].masked is True
    assert viewer.fields["email"].filterable is False and viewer.fields["email"].sortable is False
    assert owner.fields["id"].editable is False  # primary key
    assert viewer.fields["name"].editable is False  # read-only role
    with pytest.raises(FieldNotAllowedError):
        viewer.filterable("email", FilterOperator.EQ)
    with pytest.raises(FieldNotAllowedError):
        owner.readable("secret")
    with pytest.raises(FieldNotAllowedError):
        owner.filterable("id", FilterOperator.CONTAINS)  # contains is for text only


def test_mask_value() -> None:
    assert mask_value("john@example.com") == "j***@example.com"
    assert mask_value("+212600000000") == "+***"
    assert mask_value(None) is None
    assert mask_value("ab") == "***"


def test_planner_output_passes_validator() -> None:
    access = resolve_access(OrgRole.OWNER, make_resource(ALL))
    count, rows = planner.build_select(
        access,
        filters=[QueryFilter(field="name", operator=FilterOperator.CONTAINS, value="a%_")],
        search="x",
        sort=[],
        page=1,
        page_size=10,
    )
    validate_statement(count, access, Operation.GET, max_rows=100)
    validate_statement(rows, access, Operation.GET, max_rows=100)
    sql = str(rows.compile())
    assert "secret" not in sql and "LIMIT" in sql
    validate_statement(
        planner.build_update(access, "1", {"name": "x"}), access, Operation.PUT, max_rows=1
    )
    validate_statement(planner.build_delete(access, ["1"]), access, Operation.DELETE, max_rows=1)


def _t(name: str = "users", schema: str = "public", *cols: str):  # type: ignore[no-untyped-def]
    return table(name, *[column(c) for c in (cols or ("id", "name", "email"))], schema=schema)


@pytest.mark.parametrize(
    ("statement", "op"),
    [
        (select(_t("payments").c.id).limit(10), Operation.GET),  # foreign table
        (select(_t(schema="other").c.id).limit(10), Operation.GET),  # foreign schema
        (select(_t().c.id), Operation.GET),  # no LIMIT
        (select(_t().c.id).limit(100_000), Operation.GET),  # LIMIT too large
        (select(_t("users", "public", "secret").c.secret).limit(5), Operation.GET),  # hidden column
        (select(literal_column("pg_sleep(10)")).limit(1), Operation.GET),  # unbound expression
        (update(_t()).values(name="x"), Operation.PUT),  # no WHERE
        (update(_t()).where(_t().c.name == "a").values(name="x"), Operation.PUT),  # not by PK
        (
            update(_t()).where(_t().c.id == 1).values(email="x"),
            Operation.GET,
        ),  # wrong statement type
        (delete(_t()), Operation.DELETE),  # table-wide delete
    ],
)
def test_validator_rejects(statement: object, op: Operation) -> None:
    access = resolve_access(OrgRole.OWNER, make_resource(ALL))
    with pytest.raises(StatementRejectedError):
        validate_statement(statement, access, op, max_rows=100)


def test_validator_rejects_write_to_non_editable_column() -> None:
    access = resolve_access(OrgRole.DEVELOPER, make_resource(ALL))
    t = _t()
    with pytest.raises(StatementRejectedError):
        validate_statement(
            update(t).where(t.c.id == 1).values(id=5), access, Operation.PUT, max_rows=1
        )


def test_validator_rejects_operation_role_lacks() -> None:
    access = resolve_access(OrgRole.DEVELOPER, make_resource(ALL))
    t = _t()
    with pytest.raises(StatementRejectedError):
        validate_statement(delete(t).where(t.c.id == 1), access, Operation.DELETE, max_rows=1)
