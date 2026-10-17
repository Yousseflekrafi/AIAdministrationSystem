import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.permissions.roles import OrgRole
from app.resources.schemas import ResourceView

NoControl = r"^[^\x00-\x1f\x7f]*$"
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=NoControl)
]
EmbedRole = Literal["admin", "developer", "analyst", "viewer"]


class EmbedKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    role: EmbedRole = "viewer"
    resource_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    allowed_origins: list[Annotated[str, StringConstraints(max_length=255)]] = Field(
        min_length=1, max_length=20
    )


class EmbedKeyOut(BaseModel):
    id: uuid.UUID
    name: str
    key_prefix: str
    role: OrgRole
    resource_ids: list[uuid.UUID]
    allowed_origins: list[str]
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class EmbedKeyCreated(EmbedKeyOut):
    # Shown exactly once. Only its SHA-256 is stored.
    secret: str


class ExternalUser(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[\w.@:+-]+$")]
    name: Name


class EmbedTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_user: ExternalUser
    # Optional subset of the key's resources for this visitor.
    resource_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    ttl_seconds: int = Field(default=300, ge=30, le=3600)


class EmbedTokenOut(BaseModel):
    token: str
    expires_at: datetime


class EmbedSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: Annotated[str, StringConstraints(max_length=4096)]
    # The parent page origin, as reported to the iframe by the browser (postMessage).
    parent_origin: Annotated[str, StringConstraints(max_length=255)]


class EmbedSessionOut(BaseModel):
    access_token: str
    expires_at: datetime
    role: OrgRole
    external_user_name: str
    organization_name: str
    resources: list[ResourceView]
