# Security model

AAP's security rests on one rule: **the backend permission engine is the final
authority; the LLM is never trusted.** This document lists the controls implemented so
far and the ones planned, so reviewers can see exactly what is enforced today.

## Implemented

### Authentication and sessions
- Passwords hashed with **Argon2id** (argon2-cffi defaults, transparent rehash on login).
- Login timing is equalized for unknown accounts (a dummy Argon2 verification runs).
- Identical error for wrong password and unknown email (`INVALID_CREDENTIALS`).
- Access tokens: HS256 JWT, 15 minutes, `typ=access`, bound to a server-side session;
  every request checks that the session is still active, so logout is immediate.
- Refresh tokens: 256-bit random, stored as SHA-256, rotated on every use, delivered in
  an `HttpOnly; SameSite=Strict; Path=/api/v1/auth` cookie (`Secure` in production).
  Reusing a rotated token revokes the session and is audited
  (`auth.refresh_token_reuse`).
- Email verification and password reset tokens: single-use, hashed, short-lived; only
  the newest token per purpose is valid; reset revokes all sessions; forgot-password
  and resend-verification never reveal whether an account exists.
- Production startup refuses development secrets and `COOKIE_SECURE=false`.

### Tenancy and RBAC
- Every organization/project route resolves membership first; non-members get 404.
- Project listing is scoped by a membership join in SQL, not by filtering in Python.
- Role changes cannot escalate: non-owners can only grant/modify roles below their own;
  the last owner cannot be demoted or removed.

### Customer credentials
- Stored encrypted (Fernet/MultiFernet, key rotation supported); never returned by the
  API, never logged, never placed in LLM context (the AI context type has no field for
  them).
- The demo database uses a dedicated `aap_app` role: no superuser, no CREATE, DML only,
  15 s statement timeout — the setup AAP recommends to customers.

- MySQL / MariaDB connections use the same path: credentials decrypted only in the engine
  factory, per-session statement time limits (`max_statement_time` /
  `max_execution_time`), READ ONLY transactions for reads, the same validator, and
  driver errors mapped by error number to fixed messages. Introspection is limited to
  the connection's own database.

### API hygiene
- Consistent error envelope with request IDs; no stack traces; validation errors
  report field names, never submitted values.
- Security headers on every response (`nosniff`, `DENY` framing, referrer policy,
  `no-store`).
- Structured JSON logs with a redaction processor for sensitive keys; only request
  paths (not query strings) are logged.
- Rate limits in Redis: login/register/token endpoints 5/min/IP, API 100/min/user.

### AI contract
- The model can only produce a `StructuredIntent`: unknown keys rejected, identifiers
  restricted to `^[A-Za-z_][A-Za-z0-9_]{0,62}$`, operator allow-list, bounded limits
  and value sizes, PUT/DELETE require filters, query ↔ GET consistency.
- A shape-valid intent grants nothing: authorization is the permission engine's job.
- The demo database contains adversarial rows (prompt-injection text, SQL-injection
  names) for the Phase 5 injection tests.
- **Ask AI** (`POST /resources/{id}/ai/ask`): the caller must be able to read the
  resource. The model receives only that resource, the columns this caller may use
  (masked and hidden columns are left out entirely), allowed operators and up to eight
  existing values of a few categorical columns — never credentials, other resources or
  other tenants. Reads run through the permission engine → planner → validator →
  executor; anything out of bounds comes back as a refusal and is audited as denied.
  Mutations are never executed: they return a proposal that the user reviews in the
  normal form (which goes through the normal checks). One retry on invalid output, then
  `AI_INVALID_OUTPUT`; model down → `AI_UNAVAILABLE` (503). Rate limited per user
  (`RATE_LIMIT_AI_PER_MINUTE`). The audit records the interpreted intent (fields,
  operation, result kind, model, latency).

