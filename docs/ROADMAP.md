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
- Composite primary keys: such tables can be read but not edited.

## Phase 2 — Database ✅

- ✅ Connection CRUD, test, health and reconnect (`/projects/{id}/connections`,
  `/connections/{id}`, `/connections/{id}/test`). Passwords encrypted with Fernet,
  never returned; driver errors mapped to fixed, credential-free messages.
- ✅ Per-connection pooled engines with statement timeout (15 s), idle-transaction
  timeout and connect timeout; pools replaced when credentials change.
- ✅ SSRF guard: link-local/metadata, multicast and reserved ranges always refused;
  loopback refused in production.
- ✅ Superuser / over-privileged database users flagged on test.
- ✅ Schema introspection via `pg_catalog` in READ ONLY transactions: tables, views,
  columns and types, PK/FK, unique and check constraints, indexes, privileges.
- ✅ Resource configuration API + UI, validated against the live schema (types, PK,
  privileges, required columns for create). Unconfigured tables are invisible.

## Phase 3 — Admin interface ✅

- ✅ Generated data tables (TanStack Table v8): server-side paging, sorting, search and
  typed filters; column visibility; row selection.
- ✅ Generated create/edit forms from editable fields; delete with confirmation; bulk
  delete with server-side preview and typed `DELETE` confirmation in one transaction.
- ✅ Every records request goes through the permission engine, a parameterized
  planner, an independent SQL validator and a transactional executor; mutations and
  denials are audited (field names only, never values).

## Phase 4 — Security 🟡

- ✅ Data permission engine (resource config ∩ role ∩ column rules), sensitive-column
  masking, SQL validator, denial auditing, company monitoring, platform staff roles and
  back office, organization suspension. See `docs/ROLES.md`.
- ⬜ ABAC row predicates (e.g. `country = Morocco`) — "coming soon" per product decision.
- ⬜ Per-feature rate limits for AI and exports (settings exist; features do not yet).
- ⬜ Custom roles stored in the database.

## Phase 5 — AI ⬜

Intent pipeline: context builder from *permitted* resources → provider → parser (done)
→ permission engine (done) → planner (done) → SQL validator (done) → executor (done)
→ audit. What remains is wiring the model call and the AI evaluation dataset (§47),
run against a real local model.

Model: `qwen2.5:7b` via Ollama (Apache-2.0: free, commercial use allowed; ~5–6 GB RAM).
The model only produces a `StructuredIntent`; it never writes SQL that is executed.

## Phase 6 — Extensions 🟡

- ✅ Charts on every panel (ECharts, validated palette, light/dark, RTL, table view per
  chart): dashboard activity/data changes/team/resources, data-table insights (top
  categories or records over time, under the current filters, through the permission
  engine), monitoring timeline, audit activity, back-office sign-ups/sign-ins/activity/
  connection health/top organizations, per-organization and per-user activity.
- ✅ User history export (Excel/CSV; all, filtered by date/time, or selected rows), with
  spreadsheet formula-injection protection and a rate limit.
- ✅ Messenger: platform team, support (super admin ↔ owners) and company chats.
- ✅ Soft delete / restore of users.
- ⬜ Excel export of resource records, PDF export, API keys, webhooks.
- ⬜ Real-time push for the messenger (polling today).
- ✅ Public website: home, how it works, pricing, why trust us, contact, terms and
  privacy (en/fr/ar, RTL-mirrored directional scroll animations, reduced-motion safe).
  The contact form posts to `POST /api/v1/contact` (rate limited per IP, honeypot,
  header-injection-safe, emailed to `CONTACT_EMAIL`, nothing stored or logged).
  Pricing figures and legal texts are drafts — see [`FUTURE.md`](FUTURE.md).

## Phase 7 — Production readiness ⬜

Load testing, security testing, observability (metrics, tracing), production
deployment guide, secret-manager integration.

Open items, limitations and decisions still to make are tracked in [`FUTURE.md`](FUTURE.md).
