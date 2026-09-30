import httpx

from tests.conftest import SentEmail, create_org, signup

PROJECTS = "/api/v1/projects"


async def create_project(
    client: httpx.AsyncClient, headers: dict[str, str], org_id: str, name: str = "Main"
) -> httpx.Response:
    return await client.post(
        PROJECTS, json={"organization_id": org_id, "name": name}, headers=headers
    )


async def test_project_crud(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    owner = await signup(client, "owner@example.com")
    org = await create_org(client, owner)
    created = await create_project(client, owner, org["id"], "Acme Admin")
    assert created.status_code == 201
    project = created.json()
    assert project["slug"] == "acme-admin"

    assert (await client.get(f"{PROJECTS}/{project['id']}", headers=owner)).status_code == 200
    updated = await client.patch(
        f"{PROJECTS}/{project['id']}", json={"description": "Back office"}, headers=owner
    )
    assert updated.json()["description"] == "Back office"
    assert updated.json()["name"] == "Acme Admin"
    listed = (
        await client.get(PROJECTS, params={"organization_id": org["id"]}, headers=owner)
    ).json()
    assert [p["id"] for p in listed] == [project["id"]]

    assert (await client.delete(f"{PROJECTS}/{project['id']}", headers=owner)).status_code == 204
    assert (await client.get(f"{PROJECTS}/{project['id']}", headers=owner)).status_code == 404


async def test_duplicate_slug_conflicts(client: httpx.AsyncClient, outbox: list[SentEmail]) -> None:
    owner = await signup(client, "owner@example.com")
    org = await create_org(client, owner)
    assert (await create_project(client, owner, org["id"], "Main")).status_code == 201
    dup = await create_project(client, owner, org["id"], "Main")
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "SLUG_TAKEN"


async def test_cross_organization_isolation(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    alice = await signup(client, "alice@example.com")
    mallory = await signup(client, "mallory@example.com")
    alice_org = await create_org(client, alice, "Alice Inc")
    await create_org(client, mallory, "Mallory Inc")
    project = (await create_project(client, alice, alice_org["id"])).json()

    # Mallory cannot read, modify, delete, list or create inside Alice's organization.
    assert (await client.get(f"{PROJECTS}/{project['id']}", headers=mallory)).status_code == 404
    assert (
        await client.patch(f"{PROJECTS}/{project['id']}", json={"name": "x"}, headers=mallory)
    ).status_code == 404
    assert (await client.delete(f"{PROJECTS}/{project['id']}", headers=mallory)).status_code == 404
    assert (await client.get(PROJECTS, headers=mallory)).json() == []
    assert (
        await client.get(PROJECTS, params={"organization_id": alice_org["id"]}, headers=mallory)
    ).json() == []
    assert (await create_project(client, mallory, alice_org["id"], "Injected")).status_code == 404
    assert (await client.get(f"{PROJECTS}/{project['id']}", headers=alice)).json()["name"] == "Main"


async def test_project_permissions_by_role(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    owner = await signup(client, "owner@example.com")
    analyst = await signup(client, "analyst@example.com")
    developer = await signup(client, "dev@example.com")
    org = await create_org(client, owner)
    for email, role in [("analyst@example.com", "analyst"), ("dev@example.com", "developer")]:
        r = await client.post(
            f"/api/v1/organizations/{org['id']}/members",
            json={"email": email, "role": role},
            headers=owner,
        )
        assert r.status_code == 201

    assert (await create_project(client, analyst, org["id"])).status_code == 403
    project = (await create_project(client, developer, org["id"])).json()
    assert (await client.get(f"{PROJECTS}/{project['id']}", headers=analyst)).status_code == 200
    assert (
        await client.patch(f"{PROJECTS}/{project['id']}", json={"name": "x"}, headers=analyst)
    ).status_code == 403
    assert (
        await client.delete(f"{PROJECTS}/{project['id']}", headers=developer)
    ).status_code == 403
    assert (await client.delete(f"{PROJECTS}/{project['id']}", headers=owner)).status_code == 204


async def test_audit_log_records_and_is_restricted(
    client: httpx.AsyncClient, outbox: list[SentEmail]
) -> None:
    owner = await signup(client, "owner@example.com")
    viewer = await signup(client, "viewer@example.com")
    outsider = await signup(client, "outsider@example.com")
    org = await create_org(client, owner)
    await client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
        headers=owner,
    )
    await create_project(client, owner, org["id"])

    page = (
        await client.get("/api/v1/audit-logs", params={"organization_id": org["id"]}, headers=owner)
    ).json()
    actions = [i["action"] for i in page["items"]]
    assert {"organization.create", "organization.member_add", "project.create"} <= set(actions)
    assert all(i["request_id"] and i["request_id"].startswith("req_") for i in page["items"])

    assert (
        await client.get(
            "/api/v1/audit-logs", params={"organization_id": org["id"]}, headers=viewer
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/audit-logs", params={"organization_id": org["id"]}, headers=outsider
        )
    ).status_code == 404
