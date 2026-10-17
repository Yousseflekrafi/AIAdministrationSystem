"""Embedding: key management, token flow, origin and scope checks, role caps, audit."""

import httpx
import pytest
from sqlalchemy import select, update

from app.audit.models import ActorType, AuditLog, AuditStatus
from app.core.database import get_sessionmaker
from app.organizations.models import Organization, OrganizationStatus
from tests.conftest import SentEmail, create_org, signup
from tests.factories import Tenant, build_tenant

ORIGIN = "https://shop.example.com"


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def keys_url(t: Tenant) -> str:
    return f"/api/v1/organizations/{t.org_id}/embed-keys"


async def create_key(
    client: httpx.AsyncClient,
    t: Tenant,
    *,
    role: str = "viewer",
    tables: tuple[str, ...] = ("users", "products"),
    origins: tuple[str, ...] = (ORIGIN,),
    as_role: str = "owner",
) -> httpx.Response:
    return await client.post(
        keys_url(t),
        json={
            "name": "Shop back office",
            "role": role,
            "resource_ids": [t.resources[x] for x in tables],
            "allowed_origins": list(origins),
        },
        headers=t.headers[as_role],
    )


async def mint(client: httpx.AsyncClient, secret: str, **body: object) -> httpx.Response:
    return await client.post(
        "/api/v1/embed/tokens",
        json={"external_user": {"id": "cust-42", "name": "Nadia (Shop)"}, **body},
        headers={"Authorization": f"Bearer {secret}"},
    )


async def session_for(
    client: httpx.AsyncClient, t: Tenant, *, role: str = "viewer", origin: str = ORIGIN
) -> tuple[dict, dict[str, str]]:
    key = (await create_key(client, t, role=role)).json()
    token = (await mint(client, key["secret"])).json()["token"]
    r = await client.post("/api/v1/embed/session", json={"token": token, "parent_origin": origin})
    assert r.status_code == 200, r.text
    body = r.json()
    return {**body, "key": key}, {"Authorization": f"Bearer {body['access_token']}"}


