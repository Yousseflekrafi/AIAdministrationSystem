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

from app.ai.catalog import ensure_catalog
from app.ai.catalog_models import AIModel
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
    # Answered from a saved answer: no model call, free (not in ``questions``).
    cached: int = 0
    failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class ModelPart(UsageTotals):
    model: str  # "provider:model" ("" = before the model catalog)
    label: str


class OrgUsageRow(UsageTotals):
    organization_id: uuid.UUID
    organization_name: str
    # The model the company uses now (its choice, or the platform default).
    current_model: str | None
    follows_default: bool
    models: list[ModelPart]


class ModelUsageRow(ModelPart):
    provider: str
    companies: int


class AdminUsageReport(BaseModel):
    month: str
    priced: bool
    totals: UsageTotals
    companies_total: int
    companies_using: int
    by_model: list[ModelUsageRow]
    # Every company, the ones that used AI this month first.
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
        func.coalesce(func.sum(AIUsageDaily.cached), 0),
    ]


def _totals(q: int, f: int, i: int, o: int, c: Decimal, cached: int = 0) -> dict[str, int | float]:
    return {
        "questions": int(q),
        "cached": int(cached),
        "failed": int(f),
        "input_tokens": int(i),
        "output_tokens": int(o),
        "cost_usd": round(float(c), 4),
    }


def _add(target: UsageTotals, part: UsageTotals) -> None:
    target.questions += part.questions
    target.cached += part.cached
    target.failed += part.failed
    target.input_tokens += part.input_tokens
    target.output_tokens += part.output_tokens
    target.cost_usd = round(target.cost_usd + part.cost_usd, 4)


async def admin_report(db: AsyncSession, month: str | None) -> AdminUsageReport:
    """Every company with its current model, and this month's usage and cost per model."""
    label, start, end = _month_bounds(month)
    await ensure_catalog(db)
    catalog = (await db.scalars(select(AIModel))).all()
    labels = {f"{m.provider}:{m.model}": m.label for m in catalog}
    by_id = {m.id: m for m in catalog}
    default = next((m for m in catalog if m.is_default and m.enabled), None)

    def model_label(key: str) -> str:
        return labels.get(key) or key or "Before the model catalog"

    usage = (
        await db.execute(
            select(AIUsageDaily.organization_id, AIUsageDaily.model, *_sums())
            .where(AIUsageDaily.day >= start.date(), AIUsageDaily.day < end.date())
            .group_by(AIUsageDaily.organization_id, AIUsageDaily.model)
        )
    ).all()
    parts: dict[uuid.UUID, list[ModelPart]] = {}
    models: dict[str, ModelUsageRow] = {}
    for org_id, key, *sums in usage:
        part = ModelPart(model=key, label=model_label(key), **_totals(*sums))
        parts.setdefault(org_id, []).append(part)
        summary = models.setdefault(
            key,
            ModelUsageRow(model=key, label=part.label, provider=key.split(":", 1)[0], companies=0),
        )
        summary.companies += 1
        _add(summary, part)

    rows: list[OrgUsageRow] = []
    for org_id, name, chosen_id in (
        await db.execute(select(Organization.id, Organization.name, Organization.ai_model_id))
    ).all():
        chosen = by_id.get(chosen_id) if chosen_id else None
        current = chosen if chosen is not None and chosen.enabled else default
        company = OrgUsageRow(
            organization_id=org_id,
            organization_name=name,
            current_model=current.label if current else None,
            follows_default=current is default,
            models=sorted(parts.get(org_id, []), key=lambda p: -p.cost_usd),
        )
        for part in company.models:
            _add(company, part)
        rows.append(company)
    rows.sort(key=lambda r: (-r.cost_usd, -r.questions, r.organization_name.lower()))
    totals = UsageTotals()
    for r in rows:
        _add(totals, r)
    return AdminUsageReport(
        month=label,
        priced=any(m.price_input_per_mtok or m.price_output_per_mtok for m in catalog),
        totals=totals,
        companies_total=len(rows),
        companies_using=sum(1 for r in rows if r.questions or r.cached),
        by_model=sorted(models.values(), key=lambda m: (-m.cost_usd, -m.questions)),
        rows=rows,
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
            "current_model",
            "model_used",
            "questions",
            "failed",
            "input_tokens",
            "output_tokens",
            "cost_usd",
        ]
    )
    for r in report.rows:
        lines: list[ModelPart | None] = list(r.models) or [None]
        for part in lines:
            line = part or UsageTotals()
            writer.writerow(
                [
                    report.month,
                    safe_cell(r.organization_name),
                    safe_cell(r.current_model or ""),
                    safe_cell(part.label if part else ""),
                    line.questions,
                    line.failed,
                    line.input_tokens,
                    line.output_tokens,
                    f"{line.cost_usd:.4f}",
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
        await db.execute(
            select(AIUsageDaily.day, *_sums())
            .where(
                AIUsageDaily.organization_id == ctx.organization.id,
                AIUsageDaily.day >= start.date(),
                AIUsageDaily.day < end.date(),
            )
            .group_by(AIUsageDaily.day)
            .order_by(AIUsageDaily.day)
        )
    ).all()
    days = [DayUsage(day=r[0], **_totals(*r[1:])) for r in rows]
    return OrgUsageReport(
        month=label,
        totals=UsageTotals(
            questions=sum(d.questions for d in days),
            cached=sum(d.cached for d in days),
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
