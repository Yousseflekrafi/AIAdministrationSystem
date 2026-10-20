"""Write permission-checked records to CSV or Excel.

Values arrive already masked by the caller. Every text cell goes through
``safe_cell`` so a value stored in the customer database (e.g. ``=HYPERLINK(...)``)
can never execute as a spreadsheet formula when the file is opened.
"""

import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from openpyxl import Workbook
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import get_settings
from app.permissions.engine import ResourceAccess
from app.queries import planner
from app.queries.executor import run_read
from app.queries.schemas import QueryFilter, QuerySort
from app.queries.validator import validate_statement
from app.resources.models import Operation
from app.user_history.export import safe_cell


def _cell(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return value
    if isinstance(value, dict | list):
        return safe_cell(json.dumps(value, ensure_ascii=False, default=str))
    return safe_cell(value)


def to_csv(columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([safe_cell(c) for c in columns])
    for row in rows:
        writer.writerow([_cell(v) for v in row])
    # BOM so Excel opens UTF-8 (Arabic, accents) correctly.
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def to_xlsx(sheet_title: str, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(title=(sheet_title or "Export")[:31])
    sheet.append([safe_cell(c) for c in columns])
    for row in rows:
        sheet.append([_cell(v) for v in row])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


MEDIA = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    media_type: str
    total: int
    exported: int
    columns: list[str]


async def build_export(
    engine: AsyncEngine,
    label: str,
    access: ResourceAccess,
    *,
    filters: Sequence[QueryFilter],
    search: str | None,
    sort: Sequence[QuerySort],
    fmt: Literal["csv", "xlsx"],
) -> ExportFile:
    """Read through the planner and validator with ``access`` and write the file.

    Masked columns stay masked; at most ``MAX_EXPORT_ROWS`` rows. Used by the download
    button and by scheduled reports.
    """
    from app.records.router import serialize  # avoid an import cycle with the router

    limit = get_settings().max_export_rows
    count_stmt, rows_stmt = planner.build_select(
        access, filters=filters, search=search, sort=sort, page=1, page_size=limit
    )
    validate_statement(count_stmt, access, Operation.GET, max_rows=limit)
    validate_statement(rows_stmt, access, Operation.GET, max_rows=limit)
    total, rows = await run_read(engine, count_stmt, rows_stmt)
    columns = list(access.fields)
    records = [serialize(access, r) for r in rows]
    matrix = [[record.values.get(c) for c in columns] for record in records]
    header = [access.fields[c].field.label or c for c in columns]
    content = to_csv(header, matrix) if fmt == "csv" else to_xlsx(label, header, matrix)
    return ExportFile(content, MEDIA[fmt], int(total or 0), len(records), columns)
