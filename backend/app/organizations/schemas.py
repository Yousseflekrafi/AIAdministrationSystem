import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.core.text import SLUG_PATTERN
from app.organizations.models import OrganizationStatus
from app.permissions.roles import OrgRole

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Slug = Annotated[str, Field(pattern=SLUG_PATTERN, max_length=64)]


class OrganizationCreate(BaseModel):
    name: Name
    slug: Slug | None = None


class OrganizationUpdate(BaseModel):
    name: Name


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    status: OrganizationStatus
    role: OrgRole
    permissions: list[str]
    created_at: datetime
    require_two_factor: bool = False
    plan: str = "starter"


class OrganizationSecurityUpdate(BaseModel):
    require_two_factor: bool


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: OrgRole
    created_at: datetime


class MemberAdd(BaseModel):
    email: EmailStr
    role: OrgRole


class MemberUpdate(BaseModel):
    role: OrgRole
