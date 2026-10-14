"""Export audit history to Excel or CSV.

Spreadsheet formula injection: any cell starting with = + - @ (or a tab/CR) is
prefixed with an apostrophe, so a value an attacker managed to get into the audit
trail (a user agent, an action detail) can never execute as a formula when the
file is opened.
"""

import csv
import io
import json
from collections.abc import Sequence

from openpyxl import Workbook

from app.audit.models import AuditLog

COLUMNS = [
    "time_utc",
    "action",
    "status",
    "actor_user_id",
    "organization_id",
    "project_id",
    "resource_type",
    "resource_id",
    "operation",
    "affected_count",
    "ip_address",
    "user_agent",
    "request_id",
    "details",
]

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: object) -> str | int | None:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    text = str(value)
    return f"'{text}" if text.startswith(_DANGEROUS) else text


def _row(log: AuditLog) -> list[str | int | None]:
    values: list[object] = [
        log.created_at.isoformat(),
        log.action,
        log.status.value,
        log.actor_user_id,
        log.organization_id,
        log.project_id,
        log.resource_type,
        log.resource_id,
        log.operation,
        log.affected_count,
        log.ip_address,
        log.user_agent,
        log.request_id,
        json.dumps(log.details, ensure_ascii=False, sort_keys=True) if log.details else None,
    ]
    return [safe_cell(v) for v in values]


def to_csv(logs: Sequence[AuditLog]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    for log in logs:
        writer.writerow(["" if v is None else v for v in _row(log)])
    # UTF-8 BOM so Excel opens accented and Arabic text correctly.
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def to_xlsx(logs: Sequence[AuditLog], title: str) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(title=title[:31] or "History")
    sheet.append(COLUMNS)
    for log in logs:
        sheet.append(_row(log))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
