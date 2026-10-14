"""Build a fully configured tenant through the public API (the spec's demo setup)."""

from dataclasses import dataclass, field

import httpx

from tests.conftest import CUSTOMER_CONN, create_org, signup

ROLES = ("owner", "admin", "developer", "analyst", "viewer")

USERS_FIELDS = [
    {"column_name": "id", "filterable": True, "sortable": True},
    {
        "column_name": "name",
        "access": "editable",
        "filterable": True,
        "sortable": True,
        "searchable": True,
    },
    {
        "column_name": "email",
        "sensitive": True,
        "filterable": True,
        "sortable": True,
        "searchable": True,
    },
    {"column_name": "country", "filterable": True, "sortable": True},
    {"column_name": "plan", "access": "editable", "filterable": True, "sortable": True},
    {"column_name": "status", "access": "editable", "filterable": True},
    {"column_name": "created_at", "visibility": "hidden"},
]
PRODUCTS_FIELDS = [
    {"column_name": "id", "sortable": True},
    {"column_name": "name", "access": "editable", "searchable": True, "sortable": True},
    {"column_name": "sku", "access": "editable", "filterable": True},
    {"column_name": "category", "access": "editable", "filterable": True},
    {"column_name": "price", "access": "editable", "filterable": True, "sortable": True},
    {"column_name": "stock", "access": "editable", "filterable": True},
    {"column_name": "active", "access": "editable", "filterable": True},
]
ORDERS_FIELDS = [
    {"column_name": "id", "sortable": True},
    {"column_name": "user_id", "filterable": True},
    {"column_name": "total_amount", "filterable": True, "sortable": True},
    {"column_name": "status", "filterable": True},
    {"column_name": "country", "filterable": True},
]


@dataclass
class Tenant:
    org_id: str
    project_id: str
    connection_id: str
    headers: dict[str, dict[str, str]] = field(default_factory=dict)
    resources: dict[str, str] = field(default_factory=dict)


async def add_member(
    client: httpx.AsyncClient, owner: dict[str, str], org_id: str, email: str, role: str
) -> None:
    r = await client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": email, "role": role},
        headers=owner,
    )
    assert r.status_code == 201, r.text


async def create_connection(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, **overrides: object
) -> httpx.Response:
    body = {"name": "Customer DB", **CUSTOMER_CONN, **overrides}
    return await client.post(
        f"/api/v1/projects/{project_id}/connections", json=body, headers=headers
    )


async def build_tenant(
    client: httpx.AsyncClient, prefix: str = "acme", *, with_resources: bool = True
) -> Tenant:
    owner = await signup(client, f"owner@{prefix}.example.com")
    org = await create_org(client, owner, prefix.capitalize())
    headers = {"owner": owner}
    for role in ROLES[1:]:
        headers[role] = await signup(client, f"{role}@{prefix}.example.com")
        await add_member(client, owner, str(org["id"]), f"{role}@{prefix}.example.com", role)
    project = (
        await client.post(
            "/api/v1/projects",
            json={"organization_id": org["id"], "name": "Back office"},
            headers=owner,
        )
    ).json()
    conn = await create_connection(client, owner, project["id"])
    assert conn.status_code == 201, conn.text
    tenant = Tenant(str(org["id"]), project["id"], conn.json()["id"], headers)
    if with_resources:
        for table, ops, fields in [
            ("users", ["GET", "PUT"], USERS_FIELDS),
            ("orders", ["GET"], ORDERS_FIELDS),
            ("products", ["GET", "POST", "PUT", "DELETE"], PRODUCTS_FIELDS),
        ]:
            r = await client.post(
                f"/api/v1/projects/{project['id']}/resources",
                json={
                    "connection_id": tenant.connection_id,
                    "table_name": table,
                    "allowed_operations": ops,
                    "fields": fields,
                    "settings": {
                        "default_sort": {"field": "id", "direction": "asc"},
                        "page_size": 25,
                    },
                },
                headers=owner,
            )
            assert r.status_code == 201, r.text
            tenant.resources[table] = r.json()["id"]
    return tenant
