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
  records API; hidden and masked columns cannot be charted.

## Planned (tracked in ROADMAP.md)

- ABAC row predicates merged into every query.
- API keys (hashed, scoped, revocable), MFA, SSO.
- AI and export rate limits once those features exist.

## Reporting

Security issues: please open a private security advisory on the repository rather
than a public issue.
