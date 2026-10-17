"""Document storage rules shared by the company and platform GED endpoints."""

import hashlib
import re
import unicodedata
import uuid
from typing import Any
from urllib.parse import quote

from fastapi import UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import ColumnElement, ScalarResult, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.documents.models import Document, DocumentScope
from app.users.models import User

# Type comes from the extension (never from the client's header). No HTML, SVG or
# scripts: nothing that a browser could execute.
ALLOWED_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "json": "application/json",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "odp": "application/vnd.oasis.opendocument.presentation",
    "zip": "application/zip",
}
# Leading bytes a real file of that type starts with.
_MAGIC: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "gif": (b"GIF87a", b"GIF89a"),
    "webp": (b"RIFF",),
    **{ext: (b"PK\x03\x04",) for ext in ("docx", "xlsx", "pptx", "odt", "ods", "odp", "zip")},
}
_TEXT = {"txt", "md", "csv", "json"}


class DocumentRejectedError(AppError):
    status_code = 422
    code = "DOCUMENT_REJECTED"
    message = "This file cannot be stored."


class DocumentTooLargeError(AppError):
    status_code = 413
    code = "DOCUMENT_TOO_LARGE"
    message = "This file is too large."


class DocumentOut(BaseModel):
    id: uuid.UUID
    created_at: Any
    updated_at: Any
    organization_id: uuid.UUID | None
    organization_name: str | None = None
    folder: str
    title: str
    description: str | None
    tags: list[str]
    filename: str
    content_type: str
    size_bytes: int
    source: str
    uploaded_by: uuid.UUID | None
    uploaded_by_name: str | None = None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    folders: list[str]
    tags: list[str]
    total_bytes: int


class DocumentUpdate(BaseModel):
    title: str | None = None
    folder: str | None = None
    description: str | None = None
    tags: list[str] | None = None


def clean_filename(name: str | None) -> str:
    base = (name or "file").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(c for c in unicodedata.normalize("NFC", base) if c.isprintable())
    base = base.strip(" .") or "file"
    return base[:200]


def clean_folder(folder: str | None) -> str:
    parts = [p.strip() for p in (folder or "").replace("\\", "/").split("/")]
    parts = [p for p in parts if p and p not in (".", "..")]
    if len(parts) > 5 or any(len(p) > 60 or not p.isprintable() for p in parts):
        raise DocumentRejectedError("Folders: at most 5 levels of 60 characters.")
    return "/".join(parts)


def clean_tags(tags: list[str] | str | None) -> list[str]:
    items = tags.split(",") if isinstance(tags, str) else (tags or [])
    out: list[str] = []
    for tag in items:
        value = re.sub(r"\s+", " ", tag).strip()[:40]
        if value and value.isprintable() and value.lower() not in {t.lower() for t in out}:
            out.append(value)
    return out[:10]


async def read_upload(upload: UploadFile) -> tuple[str, str, bytes]:
    """Validated (filename, content type, bytes) of an upload."""
    limit = get_settings().document_max_bytes
    filename = clean_filename(upload.filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_TYPES:
        raise DocumentRejectedError(
            f"File type not allowed. Allowed: {', '.join(sorted(ALLOWED_TYPES))}."
        )
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise DocumentTooLargeError(f"Files are limited to {limit // (1024 * 1024)} MB.")
    if not data:
        raise DocumentRejectedError("The file is empty.")
    magic = _MAGIC.get(ext)
    if magic and not any(data.startswith(m) for m in magic):
        raise DocumentRejectedError("The file content does not match its extension.")
    if ext in _TEXT:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentRejectedError("Text files must be UTF-8.") from exc
    return filename, ALLOWED_TYPES[ext], data


def new_document(
    *,
    scope: DocumentScope,
    organization_id: uuid.UUID | None,
    filename: str,
    content_type: str,
    data: bytes,
    title: str | None,
    folder: str | None,
    description: str | None,
    tags: list[str] | str | None,
    uploaded_by: uuid.UUID | None,
    source: str = "upload",
) -> Document:
    return Document(
        id=uuid.uuid4(),
        scope=scope,
        organization_id=organization_id,
        folder=clean_folder(folder),
        title=(title or "").strip()[:255] or filename.rsplit(".", 1)[0][:255] or filename,
        description=(description or "").strip()[:2000] or None,
        tags=clean_tags(tags),
        filename=filename,
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        content=data,
        source=source,
        uploaded_by=uploaded_by,
    )


def apply_update(doc: Document, body: DocumentUpdate) -> None:
    if body.title is not None:
        title = body.title.strip()[:255]
        if not title:
            raise DocumentRejectedError("The title cannot be empty.")
        doc.title = title
    if body.folder is not None:
        doc.folder = clean_folder(body.folder)
    if body.description is not None:
        doc.description = body.description.strip()[:2000] or None
    if body.tags is not None:
        doc.tags = clean_tags(body.tags)


async def list_documents(
    db: AsyncSession,
    conditions: list[ColumnElement[bool]],
    *,
    folder: str | None,
    search: str | None,
    tag: str | None,
) -> DocumentPage:
    """Documents matching the scope ``conditions`` plus the optional filters."""
    filters = list(conditions)
    if folder is not None:
        clean = clean_folder(folder)
        # A folder shows its own files and everything below it.
        filters.append(or_(Document.folder == clean, Document.folder.startswith(f"{clean}/")))
    if tag:
        filters.append(Document.tags.contains([tag]))
    if search and search.strip():
        term = (
            "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        filters.append(
            or_(
                Document.title.ilike(term, escape="\\"),
                Document.filename.ilike(term, escape="\\"),
                Document.description.ilike(term, escape="\\"),
            )
        )
    rows = (
        await db.execute(
            select(Document, User.full_name)
            .outerjoin(User, User.id == Document.uploaded_by)
            .where(*filters)
            .order_by(Document.created_at.desc())
            .limit(500)
        )
    ).all()
    folders = sorted(
        {f for f in (await db.scalars(select(Document.folder).where(*conditions))).all() if f}
    )
    tag_rows: ScalarResult[str] = await db.scalars(
        select(func.unnest(Document.tags)).where(*conditions)
    )
    tags = sorted({str(t) for t in tag_rows.all()})
    total = await db.scalar(
        select(func.coalesce(func.sum(Document.size_bytes), 0)).where(*conditions)
    )
    return DocumentPage(
        items=[to_out(d, name) for d, name in rows],
        folders=folders,
        tags=tags,
        total_bytes=int(total or 0),
    )


def to_out(
    doc: Document, uploader_name: str | None = None, org_name: str | None = None
) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        organization_id=doc.organization_id,
        organization_name=org_name,
        folder=doc.folder,
        title=doc.title,
        description=doc.description,
        tags=list(doc.tags or []),
        filename=doc.filename,
        content_type=doc.content_type,
        size_bytes=doc.size_bytes,
        source=doc.source,
        uploaded_by=doc.uploaded_by,
        uploaded_by_name=uploader_name,
    )


def file_response(filename: str, content_type: str, data: bytes) -> Response:
    """Always an attachment, never rendered by the browser in AAP's origin."""
    ascii_name = filename.encode("ascii", "ignore").decode() or "file"
    ascii_name = ascii_name.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, no-store",
        },
    )
