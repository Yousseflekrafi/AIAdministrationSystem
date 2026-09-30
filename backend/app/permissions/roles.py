"""Built-in organization roles and platform permissions (basic RBAC).

Platform permissions govern AAP itself (projects, connections, configuration,
members, audit). Data permissions on customer resources (e.g. ``users.read``,
``users.delete``) are resolved by the permission engine against resource
configuration and are added in the Resource/Permission phases.

Roles are a fixed enum for the MVP; the mapping is data, so custom roles can later
be stored in the database and resolved through the same ``has_permission`` call.
"""

import enum


class OrgRole(enum.StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    DEVELOPER = "developer"
    ANALYST = "analyst"
    VIEWER = "viewer"


class Permission(enum.StrEnum):
    ORG_READ = "org.read"
    ORG_UPDATE = "org.update"
    ORG_DELETE = "org.delete"
    MEMBERS_READ = "members.read"
    MEMBERS_MANAGE = "members.manage"
    PROJECT_READ = "project.read"
    PROJECT_CREATE = "project.create"
    PROJECT_UPDATE = "project.update"
    PROJECT_DELETE = "project.delete"
    CONNECTION_MANAGE = "connection.manage"
    RESOURCE_CONFIGURE = "resource.configure"
    AUDIT_READ = "audit.read"


_ALL = frozenset(Permission)
_READ_ONLY = frozenset({Permission.ORG_READ, Permission.MEMBERS_READ, Permission.PROJECT_READ})

ROLE_PERMISSIONS: dict[OrgRole, frozenset[Permission]] = {
    OrgRole.OWNER: _ALL,
    OrgRole.ADMIN: _ALL - {Permission.ORG_DELETE},
    OrgRole.DEVELOPER: _READ_ONLY
    | {
        Permission.PROJECT_CREATE,
        Permission.PROJECT_UPDATE,
        Permission.CONNECTION_MANAGE,
        Permission.RESOURCE_CONFIGURE,
    },
    OrgRole.ANALYST: _READ_ONLY,
    OrgRole.VIEWER: _READ_ONLY,
}

# Higher rank may manage lower rank. Used to prevent privilege escalation when
# assigning roles.
ROLE_RANK: dict[OrgRole, int] = {
    OrgRole.OWNER: 50,
    OrgRole.ADMIN: 40,
    OrgRole.DEVELOPER: 30,
    OrgRole.ANALYST: 20,
    OrgRole.VIEWER: 10,
}


def has_permission(role: OrgRole, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def permissions_for(role: OrgRole) -> list[str]:
    return sorted(p.value for p in ROLE_PERMISSIONS.get(role, frozenset()))
