"""Development seed: platform staff, every customer role, and a configured demo tenant.

    python -m app.seed

Idempotent (safe to run on every start) and refuses to run in production. All
accounts share SEED_PASSWORD (development only, documented in docs/ROLES.md).
The Acme project connects to the demo customer database and exposes exactly the
spec's example: users (GET, PUT), orders (GET), products (GET, POST, PUT, DELETE);
payments and internal_logs stay forbidden because they are never configured.
"""

import asyncio
import os
import sys
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models  # noqa: F401
from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.database import dispose_engine, get_sessionmaker, utcnow
from app.core.security import hash_password
from app.database_connections.engines import dispose_all_customer_engines
from app.database_connections.models import ConnectionStatus, DatabaseConnection, DatabaseEngine
from app.database_connections.service import run_health_check
from app.organizations.models import Organization, OrganizationMember
from app.permissions.platform import PlatformRole
from app.permissions.roles import OrgRole
from app.projects.models import Project
from app.resources.models import Operation, Resource
from app.resources.schemas import FieldConfig, ResourceCreate, ResourceSettings, SortSetting
from app.resources.service import create_resource_for_project
from app.users.models import User

DEFAULT_SEED_PASSWORD = "Demo-Password-2026!"  # noqa: S105 - development seed only


@dataclass(frozen=True)
class SeedUser:
    email: str
    name: str
    platform_role: PlatformRole | None = None


PLATFORM_STAFF = [
    SeedUser("superadmin@aap.example.com", "Super Admin", PlatformRole.SUPER_ADMIN),
    SeedUser("platform-dev@aap.example.com", "Platform Developer", PlatformRole.PLATFORM_DEVELOPER),
]
ACME = [
    (SeedUser(f"{role.value}@acme.example.com", f"Acme {role.value.capitalize()}"), role)
    for role in OrgRole
]
GLOBEX = [(SeedUser("owner@globex.example.com", "Globex Owner"), OrgRole.OWNER)]


def _f(name: str, **kwargs: object) -> FieldConfig:
    return FieldConfig.model_validate({"column_name": name, **kwargs})


RESOURCES = [
    (
        "users",
        "Users",
        ["GET", "PUT"],
        [
            _f("id", filterable=True, sortable=True),
            _f("name", access="editable", filterable=True, sortable=True, searchable=True),
            _f("email", sensitive=True, filterable=True, sortable=True, searchable=True),
            _f("country", filterable=True, sortable=True),
            _f("plan", access="editable", filterable=True, sortable=True),
            _f("status", access="editable", filterable=True, sortable=True),
            _f("created_at", label="Created", filterable=True, sortable=True),
        ],
        SortSetting(field="created_at", direction="desc"),
    ),
    (
        "orders",
        "Orders",
        ["GET"],
        [
            _f("id", filterable=True, sortable=True),
            _f("user_id", label="User ID", filterable=True),
            _f("product_id", label="Product ID", filterable=True),
            _f("quantity", filterable=True, sortable=True),
            _f("total_amount", label="Total", filterable=True, sortable=True),
            _f("status", filterable=True, sortable=True),
            _f("country", filterable=True, sortable=True),
            _f("created_at", label="Created", filterable=True, sortable=True),
        ],
        SortSetting(field="created_at", direction="desc"),
    ),
    (
        "products",
        "Products",
        ["GET", "POST", "PUT", "DELETE"],
        [
            _f("id", filterable=True, sortable=True),
            _f("name", access="editable", filterable=True, sortable=True, searchable=True),
            _f("sku", label="SKU", access="editable", filterable=True, searchable=True),
            _f("category", access="editable", filterable=True, sortable=True),
            _f("price", access="editable", filterable=True, sortable=True),
            _f("stock", access="editable", filterable=True, sortable=True),
            _f("active", access="editable", filterable=True),
            _f("created_at", label="Created", visibility="hidden"),
        ],
        SortSetting(field="id", direction="asc"),
    ),
]


async def _user(db: AsyncSession, spec: SeedUser, password_hash: str) -> User:
    user = await db.scalar(select(User).where(User.email == spec.email))
    if user is None:
        user = User(
            email=spec.email,
            full_name=spec.name,
            password_hash=password_hash,
            email_verified_at=utcnow(),
        )
        db.add(user)
    user.platform_role = spec.platform_role
    await db.flush()
    return user


