"""Answer a natural-language question about one resource.

Pipeline: permission-filtered context → LLM → parse/validate StructuredIntent →
permission engine → planner → validator → executor. The model never sees credentials,
hidden or masked columns, other resources, or other tenants, and nothing it outputs is
trusted: reads go through the same checks as the table UI and writes are never executed
here — they come back as proposals a person confirms through the normal forms.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncEngine

from app.ai.base import LLMError, LLMProvider
from app.ai.context import AIContext, FieldContext, ResourceContext
from app.ai.intent import IntentType, StructuredIntent, intent_json_schema
from app.ai.parser import IntentParseError, parse_intent
from app.ai.prompts import INTENT_SYSTEM_PROMPT, build_user_message
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.permissions.engine import ResourceAccess
from app.queries import planner
from app.queries.executor import run_read
from app.queries.schemas import (
    AggregateBucket,
    AggregateResult,
    QueryFilter,
    QuerySort,
    RecordOut,
    RecordPage,
)
from app.queries.types import TypeCategory, to_json_value
from app.queries.validator import validate_statement
from app.records.router import serialize
from app.resources.models import Operation

_CATEGORICAL = re.compile(
    r"^(status|state|plan|tier|country|city|region|category|type|kind|level|role|currency"
    r"|method|segment|channel|source|priority|gender|language|\w+_status|\w+_type)$",
    re.I,
)
MAX_EXAMPLE_FIELDS = 6
MAX_EXAMPLES = 8
MAX_PROPOSAL_MATCHES = 20


class AIInvalidOutputError(AppError):
    status_code = 422
    code = "AI_INVALID_OUTPUT"
    message = "The assistant could not turn this into a request. Try rephrasing it."

    def __init__(self, problem: str = "", input_tokens: int = 0, output_tokens: int = 0) -> None:
        super().__init__()
        # Spent anyway: counted towards the usage limits.
        self.input_tokens, self.output_tokens = input_tokens, output_tokens
        # Which part of the model's answer failed validation (field paths only, never
        # the raw output, which may echo customer values).
        self.problem = problem[:200]


class AIProposal(BaseModel):
    operation: Operation
    values: dict[str, Any]
    matches: list[RecordOut]
    total_matches: int


class AIAnswer(BaseModel):
    kind: Literal["records", "aggregate", "proposal", "unsupported", "refused", "care"]
    message: str | None = None
    intent: dict[str, Any] | None = None
    records: RecordPage | None = None
    fields: list[str] = []
    aggregate: AggregateResult | None = None
    proposal: AIProposal | None = None
    model: str | None = None
    interaction_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    # Answered from a saved answer to the same question (no model call, no cost).
    from_cache: bool = False


@dataclass(frozen=True)
class Interpretation:
    intent: StructuredIntent
    latency_ms: float
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class AskOutcome:
    answer: AIAnswer
    intent: StructuredIntent | None
    latency_ms: float


async def field_examples(access: ResourceAccess, engine: AsyncEngine) -> dict[str, tuple[str, ...]]:
    """Existing values of a few categorical columns, read through the permission engine."""
    result: dict[str, tuple[str, ...]] = {}
    candidates = [
        f
        for f in access.fields.values()
        if f.filterable and f.category is TypeCategory.TEXT and _CATEGORICAL.match(f.name)
    ][:MAX_EXAMPLE_FIELDS]
    for info in candidates:
        _, stmt, _ = planner.build_aggregate(
            access, field=info.name, bucket="day", filters=[], search=None
        )
        validate_statement(stmt, access, Operation.GET, max_rows=planner.MAX_TIME_BUCKETS)
        _, rows = await run_read(engine, None, stmt)
        values = [str(r._mapping["key"]) for r in rows if r._mapping["key"] is not None]
        if values:
            result[info.name] = tuple(values[:MAX_EXAMPLES])
    return result


def build_context(
    access: ResourceAccess, project_name: str, examples: dict[str, tuple[str, ...]]
) -> AIContext:
    """Only what this user may use: masked and hidden columns are left out entirely."""
    fields = tuple(
        FieldContext(
            name=info.name,
            data_type=info.category.value,
            filterable=info.filterable,
            editable=info.editable,
            operators=tuple(sorted(op.value for op in info.operators)),
            examples=examples.get(info.name, ()),
        )
        for info in access.fields.values()
        if not info.masked
    )
    resource = access.resource
    return AIContext(
        project_name=project_name,
        today=utcnow().date().isoformat(),
        resources=(
            ResourceContext(
                name=resource.slug,
                label=resource.label,
                operations=access.operations,
                fields=fields,
            ),
        ),
    )


async def interpret(provider: LLMProvider, context: AIContext, question: str) -> Interpretation:
    """Ask the model; one retry with the validation problem if the output is unusable."""
    user = build_user_message(context.render(), question)
    latency, tokens_in, tokens_out = 0.0, 0, 0
    try:
        response = await provider.generate_json(
            system=INTENT_SYSTEM_PROMPT, user=user, json_schema=intent_json_schema()
        )
        latency = response.latency_ms
        tokens_in, tokens_out = response.input_tokens, response.output_tokens
        return Interpretation(
            parse_intent(response.content), latency, response.model, tokens_in, tokens_out
        )
    except LLMError as exc:
        if exc.cause != "invalid_output":
            raise
        first: Exception = IntentParseError("the answer was not valid JSON")
    except IntentParseError as exc:
        first = exc
    retry = (
        f"{user}\n\nYour previous answer was rejected ({first}). "
        "Answer again with one JSON object that matches the schema."
    )
    try:
        response = await provider.generate_json(
            system=INTENT_SYSTEM_PROMPT, user=retry, json_schema=intent_json_schema()
        )
    except LLMError as exc:
        if exc.cause != "invalid_output":
            raise
        raise AIInvalidOutputError(str(exc), tokens_in, tokens_out) from exc
    latency += response.latency_ms
    tokens_in += response.input_tokens
    tokens_out += response.output_tokens
    try:
        return Interpretation(
            parse_intent(response.content), latency, response.model, tokens_in, tokens_out
        )
    except IntentParseError as exc:
        raise AIInvalidOutputError(str(exc), tokens_in, tokens_out) from exc


def _matches_resource(intent: StructuredIntent, access: ResourceAccess) -> bool:
    if intent.resource is None:
        return False
    names = {access.resource.slug.lower(), access.resource.table_name.lower()}
    return intent.resource.lower() in names


def _filters(intent: StructuredIntent) -> list[QueryFilter]:
    return [QueryFilter(field=f.field, operator=f.operator, value=f.value) for f in intent.filters]


async def execute(
    intent: StructuredIntent, access: ResourceAccess, engine: AsyncEngine, model: str
) -> AIAnswer:
    """Run a validated intent. Raises AppError subclasses for anything not permitted."""
    base = {"intent": intent.model_dump(mode="json"), "model": model}
    if intent.intent is IntentType.UNSUPPORTED:
        return AIAnswer(kind="unsupported", message=intent.reason, **base)
    if not _matches_resource(intent, access):
        return AIAnswer(
            kind="unsupported",
            message=f"I can only answer questions about {access.resource.label}.",
            **base,
        )
    assert intent.operation is not None  # noqa: S101 - guaranteed by the intent validator
    settings = get_settings()
    filters = _filters(intent)

    if intent.intent is IntentType.QUERY:
        access.require(Operation.GET)
        if intent.group_by:
            count_stmt, stmt, kind = planner.build_aggregate(
                access,
                field=intent.group_by,
                bucket=intent.bucket or "month",
                filters=filters,
                search=None,
                metric=intent.metric,
                value_field=intent.value_field,
            )
            validate_statement(count_stmt, access, Operation.GET, max_rows=planner.MAX_TIME_BUCKETS)
            validate_statement(stmt, access, Operation.GET, max_rows=planner.MAX_TIME_BUCKETS)
            total, rows = await run_read(engine, count_stmt, stmt)
            aggregate = AggregateResult(
                field=intent.group_by,
                kind=kind,
                bucket=(intent.bucket or "month") if kind == "time" else None,
                metric=intent.metric,
                value_field=intent.value_field if intent.metric != "count" else None,
                buckets=[
                    AggregateBucket(
                        key=to_json_value(r._mapping["key"]),
                        count=int(r._mapping["count"]),
                        value=(
                            None
                            if r._mapping.get("value") is None
                            else round(float(r._mapping["value"]), 4)
                        ),
                    )
                    for r in rows
                ],
                total=total or 0,
            )
            return AIAnswer(kind="aggregate", aggregate=aggregate, **base)

        shown = [access.readable(name).name for name in intent.fields] or list(access.fields)
        size = min(intent.limit, settings.max_page_size)
        sort = [QuerySort(field=s.field, direction=s.direction) for s in intent.sort]
        count_stmt, rows_stmt = planner.build_select(
            access, filters=filters, search=None, sort=sort, page=1, page_size=size
        )
        validate_statement(count_stmt, access, Operation.GET, max_rows=settings.max_page_size)
        validate_statement(rows_stmt, access, Operation.GET, max_rows=settings.max_page_size)
        total, rows = await run_read(engine, count_stmt, rows_stmt)
        page = RecordPage(
            items=[serialize(access, r) for r in rows], total=total or 0, page=1, page_size=size
        )
        return AIAnswer(kind="records", records=page, fields=shown, **base)

    # Mutations: check permission and validate values, but never execute.
    access.require(intent.operation)
    matches: list[RecordOut] = []
    total_matches = 0
    if intent.values:
        planner.check_values(access, intent.values)  # writable fields, valid types
    if intent.operation is not Operation.POST:
        count_stmt, rows_stmt = planner.build_select(
            access, filters=filters, search=None, sort=[], page=1, page_size=MAX_PROPOSAL_MATCHES
        )
        validate_statement(count_stmt, access, Operation.GET, max_rows=MAX_PROPOSAL_MATCHES)
        validate_statement(rows_stmt, access, Operation.GET, max_rows=MAX_PROPOSAL_MATCHES)
        total, rows = await run_read(engine, count_stmt, rows_stmt)
        matches = [serialize(access, r) for r in rows]
        total_matches = total or 0
    return AIAnswer(
        kind="proposal",
        proposal=AIProposal(
            operation=intent.operation,
            values=dict(intent.values),
            matches=matches,
            total_matches=total_matches,
        ),
        **base,
    )
