import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.permissions.platform import PlatformRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    locale: str
    platform_role: PlatformRole | None = None
    created_at: datetime
    two_factor_enabled: bool = False
