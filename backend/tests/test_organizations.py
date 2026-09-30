import httpx

from tests.conftest import SentEmail, create_org, signup

ORGS = "/api/v1/organizations"


async def add_member(
    client: httpx.AsyncClient, headers: dict[str, str], org_id: str, email: str, role: str
) -> httpx.Response:
    return await client.post(
        f"{ORGS}/{org_id}/members", json={"email": email, "role": role}, headers=headers
    )


async def test_creator_becomes_owner(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    headers = await signup(client, "owner@example.com")
    org = await create_org(client, headers, "Acme Corp")
    assert org["role"] == "owner"
    assert org["slug"] == "acme-corp"
    assert "org.delete" in org["permissions"]
    listed = (await client.get(ORGS, headers=headers)).json()
    assert [o["id"] for o in listed] == [org["id"]]


async def test_auto_slug_deduplicates(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    headers = await signup(client, "owner@example.com")
    first = await create_org(client, headers, "Acme")
    second = await create_org(client, headers, "Acme")
    assert first["slug"] == "acme" and second["slug"] == "acme-2"
    explicit = await client.post(ORGS, json={"name": "X", "slug": "acme"}, headers=headers)
    assert explicit.status_code == 409


async def test_non_members_cannot_see_organization(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    owner = await signup(client, "owner@example.com")
    outsider = await signup(client, "outsider@example.com")
    org = await create_org(client, owner)
    for method, path in [
        ("GET", f"{ORGS}/{org['id']}"),
        ("PATCH", f"{ORGS}/{org['id']}"),
        ("GET", f"{ORGS}/{org['id']}/members"),
    ]:
        response = await client.request(method, path, headers=outsider, json={"name": "Hacked"})
        assert response.status_code == 404, (method, path)
    assert (await client.get(ORGS, headers=outsider)).json() == []


async def test_role_permissions_are_enforced(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    owner = await signup(client, "owner@example.com")
    viewer = await signup(client, "viewer@example.com")
    org = await create_org(client, owner)
    assert (
        await add_member(client, owner, org["id"], "viewer@example.com", "viewer")
    ).status_code == 201

    assert (await client.get(f"{ORGS}/{org['id']}", headers=viewer)).json()["role"] == "viewer"
    assert (await client.get(f"{ORGS}/{org['id']}/members", headers=viewer)).status_code == 200
    denied = await client.patch(f"{ORGS}/{org['id']}", json={"name": "Renamed"}, headers=viewer)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
    assert (
        await add_member(client, viewer, org["id"], "owner@example.com", "viewer")
    ).status_code == 403


async def test_admins_cannot_escalate(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    owner = await signup(client, "owner@example.com")
    admin = await signup(client, "admin@example.com")
    await signup(client, "dev@example.com")
    org = await create_org(client, owner)
    await add_member(client, owner, org["id"], "admin@example.com", "admin")

    assert (
        await add_member(client, admin, org["id"], "dev@example.com", "owner")
    ).status_code == 403
    assert (
        await add_member(client, admin, org["id"], "dev@example.com", "admin")
    ).status_code == 403
    created = await add_member(client, admin, org["id"], "dev@example.com", "developer")
    assert created.status_code == 201

    members = (await client.get(f"{ORGS}/{org['id']}/members", headers=admin)).json()
    owner_member = next(m for m in members if m["email"] == "owner@example.com")
    demote = await client.patch(
        f"{ORGS}/{org['id']}/members/{owner_member['id']}", json={"role": "viewer"}, headers=admin
    )
    assert demote.status_code == 403
    remove = await client.delete(f"{ORGS}/{org['id']}/members/{owner_member['id']}", headers=admin)
    assert remove.status_code == 403


async def test_last_owner_is_protected(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    owner = await signup(client, "owner@example.com")
    org = await create_org(client, owner)
    me = (await client.get(f"{ORGS}/{org['id']}/members", headers=owner)).json()[0]
    demote = await client.patch(
        f"{ORGS}/{org['id']}/members/{me['id']}", json={"role": "admin"}, headers=owner
    )
    assert demote.status_code == 409 and demote.json()["error"]["code"] == "LAST_OWNER"
    leave = await client.delete(f"{ORGS}/{org['id']}/members/{me['id']}", headers=owner)
    assert leave.status_code == 409


async def test_member_can_leave(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    owner = await signup(client, "owner@example.com")
    viewer = await signup(client, "viewer@example.com")
    org = await create_org(client, owner)
    member = (await add_member(client, owner, org["id"], "viewer@example.com", "viewer")).json()
    assert (
        await client.delete(f"{ORGS}/{org['id']}/members/{member['id']}", headers=viewer)
    ).status_code == 204
    assert (await client.get(f"{ORGS}/{org['id']}", headers=viewer)).status_code == 404


async def test_add_member_errors(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    owner = await signup(client, "owner@example.com")
    org = await create_org(client, owner)
    missing = await add_member(client, owner, org["id"], "nobody@example.com", "viewer")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "USER_NOT_FOUND"
    dup = await add_member(client, owner, org["id"], "owner@example.com", "viewer")
    assert dup.status_code == 409
