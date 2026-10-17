"""Write permission-checked records to CSV or Excel.

Values arrive already masked by the caller. Every text cell goes through
``safe_cell`` so a value stored in the customer database (e.g. ``=HYPERLINK(...)``)
can never execute as a spreadsheet formula when the file is opened.
"""

import csv
import io
import json
from collections.abc import Sequence
from typing import Any

from openpyxl import Workbook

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