### AI history and safety review
- Every question is stored in `ai_interactions` with the interpreted intent and a
  one-line outcome summary (counts, field names) — never returned rows. Members and
  embedded visitors see only their own history for a table (`GET .../ai/history`, keyed
  by their own actor); a conversation id belonging to someone else is replaced by a new
  one, so threads cannot be joined. Rows older than `AI_HISTORY_RETENTION_DAYS` (90) are
  purged.
- A deterministic classifier (`app/ai/safety.py`, en/fr/ar with Arabic and accent
  normalization) flags self-harm (critical), violence, prompt injection, credential
  requests (high), SQL injection, abuse, sexual content (medium) and refusals
  (out of bounds, low). Flags are audited.
- Self-harm: the question never reaches the model and no data is queried; the user gets
  a support message, and `SAFETY_ALERT_EMAIL` (or `CONTACT_EMAIL`) gets an email with
  the company, table, time and a review link — not the question text.
- Review (`/admin/ai`, `platform.ai.review`): super admin only. Review decisions are
  audited (`ai.review`) without the internal note. The privacy policy states that
  questions are stored and may be reviewed for safety.

### Customer data path (Phases 2–3)
- **Permission engine** (`app/permissions/engine.py`): effective access = resource
  configuration ∩ role data permissions ∩ column rules. Unconfigured tables and hidden
  columns do not exist for the API; "hidden" and "unknown" fields return the same error.
- **Masking**: sensitive columns are masked for analysts and viewers, and those roles
  cannot filter, sort or search on them (no probing by binary search).
- **Planner** (`app/queries/planner.py`): SQLAlchemy Core only; identifiers come from
  validated configuration, values are coerced by column type and bound as parameters.
  `LIKE` wildcards in user input are escaped. The table object a statement is built
  from contains only the columns the user may address.
- **SQL validator** (`app/queries/validator.py`): independently walks every statement
  and rejects other tables/schemas, unconfigured or hidden columns, unbound expressions,
  wrong statement type, reads without a bounded LIMIT, writes to non-editable columns,
  and UPDATE/DELETE not addressed by primary key.
- **Executor**: reads in READ ONLY transactions; writes in a transaction rolled back if
  the affected-row count differs from the expectation (bulk delete re-checks the
  previewed count). Statement timeout 15 s per connection.
- **Errors**: driver messages are never forwarded; fixed messages per SQLSTATE.
- **Audit**: every mutation and every denied data operation, with field names only.
- **SSRF**: connection hosts resolving to link-local/metadata, multicast or reserved
  ranges are refused; loopback is refused in production. DNS rebinding between check
  and connect remains possible, which is why a least-privilege database user matters.

### Platform staff
- Separate `platform_role`; back-office endpoints check platform permissions only.
- No credential fields in any back-office response; no route from the back office to
  customer rows. Suspending an organization blocks all member access immediately.

### Exports, messenger, soft delete
- History exports: staff-only, rate limited (exports per hour), audited with counts and
  filters. Selected row IDs are intersected with the user's own history, so foreign IDs
  export nothing. Cells starting with `=`, `+`, `-`, `@`, tab or CR are prefixed with an
  apostrophe (CSV and Excel) so audit content can never run as a spreadsheet formula.
- Messenger: pairing rules enforced server-side and re-checked on every message;
  non-participants get 404; bodies are plain text (never rendered as HTML), never logged
  or audited; 30 messages per minute per user.
- Soft delete: deleted accounts cannot sign in or refresh, are dropped from member lists
  and messenger contacts, and keep their audit history. A company's only owner cannot be
  deleted.
- Chart aggregates go through the same permission engine, planner and validator as the
  records API; hidden and masked columns cannot be charted, and sum/avg/min/max are
  refused on masked numeric columns.
- Record exports (`POST /resources/{id}/records/export`, CSV/Excel): viewers cannot
  export; masked columns stay masked; at most `MAX_EXPORT_ROWS` rows; rate limited per
  hour; formula-injection safe; audited with format, field names and row count.
- Live overview and activity feed: card numbers are computed through the permission
  engine (the "needs attention" counts only use filterable status columns); the feed
  shows data changes on resources the role can read, and all events only to roles that
  may read the audit log.

