import httpx
import pytest
from sqlalchemy import func, select

from app.core.database import get_sessionmaker
from app.resources.models import Resource
from app.seed import DEFAULT_SEED_PASSWORD, seed
from app.users.models import User
from tests.conftest import CUSTOMER_CONN, login


@pytest.fixture
def demo_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_DB_HOST", str(CUSTOMER_CONN["host"]))
    monkeypatch.setenv("DEMO_DB_PORT", str(CUSTOMER_CONN["port"]))
    monkeypatch.setenv("DEMO_DB_NAME", str(CUSTOMER_CONN["database"]))
    monkeypatch.setenv("DEMO_DB_USER", str(CUSTOMER_CONN["username"]))
    monkeypatch.setenv("DEMO_APP_PASSWORD", str(CUSTOMER_CONN["password"]))


async def test_seed_creates_every_role_and_is_idempotent(
    client: httpx.AsyncClient, demo_env: None
) -> None:
    assert await seed() == 0
    assert await seed() == 0  # second run changes nothing
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 8
        tables = set(await db.scalars(select(Resource.table_name)))
    assert tables == {"users", "orders", "products"}

    superadmin = await login(client, "superadmin@aap.example.com", DEFAULT_SEED_PASSWORD)
    assert (await client.get("/api/v1/admin/overview", headers=superadmin)).status_code == 200
    analyst = await login(client, "analyst@acme.example.com", DEFAULT_SEED_PASSWORD)
    orgs = (await client.get("/api/v1/organizations", headers=analyst)).json()
    assert orgs[0]["name"] == "Acme" and orgs[0]["role"] == "analyst"
    projects = (await client.get("/api/v1/projects", headers=analyst)).json()
    resources = (
        await client.get(f"/api/v1/projects/{projects[0]['id']}/resources", headers=analyst)
    ).json()
    users_res = next(r for r in resources if r["slug"] == "users")
    page = (
        await client.get(f"/api/v1/resources/{users_res['id']}/records", headers=analyst)
    ).json()
    assert page["total"] == 7 and "***@" in page["items"][0]["values"]["email"]
    globex = await login(client, "owner@globex.example.com", DEFAULT_SEED_PASSWORD)
    r = await client.get(f"/api/v1/resources/{users_res['id']}/records", headers=globex)
    assert r.status_code == 404


async def test_seed_refuses_production(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "environment", "production")
    assert await seed() == 1
