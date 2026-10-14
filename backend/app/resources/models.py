"""Resource configuration: the customer-defined boundary AAP operates within.

A Resource maps an AAP concept ("Users") onto one customer table. Only columns with
a ResourceField row are known to AAP at all; anything not configured is denied by
default. Operations not listed in ``allowed_operations`` are rejected regardless of
role or AI output.
"""

import enum
import uuid
from typing import Any

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Operation(enum.StrEnum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"


class FieldVisibility(enum.StrEnum):
    VISIBLE = "visible"
    HIDDEN = "hidden"


class FieldAccess(enum.StrEnum):
    READ_ONLY = "read_only"
    EDITABLE = "editable"


class Resource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resources"
    __table_args__ = (
        UniqueConstraint("project_id", "slug"),
        UniqueConstraint("connection_id", "schema_name", "table_name"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("database_connections.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(120))
    schema_name: Mapped[str] = mapped_column(String(63))
    table_name: Mapped[str] = mapped_column(String(63))
    primary_key: Mapped[list[str]] = mapped_column(ARRAY(String(63)))
    allowed_operations: Mapped[list[str]] = mapped_column(ARRAY(String(8)), default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Presentation/query settings: default sort, page size, search fields, charts,
    # exports, actions. Validated by Pydantic schemas before being stored.
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")

    fields: Mapped[list["ResourceField"]] = relationship(
        back_populates="resource",
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="ResourceField.position",
    )


class ResourceField(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resource_fields"
    __table_args__ = (UniqueConstraint("resource_id", "column_name"),)

    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )
    column_name: Mapped[str] = mapped_column(String(63))
    label: Mapped[str] = mapped_column(String(120))
    data_type: Mapped[str] = mapped_column(String(64))
    nullable: Mapped[bool] = mapped_column(Boolean, default=True)
    visibility: Mapped[FieldVisibility] = mapped_column(
        Enum(
            FieldVisibility, name="field_visibility", values_callable=lambda e: [m.value for m in e]
        ),
        default=FieldVisibility.VISIBLE,
    )
    access: Mapped[FieldAccess] = mapped_column(
        Enum(FieldAccess, name="field_access", values_callable=lambda e: [m.value for m in e]),
        default=FieldAccess.READ_ONLY,
    )
    filterable: Mapped[bool] = mapped_column(Boolean, default=False)
    sortable: Mapped[bool] = mapped_column(Boolean, default=False)
    searchable: Mapped[bool] = mapped_column(Boolean, default=False)
    # Sensitive values (emails, phone numbers…) are masked for roles that may not
    # see them, and cannot be filtered, sorted or searched by those roles.
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    position: Mapped[int] = mapped_column(Integer, default=0)

    resource: Mapped[Resource] = relationship(back_populates="fields", lazy="raise")
