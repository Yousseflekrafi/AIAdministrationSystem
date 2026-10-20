"""Embedding AAP resources in a company's own application.

Flow (see docs/EMBEDDING.md):
1. An owner/admin creates an embed key: max role, resources, allowed parent origins.
2. The company's *server* calls ``POST /embed/tokens`` with the key secret to mint a
   one-time init token (short-lived) for one of its signed-in users.
3. Its page loads AAP's ``/embed`` page in an iframe and hands the token over with
   ``postMessage``. The iframe sends it with the parent origin the browser reported to
   ``POST /embed/session``; the origin must be allowed by the key and the token is
   usable once. The answer is a short embed session token kept in iframe memory.
4. The embedded panel calls ``/embed/resources/...`` - the same records and AI
   endpoints as members, through the same permission engine, capped at the key's role.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, status
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.router import build_ai_router
from app.audit.models import ActorType, AuditStatus
from app.audit.service import record_audit, record_audit_now
from app.core.client_info import get_client_info
from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.email import send_email
from app.core.exceptions import (
    AppError,
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
)
from app.core.rate_limit import enforce_rate_limit
from app.core.redis import get_redis
from app.core.security import hash_token, tokens_equal
from app.embed import tokens
from app.embed.dependencies import (
    EmbedSession,
    allowed_resource_ids,
    get_embed_data_context,
    get_embed_session,
)
from app.embed.models import EmbedKey
from app.embed.schemas import (
    EmbedKeyCreate,
    EmbedKeyCreated,
    EmbedKeyOut,
    EmbedSessionOut,
    EmbedSessionRequest,
    EmbedTokenOut,
    EmbedTokenRequest,
)
from app.organizations.dependencies import OrgContext, get_org_context
from app.organizations.models import Organization, OrganizationStatus
from app.permissions.engine import resolve_access
from app.permissions.roles import ROLE_RANK, OrgRole, Permission
from app.plans import service as plans
from app.projects.models import Project
from app.records.router import build_records_router
from app.resources.models import Operation, Resource
from app.resources.router import view
from app.resources.schemas import ResourceView
from app.resources.service import get_resource


class InvalidEmbedConfigError(AppError):
    status_code = 422
    code = "INVALID_EMBED_CONFIG"


def _out(key: EmbedKey) -> EmbedKeyOut:
    return EmbedKeyOut(
        id=key.id,
        name=key.name,
        key_prefix=key.key_prefix,
        role=key.role,
        resource_ids=list(key.resource_ids),
        allowed_origins=list(key.allowed_origins),
        created_at=key.created_at,
        last_used_at=key.last_used_at,
        revoked_at=key.revoked_at,
    )


# ---- Management (owner / admin) -------------------------------------------------

manage_router = APIRouter(prefix="/organizations/{organization_id}/embed-keys", tags=["embed"])


@manage_router.get("", response_model=list[EmbedKeyOut])
async def list_keys(
    ctx: OrgContext = Depends(get_org_context), db: AsyncSession = Depends(get_db)
) -> list[EmbedKeyOut]:
    ctx.require(Permission.EMBED_MANAGE)
    keys = await db.scalars(
        select(EmbedKey)
        .where(EmbedKey.organization_id == ctx.organization.id)
        .order_by(EmbedKey.created_at.desc())
    )
    return [_out(k) for k in keys]


@manage_router.post("", response_model=EmbedKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_key(
    body: EmbedKeyCreate,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> EmbedKeyCreated:
    ctx.require(Permission.EMBED_MANAGE)
    await plans.enforce(db, ctx.organization, "embed_keys")
    role = OrgRole(body.role)
    if ROLE_RANK[role] > ROLE_RANK[ctx.role]:
        raise PermissionDeniedError("You cannot create a key with a higher role than yours.")
    resource_ids = list(dict.fromkeys(body.resource_ids))
    found = set(
        (
            await db.scalars(
                select(Resource.id)
                .join(Project, Project.id == Resource.project_id)
                .where(
                    Resource.id.in_(resource_ids),
                    Project.organization_id == ctx.organization.id,
                )
            )
        ).all()
    )
    if found != set(resource_ids):
        raise InvalidEmbedConfigError("Some resources do not exist in this organization.")
    origins: list[str] = []
    production = get_settings().is_production
    for raw in body.allowed_origins:
        origin = tokens.normalize_origin(raw)
        if origin is None:
            raise InvalidEmbedConfigError(
                f"'{raw}' is not an origin. Use scheme and host only, e.g. https://app.example.com."
            )
        local = origin.split("://", 1)[1].split(":")[0] in ("localhost", "127.0.0.1")
        if production and origin.startswith("http://") and not local:
            raise InvalidEmbedConfigError(f"'{origin}' must use https.")
        if origin not in origins:
            origins.append(origin)
    secret, prefix, digest = tokens.new_key_secret()
    key = EmbedKey(
        id=uuid.uuid4(),
        organization_id=ctx.organization.id,
        name=body.name,
        key_prefix=prefix,
        key_hash=digest,
        role=role,
        resource_ids=resource_ids,
        allowed_origins=origins,
        created_by=ctx.current.user.id,
    )
    db.add(key)
    record_audit(
        db,
        action="embed_key.create",
        status=AuditStatus.SUCCESS,
        actor_user_id=ctx.current.user.id,
        organization_id=ctx.organization.id,
        resource_type="embed_key",
        resource_id=key.id,
        client=get_client_info(request),
        details={"name": body.name, "role": role.value, "resources": len(resource_ids)},
    )
    await db.commit()
    await db.refresh(key)
    # Embedding is billable: tell the AAP team (no secret, only who and what).
    settings = get_settings()
    await send_email(
        settings.billing_email or settings.contact_email,
        f"[AAP billing] {ctx.organization.name} created an embed key",
        "\n".join(
            [
                f"Organization: {ctx.organization.name}",
                f"Key: {key.name} ({tokens.KEY_PREFIX}_{key.key_prefix}_…)",
                f"Role: {role.value} · tables: {len(resource_ids)} · sites: {', '.join(origins)}",
                f"Created by: {ctx.current.user.full_name} <{ctx.current.user.email}>",
                "",
                f"Usage and invoicing: {settings.frontend_url.rstrip('/')}/admin/embeds",
            ]
        ),
    )
    return EmbedKeyCreated(**_out(key).model_dump(), secret=secret)


@manage_router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(
    key_id: uuid.UUID,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    ctx.require(Permission.EMBED_MANAGE)
    key = await db.get(EmbedKey, key_id)
    if key is None or key.organization_id != ctx.organization.id:
        raise NotFoundError("Embed key not found.")
    if key.revoked_at is None:
        key.revoked_at = utcnow()
        record_audit(
            db,
            action="embed_key.revoke",
            status=AuditStatus.SUCCESS,
            actor_user_id=ctx.current.user.id,
            organization_id=ctx.organization.id,
            resource_type="embed_key",
            resource_id=key.id,
            client=get_client_info(request),
        )
        await db.commit()


@manage_router.post(
    "/{key_id}/preview", response_model=EmbedTokenOut, status_code=status.HTTP_201_CREATED
)
async def preview_token(
    key_id: uuid.UUID,
    ctx: OrgContext = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
) -> EmbedTokenOut:
    """A short one-time token to preview the embedded panel inside AAP itself.

    Same key, role and resources as a real embed; the only difference is that AAP's
    own origin is accepted as the parent page for this token.
    """
    ctx.require(Permission.EMBED_MANAGE)
    key = await db.get(EmbedKey, key_id)
    if key is None or key.organization_id != ctx.organization.id or key.revoked_at is not None:
        raise NotFoundError("Embed key not found.")
    token, expires = tokens.encode(
        tokens.INIT,
        key_id=key.id,
        organization_id=key.organization_id,
        external_user_id=f"aap-user:{ctx.current.user.id}",
        external_user_name=f"{ctx.current.user.full_name} (preview)",
        resource_ids=list(key.resource_ids),
        ttl_seconds=120,
        preview=True,
    )
    return EmbedTokenOut(token=token, expires_at=expires)


# ---- Token minting (customer server) and session exchange (iframe) ---------------

public_router = APIRouter(prefix="/embed", tags=["embed"])


async def _key_from_secret(db: AsyncSession, authorization: str | None) -> EmbedKey:
    scheme, _, secret = (authorization or "").partition(" ")
    prefix = tokens.split_key_secret(secret.strip()) if scheme.lower() == "bearer" else None
    key = await db.scalar(select(EmbedKey).where(EmbedKey.key_prefix == prefix)) if prefix else None
    if key is None or not tokens_equal(key.key_hash, hash_token(secret.strip())):
        raise AuthenticationError("Invalid embed key.", code="INVALID_EMBED_KEY")
    if key.revoked_at is not None:
        raise AuthenticationError("This embed key was revoked.", code="EMBED_KEY_REVOKED")
    return key


async def _active_org(db: AsyncSession, key: EmbedKey) -> Organization:
    organization = await db.get(Organization, key.organization_id)
    if organization is None or organization.status is OrganizationStatus.SUSPENDED:
        raise PermissionDeniedError(
            "This organization is suspended.", code="ORGANIZATION_SUSPENDED"
        )
    return organization


@public_router.post("/tokens", response_model=EmbedTokenOut, status_code=status.HTTP_201_CREATED)
async def mint_token(
    body: EmbedTokenRequest,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> EmbedTokenOut:
    """Server-to-server only: never call this from a browser (the key is a secret)."""
    key = await _key_from_secret(db, authorization)
    await enforce_rate_limit("embed_tokens", key.key_prefix, 300, 60)
    await _active_org(db, key)
    resources = list(key.resource_ids)
    if body.resource_ids is not None:
        if not set(body.resource_ids) <= set(resources):
            raise PermissionDeniedError("These resources are not allowed for this key.")
        resources = list(dict.fromkeys(body.resource_ids))
    ttl = min(body.ttl_seconds, get_settings().embed_init_token_max_seconds)
    token, expires = tokens.encode(
        tokens.INIT,
        key_id=key.id,
        organization_id=key.organization_id,
        external_user_id=body.external_user.id,
        external_user_name=body.external_user.name,
        resource_ids=resources,
        ttl_seconds=ttl,
    )
    key.last_used_at = utcnow()
    await db.commit()
    return EmbedTokenOut(token=token, expires_at=expires)


async def _views(
    db: AsyncSession, session_role: OrgRole, ids: set[uuid.UUID], org_id: uuid.UUID
) -> list[ResourceView]:
    result: list[ResourceView] = []
    if not ids:
        return result
    rows = await db.scalars(
        select(Resource.id)
        .join(Project, Project.id == Resource.project_id)
        .where(Resource.id.in_(ids), Project.organization_id == org_id, Resource.enabled.is_(True))
        .order_by(Resource.label)
    )
    for resource_id in rows.all():
        resource = await get_resource(db, resource_id)
        if resource is None:
            continue
        access = resolve_access(session_role, resource)
        if Operation.GET in access.operations:
            result.append(view(resource, access))
    return result


@public_router.post("/session", response_model=EmbedSessionOut)
async def start_session(
    body: EmbedSessionRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> EmbedSessionOut:
    claims = tokens.decode(body.token, tokens.INIT)
    if claims is None:
        raise AuthenticationError("Invalid or expired embed token.", code="INVALID_TOKEN")
    key = await db.get(EmbedKey, claims.key_id)
    if key is None or key.revoked_at is not None or key.organization_id != claims.organization_id:
        raise AuthenticationError("This embed key was revoked.", code="EMBED_KEY_REVOKED")
    organization = await _active_org(db, key)
    origin = tokens.normalize_origin(body.parent_origin)
    audit: dict[str, Any] = {
        "actor_type": ActorType.API_KEY,
        "organization_id": key.organization_id,
        "resource_type": "embed_key",
        "resource_id": key.id,
        "client": get_client_info(request),
    }
    details = {
        "embed_key_id": str(key.id),
        "external_user_id": claims.external_user_id,
        "external_user_name": claims.external_user_name,
        "origin": origin,
        "preview": claims.preview,
    }
    allowed = list(key.allowed_origins)
    if claims.preview:
        allowed.append(tokens.normalize_origin(get_settings().frontend_url) or "")
    if origin is None or origin not in allowed:
        await record_audit_now(
            db,
            action="embed.session",
            status=AuditStatus.DENIED,
            details={**details, "reason": "ORIGIN_NOT_ALLOWED"},
            **audit,
        )
        raise PermissionDeniedError(
            "This page is not allowed to embed AAP.", code="ORIGIN_NOT_ALLOWED"
        )
    # One-time use: the first exchange wins, even if the token leaks afterwards.
    remaining = max(int((claims.expires_at - utcnow()).total_seconds()), 1)
    try:
        first = await get_redis().set(f"embed:init:{claims.jti}", "1", nx=True, ex=remaining)
    except RedisError as exc:
        raise ServiceUnavailableError() from exc  # fail closed
    if not first:
        raise AuthenticationError("This embed token was already used.", code="TOKEN_ALREADY_USED")

    ids = set(claims.resource_ids) & set(key.resource_ids)
    access_token, expires = tokens.encode(
        tokens.SESSION,
        key_id=key.id,
        organization_id=key.organization_id,
        external_user_id=claims.external_user_id,
        external_user_name=claims.external_user_name,
        resource_ids=sorted(ids, key=str),
        ttl_seconds=get_settings().embed_session_minutes * 60,
        origin=origin,
    )
    record_audit(db, action="embed.session", status=AuditStatus.SUCCESS, details=details, **audit)
    await db.commit()
    return EmbedSessionOut(
        access_token=access_token,
        expires_at=expires,
        role=key.role,
        external_user_name=claims.external_user_name,
        organization_name=organization.name,
        resources=await _views(db, key.role, ids, key.organization_id),
    )


# ---- What the embedded panel calls ------------------------------------------------


@public_router.get("/resources", response_model=list[ResourceView])
async def embed_resources(
    session: EmbedSession = Depends(get_embed_session), db: AsyncSession = Depends(get_db)
) -> list[ResourceView]:
    return await _views(
        db, session.key.role, allowed_resource_ids(session), session.organization.id
    )


@public_router.get("/resources/{resource_id}", response_model=ResourceView)
async def embed_resource(
    resource_id: uuid.UUID,
    session: EmbedSession = Depends(get_embed_session),
    db: AsyncSession = Depends(get_db),
) -> ResourceView:
    ctx = await get_embed_data_context(resource_id, session, db)
    return view(ctx.resource, ctx.access)


records_router = build_records_router(
    "/embed/resources/{resource_id}/records", get_embed_data_context
)
ai_router = build_ai_router("/embed/resources/{resource_id}/ai", get_embed_data_context)
