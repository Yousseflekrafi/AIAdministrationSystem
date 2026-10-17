"""Customer reviews of AAP: owners and admins write one per company, the super admin
moderates, the home page shows approved ones (never invented ones)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.client_info import get_client_info
from app.core.database import get_db, utcnow
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.organizations.dependencies import OrgContext, get_org_context
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission as P
from app.permissions.roles import OrgRole
from app.platform_admin.dependencies import require_platform
from app.reviews.models import Review, ReviewStatus
from app.users.models import User

router = APIRouter(tags=["reviews"])
Moderator = Annotated[CurrentUser, Depends(require_platform(P.MANAGE_REVIEWS))]
WRITERS = frozenset({OrgRole.OWNER, OrgRole.ADMIN})

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=5)
    title: Text120
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]
    display_name: Text120
    show_company: bool = True


class ReviewOut(BaseModel):
    id: uuid.UUID
    rating: int
    title: str
    body: str
    display_name: str
    show_company: bool
    status: ReviewStatus
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None


class PublicReview(BaseModel):
    id: uuid.UUID
    rating: int
    title: str
    body: str
    display_name: str
    company: str | None
    published_at: datetime | None


class PublicReviews(BaseModel):
    items: list[PublicReview]
    count: int
    average: float | None


class AdminReview(ReviewOut):
    organization_id: uuid.UUID
    organization_name: str | None
    author_email: str | None


class Moderation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["approved", "rejected"]


def _out(r: Review) -> ReviewOut:
    return ReviewOut.model_validate(r, from_attributes=True)


# --- Members ---------------------------------------------------------------------------


@router.get("/organizations/{organization_id}/review", response_model=ReviewOut | None)
async def my_review(
    ctx: OrgContext = Depends(get_org_context), db: AsyncSession = Depends(get_db)
) -> ReviewOut | None:
    review = await db.scalar(
        select(Review).where(
            Review.organization_id == ctx.organization.id,
            Review.author_id == ctx.current.user.id,
        )
    )
    return _out(review) if review else None


@router.put("/organizations/{organization_id}/review", response_model=ReviewOut)
async def save_review(
    body: ReviewIn,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> ReviewOut:
    if ctx.role not in WRITERS:
        raise PermissionDeniedError("Only owners and admins can review AAP for their company.")
    review = await db.scalar(
        select(Review).where(
            Review.organization_id == ctx.organization.id,
            Review.author_id == ctx.current.user.id,
        )
    )
    if review is None:
        review = Review(
            id=uuid.uuid4(), organization_id=ctx.organization.id, author_id=ctx.current.user.id
        )
        db.add(review)
    for key, value in body.model_dump().items():
        setattr(review, key, value)
    # Any change goes back to moderation before it is public again.
    review.status = ReviewStatus.PENDING
    review.published_at = None
    review.updated_at = utcnow()
    await db.flush()
    record_audit(
        db,
        action="review.save",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="review",
        resource_id=review.id,
        client=get_client_info(request),
        details={"rating": body.rating},
    )
    await db.commit()
    return _out(review)


# --- Public ----------------------------------------------------------------------------


@router.get("/public/reviews", response_model=PublicReviews)
async def public_reviews(
    limit: int = Query(default=12, ge=1, le=50), db: AsyncSession = Depends(get_db)
) -> PublicReviews:
    approved = Review.status == ReviewStatus.APPROVED
    rows = (
        await db.execute(
            select(Review, Organization.name)
            .join(Organization, Organization.id == Review.organization_id)
            .where(approved)
            .order_by(Review.published_at.desc())
            .limit(limit)
        )
    ).all()
    count, average = (
        await db.execute(select(func.count(), func.avg(Review.rating)).where(approved))
    ).one()
    return PublicReviews(
        items=[
            PublicReview(
                id=r.id,
                rating=r.rating,
                title=r.title,
                body=r.body,
                display_name=r.display_name,
                company=name if r.show_company else None,
                published_at=r.published_at,
            )
            for r, name in rows
        ],
        count=int(count or 0),
        average=round(float(average), 1) if average is not None else None,
    )


# --- Super admin -----------------------------------------------------------------------


@router.get("/admin/reviews", response_model=list[AdminReview])
async def list_reviews(
    _: Moderator,
    status: ReviewStatus | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[AdminReview]:
    stmt = (
        select(Review, Organization.name, User.email)
        .join(Organization, Organization.id == Review.organization_id)
        .outerjoin(User, User.id == Review.author_id)
        .order_by(Review.updated_at.desc())
        .limit(200)
    )
    if status:
        stmt = stmt.where(Review.status == status)
    return [
        AdminReview(
            **_out(r).model_dump(),
            organization_id=r.organization_id,
            organization_name=name,
            author_email=email,
        )
        for r, name, email in (await db.execute(stmt)).all()
    ]


@router.post("/admin/reviews/{review_id}/moderate", response_model=ReviewOut)
async def moderate(
    review_id: uuid.UUID,
    body: Moderation,
    request: Request,
    current: Moderator,
    db: AsyncSession = Depends(get_db),
) -> ReviewOut:
    review = await db.get(Review, review_id)
    if review is None:
        raise NotFoundError("Review not found.")
    review.status = ReviewStatus(body.status)
    review.moderated_by = current.user.id
    review.moderated_at = utcnow()
    review.published_at = utcnow() if body.status == "approved" else None
    record_audit(
        db,
        action="review.moderate",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        organization_id=review.organization_id,
        resource_type="review",
        resource_id=review.id,
        client=get_client_info(request),
        details={"status": body.status},
    )
    await db.commit()
    return _out(review)
