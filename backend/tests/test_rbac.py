from app.permissions.roles import ROLE_PERMISSIONS, OrgRole, Permission, has_permission


def test_owner_has_every_permission() -> None:
    assert all(has_permission(OrgRole.OWNER, p) for p in Permission)


def test_read_only_roles_cannot_mutate() -> None:
    for role in (OrgRole.ANALYST, OrgRole.VIEWER):
        granted = ROLE_PERMISSIONS[role]
        assert granted == {Permission.ORG_READ, Permission.MEMBERS_READ, Permission.PROJECT_READ}


def test_only_owner_can_delete_organization() -> None:
    assert [r for r in OrgRole if has_permission(r, Permission.ORG_DELETE)] == [OrgRole.OWNER]


def test_developer_operates_the_company_but_does_not_manage_people() -> None:
    """Confirmed: developers fix connections, configure, follow logs/monitoring/security."""
    for permission in (
        Permission.RESOURCE_CONFIGURE,
        Permission.CONNECTION_MANAGE,
        Permission.AUDIT_READ,
        Permission.MONITORING_READ,
    ):
        assert has_permission(OrgRole.DEVELOPER, permission)
    assert not has_permission(OrgRole.DEVELOPER, Permission.MEMBERS_MANAGE)
    assert not has_permission(OrgRole.DEVELOPER, Permission.PROJECT_DELETE)
    assert not has_permission(OrgRole.DEVELOPER, Permission.ORG_UPDATE)


def test_monitoring_is_for_technical_roles_only() -> None:
    allowed = [r for r in OrgRole if has_permission(r, Permission.MONITORING_READ)]
    assert allowed == [OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER]
