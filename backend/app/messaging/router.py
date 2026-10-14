"""Messenger API. Polling-based for the MVP (the UI refreshes every few seconds)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, StringConstraints
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.database import get_db, utcnow
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.rate_limit import enforce_rate_limit
from app.messaging.models import Conversation, ConversationKind, ConversationParticipant, Message
from app.messaging.policy import resolve_pairing, usable
from app.organizations.models import Organization, OrganizationMember, OrganizationStatus
from app.permissions.platform import PlatformRole
from app.permissions.roles import OrgRole
from app.users.models import User

router = APIRouter(prefix="/messages", tags=["messages"])

MESSAGES_PER_MINUTE = 30


class Person(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    platform_role: PlatformRole | None = None
    org_role: OrgRole | None = None


class OrgRef(BaseModel):
    id: uuid.UUID
    name: str


class ContactGroup(BaseModel):
    kind: ConversationKind
    organization: OrgRef | None
    people: list[Person]


class MessageOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID | None
    body: str
    created_at: datetime


class ConversationOut(BaseModel):
    id: uuid.UUID
    kind: ConversationKind
    organization: OrgRef | None
    other: Person | None
    last_message: MessageOut | None
    unread: int
    can_send: bool


class StartConversation(BaseModel):
    user_id: uuid.UUID
    organization_id: uuid.UUID | None = None


class SendMessage(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class UnreadOut(BaseModel):
    count: int


def _person(user: User, org_role: OrgRole | None = None) -> Person:
    return Person(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        platform_role=user.platform_role,
        org_role=org_role,
    )


@router.get("/contacts", response_model=list[ContactGroup])
async def contacts(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[ContactGroup]:
    me = current.user
    groups: list[ContactGroup] = []
    alive = and_(User.is_active.is_(True), User.deleted_at.is_(None), User.id != me.id)

    if me.platform_role is not None:
        staff_filter = (
            User.platform_role.is_not(None)
            if me.platform_role is PlatformRole.SUPER_ADMIN
            else User.platform_role == PlatformRole.SUPER_ADMIN
        )
        staff = list(
            await db.scalars(select(User).where(alive, staff_filter).order_by(User.full_name))
        )
        groups.append(
            ContactGroup(
                kind=ConversationKind.STAFF, organization=None, people=[_person(u) for u in staff]
            )
        )

    if me.platform_role is PlatformRole.SUPER_ADMIN:
        owners = (
            await db.execute(
                select(Organization, User)
                .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
                .join(User, User.id == OrganizationMember.user_id)
                .where(
                    alive, OrganizationMember.role == OrgRole.OWNER, User.platform_role.is_(None)
                )
                .order_by(Organization.name, User.full_name)
            )
        ).all()
        by_org: dict[uuid.UUID, ContactGroup] = {}
        for org, user in owners:
            group = by_org.setdefault(
                org.id,
                ContactGroup(
                    kind=ConversationKind.SUPPORT,
                    organization=OrgRef(id=org.id, name=org.name),
                    people=[],
                ),
            )
            group.people.append(_person(user, OrgRole.OWNER))
        groups.extend(by_org.values())

    memberships = (
        await db.execute(
            select(Organization, OrganizationMember.role)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == me.id)
            .order_by(Organization.name)
        )
    ).all()
    supers: list[User] | None = None
    for org, my_role in memberships:
        ref = OrgRef(id=org.id, name=org.name)
        if my_role is OrgRole.OWNER and me.platform_role is None:
            if supers is None:
                supers = list(
                    await db.scalars(
                        select(User)
                        .where(alive, User.platform_role == PlatformRole.SUPER_ADMIN)
                        .order_by(User.full_name)
                    )
                )
            groups.append(
                ContactGroup(
                    kind=ConversationKind.SUPPORT,
                    organization=ref,
                    people=[_person(u) for u in supers],
                )
            )
        if org.status is OrganizationStatus.SUSPENDED:
            continue
        colleagues = (
            await db.execute(
                select(User, OrganizationMember.role)
                .join(OrganizationMember, OrganizationMember.user_id == User.id)
                .where(alive, OrganizationMember.organization_id == org.id)
                .order_by(User.full_name)
            )
        ).all()
        groups.append(
            ContactGroup(
                kind=ConversationKind.COMPANY,
                organization=ref,
                people=[_person(u, r) for u, r in colleagues],
            )
        )
    return [g for g in groups if g.people]


async def _participant(
    db: AsyncSession, conversation_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[Conversation, ConversationParticipant]:
    row = (
        await db.execute(
            select(Conversation, ConversationParticipant)
            .join(
                ConversationParticipant, ConversationParticipant.conversation_id == Conversation.id
            )
            .where(Conversation.id == conversation_id, ConversationParticipant.user_id == user_id)
        )
    ).first()
    if row is None:
        # Same answer whether the conversation does not exist or is someone else's.
        raise NotFoundError("Conversation not found.")
    return row[0], row[1]


async def _other_user(
    db: AsyncSession, conversation_id: uuid.UUID, me_id: uuid.UUID
) -> User | None:
    return await db.scalar(
        select(User)
        .join(ConversationParticipant, ConversationParticipant.user_id == User.id)
        .where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id != me_id,
        )
    )


async def _still_allowed(
    db: AsyncSession, conversation: Conversation, me: User, other: User | None
) -> bool:
    if other is None:
        return False
    pairing = await resolve_pairing(db, me, other, conversation.organization_id)
    return pairing is not None and pairing.kind is conversation.kind


async def _conversation_out(
    db: AsyncSession, conversation: Conversation, part: ConversationParticipant, me: User
) -> ConversationOut:
    other = await _other_user(db, conversation.id, me.id)
    org = (
        await db.get(Organization, conversation.organization_id)
        if conversation.organization_id
        else None
    )
    other_role = None
    if other is not None and org is not None:
        other_role = await db.scalar(
            select(OrganizationMember.role).where(
                OrganizationMember.organization_id == org.id, OrganizationMember.user_id == other.id
            )
        )
    last = await db.scalar(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    unread_filter = [Message.conversation_id == conversation.id, Message.sender_id != me.id]
    if part.last_read_at is not None:
        unread_filter.append(Message.created_at > part.last_read_at)
    unread = await db.scalar(select(func.count()).select_from(Message).where(*unread_filter)) or 0
    return ConversationOut(
        id=conversation.id,
        kind=conversation.kind,
        organization=OrgRef(id=org.id, name=org.name) if org else None,
        other=_person(other, other_role) if other is not None and usable(other) else None,
        last_message=MessageOut.model_validate(last, from_attributes=True) if last else None,
        unread=int(unread),
        can_send=await _still_allowed(db, conversation, me, other),
    )


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[ConversationOut]:
    rows = (
        await db.execute(
            select(Conversation, ConversationParticipant)
            .join(
                ConversationParticipant, ConversationParticipant.conversation_id == Conversation.id
            )
            .where(ConversationParticipant.user_id == current.user.id)
            .order_by(func.coalesce(Conversation.last_message_at, Conversation.created_at).desc())
            .limit(200)
        )
    ).all()
    return [await _conversation_out(db, c, p, current.user) for c, p in rows]


@router.post("/conversations", response_model=ConversationOut)
async def start_conversation(
    body: StartConversation,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationOut:
    me = current.user
    other = await db.get(User, body.user_id)
    pairing = await resolve_pairing(db, me, other, body.organization_id) if other else None
    if other is None or pairing is None:
        raise PermissionDeniedError(
            "You cannot start a conversation with this person.", code="CONVERSATION_NOT_ALLOWED"
        )
    me_part = aliased(ConversationParticipant)
    other_part = aliased(ConversationParticipant)
    org_match = (
        Conversation.organization_id.is_(None)
        if pairing.organization_id is None
        else Conversation.organization_id == pairing.organization_id
    )
    existing = await db.scalar(
        select(Conversation)
        .join(me_part, and_(me_part.conversation_id == Conversation.id, me_part.user_id == me.id))
        .join(
            other_part,
            and_(other_part.conversation_id == Conversation.id, other_part.user_id == other.id),
        )
        .where(Conversation.kind == pairing.kind, org_match)
    )
    if existing is None:
        existing = Conversation(kind=pairing.kind, organization_id=pairing.organization_id)
        db.add(existing)
        await db.flush()
        db.add_all(
            [
                ConversationParticipant(
                    conversation_id=existing.id, user_id=me.id, last_read_at=utcnow()
                ),
                ConversationParticipant(conversation_id=existing.id, user_id=other.id),
            ]
        )
        await db.commit()
    conversation, part = await _participant(db, existing.id, me.id)
    return await _conversation_out(db, conversation, part, me)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: uuid.UUID,
    before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MessageOut]:
    await _participant(db, conversation_id, current.user.id)
    conditions = [Message.conversation_id == conversation_id]
    if before is not None:
        conditions.append(Message.created_at < before)
    rows = list(
        await db.scalars(
            select(Message).where(*conditions).order_by(Message.created_at.desc()).limit(limit)
        )
    )
    return [MessageOut.model_validate(m, from_attributes=True) for m in reversed(rows)]


@router.post(
    "/conversations/{conversation_id}/messages", response_model=MessageOut, status_code=201
)
async def send_message(
    conversation_id: uuid.UUID,
    body: SendMessage,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageOut:
    me = current.user
    conversation, part = await _participant(db, conversation_id, me.id)
    if not await _still_allowed(
        db, conversation, me, await _other_user(db, conversation_id, me.id)
    ):
        raise PermissionDeniedError("This conversation is closed.", code="CONVERSATION_CLOSED")
    await enforce_rate_limit("messages", str(me.id), MESSAGES_PER_MINUTE, 60)
    now = utcnow()
    message = Message(
        conversation_id=conversation.id, sender_id=me.id, body=body.body, created_at=now
    )
    db.add(message)
    conversation.last_message_at = now
    part.last_read_at = now
    await db.commit()
    return MessageOut.model_validate(message, from_attributes=True)


@router.post("/conversations/{conversation_id}/read", status_code=204)
async def mark_read(
    conversation_id: uuid.UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    _, part = await _participant(db, conversation_id, current.user.id)
    part.last_read_at = utcnow()
    await db.commit()


@router.get("/unread", response_model=UnreadOut)
async def unread_count(
    current: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> UnreadOut:
    me = current.user
    count = await db.scalar(
        select(func.count())
        .select_from(Message)
        .join(
            ConversationParticipant,
            ConversationParticipant.conversation_id == Message.conversation_id,
        )
        .where(
            ConversationParticipant.user_id == me.id,
            Message.sender_id != me.id,
            (ConversationParticipant.last_read_at.is_(None))
            | (Message.created_at > ConversationParticipant.last_read_at),
        )
    )
    return UnreadOut(count=int(count or 0))
