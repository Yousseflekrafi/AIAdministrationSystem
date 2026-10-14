import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.database_connections.models import ConnectionStatus, DatabaseEngine

SslMode = Literal["disable", "prefer", "require", "verify-ca", "verify-full"]
Host = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=255, pattern=r"^[A-Za-z0-9.\-:_\[\]]+$"
    ),
]
Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Secret = Annotated[str, Field(min_length=1, max_length=512)]


class ConnectionCreate(BaseModel):
    name: Name
    engine: DatabaseEngine = DatabaseEngine.POSTGRESQL
    host: Host
    port: int = Field(default=5432, ge=1, le=65535)
    database: Identifier
    username: Identifier
    password: Secret
    ssl_mode: SslMode = "prefer"


class ConnectionUpdate(BaseModel):
    name: Name | None = None
    host: Host | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    database: Identifier | None = None
    username: Identifier | None = None
    # Omit to keep the stored password.
    password: Secret | None = None
    ssl_mode: SslMode | None = None


class ConnectionOut(BaseModel):
    """Never contains the password, encrypted or not."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    engine: DatabaseEngine
    host: str
    port: int
    database: str
    username: str
    ssl_mode: str
    status: ConnectionStatus
    last_checked_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class ConnectionTestResult(BaseModel):
    status: ConnectionStatus
    message: str
    latency_ms: float | None = None
    server_version: str | None = None
    warnings: list[str] = Field(default_factory=list)
