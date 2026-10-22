"""Built-in organization roles: platform permissions and data permissions.

Platform permissions govern AAP itself (projects, connections, configuration,
members, audit, monitoring). Data permissions govern rows of customer resources and
are always intersected with the resource configuration by the permission engine
(``app.permissions.engine``): a role can never do more than the customer configured.

Roles are a fixed enum for the MVP; the mappings are data, so custom roles can later
be stored in the database and resolved through the same functions.
"""

import enum

from app.resources.models import Operation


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
    # Connection health, failures and security events of this organization only.
    MONITORING_READ = "monitoring.read"
    # Embed keys: let the company show resources inside its own application.
    EMBED_MANAGE = "embed.manage"


_ALL = frozenset(Permission)
_READ_ONLY = frozenset({Permission.ORG_READ, Permission.MEMBERS_READ, Permission.PROJECT_READ})

ROLE_PERMISSIONS: dict[OrgRole, frozenset[Permission]] = {
    OrgRole.OWNER: _ALL,
    OrgRole.ADMIN: _ALL - {Permission.ORG_DELETE},
    # The organization's technical operator: keeps connections healthy, configures
    # resources, follows logs, monitoring and security events.
    OrgRole.DEVELOPER: _READ_ONLY
    | {
        Permission.PROJECT_CREATE,
        Permission.PROJECT_UPDATE,
        Permission.CONNECTION_MANAGE,
        Permission.RESOURCE_CONFIGURE,
        Permission.AUDIT_READ,
        Permission.MONITORING_READ,
    },
    OrgRole.ANALYST: _READ_ONLY,
    OrgRole.VIEWER: _READ_ONLY,
}

# Data operations each role may perform on customer resources (before intersecting
# with the resource's allowed operations).
ROLE_DATA_OPERATIONS: dict[OrgRole, frozenset[Operation]] = {
    OrgRole.OWNER: frozenset(Operation),
    OrgRole.ADMIN: frozenset(Operation),
    OrgRole.DEVELOPER: frozenset({Operation.GET, Operation.POST, Operation.PUT}),
    OrgRole.ANALYST: frozenset({Operation.GET}),
    OrgRole.VIEWER: frozenset({Operation.GET}),
}

# Roles that see sensitive column values unmasked.
ROLES_SEEING_SENSITIVE: frozenset[OrgRole] = frozenset(
    {OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}
)

# Roles that may export records to files (viewers read on screen only).
ROLES_EXPORTING: frozenset[OrgRole] = frozenset(
    {OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER, OrgRole.ANALYST}
)

# Roles that approve changes on tables requiring approval (and write there directly).
ROLES_APPROVING: frozenset[OrgRole] = frozenset({OrgRole.OWNER, OrgRole.ADMIN})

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
