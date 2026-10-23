"""AI usage reports: per company for the super admin (with CSV for invoicing), and a
company's own usage for its owners and admins. Counts only, never questions or data."""

import csv
import io
import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import AIUsageDaily
from app.auth.dependencies import CurrentUser
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.embed.admin_router import _month_bounds
from app.organizations.dependencies import OrgContext, require_org_permission
from app.organizations.models import Organization
from app.permissions.platform import PlatformPermission
from app.permissions.roles import Permission
from app.platform_admin.dependencies import require_platform
from app.user_history.export import safe_cell

MONTH = Query(default=None, pattern=r"^\d{4}-\d{2}$")
Staff = Annotated[CurrentUser, Depends(require_platform(PlatformPermission.VIEW_BILLING))]

admin_router = APIRouter(prefix="/admin/ai/usage", tags=["ai-usage"])
org_router = APIRouter(prefix="/organizations/{organization_id}/ai-usage", tags=["ai-usage"])


class UsageTotals(BaseModel):
    questions: int = 0
    failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class OrgUsageRow(UsageTotals):
    organization_id: uuid.UUID
    organization_name: str


class AdminUsageReport(BaseModel):
    month: str
    provider: str
    model: str
    priced: bool
    totals: UsageTotals
    rows: list[OrgUsageRow]


class DayUsage(UsageTotals):
    day: date


class OrgUsageReport(BaseModel):
    month: str
    totals: UsageTotals
    days: list[DayUsage]
    # Today's questions against the company's daily cap (AI_ORG_QUESTIONS_PER_DAY).
    questions_today: int = 0
    daily_question_limit: int = 0


def _sums() -> list:  # type: ignore[type-arg]
    return [
        func.coalesce(func.sum(AIUsageDaily.questions), 0),
        func.coalesce(func.sum(AIUsageDaily.failed), 0),
        func.coalesce(func.sum(AIUsageDaily.input_tokens), 0),
        func.coalesce(func.sum(AIUsageDaily.output_tokens), 0),
        func.coalesce(func.sum(AIUsageDaily.cost_usd), 0),
    ]


def _totals(q: int, f: int, i: int, o: int, c: Decimal) -> dict[str, int | float]:
    return {
        "questions": int(q),
        "failed": int(f),
        "input_tokens": int(i),
        "output_tokens": int(o),
        "cost_usd": round(float(c), 4),
    }


async def admin_report(db: AsyncSession, month: str | None) -> AdminUsageReport:
    label, start, end = _month_bounds(month)
    rows = (
        await db.execute(
            select(Organization.id, Organization.name, *_sums())
            .join(AIUsageDaily, AIUsageDaily.organization_id == Organization.id)
            .where(AIUsageDaily.day >= start.date(), AIUsageDaily.day < end.date())
            .group_by(Organization.id, Organization.name)
            .order_by(func.sum(AIUsageDaily.questions).desc(), Organization.name)
        )
    ).all()
    out = [
        OrgUsageRow(organization_id=r[0], organization_name=r[1], **_totals(*r[2:])) for r in rows
    ]
    totals = UsageTotals(
        questions=sum(r.questions for r in out),
        failed=sum(r.failed for r in out),
        input_tokens=sum(r.input_tokens for r in out),
        output_tokens=sum(r.output_tokens for r in out),
        cost_usd=round(sum(r.cost_usd for r in out), 4),
    )
    settings = get_settings()
    return AdminUsageReport(
        month=label,
        provider=settings.llm_provider,
        model=settings.ai_model,
        priced=bool(settings.llm_price_input_per_mtok or settings.llm_price_output_per_mtok),
        totals=totals,
        rows=out,
    )


@admin_router.get("", response_model=AdminUsageReport)
async def admin_usage(
    _: Staff, month: str | None = MONTH, db: AsyncSession = Depends(get_db)
) -> AdminUsageReport:
    return await admin_report(db, month)


@admin_router.get(".csv")
async def admin_usage_csv(
    _: Staff, month: str | None = MONTH, db: AsyncSession = Depends(get_db)
) -> Response:
    report = await admin_report(db, month)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "month",
            "organization",
            "questions",
            "failed",
            "input_tokens",
            "output_tokens",
            "cost_usd",
        ]
    )
    for r in report.rows:
        writer.writerow(
            [
                report.month,
                safe_cell(r.organization_name),
                r.questions,
                r.failed,
                r.input_tokens,
                r.output_tokens,
                f"{r.cost_usd:.4f}",
            ]
        )
    return Response(
        content=("﻿" + buffer.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="aap-ai-usage-{report.month}.csv"'},
    )


@org_router.get("", response_model=OrgUsageReport)
async def organization_usage(
    month: str | None = MONTH,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_UPDATE)),
    db: AsyncSession = Depends(get_db),
) -> OrgUsageReport:
    """This company's AI usage by day (owners and admins)."""
    label, start, end = _month_bounds(month)
    rows = (
        await db.scalars(
            select(AIUsageDaily)
            .where(
                AIUsageDaily.organization_id == ctx.organization.id,
                AIUsageDaily.day >= start.date(),
                AIUsageDaily.day < end.date(),
            )
            .order_by(AIUsageDaily.day)
        )
    ).all()
    days = [
        DayUsage(
            day=r.day,
            **_totals(r.questions, r.failed, r.input_tokens, r.output_tokens, r.cost_usd),
        )
        for r in rows
    ]
    return OrgUsageReport(
        month=label,
        totals=UsageTotals(
            questions=sum(d.questions for d in days),
            failed=sum(d.failed for d in days),
            input_tokens=sum(d.input_tokens for d in days),
            output_tokens=sum(d.output_tokens for d in days),
            cost_usd=round(sum(d.cost_usd for d in days), 4),
        ),
        days=days,
        questions_today=int(
            await db.scalar(
                select(func.coalesce(func.sum(AIUsageDaily.questions), 0)).where(
                    AIUsageDaily.organization_id == ctx.organization.id,
                    AIUsageDaily.day == utcnow().date(),
                )
            )
            or 0
        ),
        daily_question_limit=get_settings().ai_org_questions_per_day,
    )
