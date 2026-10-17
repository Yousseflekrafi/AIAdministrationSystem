"""The super admin's inbox for public contact-form messages.

Dashboard (volume per day, topics, open vs replied, response time), the message list,
and replies that are emailed to the sender. Super admin only
(``PlatformPermission.MANAGE_CONTACT``); replies are audited without their text.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics.series import DailyCount, NamedCount, daily_counts
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.contact.models import ContactMessage, ContactReply, ContactStatus
from app.core.client_info import get_client_info
from app.core.database import get_db, utcnow
from app.core.email import send_email
from app.core.exceptions import NotFoundError
from app.permissions.platform import PlatformPermission
from app.platform_admin.dependencies import require_platform
from app.users.models import User

router = APIRouter(prefix="/admin/contact-messages", tags=["contact-inbox"])
Staff = Annotated[CurrentUser, Depends(require_platform(PlatformPermission.MANAGE_CONTACT))]


class ReplyOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    body: str
    author_name: str | None
    delivered: bool


class ContactMessageOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    name: str
    email: str
    company: str
    topic: str
    message: str
    status: ContactStatus
    read_at: datetime | None
    replied_at: datetime | None
    reply_count: int


class ContactMessageDetail(ContactMessageOut):
    replies: list[ReplyOut]


class ContactMessagePage(BaseModel):
    items: list[ContactMessageOut]
    total: int
    page: int
    page_size: int


class InboxStats(BaseModel):
    days: int
    received: list[DailyCount]
    by_topic: list[NamedCount]
    by_status: list[NamedCount]
    unread: int
    open: int
    avg_first_reply_hours: float | None


class ReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=10_000)]


class StatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["new", "archived"]


def _out(m: ContactMessage, reply_count: int) -> ContactMessageOut:
    return ContactMessageOut(
        id=m.id,
        created_at=m.created_at,
        name=m.name,
        email=m.email,
        company=m.company,
        topic=m.topic,
        message=m.message,
        status=m.status,
        read_at=m.read_at,
        replied_at=m.replied_at,
        reply_count=reply_count,
    )


async def _detail(db: AsyncSession, message_id: uuid.UUID) -> ContactMessageDetail:
    message = await db.scalar(
        select(ContactMessage)
        .where(ContactMessage.id == message_id)
        .options(selectinload(ContactMessage.replies))
    )
    if message is None:
        raise NotFoundError("Message not found.")
    author_ids = {r.author_id for r in message.replies if r.author_id}
    names = (
        dict(
            (await db.execute(select(User.id, User.full_name).where(User.id.in_(author_ids)))).all()
        )
        if author_ids
        else {}
    )
    return ContactMessageDetail(
        **_out(message, len(message.replies)).model_dump(),
        replies=[
            ReplyOut(
                id=r.id,
                created_at=r.created_at,
                body=r.body,
                author_name=names.get(r.author_id) if r.author_id else None,
                delivered=r.delivered,
            )
            for r in message.replies
        ],
    )


@router.get("/stats", response_model=InboxStats)
async def inbox_stats(
    _: Staff,
    days: int = Query(default=30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> InboxStats:
    received = await daily_counts(db, ContactMessage.created_at, days)
    topics = (
        await db.execute(
            select(ContactMessage.topic, func.count())
            .group_by(ContactMessage.topic)
            .order_by(func.count().desc())
        )
    ).all()
    statuses = dict(
        (
            await db.execute(
                select(ContactMessage.status, func.count()).group_by(ContactMessage.status)
            )
        ).all()
    )
    unread = await db.scalar(
        select(func.count()).select_from(ContactMessage).where(ContactMessage.read_at.is_(None))
    )
    first_reply = (
        select(
            ContactReply.contact_message_id,
            func.min(ContactReply.created_at).label("first_at"),
        )
        .group_by(ContactReply.contact_message_id)
        .subquery()
    )
    avg_seconds = await db.scalar(
        select(
            func.avg(func.extract("epoch", first_reply.c.first_at - ContactMessage.created_at))
        ).join(first_reply, first_reply.c.contact_message_id == ContactMessage.id)
    )
    return InboxStats(
        days=days,
        received=received,
        by_topic=[NamedCount(name=t, count=n) for t, n in topics],
        by_status=[NamedCount(name=s.value, count=int(statuses.get(s, 0))) for s in ContactStatus],
        unread=int(unread or 0),
        open=int(statuses.get(ContactStatus.NEW, 0)),
        avg_first_reply_hours=round(float(avg_seconds) / 3600, 1) if avg_seconds else None,
    )


@router.get("", response_model=ContactMessagePage)
async def list_messages(
    _: Staff,
    status: ContactStatus | None = None,
    topic: str | None = Query(default=None, max_length=32),
    search: str | None = Query(default=None, max_length=200),
    since: date | None = None,
    day: date | None = None,
    archived: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ContactMessagePage:
    conditions: list[ColumnElement[bool]] = []
    if status:
        conditions.append(ContactMessage.status == status)
    if topic:
        conditions.append(ContactMessage.topic == topic)
    if since:
        conditions.append(func.date(ContactMessage.created_at) >= since)
    if day:
        # One UTC day: drill-down from the "messages received" chart.
        start = datetime.combine(day, datetime.min.time()).replace(tzinfo=UTC)
        conditions.append(ContactMessage.created_at >= start)
        conditions.append(ContactMessage.created_at < start + timedelta(days=1))
    # The inbox hides archived messages (archived=false); the archive shows only them.
    if archived is True:
        conditions.append(ContactMessage.status == ContactStatus.ARCHIVED)
    elif archived is False:
        conditions.append(ContactMessage.status != ContactStatus.ARCHIVED)
    if search and search.strip():
        term = (
            "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        conditions.append(
            or_(
                ContactMessage.name.ilike(term, escape="\\"),
                ContactMessage.email.ilike(term, escape="\\"),
                ContactMessage.company.ilike(term, escape="\\"),
                ContactMessage.message.ilike(term, escape="\\"),
            )
        )
    total = await db.scalar(select(func.count()).select_from(ContactMessage).where(*conditions))
    replies = (
        select(ContactReply.contact_message_id, func.count().label("n"))
        .group_by(ContactReply.contact_message_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(ContactMessage, func.coalesce(replies.c.n, 0))
            .join(replies, replies.c.contact_message_id == ContactMessage.id, isouter=True)
            .where(*conditions)
            .order_by(ContactMessage.created_at.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).all()
    return ContactMessagePage(
        items=[_out(m, int(n)) for m, n in rows], total=total or 0, page=page, page_size=page_size
    )


@router.get("/{message_id}", response_model=ContactMessageDetail)
async def get_message(
    message_id: uuid.UUID, _: Staff, db: AsyncSession = Depends(get_db)
) -> ContactMessageDetail:
    message = await db.get(ContactMessage, message_id)
    if message is None:
        raise NotFoundError("Message not found.")
    if message.read_at is None:
        message.read_at = utcnow()
        await db.commit()
    return await _detail(db, message_id)


@router.post("/{message_id}/reply", response_model=ContactMessageDetail)
async def reply(
    message_id: uuid.UUID,
    body: ReplyRequest,
    request: Request,
    current: Staff,
    db: AsyncSession = Depends(get_db),
) -> ContactMessageDetail:
    message = await db.get(ContactMessage, message_id)
    if message is None:
        raise NotFoundError("Message not found.")
    quoted = "\n".join(f"> {line}" for line in message.message.splitlines())
    text = (
        f"Hello {message.name},\n\n{body.body}\n\n— {current.user.full_name}, the AAP team\n\n"
        f"On {message.created_at:%Y-%m-%d} you wrote:\n{quoted}\n"
    )
    delivered = await send_email(message.email, "Re: your message to AAP", text)
    now = utcnow()
    db.add(
        ContactReply(
            contact_message_id=message.id,
            author_id=current.user.id,
            body=body.body,
            delivered=delivered,
        )
    )
    message.status = ContactStatus.REPLIED
    message.replied_at = now
    message.read_at = message.read_at or now
    record_audit(
        db,
        action="contact.reply",
        status=AuditStatus.SUCCESS if delivered else AuditStatus.FAILURE,
        actor_user_id=current.user.id,
        resource_type="contact_message",
        resource_id=message.id,
        client=get_client_info(request),
        details={"delivered": delivered, "chars": len(body.body)},
    )
    await db.commit()
    return await _detail(db, message.id)


@router.patch("/{message_id}", response_model=ContactMessageDetail)
async def update_status(
    message_id: uuid.UUID,
    body: StatusRequest,
    request: Request,
    current: Staff,
    db: AsyncSession = Depends(get_db),
) -> ContactMessageDetail:
    message = await db.get(ContactMessage, message_id)
    if message is None:
        raise NotFoundError("Message not found.")
    message.status = ContactStatus(body.status)
    record_audit(
        db,
        action="contact.status",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        resource_type="contact_message",
        resource_id=message.id,
        client=get_client_info(request),
        details={"status": body.status},
    )
    await db.commit()
    return await _detail(db, message.id)
