# AAP — AI Administration Platform: Specification (Source of Truth)

> This is the master specification for AAP. Implementation must stay consistent with
> it. When code and this document disagree, this document wins unless it is amended.

## Golden rule

**The customer defines the boundaries. AI operates inside those boundaries.**

The AI must never expand permissions, invent resources, bypass RBAC or ABAC, execute
arbitrary SQL, or access unauthorized tables, columns or operations. The backend
permission engine is the final authority. The LLM is never the security authority.

## 1. Product definition

AAP turns an existing database into a configurable administration interface. The
customer connects a database, defines exactly what AAP may expose and what users may
do, and AAP generates the administration layer.

```
Traditional:  Database → Developer → Custom frontend → CRUD/API/filter/chart/export → Admin panel
AAP:          Database → Customer configuration → AAP → Generated admin interface
                       → Natural-language interaction → Secure operations
```

## 2. Core product promise

A customer can: connect a database; introspect its schema; select accessible
tables/resources; select exposed columns; mark columns visible / hidden / read-only /
editable; allow operations (GET, POST, PUT, DELETE); configure filters, sorting,
pagination, charts, actions, exports, roles and permissions; generate the admin
interface; interact with data in natural language; and audit all important actions.

Example: with `users`, `orders`, `products` allowed and `payments`, `internal_logs`
forbidden, "Show me payments." is rejected. If `users` allows GET and PUT but not
DELETE, "Delete John." is rejected **even if the LLM generates valid SQL**.

## 3. Non-goals

Not a generic chatbot, text-to-SQL wrapper, AI CRM, workflow automation platform,
autonomous database agent, unrestricted SQL interface, simple admin template, or an AI
that directly controls production databases. AI is an interaction and planning layer.

## 4. Technology stack

- **Frontend:** React, TypeScript, Vite, React Router, TanStack Query, Zustand,
  Tailwind CSS, shadcn/ui, Radix UI, TanStack Table, React Hook Form, Zod,
  Apache ECharts, i18next, react-i18next.
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic, PostgreSQL, Redis.
- **AI:** Ollama with locally hosted models, behind a provider abstraction so the model
  provider can be replaced.
- **Infrastructure:** Docker, Docker Compose (frontend, backend, postgres, redis,
  ollama; optional prometheus, grafana).

## 5. Database support

MVP: PostgreSQL only. The connection layer must allow future adapters (MySQL, MariaDB,
SQL Server, MongoDB).

## 6. High-level architecture

React frontend → FastAPI backend → {Configuration engine, Permission engine,
AI/Ollama → Structured intent} → Query planner → SQL validator → Customer database.

Never `User → Ollama → Production DB`. Always:
`User → Ollama → Structured intent → Permission engine → Query planner → SQL validation → Execution → Audit`.

## 7. Security architecture

Security is first-class; the backend is the final authority. The LLM is never trusted
for authorization, permissions, security decisions, or table/column/operation access.
The LLM suggests an intent; the backend validates: does the resource exist; does the
user have access; is the operation enabled and permitted for the user; are fields and
filters allowed and valid; does ABAC permit it; does it require confirmation. Only
then may execution occur.

## 8. Database credential security

Never expose customer credentials to the frontend, browser, Ollama/LLM prompts, or
logs. Encrypt at rest. Environment secrets in development; production design must
allow a secret manager/KMS. Recommend dedicated least-privilege database users; never
require PostgreSQL superuser credentials.

## 9. SQL security

No unsafe SQL from raw input: SQLAlchemy, parameterized queries, allowlists, validated
identifiers. Validate before execution: allowed tables, columns, operations, joins,
filters, ordering, query limits, tenant boundaries, operation type. Reject unauthorized
SQL even if syntactically valid.

## 10–12. AI architecture, structured output, natural-language flow

`ai/` contains `ollama_client.py`, `prompts.py`, `context.py`, `parser.py`,
`planner.py`. The model receives only the context it needs (allowed resources, their
allowed fields and operations) — never passwords, tokens, API keys, DB credentials,
secrets, or the unrestricted schema. The model must produce structured JSON (intent,
resource, operation, fields, filters, limit), validated with Pydantic and never trusted.

Flow: natural language → Ollama → structured intent → Pydantic validation → resource
validation → permission validation → ABAC validation → query planner → SQLAlchemy
query → SQL validation → execution → result → audit log.

## 13. Prompt-injection defense

