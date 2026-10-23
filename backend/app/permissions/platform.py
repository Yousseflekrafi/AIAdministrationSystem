"""Platform staff roles: the people who operate AAP itself (the back office of the app).

These are separate from customer organization roles. Platform staff can see every
organization's metadata and health, but never customer database credentials or
customer data rows.
"""

import enum


class PlatformRole(enum.StrEnum):
    SUPER_ADMIN = "super_admin"
    # Operates the platform: health, logs, monitoring, security events. Read-only on
    # organizations and users.
    PLATFORM_DEVELOPER = "platform_developer"


class PlatformPermission(enum.StrEnum):
    VIEW_OVERVIEW = "platform.overview"
    VIEW_ORGANIZATIONS = "platform.organizations.read"
    MANAGE_ORGANIZATIONS = "platform.organizations.manage"
    VIEW_USERS = "platform.users.read"
    MANAGE_USERS = "platform.users.manage"
    VIEW_AUDIT = "platform.audit.read"
    VIEW_SYSTEM = "platform.system.read"
    # The public contact-form inbox (read and reply). Super admin only.
    MANAGE_CONTACT = "platform.contact.manage"
    # Read AI conversations (questions and the model's answers). Staff, read-only.
    VIEW_AI = "platform.ai.read"
    # Safety review of AI conversations (resolve, dismiss). Super admin only.
    REVIEW_AI = "platform.ai.review"
    # Embed keys and monthly usage per company, for invoicing. Super admin only.
    VIEW_BILLING = "platform.billing.read"
    # Alert a company's members (email + in-app banner) about a problem. Super admin only.
    MANAGE_ALERTS = "platform.alerts.manage"
    # Test the AI model and download it into Ollama. Super admin only.
    MANAGE_SYSTEM = "platform.system.manage"
    # The platform archive (GED): contracts, invoices, reports. Super admin only.
    MANAGE_DOCUMENTS = "platform.documents.manage"
    # Approve or reject customer reviews before they appear on the home page.
    MANAGE_REVIEWS = "platform.reviews.manage"


_READ = frozenset(
    {
        PlatformPermission.VIEW_OVERVIEW,
        PlatformPermission.VIEW_ORGANIZATIONS,
        PlatformPermission.VIEW_USERS,
        PlatformPermission.VIEW_AUDIT,
        PlatformPermission.VIEW_SYSTEM,
        PlatformPermission.VIEW_AI,
    }
)

PLATFORM_ROLE_PERMISSIONS: dict[PlatformRole, frozenset[PlatformPermission]] = {
    PlatformRole.SUPER_ADMIN: frozenset(PlatformPermission),
    PlatformRole.PLATFORM_DEVELOPER: _READ,
}


def has_platform_permission(role: PlatformRole | None, permission: PlatformPermission) -> bool:
    return role is not None and permission in PLATFORM_ROLE_PERMISSIONS.get(role, frozenset())


def platform_permissions_for(role: PlatformRole | None) -> list[str]:
    if role is None:
        return []
    return sorted(p.value for p in PLATFORM_ROLE_PERMISSIONS[role])
