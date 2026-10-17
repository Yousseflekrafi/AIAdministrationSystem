"""The platform archive (GED) for the super admin: files such as contracts, invoices
and monthly billing reports, optionally linked to a company. Never visible to
companies or to platform developers."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.client_info import get_client_info
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.documents.models import Document, DocumentScope
from app.documents.service import (
    DocumentOut,
    DocumentPage,
    DocumentUpdate,
    apply_update,
    file_response,
    list_documents,
    new_document,
    read_upload,
    to_out,
)
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission as P
from app.platform_admin.dependencies import require_platform

router = APIRouter(prefix="/admin/documents", tags=["platform-admin"])
Staff = Annotated[CurrentUser, Depends(require_platform(P.MANAGE_DOCUMENTS))]

PLATFORM: list[ColumnElement[bool]] = [Document.scope == DocumentScope.PLATFORM]


async def _get(db: AsyncSession, document_id: uuid.UUID) -> Document:
    doc = await db.scalar(select(Document).where(Document.id == document_id, *PLATFORM))
    if doc is None:
        raise NotFoundError("Document not found.")
    return doc


def audit_document(
    db: AsyncSession, current: CurrentUser, action: str, doc: Document, request: Request | None
) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=doc.organization_id,
        resource_type="document",
        resource_id=doc.id,
        client=get_client_info(request) if request else None,
        details={"title": doc.title, "folder": doc.folder, "scope": "platform"},
    )


async def _with_names(db: AsyncSession, page: DocumentPage) -> DocumentPage:
    ids = {d.organization_id for d in page.items if d.organization_id}
    if ids:
        names = dict(
            (
                await db.execute(
                    select(Organization.id, Organization.name).where(Organization.id.in_(ids))
                )
            ).all()
        )
        for d in page.items:
            d.organization_name = names.get(d.organization_id) if d.organization_id else None
    return page


@router.get("", response_model=DocumentPage)
async def list_platform_documents(
    _: Staff,
    folder: str | None = Query(default=None, max_length=320),
    search: str | None = Query(default=None, max_length=200),
    tag: str | None = Query(default=None, max_length=40),
    organization_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> DocumentPage:
    conditions = list(PLATFORM)
    if organization_id:
        conditions.append(Document.organization_id == organization_id)
    page = await list_documents(db, conditions, folder=folder, search=search, tag=tag)
    return await _with_names(db, page)


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_platform_document(
    request: Request,
    current: Staff,
    file: Annotated[UploadFile, File()],
    folder: Annotated[str, Form(max_length=320)] = "",
    title: Annotated[str, Form(max_length=255)] = "",
    description: Annotated[str, Form(max_length=2000)] = "",
    tags: Annotated[str, Form(max_length=500)] = "",
    organization_id: Annotated[uuid.UUID | None, Form()] = None,
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    if organization_id and await db.get(Organization, organization_id) is None:
        raise NotFoundError("Organization not found.")
    filename, content_type, data = await read_upload(file)
    doc = new_document(
        scope=DocumentScope.PLATFORM,
        organization_id=organization_id,
        filename=filename,
        content_type=content_type,
        data=data,
        title=title,
        folder=folder,
        description=description,
        tags=tags,
        uploaded_by=current.user.id,
    )
    db.add(doc)
    await db.flush()
    audit_document(db, current, "document.upload", doc, request)
    await db.commit()
    return to_out(doc, current.user.full_name)


@router.get("/{document_id}/download")
async def download_platform_document(
    document_id: uuid.UUID, request: Request, current: Staff, db: AsyncSession = Depends(get_db)
) -> Response:
    doc = await _get(db, document_id)
    data = await db.scalar(select(Document.content).where(Document.id == doc.id))
    audit_document(db, current, "document.download", doc, request)
    await db.commit()
    return file_response(doc.filename, doc.content_type, data or b"")


@router.patch("/{document_id}", response_model=DocumentOut)
async def update_platform_document(
    document_id: uuid.UUID,
    body: DocumentUpdate,
    request: Request,
    current: Staff,
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    doc = await _get(db, document_id)
    apply_update(doc, body)
    audit_document(db, current, "document.update", doc, request)
    await db.commit()
    return to_out(doc)


@router.delete("/{document_id}", status_code=204)
async def delete_platform_document(
    document_id: uuid.UUID, request: Request, current: Staff, db: AsyncSession = Depends(get_db)
) -> None:
    doc = await _get(db, document_id)
    audit_document(db, current, "document.delete", doc, request)
    await db.delete(doc)
    await db.commit()
