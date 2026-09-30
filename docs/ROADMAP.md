# Roadmap and status

Status legend: ✅ done and tested · 🟡 partially done · ⬜ not started.
This file is updated at the end of every phase. It never marks work as done that is
not implemented and tested.

## Phase 0 — First task (spec §58) ✅

| Item | Status | Where |
| --- | --- | --- |
| Project structure | ✅ | `backend/`, `frontend/`, `infra/`, `e2e/`, `docs/` |
| Docker Compose (frontend, backend, postgres, redis, ollama + demo-db, mailpit) | ✅ | `docker-compose.yml` |
| FastAPI skeleton (config, logging, errors, request IDs, health) | ✅ | `backend/app/core`, `backend/app/health` |
| React skeleton (router, query, state, i18n, theming, RTL) | ✅ | `frontend/src` |
| PostgreSQL + Redis configuration | ✅ | `docker-compose.yml`, `app/core/database.py`, `app/core/redis.py` |
| Ollama integration abstraction | ✅ | `app/ai/base.py`, `app/ai/ollama_client.py`, `app/ai/provider.py` |
| Environment configuration | ✅ | `.env.example`, `app/core/config.py` |
| Database migrations | ✅ | `backend/alembic` (drift checked by a test) |
| Initial domain models | ✅ | users, sessions, organizations, members, projects, connections, resources, fields, audit |
| Testing infrastructure | ✅ | pytest (real PostgreSQL), Vitest, Playwright, GitHub Actions |
| Stack starts with `docker compose up` | ✅ | verified: all services healthy, migrations applied, demo DB seeded |

## Phase 1 — Foundation ✅

- ✅ Authentication: register, login, logout, access tokens (15 min JWT), rotating
  refresh tokens in an HttpOnly cookie with reuse detection, Argon2id, forgot/reset
  password, email verification (Mailpit in development), session list/revoke,
  change password.
- ✅ Organizations: create, rename, members (add existing users, change role, remove,
  leave), last-owner protection, anti-escalation rules.
- ✅ Projects: CRUD scoped to organizations; cross-tenant access returns 404.
- ✅ Basic platform RBAC (Owner/Admin/Developer/Analyst/Viewer).
- ✅ Audit log for auth, organization and project events; read API + UI.
- ✅ Login rate limit (5/min/IP) and API rate limit (100/min/user) via Redis.
- ✅ UI: auth pages, onboarding, app shell, sidebar, Ctrl/Cmd+K command palette,
  dashboard, projects, team, account/sessions, audit logs; light/dark/system; en/fr/ar
  with RTL.

Known gaps carried forward:
- Member invitations for people without an account (needs the notifications module).
- The AI "Ask" entry in the command palette is visibly disabled until Phase 5.
- Frontend bundle is not yet code-split (Vite warns about a >500 kB chunk).

## Phase 2 — Database ⬜

- ⬜ Connection CRUD + test/health/reconnect, using the encrypted credential model.
  Connection errors are sanitized before storage (`last_error`).
- ⬜ Per-connection engine pool with statement timeout and read-only default
  transaction mode for introspection.
- ⬜ Schema introspection (schemas, tables, columns, types, PK/FK, indexes,
  constraints) via `information_schema`/`pg_catalog`.
- ⬜ Resource configuration API + UI (table allow-list, column visibility/access,
  operations, filter/sort/search flags).
- ⬜ SSRF guard for connection hosts (block link-local/metadata addresses; configurable
  allow/deny lists).

## Phase 3 — Admin interface ⬜

Dynamic resource pages, TanStack Table with server-side pagination/sort/filter,
generated forms from field configuration, CRUD through the permission engine,
dangerous-operation confirmation with affected-row estimates.

## Phase 4 — Security ⬜

Data permission engine (`<resource>.<operation>` + column rules), ABAC policy
architecture, SQL validator, per-feature rate limits (AI, exports), audit of every
data operation, security test suite (the §46 matrix).

## Phase 5 — AI ⬜

Intent pipeline: context builder from *permitted* resources → provider → parser (done)
→ permission engine → query planner → SQL validator → executor → audit. AI evaluation
dataset (§47) including malicious prompts, run against a real local model.

## Phase 6 — Extensions ⬜

Excel export (MVP), charts, PDF export, API keys, webhooks.

## Phase 7 — Production readiness ⬜

Load testing, security testing, observability (metrics, tracing), production
deployment guide, secret-manager integration.
