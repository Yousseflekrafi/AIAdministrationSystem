"""AI model catalog: companies choose their model; platform staff manage the list."""

import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.catalog import (
    cost_per_thousand_questions,
    ensure_catalog,
    model_for_organization,
    provider_for,
)
from app.ai.catalog_models import AIModel
from app.ai.model_admin import ModelTest, run_model_test
from app.audit.models import AuditStatus
from app.audit.service import record_audit
from app.auth.dependencies import CurrentUser
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.rate_limit import enforce_rate_limit
from app.organizations.dependencies import OrgContext, require_org_permission
from app.permissions.platform import PlatformPermission as P
from app.permissions.roles import Permission
from app.platform_admin.dependencies import require_platform

org_router = APIRouter(prefix="/organizations/{organization_id}/ai-model", tags=["ai-models"])
admin_router = APIRouter(prefix="/admin/ai/models", tags=["platform-admin"])
Reader = Annotated[CurrentUser, Depends(require_platform(P.VIEW_SYSTEM))]
Manager = Annotated[CurrentUser, Depends(require_platform(P.MANAGE_SYSTEM))]
Provider = Literal["groq", "anthropic", "openai", "ollama"]
Price = Annotated[Decimal, Field(ge=0, le=1000, max_digits=10, decimal_places=4)]


class InvalidModelError(AppError):
    code = "INVALID_AI_MODEL"


class ModelOut(BaseModel):
    id: uuid.UUID
    label: str
    description: str | None
    provider: str
    hosted: bool
    price_input_per_mtok: Decimal
    price_output_per_mtok: Decimal
    cost_per_1000_questions: Decimal
    is_default: bool


class AdminModelOut(ModelOut):
    model: str
    enabled: bool
    key_configured: bool


class CompanyChoice(BaseModel):
    selected_id: uuid.UUID | None
    effective_id: uuid.UUID | None
    models: list[ModelOut]


class ChoiceIn(BaseModel):
    # None = follow the platform default.
    model_id: uuid.UUID | None


class ModelIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    provider: Provider
    model: str = Field(min_length=1, max_length=200)
    price_input_per_mtok: Price = Decimal(0)
    price_output_per_mtok: Price = Decimal(0)
    enabled: bool = True

    @model_validator(mode="after")
    def _priced(self) -> "ModelIn":
        # Hosted models cost money: without a price the budget would count them as free.
        if self.provider != "ollama" and not (
            self.price_input_per_mtok > 0 and self.price_output_per_mtok > 0
        ):
            raise ValueError("Hosted models need an input and an output price")
        return self


class ModelUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    price_input_per_mtok: Price | None = None
    price_output_per_mtok: Price | None = None
    enabled: bool | None = None
    is_default: Literal[True] | None = None


def _out(m: AIModel) -> ModelOut:
    return ModelOut(
        id=m.id,
        label=m.label,
        description=m.description,
        provider=m.provider,
        hosted=m.hosted,
        price_input_per_mtok=m.price_input_per_mtok,
        price_output_per_mtok=m.price_output_per_mtok,
        cost_per_1000_questions=cost_per_thousand_questions(m),
        is_default=m.is_default,
    )


def _admin_out(m: AIModel) -> AdminModelOut:
    key = m.provider == "ollama" or bool(get_settings().api_key_for(m.provider))
    return AdminModelOut(
        **_out(m).model_dump(), model=m.model, enabled=m.enabled, key_configured=key
    )


# ---------- companies ----------


@org_router.get("", response_model=CompanyChoice)
async def company_models(
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_READ)),
    db: AsyncSession = Depends(get_db),
) -> CompanyChoice:
    """The models this company can choose from, with prices, and the one in use."""
    await ensure_catalog(db)
    models = (
        await db.scalars(select(AIModel).where(AIModel.enabled.is_(True)).order_by(AIModel.label))
    ).all()
    effective = await model_for_organization(db, ctx.organization.id)
    return CompanyChoice(
        selected_id=ctx.organization.ai_model_id,
        effective_id=effective.id if effective else None,
        models=[_out(m) for m in models],
    )