All database content is untrusted data and can never redefine system instructions,
permissions, roles, policies, allowed resources or security boundaries. Protect
against prompt injection (direct and indirect), data exfiltration, unauthorized table
access and operations, SQL injection, malicious filters, and huge queries.

## 14. Authentication

Register, login, logout, access tokens, refresh tokens, Argon2id password hashing,
forgot/reset password, email verification, session management. Designed to add Google/
GitHub/Microsoft OAuth, OIDC, SAML, SSO, MFA later (MFA not required for MVP).

## 15–17. Multi-tenancy, RBAC, ABAC

Organization → Members → Projects → Database connections → Resources → Roles → API
keys. Every request has a clear tenant context; never allow cross-organization access.
Initial roles: Owner, Admin, Developer, Analyst, Viewer, with permissions such as
`users.read|create|update|delete`; custom roles later. ABAC (e.g. `country = Morocco`)
supported by the architecture; authorization combines RBAC + ABAC + resource, column
and operation permissions.

## 18–21. Connections, introspection, resources, customer configuration

PostgreSQL connections: create, test, update, delete, reconnect, health; credentials
stored securely and never returned. Introspect schemas, tables, columns, types,
primary/foreign keys, relationships, indexes, constraints. Expose tables through a
**Resource** abstraction holding allowed/visible/hidden/read-only/editable fields,
allowed operations, filters, sorting, pagination, charts, actions and exports.
Customers configure tables (allowed/forbidden), columns (visible/hidden/read-only/
editable), operations, query features, visualizations, safe custom actions, exports
(Excel, PDF), and API access (scopes, keys).

## 22–26. Generated admin UI

Configuration-driven React rendering (tables, forms, filters, charts, actions,
exports). Data tables: search, filter, sort, server-side pagination (never load
100,000 records into the browser), column visibility, row selection, bulk actions,
responsive. Global natural-language command bar and command palette (Ctrl+K / Cmd+K).
DELETE and bulk mutations require extra protection: operation summary, affected-row
estimate, target, filter; Cancel / Preview / Confirm; "Type DELETE to confirm" for
particularly dangerous actions; preview, estimate, transaction and rollback where
possible; always audited.

## 27–30. Limits, audit, rate limiting, API keys

Query limits: max rows, execution time, result size, pagination, DB timeouts,
connection pooling; read replicas later. Audit organization, project, user, timestamp,
IP, action, resource, operation, request ID, query metadata, affected count, success/
failure — never passwords, credentials, API keys, tokens or secrets, and minimal
customer data. Redis rate limits (configurable): login 5/min/IP, API 100/min/user,
AI 20/min/user, exports 10/hour/user. API keys: hashed, scoped (e.g. `users:read`),
revocable, auditable, rate limited, secret shown once.

## 31–35. Exports, background jobs, webhooks, notifications, observability

Exports (Excel, PDF): permission check → query → dataset → exporter → file; large
exports via background jobs and object storage. Background jobs for exports, large
queries, emails, introspection, AI processing, reports, scheduled jobs (choose one of
Celery/ARQ/Dramatiq). Webhooks (`database.connected`, `export.completed`,
`user.created`, `resource.updated`, `action.executed`) with retry, signatures,
delivery logs. Notifications: email, in-app, webhook (not overbuilt). Observability:
API/DB/LLM latency, errors, failed logins, rate-limit hits, export/connection/query
failures (OpenTelemetry, Prometheus, Grafana, Sentry; lightweight in MVP).

## 36–39. Frontend structure, layout, UI and design system

Routes: `/auth` (login, register, forgot-password); `/app` (dashboard, projects, data,
analytics, ai, configuration {database, resources, fields, operations, filters,
charts, exports}, security {roles, permissions, api-keys, audit-logs}, settings {team,
integrations, billing}). Layout: top bar (logo, project, search, notifications,
avatar) and sidebar (Overview, Data, Analytics, AI, Configuration, Security,
Settings). Modern developer/B2B feel (inspired by the quality of Linear, Vercel,
Raycast without copying branding): clean spacing, subtle borders, minimal shadows,
rounded corners, keyboard shortcuts, accessible components, empty states, skeletons,
responsive, clear errors, confirmation dialogs — "Calm UI + powerful underneath".
Inter font; sizes xs 12 / sm 14 / base 16 / lg 18 / xl 20 / 2xl 24 / 3xl 30 / 4xl 36;
light, dark, system themes; full RTL readiness for Arabic; one primary accent and
restrained semantic colors.