### Embedding
See [`EMBEDDING.md`](EMBEDDING.md): hashed, revocable server-side keys; one-time,
short-lived init tokens (separate signing key, single use via Redis, fail closed);
parent-origin allow-list checked with the browser-reported `postMessage` origin;
role- and resource-capped access through the same records/AI code; audit as
`api_key` actor with the external user; only `/embed` is frameable.

### Public contact form and inbox
- `POST /contact`: rate limited per IP, honeypot, control characters refused (no header
  injection). Messages are stored for the super admin's inbox; the sender receives a
  fixed-text acknowledgment (nothing they typed is echoed, so the form cannot relay
  spam). Only the topic is logged.
- Inbox (`/admin/contact-messages`): super admin only (platform developers and customers
  get 403). Replies are emailed to the sender with their message quoted and audited
  without their text.

### Back-office drill-downs, alerts and billing
- `GET /admin/problems?day=` (audit readers) and `GET /admin/connections` (system
  readers) return audit metadata and connection metadata only: host, port, database,
  status and the last error — never usernames or passwords (tested).
- Company alerts (`platform.alerts.manage`, super admin only) are emailed to the chosen
  audience and shown to those roles via `GET /organizations/{id}/alerts`, which goes
  through the normal tenant check (other companies get 404 and never see them). A
  connection-id on an alert must belong to that company. Automatic alerts are raised
  only on a healthy → failing transition (once, until recovery) and are audited as a
  system actor; members do not see which staff member wrote an alert.
- Embed billing (`platform.billing.read`, super admin only): key metadata and usage
  counts; key secrets are never stored or shown. New embed keys notify `BILLING_EMAIL`
  (or `CONTACT_EMAIL`) without the secret. The usage CSV is formula-injection safe.

### Documents (GED)
- Company files are reachable only through `/organizations/{id}/documents` (tenant
  check; other companies get 404) and platform files only through `/admin/documents`
  (super admin). Scopes never mix: tests show a platform file is invisible to the
  company it is linked to.
- Uploads: 10 MB limit (`DOCUMENT_MAX_BYTES`), extension allow-list (PDF, images,
  Office/OpenDocument, text, CSV, JSON, ZIP — no HTML, SVG or scripts), content checked
  against the extension's magic bytes, UTF-8 text only, path parts stripped from file
  names, per-user upload rate limit. The stored type comes from the extension, never
  from the client.
- Downloads are always `Content-Disposition: attachment` with `nosniff`,
  `Content-Security-Policy: sandbox` and `no-store`. Uploads, edits, downloads and
  deletions are audited (title and folder, never content).
- "My AI conversations" are filtered by the asker's own actor key; the Markdown export
  contains questions and outcome summaries, never returned rows.

### Customer reviews
- Written only by owners/admins of the company (tenant check), length-limited, audited.
  `GET /public/reviews` returns approved reviews only, with the display name the author
  chose and the company name only if they allowed it — never emails or IDs. The home
  page section is hidden while there is no approved review.

### Two-factor authentication
- TOTP (RFC 6238: SHA-1, 6 digits, 30 s, ±1 step), implemented with the standard library
  and tested against the RFC vector. The secret is encrypted with the credentials key
  and only shown during setup; the last accepted step is stored so a code works once.
- 10 single-use recovery codes, shown once, stored as SHA-256 digests.
- Sign-in with 2FA is two steps: a correct password returns a 5-minute signed
  challenge (`typ=mfa`, never usable as an access token) and no session; the session is
  issued only after `/auth/login/2fa` accepts a code. The second step is rate-limited
  per IP and per account (5/min); failures are audited (`invalid_2fa_code`).
- Turning 2FA off needs the password and a code; new recovery codes need a code.
- Companies can require 2FA (`PUT /organizations/{id}/security`, owners/admins, only
  once their own account has 2FA). `load_org_context` then refuses members without
  it (`TWO_FACTOR_REQUIRED`); the project list hides such organizations too.
  `PLATFORM_REQUIRE_TWO_FACTOR` does the same for the back office.

