"""Company documents (GED): every member reads; members who may work with data
upload; the uploader or an owner/admin edits and deletes. Tenant-scoped: another
company's document ids are simply not found."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.rate_limit import enforce_rate_limit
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
from app.organizations.dependencies import OrgContext, get_org_context
from app.permissions.roles import OrgRole

router = APIRouter(prefix="/organizations/{organization_id}/documents", tags=["documents"])

UPLOADERS = frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER, OrgRole.ANALYST})
MANAGERS = frozenset({OrgRole.OWNER, OrgRole.ADMIN})


def _scope(ctx: OrgContext) -> list:  # type: ignore[type-arg]
    return [
        Document.scope == DocumentScope.ORGANIZATION,
        Document.organization_id == ctx.organization.id,
    ]


async def _get(db: AsyncSession, ctx: OrgContext, document_id: uuid.UUID) -> Document:
    doc = await db.scalar(select(Document).where(Document.id == document_id, *_scope(ctx)))
    if doc is None:
        raise NotFoundError("Document not found.")
    return doc


def _can_change(ctx: OrgContext, doc: Document) -> bool:
    return ctx.role in MANAGERS or doc.uploaded_by == ctx.current.user.id


def _audit(db: AsyncSession, ctx: OrgContext, action: str, doc: Document, request: Request) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="document",
        resource_id=doc.id,
        client=get_client_info(request),
        details={"title": doc.title, "folder": doc.folder, "size": doc.size_bytes},
    )


@router.get("", response_model=DocumentPage)
async def list_company_documents(
    folder: str | None = Query(default=None, max_length=320),
    search: str | None = Query(default=None, max_length=200),
    tag: str | None = Query(default=None, max_length=40),
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> DocumentPage:
    return await list_documents(db, _scope(ctx), folder=folder, search=search, tag=tag)


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    request: Request,
    file: Annotated[UploadFile, File()],
    folder: Annotated[str, Form(max_length=320)] = "",
    title: Annotated[str, Form(max_length=255)] = "",
    description: Annotated[str, Form(max_length=2000)] = "",
    tags: Annotated[str, Form(max_length=500)] = "",
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    if ctx.role not in UPLOADERS:
        raise PermissionDeniedError("Viewers can read documents but not upload them.")
    await enforce_rate_limit(
        "documents", str(ctx.current.user.id), get_settings().rate_limit_uploads_per_hour, 3600
    )
    filename, content_type, data = await read_upload(file)
    doc = new_document(
        scope=DocumentScope.ORGANIZATION,
        organization_id=ctx.organization.id,
        filename=filename,
        content_type=content_type,
        data=data,
        title=title,
        folder=folder,
        description=description,
        tags=tags,
        uploaded_by=ctx.current.user.id,
    )
    db.add(doc)
    await db.flush()
    _audit(db, ctx, "document.upload", doc, request)
    await db.commit()
    return to_out(doc, ctx.current.user.full_name)


@router.get("/{document_id}/download")
async def download_document(
    document_id: uuid.UUID,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    doc = await _get(db, ctx, document_id)
    data = await db.scalar(select(Document.content).where(Document.id == doc.id))
    _audit(db, ctx, "document.download", doc, request)
    await db.commit()
    return file_response(doc.filename, doc.content_type, data or b"")


@router.patch("/{document_id}", response_model=DocumentOut)
async def update_document(
    document_id: uuid.UUID,
    body: DocumentUpdate,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    doc = await _get(db, ctx, document_id)
    if not _can_change(ctx, doc):
        raise PermissionDeniedError("Only the uploader or an owner/admin can edit this file.")
    apply_update(doc, body)
    _audit(db, ctx, "document.update", doc, request)
    await db.commit()
    return to_out(doc)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    doc = await _get(db, ctx, document_id)
    if not _can_change(ctx, doc):
        raise PermissionDeniedError("Only the uploader or an owner/admin can delete this file.")
    _audit(db, ctx, "document.delete", doc, request)
    await db.delete(doc)
    await db.commit()
