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

- ✅ MySQL / MariaDB connections: engine choice on creation, `information_schema`
  introspection (columns, keys, foreign keys, checks, indexes, privileges from
  `SHOW GRANTS`), type mapping, portable time buckets, writes without `RETURNING`
  (re-read in the same transaction), MySQL error codes mapped to the same safe
  messages. Tested end to end against MariaDB 10.11 (`tests/test_mysql.py`, also in CI).
  MongoDB: "coming soon".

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

## Phase 5 — AI 🟡

- ✅ Ask AI inside any table (`POST /resources/{id}/ai/ask`) and from the sidebar
  (pick a table as cards or a list, then ask): context built only from what the caller
  may use → Ollama → validated `StructuredIntent` (now with group by / bucket /
  sum·avg·min·max) → permission engine → planner → validator → executor → audit.
- ✅ Answers: matching records (apply to the table), charts (bar/line), refusals with
  the reason, and change proposals opened as a prefilled form — never executed by AI.
- ✅ One retry on invalid output, `AI_UNAVAILABLE` when the model is down, per-user rate
  limit.
- ✅ AI history: each member's (and embedded visitor's) own earlier questions in the
  panel with "ask again", conversation threads, 90-day retention.
- ✅ Safety: en/fr/ar classifier (self-harm, violence, prompt injection, credentials,
  SQL injection, abuse, sexual, out of bounds); self-harm gets a support message with
  no model call and alerts the safety contact; super admin "AI conversations" page
  (KPIs, daily flagged chart, reasons, filters, thread, review with note). Tested with a fake model (prompt contents, refusals,
  proposals not executed, failures, isolation) and in the browser against a stand-in.
- ✅ Failure causes recorded (timeout, unreachable, model not found, bad response, invalid
  field) with a matching message for the user; 120 s timeout and the model kept loaded
  for 30 minutes (`OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_KEEP_ALIVE`).
- ✅ Hosted AI providers: Groq and any OpenAI-compatible API (JSON mode) and Anthropic
  (forced tool call), chosen with `LLM_PROVIDER` / `LLM_API_KEY`; Ollama becomes optional
  ("private mode", `--profile ollama`). Key never logged or returned; production refuses
  to start without it; key/rate-limit/model failures explained on the System page.
  Tested against mocked provider APIs (request shape, every failure cause, diagnostics).
- ⬜ A real call to each hosted provider (needs an API key; none in the build environment).
- ⬜ AI evaluation dataset (§47) run against the real models (needs an API key or Ollama).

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
- ✅ Live table cards (record count, 14-day sparkline and weekly change, "needs
  attention" status counts, last change and who), single access label with icon
  tooltip, role-gated quick actions (new, export, Ask AI), filter and cards/table toggle,
  recent-changes feed; live KPI tiles and activity on the dashboard and projects for
  every role; full-width layouts.
- ✅ Bar/line switch on every time-series chart (remembered per chart).
- ✅ Analytics page: KPI tiles and an explorer (group by, count/sum/avg/min/max, filters).
- ✅ Record export (CSV/Excel) with the current search, filters and sort.
- ✅ Embedding in the customer's own application (embed keys, one-time tokens, origin
  allow-list, preview, `embed.js`) — see [`EMBEDDING.md`](EMBEDDING.md).
- ✅ Contact inbox for the super admin (dashboard, list, reply by email) and sign-up /
  sign-in drill-down on the back-office overview.
- ✅ Back-office drill-downs: failed/denied events per day (action, reason, company,
  user, request ID) and connection health per status (company, project, database,
  tables, last error, owner, check now).
- ✅ Company alerts: super admin alerts owners / technical team / everyone (email +
  in-app banner, resolve); automatic alert when a healthy connection breaks, resolved on
  recovery; "message owner" opens a support conversation.
- ✅ Drill-down details on every chart for every role (events of a day with names and
  plain-language reasons and fixes; the records behind a bar or a day).
- ✅ GED: company Documents (my AI conversations, shared files with folders, tags and
  search) and the super admin Archive (archived inbox, resolved alerts, closed AI
  reviews, platform files, monthly billing reports).
- ✅ AI model diagnostics on the System page (status, test question, download).
- ✅ Responsive shell: one sidebar button in the top bar (panel icon) collapses the
  sidebar to icons on desktop (remembered) and opens a slide-in drawer on phones, in the
  company app and the back office; every page checked at 375, 768 and 1280 px with no
  horizontal overflow (e2e `layout.spec.ts`).
- ✅ AI answers in words: a highlighted summary card with an ordered list, with a
  Text / Table-or-Chart switch.
- ✅ Customer reviews: owners/admins write, super admin moderates, approved reviews on
  the home page.
- ✅ Embeds & billing: email when a company creates an embed key, every company's keys
  with usage, monthly usage per company and CSV export for invoices.
- ✅ Security: sign-out after 30 minutes without activity (server-enforced on refresh,
  `SESSION_IDLE_TIMEOUT_MINUTES`) and two-factor authentication (TOTP, recovery codes,
  companies can require it).
- ✅ AI usage per company (questions, tokens, estimated cost) and plans with limits
  (`starter` / `team` / `enterprise`).
- ✅ Background worker (`python -m app.worker`) with data alerts ("email me when the
  count crosses…"), saved views (personal or shared, pinned to the Overview) and
  scheduled email reports (daily, weekly or monthly; each recipient's file is read with
  their own access; every send audited).
- ✅ AI model catalog: Groq, Anthropic and local Ollama models side by side, each with
  its price; companies choose theirs on Plan & usage; staff manage it in System.
- ✅ Saved AI answers: a repeated question reuses the stored model answer for free;
  filters on My AI conversations and the back office; the AI costs page per company.
- ✅ Approval workflow: tables can require an owner or admin to approve changes
  (Approvals page with before/after, approve, reject, withdraw).
- ⬜ PDF export, general API keys, webhooks.
- ⬜ Real-time push for the messenger (polling today).
- ✅ Public website: home, how it works, pricing, why trust us, contact, terms and
  privacy (en/fr/ar, RTL-mirrored directional scroll animations, reduced-motion safe).
  The contact form posts to `POST /api/v1/contact` (rate limited per IP, honeypot,
  header-injection-safe, stored for the super admin's inbox, notified to
  `CONTACT_EMAIL`, fixed-text acknowledgment to the sender).
  Pricing figures and legal texts are drafts — see [`FUTURE.md`](FUTURE.md).

## Phase 7 — Production readiness ⬜

Load testing, security testing, observability (metrics, tracing), production
deployment guide, secret-manager integration.

Open items, limitations and decisions still to make are tracked in [`FUTURE.md`](FUTURE.md).