### Inactivity sign-out
- `SESSION_IDLE_TIMEOUT_MINUTES` (default 30, 0 disables). The browser tracks real use
  (pointer, keyboard, scroll, touch; shared across tabs) and reports the idle time on
  each token refresh; background polling never counts. The server keeps the last
  activity per session (`last_used_at`, never moved backwards) and revokes a session
  idle past the limit (`SESSION_IDLE`, audited as `auth.session_idle_timeout`). A
  refresh without idle information never counts as activity.
- The browser warns one minute before the limit ("Stay signed in"), then revokes the
  session and explains the sign-out on the sign-in page. Server guarantee: an idle
  session cannot be renewed; at most the current access token (15 minutes) remains.

### Hosted AI providers
- `LLM_PROVIDER` = `groq`, `openai` (any OpenAI-compatible API), `anthropic` or `ollama`.
  The API key (`LLM_API_KEY`) is a `SecretStr`: it lives only in the backend's
  environment, is sent only in the provider's request header, and is never logged,
  returned by the API or shown in the back office. Production refuses to start with a
  hosted provider and no key.
- What leaves the server: the question, the names of the tables and columns the asker
  may use, and a few category values they can already read. Never data rows, database
  credentials or hidden columns. Summaries are computed by AAP from the real results.
- Provider failures are classified (`auth_failed`, `rate_limited`, `model_not_found`,
  `timeout`, `unreachable`, `bad_response`) for the audit log and the diagnostics page.

### AI usage per company
- Every question adds to `ai_usage_daily` (company, day): questions, failures, input
  and output tokens reported by the provider, and the estimated cost at the configured
  price (`LLM_PRICE_*_PER_MTOK`). Counts only, never question text or data; kept for
  billing after the 90-day AI history is purged. Care answers (no model call) are not
  counted. Reports: `/admin/ai/usage` (+ `.csv`, staff with billing access) and
  `/organizations/{id}/ai-usage` (owners and admins).

### Saved AI answers
- Each question stores the model's structured answer (intent), tokens and latency. When
  the same question (normalized) is asked again in the same company, on the same table,
  with the same role and table configuration (`access_key`), within
  `AI_ANSWER_CACHE_DAYS` (default 30; answers whose filters contain dates only the same
  day), the saved intent is reused: no model call, no tokens, no cost. It is re-executed
  through the permission engine, planner and validator with the asker's own access, so
  data is current and never wider than they may see. Flagged questions always go to the
  normal flow; "Ask the AI again" (`fresh`) forces a model call. Saved answers are
  counted apart (`ai_usage_daily.cached`) and don't count towards question limits.
- Platform developers can read AI conversations (questions and the model's answers,
  never customer rows) with `platform.ai.read`; reviewing stays super admin only.

