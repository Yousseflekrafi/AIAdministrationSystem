from app.permissions.roles import ROLE_PERMISSIONS, OrgRole, Permission, has_permission


def test_owner_has_every_permission() -> None:
    assert all(has_permission(OrgRole.OWNER, p) for p in Permission)


def test_read_only_roles_cannot_mutate() -> None:
    for role in (OrgRole.ANALYST, OrgRole.VIEWER):
        granted = ROLE_PERMISSIONS[role]
        assert granted == {Permission.ORG_READ, Permission.MEMBERS_READ, Permission.PROJECT_READ}


def test_only_owner_can_delete_organization() -> None:
    assert [r for r in OrgRole if has_permission(r, Permission.ORG_DELETE)] == [OrgRole.OWNER]


def test_developer_configures_but_does_not_manage_people_or_audit() -> None:
    assert has_permission(OrgRole.DEVELOPER, Permission.RESOURCE_CONFIGURE)
    assert has_permission(OrgRole.DEVELOPER, Permission.CONNECTION_MANAGE)
    assert not has_permission(OrgRole.DEVELOPER, Permission.MEMBERS_MANAGE)
    assert not has_permission(OrgRole.DEVELOPER, Permission.AUDIT_READ)
    assert not has_permission(OrgRole.DEVELOPER, Permission.PROJECT_DELETE)
