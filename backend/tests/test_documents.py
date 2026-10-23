"""GED: company documents, a member's own AI conversations, the platform archive."""

import httpx
import pytest
from sqlalchemy import select

from app.audit.models import AuditLog
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.permissions.platform import PlatformRole
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant
from tests.test_ai_ask import FakeProvider, query
from tests.test_platform_admin import make_staff

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF"


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def docs(t: Tenant) -> str:
    return f"/api/v1/organizations/{t.org_id}/documents"


async def upload(
    client: httpx.AsyncClient,
    t: Tenant,
    role: str,
    name: str = "contract.pdf",
    data: bytes = PDF,
    **form: str,
) -> httpx.Response:
    return await client.post(
        docs(t),
        files={"file": (name, data, "application/octet-stream")},
        data=form,
        headers=t.headers[role],
    )


async def test_members_share_documents_with_role_rules(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    r = await upload(client, tenant, "analyst", folder="Contracts/2026", tags="legal, signed")
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["title"] == "contract" and doc["folder"] == "Contracts/2026"
    assert doc["tags"] == ["legal", "signed"] and doc["content_type"] == "application/pdf"

    # Viewers read and download but cannot upload.
    assert (await upload(client, tenant, "viewer")).status_code == 403
    listing = (await client.get(docs(tenant), headers=tenant.headers["viewer"])).json()
    assert [d["id"] for d in listing["items"]] == [doc["id"]]
    assert listing["folders"] == ["Contracts/2026"] and listing["tags"] == ["legal", "signed"]
    assert (
        await client.get(
            docs(tenant), params={"folder": "Contracts"}, headers=tenant.headers["viewer"]
        )
    ).json()["items"]
    assert not (
        await client.get(
            docs(tenant), params={"folder": "Invoices"}, headers=tenant.headers["viewer"]
        )
    ).json()["items"]
    download = await client.get(
        f"{docs(tenant)}/{doc['id']}/download", headers=tenant.headers["viewer"]
    )
    assert download.status_code == 200 and download.content == PDF
    assert download.headers["content-disposition"].startswith("attachment;")
    assert download.headers["x-content-type-options"] == "nosniff"

    # Only the uploader or an owner/admin edits or deletes.
    patch = {"title": "Signed contract"}
    assert (
        await client.patch(
            f"{docs(tenant)}/{doc['id']}", json=patch, headers=tenant.headers["developer"]
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"{docs(tenant)}/{doc['id']}", json=patch, headers=tenant.headers["analyst"]
        )
    ).json()["title"] == "Signed contract"
    assert (
        await client.delete(f"{docs(tenant)}/{doc['id']}", headers=tenant.headers["viewer"])
    ).status_code == 403

    # Another company never sees it, even with the id.
    other = await build_tenant(client, prefix="globex")
    assert (
        await client.get(
            f"/api/v1/organizations/{other.org_id}/documents/{doc['id']}/download",
            headers=other.headers["owner"],
        )
    ).status_code == 404
    assert (await client.get(docs(tenant), headers=other.headers["owner"])).status_code == 404

    assert (
        await client.delete(f"{docs(tenant)}/{doc['id']}", headers=tenant.headers["admin"])
    ).status_code == 204
    async with get_sessionmaker()() as db:
        actions = set(
            (
                await db.scalars(
                    select(AuditLog.action).where(AuditLog.resource_type == "document")
                )
            ).all()
        )
    assert actions == {"document.upload", "document.download", "document.update", "document.delete"}


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("page.html", b"<script>alert(1)</script>", 422),
        ("logo.svg", b"<svg onload=alert(1)>", 422),
        ("fake.pdf", b"MZ\x90\x00 not a pdf", 422),
        ("notes.txt", b"\xff\xfe\x00bad", 422),
        ("empty.pdf", b"", 422),
        ("../../etc/passwd.txt", b"hello", 201),
    ],
)
async def test_unsafe_uploads_are_refused(
    client: httpx.AsyncClient, tenant: Tenant, name: str, data: bytes, status: int
) -> None:
    r = await upload(client, tenant, "owner", name=name, data=data)
    assert r.status_code == status, r.text
    if status == 201:
        assert r.json()["filename"] == "passwd.txt"  # no path survives


async def test_size_limit(
    client: httpx.AsyncClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "document_max_bytes", 1024)
    r = await upload(client, tenant, "owner", data=PDF + b"x" * 2000)
    assert r.status_code == 413


async def test_my_ai_conversations_are_mine_only(
    client: httpx.AsyncClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = FakeProvider()
    monkeypatch.setattr("app.ai.router.provider_for", lambda _model: llm)
    llm.replies.append(query(limit=3))
    url = f"/api/v1/resources/{tenant.resources['users']}/ai/ask"
    first = await client.post(
        url, json={"question": "show 3 users"}, headers=tenant.headers["analyst"]
    )
    assert first.status_code == 200
    mine = f"/api/v1/organizations/{tenant.org_id}/ai/conversations"
    listed = (await client.get(mine, headers=tenant.headers["analyst"])).json()
    assert len(listed) == 1 and listed[0]["title"] == "show 3 users"
    cid = listed[0]["conversation_id"]
    thread = (await client.get(f"{mine}/{cid}", headers=tenant.headers["analyst"])).json()
    assert thread[0]["question"] == "show 3 users"
    export = await client.get(f"{mine}/{cid}/export", headers=tenant.headers["analyst"])
    assert export.status_code == 200 and "show 3 users" in export.text
    assert export.headers["content-disposition"].startswith("attachment;")

    # Even the owner does not read an employee's questions.
    assert (await client.get(mine, headers=tenant.headers["owner"])).json() == []
    assert (await client.get(f"{mine}/{cid}", headers=tenant.headers["owner"])).status_code == 404


async def test_platform_archive_is_super_admin_only(
    client: httpx.AsyncClient, tenant: Tenant, outbox: list[SentEmail]
) -> None:
    sa = await make_staff(client, "superadmin@aap.example.com", PlatformRole.SUPER_ADMIN)
    dev = await make_staff(client, "dev@aap.example.com", PlatformRole.PLATFORM_DEVELOPER)
    form = {"folder": "Invoices/2026", "organization_id": tenant.org_id}
    files = {"file": ("invoice-acme.pdf", PDF, "application/pdf")}
    assert (
        await client.post("/api/v1/admin/documents", files=files, data=form, headers=dev)
    ).status_code == 403
    r = await client.post("/api/v1/admin/documents", files=files, data=form, headers=sa)
    assert r.status_code == 201, r.text
    listed = (await client.get("/api/v1/admin/documents", headers=sa)).json()
    assert listed["items"][0]["organization_name"] == "Acme"
    assert (await client.get("/api/v1/admin/documents", headers=dev)).status_code == 403

    # Platform files never show in the company's documents.
    company = (await client.get(docs(tenant), headers=tenant.headers["owner"])).json()
    assert company["items"] == []
    assert (
        await client.get(
            f"{docs(tenant)}/{r.json()['id']}/download", headers=tenant.headers["owner"]
        )
    ).status_code == 404

    report = await client.post(
        "/api/v1/admin/embeds/usage/archive", params={"month": "2026-10"}, headers=sa
    )
    assert report.status_code == 201, report.text
    assert (
        report.json()["folder"] == "Billing/2026-10" and report.json()["source"] == "billing_report"
    )
    assert (await client.post("/api/v1/admin/embeds/usage/archive", headers=dev)).status_code == 403
