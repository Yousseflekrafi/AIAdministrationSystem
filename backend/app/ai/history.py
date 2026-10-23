"""Keep AI questions for the asker's history and the super admin's safety review."""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import AIInteraction, ReviewStatus
from app.ai.safety import Flag, Severity, max_severity
from app.ai.service import AIAnswer
from app.audit.models import AuditStatus
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.email import send_email
from app.core.logging import get_logger
from app.organizations.models import Organization
from app.records.context import DataContext

logger = get_logger(__name__)


async def resolve_conversation(
    db: AsyncSession, ctx: DataContext, requested: uuid.UUID | None
) -> uuid.UUID:
    """Continue the caller's own conversation; someone else's id starts a new one."""
    if requested is not None:
        owner = await db.scalar(
            select(AIInteraction.actor_key)
            .where(AIInteraction.conversation_id == requested)
            .limit(1)
        )
        if owner is None or owner == ctx.actor_key:
            return requested
    return uuid.uuid4()


def store_interaction(
    db: AsyncSession,
    ctx: DataContext,
    *,
    question: str,
    conversation_id: uuid.UUID,
    result_kind: str,
    status: AuditStatus,
    flags: list[Flag],
    summary: str | None = None,
    intent: dict[str, Any] | None = None,
    model: str | None = None,
    latency_ms: float | None = None,
    question_key: str | None = None,
    access_key: str | None = None,
    from_cache: bool = False,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> AIInteraction:
    severity = max_severity(flags)
    interaction = AIInteraction(
        id=uuid.uuid4(),
        created_at=utcnow(),
        organization_id=ctx.organization_id,
        project_id=ctx.project_id,
        resource_id=ctx.resource.id,
        resource_label=ctx.resource.label,
        conversation_id=conversation_id,
        actor_type=ctx.actor_type,
        actor_user_id=ctx.actor_user_id,
        actor_key=ctx.actor_key,
        external_user_name=ctx.actor_details.get("external_user_name"),
        question=question,
        intent=intent,
        result_kind=result_kind,
        result_summary=(summary or "")[:500] or None,
        status=status,
        model=model,
        latency_ms=latency_ms,
        question_key=question_key,
        access_key=access_key,
        from_cache=from_cache,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        flags=[f.value for f in dict.fromkeys(flags)],
        severity=severity,
        review_status=ReviewStatus.OPEN if flags else None,
    )
    db.add(interaction)
    return interaction


async def purge_expired(db: AsyncSession) -> None:
    cutoff = utcnow() - timedelta(days=get_settings().ai_history_retention_days)
    await db.execute(delete(AIInteraction).where(AIInteraction.created_at < cutoff))


async def alert_critical(db: AsyncSession, interaction: AIInteraction) -> None:
    """Email the safety contact. The question itself is not emailed, only where to look."""
    if interaction.severity is not Severity.CRITICAL:
        return
    settings = get_settings()
    organization = (
        await db.get(Organization, interaction.organization_id)
        if interaction.organization_id
        else None
    )
    body = "\n".join(
        [
            "An AI question was flagged as critical and needs a human review.",
            "",
            f"Flags: {', '.join(interaction.flags)}",
            f"Organization: {organization.name if organization else '-'}",
            f"Table: {interaction.resource_label}",
            f"Time (UTC): {interaction.created_at:%Y-%m-%d %H:%M}",
            "",
            f"Review it: {settings.frontend_url.rstrip('/')}/admin/ai?interaction={interaction.id}",
        ]
    )
    await send_email(
        settings.safety_alert_email or settings.contact_email,
        "[AAP safety] A critical AI question needs review",
        body,
    )
    logger.warning("ai_safety_critical", interaction_id=str(interaction.id))


def summarize(answer: AIAnswer) -> str | None:
    """A one-line outcome without customer values (rows are never stored)."""
    if answer.kind == "records" and answer.records is not None:
        return f"{answer.records.total} matching records ({len(answer.records.items)} shown)"
    if answer.kind == "aggregate" and answer.aggregate is not None:
        agg = answer.aggregate
        return f"{len(agg.buckets)} groups by {agg.field} ({agg.metric}), {agg.total} records"
    if answer.kind == "proposal" and answer.proposal is not None:
        p = answer.proposal
        fields = ", ".join(sorted(p.values)) or "-"
        return f"{p.operation.value} proposal, {p.total_matches} matching, fields: {fields}"
    return answer.message


def result_conditions(result: str | None) -> list[ColumnElement[bool]]:
    """List filters: answered (by the model or a saved answer), failed, or saved only."""
    if result == "answered":
        return [
            AIInteraction.status == AuditStatus.SUCCESS,
            AIInteraction.result_kind.not_in(("error", "care")),
        ]
    if result == "failed":
        return [AIInteraction.result_kind == "error"]
    if result == "saved":
        return [AIInteraction.from_cache.is_(True)]
    return []
