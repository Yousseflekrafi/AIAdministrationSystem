"""Record export: role gate, masking, filters, formula safety, audit, rate limit."""

import csv
import io

import httpx
import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.audit.models import AuditLog, AuditStatus
from app.core.database import get_sessionmaker
from tests.conftest import SentEmail
from tests.factories import Tenant, build_tenant


@pytest.fixture
async def tenant(client: httpx.AsyncClient, outbox: list[SentEmail]) -> Tenant:
    return await build_tenant(client)


def export_url(t: Tenant, table: str) -> str:
    return f"/api/v1/resources/{t.resources[table]}/records/export"


async def test_analyst_export_is_masked_and_filtered(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    r = await client.post(
        export_url(tenant, "users"),
        json={
            "format": "xlsx",
            "filters": [{"field": "country", "operator": "eq", "value": "Morocco"}],
            "sort": [{"field": "id", "direction": "asc"}],
        },
        headers=tenant.headers["analyst"],
    )
    assert r.status_code == 200, r.text
    assert 'filename="users.xlsx"' in r.headers["content-disposition"]
    sheet = load_workbook(io.BytesIO(r.content)).active
    assert sheet is not None
    rows = list(sheet.iter_rows(values_only=True))
    header, data = rows[0], rows[1:]
    assert "created_at" not in [str(h).lower() for h in header]  # hidden column never exported
    email = header.index("Email")
    assert data and all(str(row[email]).startswith(str(row[email])[0] + "***@") for row in data)
    country = header.index("Country")
    assert {row[country] for row in data} == {"Morocco"}
    assert r.headers["x-exported-count"] == str(len(data))


async def test_viewer_cannot_export_and_is_audited(
    client: httpx.AsyncClient, tenant: Tenant
) -> None:
    r = await client.post(export_url(tenant, "users"), json={}, headers=tenant.headers["viewer"])
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "EXPORT_NOT_ALLOWED"
    async with get_sessionmaker()() as db:
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "records.export"))
    assert log is not None and log.status is AuditStatus.DENIED


async def test_csv_cells_cannot_become_formulas(client: httpx.AsyncClient, tenant: Tenant) -> None:
    created = await client.post(
        f"/api/v1/resources/{tenant.resources['products']}/records",
        json={
            "values": {
                "name": '=HYPERLINK("http://evil.example.com","click")',
                "sku": "SKU-EVIL-1",
                "category": "Office",
                "price": 1,
                "stock": 1,
                "active": True,
            }
        },
        headers=tenant.headers["owner"],
    )
    assert created.status_code == 201, created.text
    r = await client.post(
        export_url(tenant, "products"),
        json={
            "format": "csv",
            "filters": [{"field": "sku", "operator": "eq", "value": "SKU-EVIL-1"}],
        },
        headers=tenant.headers["owner"],
    )
    assert r.status_code == 200, r.text
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    name = rows[0].index("Name")
    assert rows[1][name].startswith("'=")


async def test_export_is_audited_without_values(client: httpx.AsyncClient, tenant: Tenant) -> None:
    r = await client.post(
        export_url(tenant, "users"), json={"format": "csv"}, headers=tenant.headers["owner"]
    )
    assert r.status_code == 200
    async with get_sessionmaker()() as db:
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "records.export"))
    assert log is not None and log.status is AuditStatus.SUCCESS
    assert log.details["format"] == "csv" and "email" in log.details["fields"]
    assert "example.com" not in str(log.details)
    assert log.affected_count == int(r.headers["x-exported-count"])


async def test_exports_are_rate_limited(client: httpx.AsyncClient, tenant: Tenant) -> None:
    url = export_url(tenant, "products")
    for _ in range(10):
        ok = await client.post(url, json={"format": "csv"}, headers=tenant.headers["analyst"])
        assert ok.status_code == 200
    limited = await client.post(url, json={"format": "csv"}, headers=tenant.headers["analyst"])
    assert limited.status_code == 429