### AI model catalog
- Platform staff offer models to companies (`ai_models`: provider, model id, price per
  million input/output tokens, enabled, default); hosted models must have prices. On
  first use the catalog is filled from the environment (the configured hosted model and
  the Ollama model). API keys stay in the environment, one per provider
  (`GROQ_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, falling back to `LLM_API_KEY`),
  never in the database or the browser; companies never see provider model ids or keys.
- Owners and admins choose their company's model (`organizations.ai_model_id`,
  audited `organization.ai_model_change`); a disabled choice falls back to the default.
  Usage cost is recorded at the chosen model's price; local Ollama models don't count
  towards the platform's hosted-provider caps. Catalog changes are audited
  (`platform.ai_model_add` / `_update`), tests use the fixed made-up question.

### AI spending guard
- Checked before every model call (`app/ai/budget.py`): per-person and per-company
  rate limits (fail closed if Redis is down), per-company daily question and token
  caps regardless of plan, the plan's monthly quota, and for hosted providers
  platform-wide daily and monthly token and dollar caps. A platform cap pauses the
  assistant for everyone (`AI_PLATFORM_LIMIT_REACHED`, no figures shown to customers)
  and emails `AI_BUDGET_ALERT_EMAIL` once at 80% and once when reached. Tokens of
  unusable answers are counted. Production refuses to start with a hosted provider and
  no `LLM_PRICE_*`. The super admin's model test is limited to 10 per hour.

### Background worker and data alerts
- `python -m app.worker` (the `worker` service) runs scheduled jobs once a minute; a
  Redis lock (`aap:worker:tick`) makes each minute run once even with several workers.
- A data alert counts the rows of a table matching filters, as the person who created
  it: their current membership and role are resolved on every check, through the
  permission engine, planner and validator. Lost access (left the company, account
  disabled, table disabled, company suspended or 2FA required) stops the check with a
  reason. Alerts store counts only; the email contains the count, the threshold and a
  link, never row values. Members only (not embeds); 20 alerts per person.

### Scheduled reports
- A scheduled report emails a table export (CSV or Excel) daily, weekly or monthly at a
  UTC hour. Only roles that may export can create one, and recipients must be members
  of the company whose role may export (checked when saved and again at each send).
- Each recipient's file is built with **their own** current access through the
  planner and validator (masked columns stay masked, at most `MAX_EXPORT_ROWS` rows), so
  adding someone to a report never shows them more than the export button would.
  Someone who left, was disabled, lost export rights or lacks required 2FA is skipped
  with a reason (`scheduled_report.skipped`); every delivery is audited
  (`scheduled_report.sent`, with the recipient, fields and row count, never values).
- The next run is moved before sending, so a crash never sends a report twice. "Send
  now" counts against the export rate limit. Members only (not embeds); 20 reports per
  person, 20 recipients per report.

### Approval workflow
- A table can require approval (`settings.require_approval`). Creates, updates and
  deletes by roles below admin are then validated with the requester's access and
  stored as a change request (202) instead of running; owners and admins write
  directly and decide. Approving re-resolves the requester's **current** role and
  runs the change through the planner and validator with their access (the approver's
  role must allow the operation too); an update whose record changed since the request
  is refused (`RECORD_CHANGED`). Requests hold the proposed values (and the replaced
  ones, masked as the requester sees them), visible only to the requester and the
  company's owners/admins. Every step is audited (`change_request.*`). Embedded
  visitors can't write to such tables (`APPROVAL_REQUIRED`).

### Saved views
- A view stores filters, sort, search and hidden columns (strict schema, validated
  against the creator's access when saved). Personal, or shared with members who can
  read the table; owners/admins can edit or delete shared ones. Applying a view never
  widens access: the Overview's pinned counts are read with each viewer's own role,
  and a view using a column the viewer can't filter on shows as unavailable to them.

### Plans and limits
- Each company has a plan (`starter`, `team`, `enterprise`; `DEFAULT_PLAN` for new
  ones). Limits are checked by the server when something is added: members, projects,
  connections, tables, embed keys, and AI questions per month (from `ai_usage_daily`).
  Refusals return `PLAN_LIMIT_REACHED` (403). Nothing existing is removed when a plan
  changes. Only platform staff with `platform.organizations.manage` change plans
  (audited `platform.org_plan_change`). `PLANS_ENFORCED=false` disables limits.

### AI model diagnostics
- `/admin/ai/model` (platform staff) reports the provider: for hosted APIs whether the
  key is accepted (`ok`/`missing`/`rejected`, never the key) and the model is listed;
  for Ollama its reachability, version, installed and loaded models. The test question (super admin) uses a fixed, made-up table — no
  customer schema or data — and is audited; so is a model download.

## Planned (tracked in ROADMAP.md)

- ABAC row predicates merged into every query.
- General-purpose API keys (embed keys exist), MFA, SSO.
- AI evaluation dataset run against the real models (hosted and local).

## Reporting

Security issues: please open a private security advisory on the repository rather
than a public issue.
