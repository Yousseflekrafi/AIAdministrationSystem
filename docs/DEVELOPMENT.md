# Development guide

## Prerequisites

- Docker with Compose v2 (everything runs in containers)
- For running tools outside Docker: Python 3.11+ with [uv](https://docs.astral.sh/uv/),
  Node.js 22+, PostgreSQL 16 (for backend tests)

## Start the stack

```bash
cp .env.example .env   # optional: every value has a development default
docker compose up      # or: make up
```

| URL | What |
| --- | --- |
| http://localhost:5173 | AAP web app |
| http://localhost:8000/api/docs | OpenAPI docs (disabled in production) |
| http://localhost:8025 | Mailpit inbox (verification / reset emails) |
| localhost:5433 | Demo customer database (`demo_admin` / see `.env.example`) |

The first start seeds the demo database (≈12k users, ≈96k orders; set `DEMO_USERS` for
more — `DEMO_USERS=100000` gives ≈800k orders).

Ask AI uses a hosted provider by default: set `LLM_PROVIDER=groq` (free tier) or
`anthropic`/`openai` and `LLM_API_KEY` in `.env`. The app works without a key; only
natural-language features need it. For a local model instead, set `LLM_PROVIDER=ollama`
and run `docker compose --profile ollama up`: the `ollama-init` service downloads
`OLLAMA_MODEL` (default `qwen2.5:7b`, Apache-2.0, ~4.7 GB download, ~5–6 GB RAM). Enable
GPU acceleration by uncommenting the `deploy` block of the `ollama` service.

The `worker` service runs scheduled jobs (data alerts) once a minute: `docker compose logs -f worker`.

`docker compose up` also runs the development seed: platform staff, one account per
customer role and a configured demo tenant. Accounts and the shared password are listed
in [`ROLES.md`](ROLES.md#4-development-accounts). Disable with `SEED_DEMO_DATA=false`.

Behind a corporate proxy or mirror, override base images at build time:
`docker compose build --build-arg PYTHON_IMAGE=... --build-arg NODE_IMAGE=... --build-arg POSTGRES_IMAGE=...`.

To connect the demo database yourself (e.g. in a new project), use host `demo-db`,
port `5432`, database `demo`, user `aap_app`, password `aap_app_dev_password` (the
`DEMO_APP_PASSWORD` value). The host is `demo-db`, not `localhost`: the backend
container makes the connection.

### Troubleshooting

- **`Failed to resolve import "<package>"` in the browser after pulling.** The frontend
  keeps `node_modules` in a Docker volume, which survives rebuilds. The container now
  reinstalls automatically when `package-lock.json` changes; if you are on an older
  image, run `docker compose up -d --build --renew-anon-volumes frontend` once.
- **Demo connection shows "Authentication failed" and the Data page is empty.** The demo
  database was first created from init scripts with Windows (CRLF) line endings, which
  aborts Postgres initialisation half-way: tables exist but no data and no `aap_app` role.
  The image now bakes the scripts in with CRLF stripped, but the broken volume must be
  recreated once (only the demo data is lost):
  `docker compose rm -sf demo-db`, `docker volume rm <project>_demo-db-data`
  (see `docker volume ls`), then `docker compose up -d --build`, then
  `docker compose restart backend` so the seed configures the demo resources.

## Backend

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy app
uv run pytest
```

Tests use a real PostgreSQL database (default
`postgresql+asyncpg://aap:aap@localhost:5432/aap_test`, override with
`TEST_DATABASE_URL`). The test session drops and re-creates the schema and applies all
Alembic migrations, so the tested schema is exactly the migrated one. Redis is replaced
by fakeredis and outgoing email is captured in memory.

To run tests against the Compose PostgreSQL:
`docker compose exec postgres createdb -U aap aap_test`, then run pytest from the host.

MySQL / MariaDB tests (`tests/test_mysql.py`) run against `TEST_MYSQL_URL`
(default `mysql://aap:aap@127.0.0.1:3306/mysql`, a user allowed to create databases and
users) and are skipped when no server answers. For example:
`docker run -d -p 3306:3306 -e MARIADB_ROOT_PASSWORD=aap mariadb:11.4` and
`TEST_MYSQL_URL=mysql://root:aap@127.0.0.1:3306/mysql uv run pytest tests/test_mysql.py`.

Migrations:

```bash
make migration m="add something"   # autogenerate inside the backend container
make migrate
```

`tests/test_migrations.py` fails if a model changes without a migration.

## Frontend

```bash
cd frontend
npm install
npm run dev          # proxies /api to http://localhost:8000
npm run lint && npm run format:check && npm run typecheck
npm test
```

UI text lives in `src/i18n/locales/{en,fr,ar}.json`; a test enforces identical keys.
Use logical CSS utilities (`ms-*`, `pe-*`, `start-*`, `text-start`) so layouts mirror
correctly in Arabic.

## End-to-end tests

With the stack running:

```bash
cd e2e
npm install
npx playwright install chromium
npx playwright test
```

## Conventions

- Every new security boundary ships with tests (spec §55.15).
- Errors are raised as `AppError` subclasses; never return ad-hoc error bodies.
- Anything that changes state records an audit entry via `record_audit`.
- Never log or return secrets. The log redactor is a safety net, not a license.
