"""Ask AI about a resource.

The question is answered inside the same boundaries as the table UI: the caller must be
able to read the resource, the context handed to the model contains only what this
caller may use, and the model's output is a proposal checked by the permission engine.
Questions are not stored; the audit trail records what was interpreted and executed.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import LLMError
from app.ai.intent import StructuredIntent
from app.ai.provider import get_llm_provider
from app.ai.service import (
    AIAnswer,
    AIInvalidOutputError,
    build_context,
    execute,
    field_examples,
    interpret,
)
from app.audit.models import AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.auth.dependencies import CurrentUser, get_current_user
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import PermissionDeniedError, ServiceUnavailableError
from app.core.rate_limit import enforce_rate_limit
from app.permissions.engine import FieldNotAllowedError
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


class AIStatus(BaseModel):
    provider: str
    model: str
    available: bool


class AIUnavailableError(ServiceUnavailableError):
    code = "AI_UNAVAILABLE"
    message = "The AI assistant is not available right now. Please try again later."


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
        await enforce_rate_limit("ai", ctx.actor_key, settings.rate_limit_ai_per_minute, 60)
        engine = await engine_for(ctx, db)
        project = await db.get(Project, ctx.project_id)
        context = build_context(
            access, project.name if project else "", await field_examples(access, engine)
        )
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
        try:
            intent, latency_ms, model = await interpret(get_llm_provider(), context, body.question)
        except (LLMError, AIInvalidOutputError) as exc:
            reason = "model_unavailable" if isinstance(exc, LLMError) else "invalid_output"
            await record_audit_now(
                db,
                action="ai.ask",
                status=AuditStatus.FAILURE,
                details=_details(ctx, body.question, None, {"reason": reason}),
                **audit,
            )
            if isinstance(exc, LLMError):
                raise AIUnavailableError() from exc
            raise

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
        record_audit(
            db,
            action="ai.ask",
            status=status,
            details=_details(
                ctx,
                body.question,
                intent,
                {"result": answer.kind, "model": model, "latency_ms": latency_ms},
            ),
            **audit,
        )
        await db.commit()
        return answer

    return router


router = build_ai_router("/resources/{resource_id}/ai", get_data_context)

status_router = APIRouter(prefix="/ai", tags=["ai"])


@status_router.get("/status", response_model=AIStatus)
async def ai_status(_: CurrentUser = Depends(get_current_user)) -> AIStatus:
    provider = get_llm_provider()
    return AIStatus(
        provider=provider.name,
        model=get_settings().ollama_model,
        available=await provider.health(),
    )
