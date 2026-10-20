"""Test infrastructure.

Tests run against a real PostgreSQL database (TEST_DATABASE_URL), migrated with
Alembic at session start, so the schema under test is exactly the migrated one.
Redis is replaced by fakeredis; outbound email is captured in memory.
"""

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import pytest

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://aap:aap@localhost:5432/aap_test"
)
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": TEST_DATABASE_URL,
        "EMAIL_BACKEND": "disabled",
        "LOG_LEVEL": "WARNING",
        "OLLAMA_BASE_URL": "http://127.0.0.1:9",  # nothing listens here
        # Tenant factories register several users from one test client IP.
        "RATE_LIMIT_LOGIN_PER_MINUTE": "30",
        # Most tests build companies bigger than the Starter plan; plan tests set it.
        "DEFAULT_PLAN": "enterprise",
    }
)

import fakeredis  # noqa: E402
import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.core import redis as redis_module  # noqa: E402
from app.core.database import Base, dispose_engine, get_engine  # noqa: E402
from app.database_connections.engines import dispose_all_customer_engines  # noqa: E402
from app.main import create_app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
_TEST_URL = make_url(TEST_DATABASE_URL)
CUSTOMER_DB = "aap_customer_test"
# Connection details for the "customer" database used by Phase 2/3 tests. It lives on
# the same server as the test database but is a separate database, like a customer's.
CUSTOMER_CONN = {
    "host": _TEST_URL.host or "localhost",
    "port": _TEST_URL.port or 5432,
    "database": CUSTOMER_DB,
    "username": _TEST_URL.username or "aap",
    "password": _TEST_URL.password or "aap",
    "ssl_mode": "disable",
}


async def _create_customer_database() -> None:
    import asyncpg

    admin_dsn = TEST_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(admin_dsn)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{CUSTOMER_DB}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{CUSTOMER_DB}"')
    finally:
        await conn.close()
    customer_dsn = admin_dsn.rsplit("/", 1)[0] + f"/{CUSTOMER_DB}"
    conn = await asyncpg.connect(customer_dsn)
    try:
        await conn.execute((REPO_DIR / "infra/demo-db/01-schema.sql").read_text())
        await conn.execute((BACKEND_DIR / "tests/fixtures/customer_seed.sql").read_text())
    finally:
        await conn.close()


async def customer_fetchval(sql: str) -> object:
    import asyncpg

    dsn = (
        TEST_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://").rsplit("/", 1)[0]
        + f"/{CUSTOMER_DB}"
    )
    conn = await asyncpg.connect(dsn)
    try:
        return await conn.fetchval(sql)
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Reset the test database and apply all migrations."""
    import asyncio

    import asyncpg

    async def reset() -> None:
        dsn = TEST_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(dsn)
        try:
            await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        finally:
            await conn.close()

    asyncio.run(reset())
    asyncio.run(_create_customer_database())
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.exit(f"Alembic migration failed:\n{result.stderr}", returncode=1)


@pytest.fixture(autouse=True)
async def clean_state() -> AsyncIterator[None]:
    fake = fakeredis.FakeAsyncRedis(decode_responses=True)
    redis_module.set_redis(fake)
    yield
    tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    async with get_engine().begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    await fake.flushall()
    await dispose_all_customer_engines()
    await dispose_engine()
    redis_module.set_redis(None)


@dataclass
class SentEmail:
    to: str
    subject: str
    body: str

    def token(self) -> str:
        return self.body.split("token=", 1)[1].split()[0]


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[SentEmail]:
    sent: list[SentEmail] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append(SentEmail(to, subject, body))
        return True

    monkeypatch.setattr("app.auth.service.send_email", fake_send)
    return sent


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


DEFAULT_PASSWORD = "correct-horse-battery"


async def register(
    client: httpx.AsyncClient, email: str, password: str = DEFAULT_PASSWORD
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": email.split("@")[0], "password": password},
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def login(
    client: httpx.AsyncClient, email: str, password: str = DEFAULT_PASSWORD
) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def signup(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    await register(client, email)
    return await login(client, email)


async def create_org(
    client: httpx.AsyncClient, headers: dict[str, str], name: str = "Acme"
) -> dict[str, object]:
    response = await client.post("/api/v1/organizations", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]
