# Architecture

## Services

| Service | Purpose |
| --- | --- |
| `frontend` | React + Vite. Configuration-driven admin UI. Talks only to the backend, same-origin via `/api`. |
| `backend` | FastAPI. The only component that holds secrets or touches any database. Final security authority. |
| `postgres` | AAP's **metadata** database: users, tenants, projects, connections, resource configuration, audit. |
| `redis` | Rate limiting today; caching and background jobs later. |
| `ollama` | Optional local LLM runtime (`--profile ollama`). The default is a hosted API (Groq, Anthropic, OpenAI-compatible). Either way it is reached only by the backend through the provider abstraction. |
| `demo-db` | A realistic **customer** database used for development and tests. AAP reaches it only through a configured connection, exactly like a real customer database. |
| `mailpit` | Development SMTP inbox for verification and reset emails. |

AAP's metadata database and customer databases are never the same database and never
share an engine or connection pool.

## Request pipeline (target, spec §6/§12)

```
User → LLM (hosted API or Ollama) → Structured intent → Pydantic validation → Permission engine (RBAC+ABAC,
resource/column/operation) → Query planner → SQL validator → Executor → Audit
```

The LLM only ever produces a `StructuredIntent` (see `app/ai/intent.py`). It never sees
credentials, hidden columns, forbidden tables, or other tenants' configuration: the
context builder (`app/ai/context.py`) takes only resources the permission engine has
already filtered for the current user.

Implemented today: provider abstraction, intent contract and parser, context renderer,
prompts. The permission engine, planner, validator and executor arrive in Phases 2–5.

## Backend layout

```
backend/app/
├── main.py                 app factory, middleware, routers
├── core/                   config, database, security (Argon2id/JWT), crypto (Fernet),
│                           logging (redaction), exceptions (error envelope), middleware
│                           (request IDs, security headers), redis, rate_limit, email
├── auth/                   sessions, tokens, auth use cases and routes
├── users/                  user model and schemas
├── organizations/          tenants, membership, tenant-context dependencies
├── projects/               projects and project-context dependencies
├── permissions/            built-in roles and platform permissions
├── database_connections/   customer connection model (encrypted credentials)
├── resources/              resource + field configuration model
├── audit/                  audit model, service, read API
├── ai/                     provider protocol, hosted + Ollama providers, intent, parser, context, prompts
├── health/                 liveness/readiness
└── api/router.py           /api/v1 router
```

Modules are domain-oriented. Routers depend on services; services depend on models and
`core`. Tenant context is resolved by dependencies (`get_org_context`,
`get_project_context`), which every organization/project-scoped route goes through.

## Tenancy model

```
Organization ─┬─ OrganizationMember (user, role)
              └─ Project ─┬─ DatabaseConnection
                          └─ Resource ── ResourceField
```

Every tenant-owned row resolves to exactly one organization. A request for another
organization's object returns `404 NOT_FOUND`, never `403`, so IDs cannot be probed.

## Frontend layout

```
frontend/src/
├── app/            router and providers (query client, theme, session bootstrap)
├── components/ui   shadcn-style primitives on Radix (button, dialog, dropdown, …)
├── components/layout  app shell: sidebar, top bar, command palette, auth layout
├── features/       auth, organizations, projects, dashboard, security, settings
├── i18n/           i18next setup + en/fr/ar (Arabic switches the document to RTL)
├── lib/            API client (error envelope, silent refresh), types, formatting
└── stores/         Zustand: auth (in-memory token), UI preferences (persisted)
```

The access token lives only in memory; the refresh token is an HttpOnly,
SameSite=Strict cookie scoped to `/api/v1/auth`. On load, the app exchanges the cookie
for a new access token. Concurrent 401s share one refresh request because refresh
tokens rotate.

## Key decisions

| Decision | Reason |
| --- | --- |
| Async SQLAlchemy 2 + asyncpg | Async FastAPI end to end; SQLAlchemy Core gives parameterized, composable queries for the planner. |
| Alembic, drift test | `tests/test_migrations.py` fails if models change without a migration. |
| Fernet/MultiFernet for credentials | Authenticated encryption with key rotation; swappable for KMS envelope encryption. |
| Opaque, rotating refresh tokens stored hashed | Revocable sessions and theft detection; access tokens stay short-lived. |
| Built-in role enum + permission map | Meets MVP RBAC; the map is data so custom roles can move to the database later. |
| Background jobs: deferred | Spec asks for one of Celery/ARQ/Dramatiq; ARQ (Redis, asyncio-native) is the intended choice when exports/introspection need it. |
| Mailpit in development | Verification/reset links are delivered to a real inbox, never logged. |
