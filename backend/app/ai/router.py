"""Ask AI about a resource.

The question is answered inside the same boundaries as the table UI: the caller must be
able to read the resource, the context handed to the model contains only what this
caller may use, and the model's output is a proposal checked by the permission engine.
Questions are not stored; the audit trail records what was interpreted and executed.
"""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import LLMError
from app.ai.budget import check_budget
from app.ai.catalog import default_model, model_for_organization, provider_for
from app.ai.history import (
    alert_critical,
    purge_expired,
    resolve_conversation,
    store_interaction,
    summarize,
)
from app.ai.intent import StructuredIntent
from app.ai.models import AIInteraction
from app.ai.provider import get_llm_provider
from app.ai.safety import Flag, classify
from app.ai.saved_answers import access_key, find_saved_answer, question_key
from app.ai.service import (
    AIAnswer,
    AIInvalidOutputError,
    build_context,
    execute,
    field_examples,
    interpret,
)
from app.ai.usage import record_usage
from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.auth.dependencies import CurrentUser, get_current_user
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import PermissionDeniedError, ServiceUnavailableError
from app.core.rate_limit import enforce_rate_limit
from app.organizations.models import Organization
from app.permissions.engine import FieldNotAllowedError
from app.plans import service as plans
from app.projects.models import Project
from app.queries.planner import InvalidValueError
from app.queries.validator import StatementRejectedError
from app.records.context import DataContext, get_data_context
from app.records.router import DataContextDependency, authorize, engine_for
from app.resources.models import Operation

REFUSALS = (PermissionDeniedError, FieldNotAllowedError, InvalidValueError, StatementRejectedError)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)
    ]
    # Groups follow-up questions in the history; the server only honours the caller's own.
    conversation_id: uuid.UUID | None = None
    # True: ask the model again even if a saved answer exists.
    fresh: bool = False


class HistoryItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    conversation_id: uuid.UUID
    question: str
    result_kind: str
    result_summary: str | None
    intent: dict[str, Any] | None
    from_cache: bool = False


class AIStatus(BaseModel):
    provider: str
    model: str
    available: bool


class AIUnavailableError(ServiceUnavailableError):
    code = "AI_UNAVAILABLE"
    message = "The AI assistant is not available right now. Please try again later."


# What the person asking sees, by provider failure (operators get the cause in the audit).
UNAVAILABLE_MESSAGES = {
    "timeout": (
        "The AI model took too long to answer. The first question after a restart loads "
        "the model into memory; please try again in a minute."
    ),
    "model_not_found": (
        "The AI model is not available on the server yet. Ask your administrator to check "
        "it in the back office (System, AI model)."
    ),
    "unreachable": "The AI server cannot be reached right now. Please try again later.",
    "auth_failed": (
        "The AI service is not configured correctly. Ask your administrator to check the "
        "AI API key in the back office (System, AI model)."
    ),
    "rate_limited": "The AI service is busy right now. Please try again in a minute.",
}


FAILURE_SUMMARIES = {
    "auth_failed": "Failed: the AI provider rejected the API key",
    "model_not_found": "Failed: the AI model was not found",
    "rate_limited": "Failed: the AI provider's rate limit or quota was reached",
    "unreachable": "Failed: the AI provider could not be reached",
    "timeout": "Failed: the AI took too long to answer",
    "bad_response": "Failed: the AI provider returned an error",
    "invalid_output": "Failed: the AI's answer could not be understood",
}


def _details(
    ctx: DataContext, question: str, intent: StructuredIntent | None, extra: dict[str, Any]
) -> dict[str, Any]:
    details: dict[str, Any] = {
        "resource": ctx.resource.slug,
        "question_chars": len(question),
        **ctx.actor_details,
        **extra,
    }
    if intent is not None:
        details.update(
            intent=intent.intent.value,
            operation=intent.operation.value if intent.operation else None,
            filter_fields=sorted({f.field for f in intent.filters}),
            group_by=intent.group_by,
        )
    return details


