"""AI model diagnostics for platform staff: is the provider reachable (Ollama, or a
hosted API and its key), is the model available (and loaded, for Ollama), does a real
question come back usable — and, for Ollama, download it.

Answers "why doesn't the AI reply?" from inside the app. The test question uses a
fixed, made-up table: no customer schema or data is ever sent from here.
"""

import asyncio
import time
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import LLMError
from app.ai.hosted_clients import _HostedProvider
from app.ai.intent import intent_json_schema
from app.ai.ollama_client import OllamaProvider
from app.ai.parser import IntentParseError, parse_intent
from app.ai.prompts import INTENT_SYSTEM_PROMPT, build_user_message
from app.ai.provider import get_llm_provider
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.core.rate_limit import enforce_rate_limit
from app.permissions.platform import PlatformPermission as P
from app.platform_admin.dependencies import require_platform

logger = get_logger(__name__)
router = APIRouter(prefix="/admin/ai/model", tags=["platform-admin"])

Reader = Annotated[CurrentUser, Depends(require_platform(P.VIEW_SYSTEM))]
Manager = Annotated[CurrentUser, Depends(require_platform(P.MANAGE_SYSTEM))]

SLOW_SECONDS = 30.0
SAMPLE_CONTEXT = """\
Project: Diagnostics
Today: {today}

Allowed resources:

resource orders (Orders)
  operations: GET
  - id: integer [filterable] operators: eq, gt, lt
  - status: text [filterable] operators: eq, in values: "paid", "pending", "refunded"
  - total: numeric [filterable] operators: eq, gt, lt
  - created_at: datetime [filterable] operators: gte, lt"""
SAMPLE_QUESTION = "How many orders per status?"


class PullState(BaseModel):
    state: Literal["idle", "running", "done", "failed"] = "idle"
    status: str | None = None
    completed: int | None = None
    total: int | None = None
    error: str | None = None
    started_at: datetime | None = None


class ModelStatus(BaseModel):
    provider: str
    # True for hosted APIs (Groq, OpenAI, Anthropic): no download, no memory to manage.
    hosted: bool = False
    # Hosted only: "ok", "missing", "rejected" or "unknown" (never the key itself).
    key_status: str | None = None
    base_url: str
    model: str
    timeout_seconds: float
    keep_alive: str
    num_ctx: int
    reachable: bool
    version: str | None
    installed: list[dict[str, Any]]
    model_installed: bool
    model_loaded: bool
    # Hosted only: the chat models this key can use (to pick LLM_MODEL from).
    available_models: list[str] = []
    pull: PullState


class ModelTest(BaseModel):
    ok: bool
    cause: str | None
    detail: str | None
    latency_ms: float | None
    expected: bool
    intent: dict[str, Any] | None
    advice: list[str]


_pull = PullState()
_pull_task: asyncio.Task[None] | None = None


def _provider() -> OllamaProvider | None:
    provider = get_llm_provider()
    return provider if isinstance(provider, OllamaProvider) else None


def _non_chat(model: str) -> bool:
    """Speech, embedding, moderation and image models can't answer questions."""
    lowered = model.lower()
    return any(
        k in lowered for k in ("whisper", "tts", "embed", "guard", "moderation", "dall-e", "image")
    )


def _same_model(installed: str, wanted: str) -> bool:
    # "qwen2.5:7b" vs "qwen2.5:7b"; "llama3" means "llama3:latest".
    def norm(name: str) -> str:
        return name if ":" in name else f"{name}:latest"

    return norm(installed) == norm(wanted)


@router.get("", response_model=ModelStatus)
async def model_status(_: Reader) -> ModelStatus:
    settings = get_settings()
    llm = get_llm_provider()
    if isinstance(llm, _HostedProvider):
        hosted = await llm.diagnose()
        models: list[str] = hosted["models"]
        # Some providers don't list every model: only a non-empty list can say "missing".
        available = hosted["reachable"] and (not models or settings.ai_model in models)
        return ModelStatus(
            provider=settings.llm_provider,
            hosted=True,
            key_status=hosted["key_status"],
            base_url=settings.ai_base_url,
            model=settings.ai_model,
            timeout_seconds=settings.ai_timeout_seconds,
            keep_alive="",
            num_ctx=0,
            reachable=hosted["reachable"],
            version=None,
            installed=[],
            model_installed=available,
            model_loaded=available,
            available_models=sorted(m for m in models if m and not _non_chat(m))[:60],
            pull=_pull,
        )
    provider = _provider()
    info: dict[str, Any] = await provider.diagnose() if provider else {"reachable": False}
    installed = info.get("installed", [])
    return ModelStatus(
        provider=settings.llm_provider,
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
        keep_alive=settings.ollama_keep_alive,
        num_ctx=settings.ollama_num_ctx,
        reachable=bool(info.get("reachable")),
        version=info.get("version"),
        installed=installed,
        model_installed=any(_same_model(m["name"] or "", settings.ollama_model) for m in installed),
        model_loaded=any(
            _same_model(name or "", settings.ollama_model) for name in info.get("loaded", [])
        ),
        pull=_pull,
    )