async def _org(
    db: AsyncSession, name: str, slug: str, members: list[tuple[User, OrgRole]]
) -> Organization:
    org = await db.scalar(select(Organization).where(Organization.slug == slug))
    if org is None:
        org = Organization(name=name, slug=slug)
        db.add(org)
        await db.flush()
    for user, role in members:
        member = await db.scalar(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org.id, OrganizationMember.user_id == user.id
            )
        )
        if member is None:
            db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=role))
        else:
            member.role = role
    await db.flush()
    return org


async def _project(
    db: AsyncSession, org: Organization, name: str, slug: str, description: str
) -> Project:
    project = await db.scalar(
        select(Project).where(Project.organization_id == org.id, Project.slug == slug)
    )
    if project is None:
        project = Project(organization_id=org.id, name=name, slug=slug, description=description)
        db.add(project)
        await db.flush()
    return project


async def seed() -> int:
    settings = get_settings()
    if settings.is_production:
        print("Refusing to seed: ENVIRONMENT=production.", file=sys.stderr)
        return 1
    password = os.environ.get("SEED_PASSWORD", DEFAULT_SEED_PASSWORD)
    password_hash = hash_password(password)

    async with get_sessionmaker()() as db:
        for spec in PLATFORM_STAFF:
            await _user(db, spec, password_hash)
        acme_members = [(await _user(db, spec, password_hash), role) for spec, role in ACME]
        globex_members = [(await _user(db, spec, password_hash), role) for spec, role in GLOBEX]
        acme = await _org(db, "Acme", "acme", acme_members)
        acme.plan = "enterprise"
        globex = await _org(db, "Globex", "globex", globex_members)
        project = await _project(
            db, acme, "Back office", "back-office", "Acme's back office on the demo database"
        )
        await _project(db, globex, "Main", "main", "Second tenant used to demonstrate isolation")

        connection = await db.scalar(
            select(DatabaseConnection).where(DatabaseConnection.project_id == project.id)
        )
        if connection is None:
            connection = DatabaseConnection(
                id=uuid.uuid4(),
                project_id=project.id,
                name="Demo database",
                engine=DatabaseEngine.POSTGRESQL,
                host=os.environ.get("DEMO_DB_HOST", "demo-db"),
                port=int(os.environ.get("DEMO_DB_PORT", "5432")),
                database=os.environ.get("DEMO_DB_NAME", "demo"),
                username=os.environ.get("DEMO_DB_USER", "aap_app"),
                encrypted_password=encrypt_secret(
                    os.environ.get("DEMO_APP_PASSWORD", "aap_app_dev_password")
                ),
                ssl_mode="disable",
                updated_at=utcnow(),
            )
            db.add(connection)
            await db.flush()
        result = await run_health_check(db, connection)
        await db.commit()

        configured = set(
            await db.scalars(select(Resource.table_name).where(Resource.project_id == project.id))
        )
        owner = acme_members[0][0]
        if result.status is ConnectionStatus.HEALTHY:
            for table, label, ops, fields, sort in RESOURCES:
                if table in configured:
                    continue
                await create_resource_for_project(
                    db,
                    project,
                    owner.id,
                    ResourceCreate(
                        connection_id=connection.id,
                        table_name=table,
                        label=label,
                        allowed_operations=[Operation(op) for op in ops],
                        fields=fields,
                        settings=ResourceSettings(default_sort=sort, page_size=25),
                    ),
                    client=None,
                )
        else:
            print(
                f"Demo database not reachable ({result.message}); resources not configured yet.",
                file=sys.stderr,
            )

    print("\nAAP development accounts (password for all: " + password + ")\n")
    rows = [(s.email, str(s.platform_role), "-") for s in PLATFORM_STAFF]
    rows += [(s.email, r.value, "Acme") for s, r in ACME]
    rows += [(s.email, r.value, "Globex") for s, r in GLOBEX]
    for email, role, org in rows:
        print(f"  {email:<34} {role:<20} {org}")
    print()
    return 0


async def _main() -> int:
    try:
        return await seed()
    finally:
        await dispose_all_customer_engines()
        await dispose_engine()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