def build_ai_router(prefix: str, dependency: DataContextDependency) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=["ai"])

    @router.post("/ask", response_model=AIAnswer)
    async def ask(
        body: AskRequest,
        request: Request,
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> AIAnswer:
        access = await authorize(ctx, Operation.GET, db, request, action="ai.ask")
        settings = get_settings()
        await enforce_rate_limit(
            "ai", ctx.actor_key, settings.rate_limit_ai_per_minute, 60, fail_closed=True
        )
        # Per company too: embedded visitors can't multiply the limit with new user ids.
        await enforce_rate_limit(
            "ai_org",
            str(ctx.organization_id),
            settings.rate_limit_ai_org_per_minute,
            60,
            fail_closed=True,
        )
        safety = classify(body.question)
        conversation_id = await resolve_conversation(db, ctx, body.conversation_id)
        await purge_expired(db)
        audit: dict[str, Any] = {
            "actor_user_id": ctx.actor_user_id,
            "actor_type": ctx.actor_type,
            "organization_id": ctx.organization_id,
            "project_id": ctx.project_id,
            "resource_type": "resource",
            "resource_id": ctx.resource.id,
            "operation": Operation.GET.value,
            "client": get_client_info(request),
        }
        flags = [f.value for f in safety.flags]

        if safety.self_harm:
            # A person may be in distress: no data query, no model call — a caring
            # answer, and the safety team is alerted.
            interaction = store_interaction(
                db,
                ctx,
                question=body.question,
                conversation_id=conversation_id,
                result_kind="care",
                status=AuditStatus.SUCCESS,
                flags=list(safety.flags),
                summary="Care message shown; question not sent to the model.",
            )
            record_audit(
                db,
                action="ai.ask",
                status=AuditStatus.SUCCESS,
                details=_details(ctx, body.question, None, {"result": "care", "flags": flags}),
                **audit,
            )
            await db.commit()
            await alert_critical(db, interaction)
            return AIAnswer(
                kind="care", interaction_id=interaction.id, conversation_id=conversation_id
            )

        engine = await engine_for(ctx, db)
        q_key, a_key = question_key(body.question), access_key(ctx)
        # The same question on this table with the same access: reuse the saved answer
        # (re-run on current data with this person's access) instead of paying the model.
        saved = (
            None if body.fresh or safety.flags else await find_saved_answer(db, ctx, q_key, a_key)
        )
        tokens_in = tokens_out = 0
        if saved is not None:
            source, intent = saved
            latency_ms, model, from_cache = 0.0, source.model or "", True
            await record_usage(
                db,
                ctx.organization_id,
                cached=True,
                model=await model_for_organization(db, ctx.organization_id),
            )
        else:
            from_cache = False
            organization = await db.get(Organization, ctx.organization_id)
            if organization is not None:
                await plans.enforce(db, organization, "ai_questions_per_month")
            ai_model = await model_for_organization(db, ctx.organization_id)
            if ai_model is None:
                raise AIUnavailableError("No AI model is enabled. Ask the platform team.")
            await check_budget(db, ctx.organization_id, hosted=ai_model.hosted)
            project = await db.get(Project, ctx.project_id)
            context = build_context(
                access, project.name if project else "", await field_examples(access, engine)
            )
            try:
                result = await interpret(provider_for(ai_model), context, body.question)
            except (LLMError, AIInvalidOutputError) as exc:
                reason = "model_unavailable" if isinstance(exc, LLMError) else "invalid_output"
                cause = exc.cause if isinstance(exc, LLMError) else exc.problem
                interaction = store_interaction(
                    db,
                    ctx,
                    question=body.question,
                    conversation_id=conversation_id,
                    result_kind="error",
                    status=AuditStatus.FAILURE,
                    flags=list(safety.flags),
                    summary=FAILURE_SUMMARIES.get(
                        cause if reason == "model_unavailable" else reason,
                        FAILURE_SUMMARIES["bad_response"],
                    ),
                )
                # Tokens spent on unusable answers still count towards the limits.
                await record_usage(
                    db,
                    ctx.organization_id,
                    failed=True,
                    input_tokens=exc.input_tokens if isinstance(exc, AIInvalidOutputError) else 0,
                    output_tokens=exc.output_tokens if isinstance(exc, AIInvalidOutputError) else 0,
                    model=ai_model,
                )
                await record_audit_now(
                    db,
                    action="ai.ask",
                    status=AuditStatus.FAILURE,
                    details=_details(
                        ctx, body.question, None, {"reason": reason, "cause": cause, "flags": flags}
                    ),
                    **audit,
                )
                await alert_critical(db, interaction)
                if isinstance(exc, LLMError):
                    raise AIUnavailableError(UNAVAILABLE_MESSAGES.get(exc.cause)) from exc
                raise

            intent, latency_ms, model = result.intent, result.latency_ms, result.model
            await record_usage(
                db,
                ctx.organization_id,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                model=ai_model,
            )
            tokens_in, tokens_out = result.input_tokens, result.output_tokens
        status = AuditStatus.SUCCESS
        try:
            answer = await execute(intent, access, engine, model)
        except REFUSALS as exc:
            status = AuditStatus.DENIED
            answer = AIAnswer(
                kind="refused",
                message=exc.message,
                intent=intent.model_dump(mode="json"),
                model=model,
            )
        all_flags = list(safety.flags) + ([Flag.OUT_OF_BOUNDS] if answer.kind == "refused" else [])
        interaction = store_interaction(
            db,
            ctx,
            question=body.question,
            conversation_id=conversation_id,
            result_kind=answer.kind,
            status=status,
            flags=all_flags,
            summary=summarize(answer),
            intent=intent.model_dump(mode="json"),
            model=model,
            latency_ms=latency_ms,
            question_key=q_key,
            access_key=a_key,
            from_cache=from_cache,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
        )
        record_audit(
            db,
            action="ai.ask",
            status=status,
            details=_details(
                ctx,
                body.question,
                intent,
                {
                    "result": answer.kind,
                    "model": model,
                    "latency_ms": latency_ms,
                    "from_cache": from_cache,
                    "flags": [f.value for f in dict.fromkeys(all_flags)],
                },
            ),
            **audit,
        )
        await db.commit()
        await alert_critical(db, interaction)
        return answer.model_copy(
            update={
                "interaction_id": interaction.id,
                "conversation_id": conversation_id,
                "from_cache": from_cache,
            }
        )

    @router.get("/history", response_model=list[HistoryItem])
    async def history(
        limit: int = Query(default=20, ge=1, le=100),
        ctx: DataContext = Depends(dependency),
        db: AsyncSession = Depends(get_db),
    ) -> list[HistoryItem]:
        """The caller's own questions about this resource, newest first."""
        rows = await db.scalars(
            select(AIInteraction)
            .where(
                AIInteraction.actor_key == ctx.actor_key,
                AIInteraction.resource_id == ctx.resource.id,
            )
            .order_by(AIInteraction.created_at.desc())
            .limit(limit)
        )
        return [
            HistoryItem(
                id=r.id,
                created_at=r.created_at,
                conversation_id=r.conversation_id,
                question=r.question,
                result_kind=r.result_kind,
                result_summary=r.result_summary,
                intent=r.intent,
                from_cache=r.from_cache,
            )
            for r in rows
        ]

    return router


router = build_ai_router("/resources/{resource_id}/ai", get_data_context)

status_router = APIRouter(prefix="/ai", tags=["ai"])


@status_router.get("/status", response_model=AIStatus)
async def ai_status(
    _: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> AIStatus:
    """The platform's default model (each company may have chosen another)."""
    model = await default_model(db)
    provider = provider_for(model) if model else get_llm_provider()
    return AIStatus(
        provider=provider.name,
        model=model.model if model else get_settings().ai_model,
        available=await provider.health(),
    )