def _advice(
    cause: str | None, latency_ms: float | None, expected: bool, hosted: bool = False
) -> list[str]:
    advice: list[str] = []
    if cause == "auth_failed":
        advice.append("check_api_key")
    if cause == "rate_limited":
        advice.append("rate_limited")
    if cause == "unreachable":
        advice.append("provider_down" if hosted else "start_ollama")
    if cause == "model_not_found":
        advice.append("check_model" if hosted else "download_model")
    if cause == "timeout" or (latency_ms is not None and latency_ms > SLOW_SECONDS * 1000):
        slow = ["raise_timeout_hosted"] if hosted else ["smaller_model", "gpu", "raise_timeout"]
        advice.extend(slow)
    if cause == "invalid_output" or (cause is None and not expected):
        advice.append("other_hosted_model" if hosted else "smaller_or_better_model")
    return advice


@router.post("/test", response_model=ModelTest)
async def test_model(current: Manager, db: AsyncSession = Depends(get_db)) -> ModelTest:
    """Ask the model a fixed question about a made-up table, exactly like Ask AI does."""
    await enforce_rate_limit("ai_model_test", str(current.user.id), 10, 3600, fail_closed=True)
    return await run_model_test(db, current, get_llm_provider())


async def run_model_test(
    db: AsyncSession, current: CurrentUser, provider: Any, model_label: str | None = None
) -> ModelTest:
    """The fixed test question against ``provider``; audited, never customer data."""
    user = build_user_message(
        SAMPLE_CONTEXT.format(today=utcnow().date().isoformat()), SAMPLE_QUESTION
    )
    start = time.perf_counter()
    cause: str | None = None
    detail: str | None = None
    intent: dict[str, Any] | None = None
    latency: float | None = None
    try:
        response = await provider.generate_json(
            system=INTENT_SYSTEM_PROMPT, user=user, json_schema=intent_json_schema()
        )
        latency = response.latency_ms
        parsed = parse_intent(response.content)
        intent = parsed.model_dump(mode="json", exclude_defaults=True)
    except LLMError as exc:
        cause, detail = exc.cause, str(exc)
    except IntentParseError as exc:
        cause, detail = "invalid_output", str(exc)[:200]
    if latency is None and cause != "unreachable":
        latency = round((time.perf_counter() - start) * 1000, 1)
    expected = bool(intent and intent.get("group_by") == "status")
    record_audit(
        db,
        action="platform.ai_test",
        status=AuditStatus.SUCCESS if cause is None else AuditStatus.FAILURE,
        actor_user_id=current.user.id,
        details={
            "cause": cause,
            "latency_ms": latency,
            "expected": expected,
            "model": model_label,
        },
    )
    await db.commit()
    return ModelTest(
        ok=cause is None,
        cause=cause,
        detail=detail,
        latency_ms=latency,
        expected=expected,
        intent=intent,
        advice=_advice(cause, latency, expected, isinstance(provider, _HostedProvider)),
    )


async def _run_pull(provider: OllamaProvider) -> None:
    global _pull
    try:
        async for event in provider.pull():
            if "error" in event:
                raise RuntimeError(str(event["error"])[:300])
            _pull = _pull.model_copy(
                update={
                    "status": str(event.get("status", ""))[:120],
                    "completed": event.get("completed", _pull.completed),
                    "total": event.get("total", _pull.total),
                }
            )
        _pull = _pull.model_copy(update={"state": "done", "status": "success"})
    except Exception as exc:  # report any failure (network, registry, disk) to the UI
        logger.warning("ollama_pull_failed", error=type(exc).__name__)
        _pull = _pull.model_copy(update={"state": "failed", "error": str(exc)[:300]})


@router.post("/pull", response_model=PullState, status_code=202)
async def pull_model(current: Manager, db: AsyncSession = Depends(get_db)) -> PullState:
    """Start downloading the configured model into Ollama (progress via GET)."""
    global _pull, _pull_task
    provider = _provider()
    if provider is None:
        raise ConflictError("Model download is only available for Ollama.")
    if _pull.state == "running":
        return _pull
    started = _pull = PullState(state="running", status="starting", started_at=utcnow())
    _pull_task = asyncio.create_task(_run_pull(provider))
    record_audit(
        db,
        action="platform.ai_pull",
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        details={"model": provider.model},
    )
    await db.commit()
    return started