## 40–43. API, errors, logging, performance

REST under `/api/v1/` (auth, projects, connections, schema, resources, records CRUD,
`ai/query`, exports, audit-logs). Errors:
`{"error": {"code": "PERMISSION_DENIED", "message": "...", "request_id": "req_123"}}`
— never stack traces. Structured logging with request/correlation IDs, never secrets or
sensitive customer data. Performance: indexes, pagination, limits, pooling, Redis
caching, background jobs, streaming exports, async FastAPI, lazy loading, frontend
virtualization.

## 44. Backend project structure

Domain-oriented modules under `backend/app/`: `core/` (config, security, database,
logging, exceptions), `auth`, `users`, `organizations`, `projects`,
`database_connections`, `schema_introspection`, `resources`, `permissions`, `roles`,
`policies`, `queries/` (parser, planner, validator, executor), `ai/` (ollama_client,
prompts, context, parser, planner), `actions`, `exports`, `api_keys`, `webhooks`,
`audit`, `notifications`, `background_jobs`, `billing`, `health`. Small cohesive
modules, no circular dependencies.

## 45–48. Test database, testing, AI evaluation, E2E

A dedicated realistic PostgreSQL test database (users, orders, products, payments,
internal_logs) with fake data at 10,000+ and 100,000+ scale. Tests: unit, integration,
API, security, permission, database, AI evaluation, E2E, load — security boundaries
tested aggressively. AI evaluation cases list question, expected intent, resource,
operation, fields, filters and authorization result, including malicious prompts. The
E2E regression flow: register → create organization → create project → connect
PostgreSQL → introspect → select tables → select columns → configure operations →
configure charts → generate panel → ask AI → validate result → update record → export
Excel → check audit log.

## 49–50. Docker development and code quality

`docker compose up` starts frontend, backend, postgres, redis, ollama; `.env.example`;
never commit secrets. Frontend: TypeScript strict, ESLint, Prettier. Backend: Ruff,
Pytest, type checking. Security-sensitive modules must have tests. No abstractions
without a current use case.

## 51–53. Scope by version

- **MVP:** React, FastAPI, PostgreSQL, Ollama, Redis, Docker; authentication,
  organizations, projects; PostgreSQL connection and introspection; table and column
  selection; GET/POST/PUT/DELETE; basic RBAC and permission engine; generated data
  table and CRUD; natural-language queries, structured AI intent, SQL validation; audit
  log; Excel export. Not blocked on RAG, embeddings, multiple engines, SSO, advanced
  ABAC, billing, enterprise security, advanced analytics.
- **V2:** charts, PDF export, API keys, webhooks, custom roles, advanced permissions,
  background jobs, MFA.
- **V3:** RAG, embeddings (only when they solve a demonstrated problem), multiple
  database engines, SSO, advanced ABAC, enterprise security, read replicas, advanced
  analytics, billing.

## 54. Development order

1. **Foundation** — project setup, Docker, PostgreSQL, FastAPI, React, authentication,
   organization, project.
2. **Database** — connection, schema introspection, resource configuration.
3. **Admin interface** — dynamic admin panel, data tables, forms, CRUD, filters,
   pagination.
4. **Security** — RBAC, permissions, audit logs, rate limiting, security controls.
5. **AI** — Ollama, natural language, structured intent, query planner, SQL validation.
6. **Extensions** — charts, exports, API keys, webhooks.
7. **Production readiness** — testing, load testing, security testing, observability,
   deployment.

After each major phase: implement → test → verify → fix → document → continue.

## 55. Implementation rules

1. No fake functionality presented as complete. 2. Never silently skip security
checks. 3. Never bypass the permission engine. 4. AI never executes SQL directly.
5. Never expose credentials to the frontend. 6. No hardcoded customer resources.
7. No unnecessary abstractions. 8. No V2/V3 features before the MVP foundation works.
9. Prefer tested, understandable code. 10. Centralize security-sensitive logic.
11. Keep configuration separate from execution. 12. Keep AI separate from
authorization. 13. Validate all external input. 14. Use parameterized queries.
15. Add tests whenever a security boundary is introduced.

## 57. Final product definition

> An administration layer that understands your database, but only within the
> boundaries you define.
>
> **Connect your database. Define what your team can access and do. AAP builds the
> administration layer for you.**
