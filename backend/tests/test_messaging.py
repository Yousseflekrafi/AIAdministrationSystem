import httpx
import pytest

from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail, create_org, signup
from tests.factories import build_tenant
from tests.test_platform_admin import make_staff

M = "/api/v1/messages"


@pytest.fixture
async def world(client: httpx.AsyncClient, outbox: list[SentEmail]) -> dict[str, object]:
    acme = await build_tenant(client, "acme", with_resources=False)
    globex = await build_tenant(client, "globex", with_resources=False)
    staff = {
        "super": await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN),
        "dev": await make_staff(
            client, "platform-dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER
        ),
        "dev2": await make_staff(
            client, "platform-dev2@aap.example.com", PlatformRole.PLATFORM_DEVELOPER
        ),
    }
    return {"acme": acme, "globex": globex, "staff": staff}


async def contacts(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> dict[tuple[str, str | None], set[str]]:
    groups = (await client.get(f"{M}/contacts", headers=headers)).json()
    return {
        (g["kind"], g["organization"]["name"] if g["organization"] else None): {
            p["email"] for p in g["people"]
        }
        for g in groups
    }


async def user_id(client: httpx.AsyncClient, staff: dict[str, str], email: str) -> str:
    return (
        await client.get("/api/v1/admin/users", params={"search": email}, headers=staff)
    ).json()["items"][0]["id"]


async def start(
    client: httpx.AsyncClient, headers: dict[str, str], uid: str, org: str | None = None
) -> httpx.Response:
    return await client.post(
        f"{M}/conversations", json={"user_id": uid, "organization_id": org}, headers=headers
    )


async def test_contacts_follow_the_pairing_rules(client: httpx.AsyncClient, world: dict) -> None:
    staff, acme = world["staff"], world["acme"]
    sup = await contacts(client, staff["super"])
    assert sup[("staff", None)] == {"platform-dev@aap.example.com", "platform-dev2@aap.example.com"}
    assert sup[("support", "Acme")] == {"owner@acme.example.com"}
    assert sup[("support", "Globex")] == {"owner@globex.example.com"}
    dev = await contacts(client, staff["dev"])
    assert dev == {
        ("staff", None): {"superadmin@aap.example.com"}
    }  # no other developers, no customers
    owner = await contacts(client, acme.headers["owner"])
    assert owner[("support", "Acme")] == {"superadmin@aap.example.com"}
    assert owner[("company", "Acme")] == {
        f"{r}@acme.example.com" for r in ("admin", "developer", "analyst", "viewer")
    }
    viewer = await contacts(client, acme.headers["viewer"])
    assert set(viewer) == {("company", "Acme")}  # members can't reach support or other companies


async def test_staff_conversation(client: httpx.AsyncClient, world: dict) -> None:
    staff = world["staff"]
    dev_id = await user_id(client, staff["super"], "platform-dev@aap.example.com")
    conv = (await start(client, staff["super"], dev_id)).json()
    assert conv["kind"] == "staff" and conv["can_send"] is True
    assert (await start(client, staff["super"], dev_id)).json()["id"] == conv["id"]  # get-or-create
    sent = await client.post(
        f"{M}/conversations/{conv['id']}/messages",
        json={"body": "  Deploy at 18:00  "},
        headers=staff["super"],
    )
    assert sent.status_code == 201 and sent.json()["body"] == "Deploy at 18:00"
    assert (await client.get(f"{M}/unread", headers=staff["dev"])).json() == {"count": 1}
    inbox = (await client.get(f"{M}/conversations", headers=staff["dev"])).json()
    assert inbox[0]["unread"] == 1 and inbox[0]["other"]["email"] == "superadmin@aap.example.com"
    assert inbox[0]["last_message"]["body"] == "Deploy at 18:00"
    await client.post(f"{M}/conversations/{conv['id']}/read", headers=staff["dev"])
    assert (await client.get(f"{M}/unread", headers=staff["dev"])).json() == {"count": 0}
    msgs = (
        await client.get(f"{M}/conversations/{conv['id']}/messages", headers=staff["dev"])
    ).json()
    assert [m["body"] for m in msgs] == ["Deploy at 18:00"]
    # Two platform developers cannot open a chat with each other.
    dev2_id = await user_id(client, staff["super"], "platform-dev2@aap.example.com")
    assert (await start(client, staff["dev"], dev2_id)).status_code == 403


async def test_support_conversation_with_owners_only(
    client: httpx.AsyncClient, world: dict
) -> None:
    staff, acme = world["staff"], world["acme"]
    owner_id = await user_id(client, staff["super"], "owner@acme.example.com")
    viewer_id = await user_id(client, staff["super"], "viewer@acme.example.com")
    super_id = await user_id(client, staff["super"], "superadmin@aap.example.com")
    conv = (await start(client, staff["super"], owner_id, acme.org_id)).json()
    assert conv["kind"] == "support" and conv["organization"]["name"] == "Acme"
    assert (
        await start(client, staff["super"], viewer_id, acme.org_id)
    ).status_code == 403  # not an owner
    assert (await start(client, acme.headers["viewer"], super_id, acme.org_id)).status_code == 403
    dev_id = await user_id(client, staff["super"], "platform-dev@aap.example.com")
    assert (
        await start(client, acme.headers["owner"], dev_id, acme.org_id)
    ).status_code == 403  # developers aren't support
    # The owner can start it too and gets the same conversation.
    assert (await start(client, acme.headers["owner"], super_id, acme.org_id)).json()["id"] == conv[
        "id"
    ]
    # Support still works while the company is suspended (owners need to reach support).
    await client.post(f"/api/v1/admin/organizations/{acme.org_id}/suspend", headers=staff["super"])
    r = await client.post(
        f"{M}/conversations/{conv['id']}/messages",
        json={"body": "Why suspended?"},
        headers=acme.headers["owner"],
    )
    assert r.status_code == 201


async def test_company_conversations_stay_inside_the_company(
    client: httpx.AsyncClient, world: dict
) -> None:
    staff, acme, globex = world["staff"], world["acme"], world["globex"]
    analyst_id = await user_id(client, staff["super"], "analyst@acme.example.com")
    conv = (await start(client, acme.headers["viewer"], analyst_id, acme.org_id)).json()
    assert conv["kind"] == "company"
    await client.post(
        f"{M}/conversations/{conv['id']}/messages",
        json={"body": "hi"},
        headers=acme.headers["viewer"],
    )
    # Another company's member can neither join nor read nor start a chat across companies.
    assert (
        await start(client, globex.headers["owner"], analyst_id, acme.org_id)
    ).status_code == 403
    assert (
        await start(client, globex.headers["owner"], analyst_id, globex.org_id)
    ).status_code == 403
    for method, path in [
        ("GET", f"{M}/conversations/{conv['id']}/messages"),
        ("POST", f"{M}/conversations/{conv['id']}/messages"),
    ]:
        r = await client.request(method, path, json={"body": "x"}, headers=globex.headers["owner"])
        assert r.status_code == 404
    # Platform staff are not company members and can't read company chats.
    assert (
        await client.get(f"{M}/conversations/{conv['id']}/messages", headers=staff["super"])
    ).status_code == 404
    # A suspended company closes its internal chats.
    await client.post(f"/api/v1/admin/organizations/{acme.org_id}/suspend", headers=staff["super"])
    r = await client.post(
        f"{M}/conversations/{conv['id']}/messages",
        json={"body": "still?"},
        headers=acme.headers["viewer"],
    )
    assert r.status_code in (403,)


async def test_conversation_closes_when_the_rule_stops_holding(
    client: httpx.AsyncClient, world: dict
) -> None:
    staff, acme = world["staff"], world["acme"]
    analyst_id = await user_id(client, staff["super"], "analyst@acme.example.com")
    conv = (await start(client, acme.headers["viewer"], analyst_id, acme.org_id)).json()
    members = (
        await client.get(
            f"/api/v1/organizations/{acme.org_id}/members", headers=acme.headers["owner"]
        )
    ).json()
    analyst_member = next(m for m in members if m["email"] == "analyst@acme.example.com")
    await client.delete(
        f"/api/v1/organizations/{acme.org_id}/members/{analyst_member['id']}",
        headers=acme.headers["owner"],
    )
    r = await client.post(
        f"{M}/conversations/{conv['id']}/messages",
        json={"body": "hello?"},
        headers=acme.headers["viewer"],
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "CONVERSATION_CLOSED"
    inbox = (await client.get(f"{M}/conversations", headers=acme.headers["viewer"])).json()
    assert inbox[0]["can_send"] is False


async def test_message_validation_and_rate_limit(client: httpx.AsyncClient, world: dict) -> None:
    staff = world["staff"]
    dev_id = await user_id(client, staff["super"], "platform-dev@aap.example.com")
    conv = (await start(client, staff["super"], dev_id)).json()
    url = f"{M}/conversations/{conv['id']}/messages"
    assert (await client.post(url, json={"body": "   "}, headers=staff["super"])).status_code == 422
    assert (
        await client.post(url, json={"body": "x" * 4001}, headers=staff["super"])
    ).status_code == 422
    codes = [
        (await client.post(url, json={"body": f"m{i}"}, headers=staff["super"])).status_code
        for i in range(31)
    ]
    assert codes[-1] == 429 and codes[:30] == [201] * 30


async def test_unknown_user_or_self(client: httpx.AsyncClient, world: dict) -> None:
    staff = world["staff"]
    me = await user_id(client, staff["super"], "superadmin@aap.example.com")
    assert (await start(client, staff["super"], me)).status_code == 403
    assert (
        await start(client, staff["super"], "00000000-0000-0000-0000-000000000000")
    ).status_code == 403
    outsider = await signup(client, "loner@example.com")
    await create_org(client, outsider, "Loner")
    assert (await client.get(f"{M}/conversations", headers=outsider)).json() == []
