"""Super admin: who embeds AAP and how much, for invoicing.

Lists every company's embed keys (never secrets) with usage, and a monthly usage report
per company (active keys, embedded sessions, distinct visitors, embedded actions) that
can be downloaded as CSV. Usage is derived from the audit log.
"""

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditLog, AuditStatus
from app.auth.dependencies import CurrentUser
from app.core.database import get_db, utcnow
from app.core.exceptions import AppError
from app.documents.admin_router import audit_document
from app.documents.models import DocumentScope
from app.documents.service import DocumentOut, new_document, to_out
from app.embed.models import EmbedKey
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission
from app.platform_admin.dependencies import require_platform
from app.resources.models import Resource
from app.user_history.export import safe_cell
from app.users.models import User

router = APIRouter(prefix="/admin/embeds", tags=["embed-billing"])
Staff = Annotated[CurrentUser, Depends(require_platform(PlatformPermission.VIEW_BILLING))]

EMBED_ACTIONS = (
    "records.create",
    "records.update",
    "records.delete",
    "records.bulk_delete",
    "records.export",
    "ai.ask",
)


class InvalidMonthError(AppError):
    status_code = 422
    code = "INVALID_MONTH"
    message = "Use a real month in the YYYY-MM format."


class EmbedKeyRow(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    name: str
    key_prefix: str
    role: str
    tables: list[str]
    allowed_origins: list[str]
    created_at: datetime
    created_by_name: str | None
    created_by_email: str | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    sessions_30d: int
    actions_30d: int


class UsageRow(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    active_keys: int
    keys_created: int
    sessions: int
    visitors: int
    actions: int


class UsageReport(BaseModel):
    month: str
    rows: list[UsageRow]


def _month_bounds(month: str | None) -> tuple[str, datetime, datetime]:
    now = utcnow()
    try:
        year, mon = (int(x) for x in (month or f"{now:%Y-%m}").split("-"))
        start = datetime(year, mon, 1, tzinfo=UTC)
    except ValueError as exc:
        raise InvalidMonthError() from exc
    end = datetime(year + (mon == 12), mon % 12 + 1, 1, tzinfo=UTC)
    return f"{year:04d}-{mon:02d}", start, end


@router.get("", response_model=list[EmbedKeyRow])
async def list_embed_keys(
    _: Staff,
    organization_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[EmbedKeyRow]:
    conditions = [EmbedKey.organization_id == organization_id] if organization_id else []
    rows = (
        await db.execute(
            select(EmbedKey, Organization.name, User.full_name, User.email)
            .join(Organization, Organization.id == EmbedKey.organization_id)
            .join(User, User.id == EmbedKey.created_by, isouter=True)
            .where(*conditions)
            .order_by(EmbedKey.created_at.desc())
        )
    ).all()
    resource_ids = {rid for key, *_ in rows for rid in key.resource_ids}
    labels = (
        dict(
            (
                await db.execute(
                    select(Resource.id, Resource.label).where(Resource.id.in_(resource_ids))
                )
            ).all()
        )
        if resource_ids
        else {}
    )
    window_start = utcnow() - timedelta(days=30)
    key_ids = [str(key.id) for key, *_ in rows]
    sessions: dict[str, int] = {}
    actions: dict[str, int] = {}
    if key_ids:
        sessions = {
            str(k): int(n)
            for k, n in (
                await db.execute(
                    select(AuditLog.resource_id, func.count())
                    .where(
                        AuditLog.action == "embed.session",
                        AuditLog.status == AuditStatus.SUCCESS,
                        AuditLog.resource_id.in_(key_ids),
                        AuditLog.created_at >= window_start,
                    )
                    .group_by(AuditLog.resource_id)
                )
            ).all()
        }
        embed_key = AuditLog.details["embed_key_id"].astext
        actions = {
            k: int(n)
            for k, n in (
                await db.execute(
                    select(embed_key, func.count())
                    .where(
                        AuditLog.action.in_(EMBED_ACTIONS),
                        embed_key.in_(key_ids),
                        AuditLog.created_at >= window_start,
                    )
                    .group_by(embed_key)
                )
            ).all()
        }
    return [
        EmbedKeyRow(
            id=key.id,
            organization_id=key.organization_id,
            organization_name=org_name,
            name=key.name,
            key_prefix=key.key_prefix,
            role=key.role.value,
            tables=[labels.get(r, "—") for r in key.resource_ids],
            allowed_origins=list(key.allowed_origins),
            created_at=key.created_at,
            created_by_name=creator_name,
            created_by_email=creator_email,
            last_used_at=key.last_used_at,
            revoked_at=key.revoked_at,
            sessions_30d=sessions.get(str(key.id), 0),
            actions_30d=actions.get(str(key.id), 0),
        )
        for key, org_name, creator_name, creator_email in rows
    ]


async def _usage(db: AsyncSession, month: str | None) -> UsageReport:
    label, start, end = _month_bounds(month)
    keys = (
        await db.execute(
            select(
                EmbedKey.organization_id,
                Organization.name,
                EmbedKey.created_at,
                EmbedKey.revoked_at,
            )
            .join(Organization, Organization.id == EmbedKey.organization_id)
            .where(
                EmbedKey.created_at < end,
                or_(EmbedKey.revoked_at.is_(None), EmbedKey.revoked_at >= start),
            )
        )
    ).all()
    report: dict[uuid.UUID, UsageRow] = {}
    for org_id, org_name, created_at, _revoked in keys:
        row = report.setdefault(
            org_id,
            UsageRow(
                organization_id=org_id,
                organization_name=org_name,
                active_keys=0,
                keys_created=0,
                sessions=0,
                visitors=0,
                actions=0,
            ),
        )
        row.active_keys += 1
        if created_at >= start:
            row.keys_created += 1
    in_month = and_(AuditLog.created_at >= start, AuditLog.created_at < end)
    session_rows = (
        await db.execute(
            select(
                AuditLog.organization_id,
                func.count(),
                func.count(
                    func.distinct(cast(AuditLog.details["external_user_id"].astext, String))
                ),
            )
            .where(
                AuditLog.action == "embed.session", AuditLog.status == AuditStatus.SUCCESS, in_month
            )
            .group_by(AuditLog.organization_id)
        )
    ).all()
    for session_org, sessions, visitors in session_rows:
        if session_org in report:
            report[session_org].sessions = int(sessions)
            report[session_org].visitors = int(visitors)
    action_rows = (
        await db.execute(
            select(AuditLog.organization_id, func.count())
            .where(
                AuditLog.action.in_(EMBED_ACTIONS),
                AuditLog.details.has_key("embed_key_id"),
                in_month,
            )
            .group_by(AuditLog.organization_id)
        )
    ).all()
    for action_org, count in action_rows:
        if action_org in report:
            report[action_org].actions = int(count)
    rows = sorted(report.values(), key=lambda r: (-r.active_keys, r.organization_name))
    return UsageReport(month=label, rows=rows)


@router.get("/usage", response_model=UsageReport)
async def usage(
    _: Staff,
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    db: AsyncSession = Depends(get_db),
) -> UsageReport:
    return await _usage(db, month)


def _csv(report: UsageReport) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["month", "organization", "active_keys", "keys_created", "sessions", "visitors", "actions"]
    )
    for r in report.rows:
        writer.writerow(
            [
                report.month,
                safe_cell(r.organization_name),
                r.active_keys,
                r.keys_created,
                r.sessions,
                r.visitors,
                r.actions,
            ]
        )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


@router.get("/usage.csv")
async def usage_csv(
    _: Staff,
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    report = await _usage(db, month)
    return Response(
        content=_csv(report),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="aap-embed-usage-{report.month}.csv"'
        },
    )


@router.post("/usage/archive", response_model=DocumentOut, status_code=201)
async def archive_usage(
    request: Request,
    current: Annotated[CurrentUser, Depends(require_platform(PlatformPermission.MANAGE_DOCUMENTS))],
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    """Save the month's usage report into the platform archive (for invoicing)."""
    report = await _usage(db, month)
    doc = new_document(
        scope=DocumentScope.PLATFORM,
        organization_id=None,
        filename=f"aap-embed-usage-{report.month}.csv",
        content_type="text/csv",
        data=_csv(report),
        title=f"Embed usage {report.month}",
        folder=f"Billing/{report.month}",
        description=f"{len(report.rows)} companies with embed activity.",
        tags=["billing", "embed"],
        uploaded_by=current.user.id,
        source="billing_report",
    )
    db.add(doc)
    await db.flush()
    audit_document(db, current, "document.upload", doc, request)
    await db.commit()
    return to_out(doc, current.user.full_name)
