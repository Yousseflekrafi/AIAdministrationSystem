"""The permission engine for customer data: the final authority on data access.

Effective access = resource configuration (what the customer allows at all)
                 ∩ role data permissions (what this member may do)
                 ∩ column configuration (visible / editable / sensitive).
ABAC row predicates plug in here in a later phase.

Every records endpoint and, later, every AI intent goes through ``ResourceAccess``.
Nothing that touches customer data may bypass it.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.core.exceptions import AppError, PermissionDeniedError
from app.permissions.roles import ROLE_DATA_OPERATIONS, ROLES_SEEING_SENSITIVE, OrgRole
from app.queries.types import FilterOperator, TypeCategory, operators_for, type_category
from app.resources.models import FieldAccess, FieldVisibility, Operation, Resource, ResourceField

_VERBS = {
    Operation.GET: "read",
    Operation.POST: "create",
    Operation.PUT: "update",
    Operation.DELETE: "delete",
}


class FieldNotAllowedError(AppError):
    status_code = 403
    code = "FIELD_NOT_ALLOWED"


@dataclass(frozen=True)
class FieldAccessInfo:
    field: ResourceField
    category: TypeCategory
    masked: bool
    editable: bool
    filterable: bool
    sortable: bool
    searchable: bool

    @property
    def name(self) -> str:
        return self.field.column_name

    @property
    def operators(self) -> frozenset[FilterOperator]:
        return operators_for(self.category) if self.filterable else frozenset()


@dataclass(frozen=True)
class ResourceAccess:
    resource: Resource
    role: OrgRole
    operations: frozenset[Operation]
    fields: dict[str, FieldAccessInfo] = field(default_factory=dict)  # visible fields only

    @property
    def label(self) -> str:
        return self.resource.label

    @property
    def single_primary_key(self) -> str | None:
        pk = self.resource.primary_key
        return pk[0] if len(pk) == 1 else None

    def configured(self, op: Operation) -> bool:
        return self.resource.enabled and op.value in self.resource.allowed_operations

    def require(self, op: Operation) -> None:
        if not self.configured(op):
            raise PermissionDeniedError(
                f"The {op.value} operation is not enabled for {self.label}.",
                code="OPERATION_NOT_ALLOWED",
            )
        if op not in self.operations:
            raise PermissionDeniedError(
                f"You do not have permission to {_VERBS[op]} {self.label.lower()}."
            )

    def readable(self, name: str) -> FieldAccessInfo:
        info = self.fields.get(name)
        if info is None:
            # Same answer for "hidden" and "does not exist": hidden columns stay secret.
            raise FieldNotAllowedError(f"Unknown field '{name}'.")
        return info

    def filterable(self, name: str, operator: FilterOperator) -> FieldAccessInfo:
        info = self.readable(name)
        if not info.filterable:
            raise FieldNotAllowedError(f"Filtering on '{name}' is not allowed.")
        if operator not in info.operators:
            raise FieldNotAllowedError(
                f"Operator '{operator.value}' is not supported for '{name}'."
            )
        return info

    def sortable(self, name: str) -> FieldAccessInfo:
        info = self.readable(name)
        if not info.sortable:
            raise FieldNotAllowedError(f"Sorting by '{name}' is not allowed.")
        return info

    def writable(self, names: Iterable[str]) -> list[FieldAccessInfo]:
        result = []
        for name in names:
            info = self.fields.get(name)
            if info is None or not info.editable:
                raise FieldNotAllowedError(f"Field '{name}' cannot be edited.")
            result.append(info)
        return result

    @property
    def searchable_fields(self) -> list[FieldAccessInfo]:
        return [f for f in self.fields.values() if f.searchable]


def resolve_access(role: OrgRole, resource: Resource) -> ResourceAccess:
    configured = (
        {Operation(op) for op in resource.allowed_operations} if resource.enabled else set()
    )
    operations = frozenset(configured & ROLE_DATA_OPERATIONS.get(role, frozenset()))
    sees_sensitive = role in ROLES_SEEING_SENSITIVE
    can_write = bool(operations & {Operation.POST, Operation.PUT})
    pk = set(resource.primary_key)

    fields: dict[str, FieldAccessInfo] = {}
    for f in sorted(resource.fields, key=lambda x: x.position):
        if f.visibility is not FieldVisibility.VISIBLE:
            continue
        category = type_category(f.data_type)
        masked = f.sensitive and not sees_sensitive
        usable = not masked  # masked values can't be probed via filter/sort/search
        fields[f.column_name] = FieldAccessInfo(
            field=f,
            category=category,
            masked=masked,
            editable=can_write
            and f.access is FieldAccess.EDITABLE
            and not masked
            and f.column_name not in pk,
            filterable=usable and f.filterable,
            sortable=usable
            and f.sortable
            and category not in (TypeCategory.JSON, TypeCategory.OTHER),
            searchable=usable and f.searchable and category is TypeCategory.TEXT,
        )
    return ResourceAccess(resource=resource, role=role, operations=operations, fields=fields)
