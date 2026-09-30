import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.organizations.schemas import Name, Slug

Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class ProjectCreate(BaseModel):
    organization_id: uuid.UUID
    name: Name
    slug: Slug | None = None
    description: Description | None = None


class ProjectUpdate(BaseModel):
    name: Name | None = None
    description: Description | None = Field(default=None)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    description: str | None
    created_at: datetime
    updated_at: datetime