@org_router.put("", response_model=CompanyChoice)
async def choose_model(
    body: ChoiceIn,
    request: Request,
    ctx: OrgContext = Depends(require_org_permission(Permission.ORG_UPDATE)),
    db: AsyncSession = Depends(get_db),
) -> CompanyChoice:
    """Owners and admins pick the model for their company's questions."""
    if body.model_id is not None:
        chosen = await db.get(AIModel, body.model_id)
        if chosen is None or not chosen.enabled:
            raise NotFoundError("This model is not available.")
    previous = ctx.organization.ai_model_id
    ctx.organization.ai_model_id = body.model_id
    record_audit(
        db,
        action="organization.ai_model_change",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        client=get_client_info(request),
        details={
            "from": str(previous) if previous else None,
            "to": str(body.model_id) if body.model_id else None,
        },
    )
    await db.commit()
    return await company_models(ctx, db)


# ---------- platform staff ----------


@admin_router.get("", response_model=list[AdminModelOut])
async def list_models(_: Reader, db: AsyncSession = Depends(get_db)) -> list[AdminModelOut]:
    await ensure_catalog(db)
    models = (await db.scalars(select(AIModel).order_by(AIModel.label))).all()
    return [_admin_out(m) for m in models]


def _audit(db: AsyncSession, current: CurrentUser, action: str, m: AIModel) -> None:
    record_audit(
        db,
        action=action,
        status=AuditStatus.SUCCESS,
        actor_user_id=current.user.id,
        details={
            "model_id": str(m.id),
            "provider": m.provider,
            "model": m.model,
            "price_input_per_mtok": str(m.price_input_per_mtok),
            "price_output_per_mtok": str(m.price_output_per_mtok),
            "enabled": m.enabled,
        },
    )


@admin_router.post("", response_model=AdminModelOut, status_code=status.HTTP_201_CREATED)
async def add_model(
    body: ModelIn, current: Manager, db: AsyncSession = Depends(get_db)
) -> AdminModelOut:
    await ensure_catalog(db)
    model = AIModel(id=uuid.uuid4(), is_default=False, **body.model_dump())
    db.add(model)
    await db.flush()
    _audit(db, current, "platform.ai_model_add", model)
    await db.commit()
    return _admin_out(model)


@admin_router.patch("/{model_id}", response_model=AdminModelOut)
async def update_model(
    model_id: uuid.UUID, body: ModelUpdate, current: Manager, db: AsyncSession = Depends(get_db)
) -> AdminModelOut:
    model = await db.get(AIModel, model_id)
    if model is None:
        raise NotFoundError("Model not found.")
    for name in ("label", "description", "price_input_per_mtok", "price_output_per_mtok"):
        value = getattr(body, name)
        if value is not None:
            setattr(model, name, value)
    if model.hosted and not (model.price_input_per_mtok > 0 and model.price_output_per_mtok > 0):
        raise InvalidModelError("Hosted models need an input and an output price.")
    if body.enabled is not None:
        if not body.enabled and model.is_default:
            raise ConflictError(
                "Choose another default model before disabling this one.",
                code="DEFAULT_MODEL",
            )
        model.enabled = body.enabled
    if body.is_default:
        if not model.enabled:
            raise ConflictError("Enable the model before making it the default.")
        await db.execute(update(AIModel).where(AIModel.id != model.id).values(is_default=False))
        model.is_default = True
    _audit(db, current, "platform.ai_model_update", model)
    await db.commit()
    return _admin_out(model)


@admin_router.post("/{model_id}/test", response_model=ModelTest)
async def test_catalog_model(
    model_id: uuid.UUID, current: Manager, db: AsyncSession = Depends(get_db)
) -> ModelTest:
    """The fixed test question (made-up table, no customer data) against this model."""
    model = await db.get(AIModel, model_id)
    if model is None:
        raise NotFoundError("Model not found.")
    await enforce_rate_limit("ai_model_test", str(current.user.id), 10, 3600, fail_closed=True)
    return await run_model_test(db, current, provider_for(model), f"{model.provider}:{model.model}")