async def test_key_management_permissions_and_validation(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    r = await create_key(client, tenant, origins=("https://Shop.Example.com/",))
    assert r.status_code == 201, r.text
    key = r.json()
    assert key["secret"].startswith("aapk_") and key["allowed_origins"] == [ORIGIN]
    listed = (await client.get(keys_url(tenant), headers=tenant.headers["owner"])).json()
    assert [k["id"] for k in listed] == [key["id"]] and "secret" not in listed[0]

    for role in ("developer", "analyst", "viewer"):
        assert (await create_key(client, tenant, as_role=role)).status_code == 403
        assert (await client.get(keys_url(tenant), headers=tenant.headers[role])).status_code == 403
    assert (await create_key(client, tenant, role="admin", as_role="admin")).status_code == 201
    assert (await create_key(client, tenant, role="owner")).status_code == 422

    for bad in ("shop.example.com", "https://shop.example.com/path", "javascript:alert(1)"):
        r = await create_key(client, tenant, origins=(bad,))
        assert r.status_code == 422, bad

    other = await build_tenant(client, "globex")
    r = await client.post(
        keys_url(tenant),
        json={
            "name": "x",
            "resource_ids": [other.resources["users"]],
            "allowed_origins": [ORIGIN],
        },
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 422
    stranger = await signup(client, "stranger@evil.example.com")
    await create_org(client, stranger, "Evil")
    assert (await client.get(keys_url(tenant), headers=stranger)).status_code == 404


async def test_embedded_viewer_reads_masked_and_cannot_write(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    session, headers = await session_for(client, tenant)
    assert session["role"] == "viewer" and session["external_user_name"] == "Nadia (Shop)"
    assert {r["slug"] for r in session["resources"]} == {"users", "products"}

    listed = (await client.get("/api/v1/embed/resources", headers=headers)).json()
    assert {r["slug"] for r in listed} == {"users", "products"}

    users = f"/api/v1/embed/resources/{tenant.resources['users']}/records"
    page = (await client.get(users, headers=headers)).json()
    assert page["total"] > 0 and all("***@" in i["values"]["email"] for i in page["items"])

    r = await client.put(f"{users}/1", json={"values": {"plan": "pro"}}, headers=headers)
    assert r.status_code == 403
    async with get_sessionmaker()() as db:
        log = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "records.put", AuditLog.status == AuditStatus.DENIED
            )
        )
    assert log is not None and log.actor_type is ActorType.API_KEY and log.actor_user_id is None
    assert log.details["external_user_id"] == "cust-42"
    assert log.details["embed_key_id"] == session["key"]["id"]

    orders = f"/api/v1/embed/resources/{tenant.resources['orders']}/records"
    assert (await client.get(orders, headers=headers)).status_code == 404


async def test_developer_key_writes_are_audited_as_the_embed(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    _, headers = await session_for(client, tenant, role="developer")
    products = f"/api/v1/embed/resources/{tenant.resources['products']}/records"
    created = await client.post(
        products,
        json={
            "values": {
                "name": "Embedded Lamp",
                "sku": "SKU-EMBED-1",
                "category": "Office",
                "price": 12,
                "stock": 3,
                "active": True,
            }
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    record_id = created.json()["id"]
    assert (await client.delete(f"{products}/{record_id}", headers=headers)).status_code == 403

    cards = (
        await client.get(
            f"/api/v1/organizations/{tenant.org_id}/data/overview", headers=tenant.headers["owner"]
        )
    ).json()
    last = next(c for c in cards if c["slug"] == "products")["last_activity"]
    assert last["actor_kind"] == "embed" and last["actor_name"] == "Nadia (Shop)"
    await client.delete(
        f"/api/v1/resources/{tenant.resources['products']}/records/{record_id}",
        headers=tenant.headers["owner"],
    )


async def test_init_tokens_are_single_use_and_origin_bound(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    key = (await create_key(client, tenant)).json()
    token = (await mint(client, key["secret"])).json()["token"]

    wrong = await client.post(
        "/api/v1/embed/session",
        json={"token": token, "parent_origin": "https://evil.example.com"},
    )
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"

    ok = await client.post("/api/v1/embed/session", json={"token": token, "parent_origin": ORIGIN})
    assert ok.status_code == 200
    again = await client.post(
        "/api/v1/embed/session", json={"token": token, "parent_origin": ORIGIN}
    )
    assert again.status_code == 401 and again.json()["error"]["code"] == "TOKEN_ALREADY_USED"


async def test_bad_keys_and_token_confusion(client: httpx.AsyncClient, tenant: Tenant) -> None:
    session, headers = await session_for(client, tenant)
    secret = session["key"]["secret"]
    assert (await mint(client, secret[:-2] + "xx")).status_code == 401
    assert (await mint(client, "not-a-key")).status_code == 401
    assert (
        await client.post("/api/v1/embed/tokens", json={"external_user": {"id": "a", "name": "b"}})
    ).status_code == 401
    # Narrowing to resources outside the key is refused.
    assert (
        await mint(client, secret, resource_ids=[tenant.resources["orders"]])
    ).status_code == 403

    users = tenant.resources["users"]
    # An embed session is not a user token, and a user token is not an embed session.
    assert (
        await client.get(f"/api/v1/resources/{users}/records", headers=headers)
    ).status_code == 401
    assert (
        await client.get(
            f"/api/v1/embed/resources/{users}/records", headers=tenant.headers["owner"]
        )
    ).status_code == 401
    # An init token cannot be used as a session.
    init = (await mint(client, secret)).json()["token"]
    assert (
        await client.get(
            f"/api/v1/embed/resources/{users}/records",
            headers={"Authorization": f"Bearer {init}"},
        )
    ).status_code == 401


async def test_revocation_and_suspension_take_effect_immediately(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    session, headers = await session_for(client, tenant)
    users = f"/api/v1/embed/resources/{tenant.resources['users']}/records"
    assert (await client.get(users, headers=headers)).status_code == 200

    r = await client.delete(
        f"{keys_url(tenant)}/{session['key']['id']}", headers=tenant.headers["owner"]
    )
    assert r.status_code == 204
    assert (await client.get(users, headers=headers)).status_code == 401
    assert (await mint(client, session["key"]["secret"])).status_code == 401

    session2, headers2 = await session_for(client, tenant)
    async with get_sessionmaker()() as db:
        await db.execute(
            update(Organization)
            .where(Organization.id == tenant.org_id)
            .values(status=OrganizationStatus.SUSPENDED)
        )
        await db.commit()
    assert (await client.get(users, headers=headers2)).status_code == 403
    assert (await mint(client, session2["key"]["secret"])).status_code == 403


async def test_preview_tokens_allow_only_aap_itself(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    key = (await create_key(client, tenant)).json()
    url = f"{keys_url(tenant)}/{key['id']}/preview"
    for role in ("developer", "viewer"):
        assert (await client.post(url, headers=tenant.headers[role])).status_code == 403
    token = (await client.post(url, headers=tenant.headers["owner"])).json()["token"]
    # The preview token is not accepted on someone else's page...
    evil = await client.post(
        "/api/v1/embed/session", json={"token": token, "parent_origin": "https://evil.example.com"}
    )
    assert evil.status_code == 403
    # ...only on AAP's own origin (FRONTEND_URL), as the owner themselves.
    ok = await client.post(
        "/api/v1/embed/session", json={"token": token, "parent_origin": "http://localhost:5173"}
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["external_user_name"].endswith("(preview)")

    # A regular token does not get that exception.
    regular = (await mint(client, key["secret"])).json()["token"]
    denied = await client.post(
        "/api/v1/embed/session", json={"token": regular, "parent_origin": "http://localhost:5173"}
    )
    assert denied.status_code == 403
