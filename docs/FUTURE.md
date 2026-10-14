# AAP — future work, limitations and open decisions

What AAP needs before it can be trusted with live customer data, and what was
deliberately left for later. Keep this file current: move items to
[`ROADMAP.md`](ROADMAP.md) when work starts, and delete them here when they ship.

## 1. Does AAP work with real databases today?

Yes, with **PostgreSQL**. The demo database is an ordinary Postgres server; any
reachable Postgres (local, company server, Supabase, Neon, AWS RDS, Azure, Cloud SQL)
works the same way: connect → introspect → configure resources → generated panel,
with roles, masking and the audit log.

How to connect a real database safely:

1. Create a dedicated least-privilege user for AAP (never `postgres` / the owner):
   ```sql
   CREATE ROLE aap_app LOGIN PASSWORD 'a-strong-password';
   GRANT CONNECT ON DATABASE mydb TO aap_app;
   GRANT USAGE ON SCHEMA public TO aap_app;
   GRANT SELECT ON ALL TABLES IN SCHEMA public TO aap_app;   -- read-only to start
   -- add INSERT, UPDATE, DELETE only on tables that must be editable
   ```
2. Make the database reachable from the backend: `host.docker.internal` for Postgres
   on the developer machine; for cloud databases, the public host plus an IP
   allow-list entry and `sslmode=require` or stricter.
3. Start with a copy or staging database, not production.

## 2. Current limitations

| Limitation | Impact | Planned fix |
|---|---|---|
| PostgreSQL only | MySQL, MariaDB, SQL Server, MongoDB unsupported | Adapters behind `DatabaseEngine` (extension point exists) |
| Composite primary keys | Such tables are read-only | Multi-column record addressing |
| `verify-ca` / `verify-full` | Use the system CA store; no custom CA upload | Per-connection CA certificate (encrypted) |
| AI ("Ask AI") | Not wired (Phase 5) | Ollama call → `StructuredIntent` → same pipeline, eval dataset |
| ABAC row rules | e.g. "analyst only sees country = Morocco" impossible | Row predicates in the permission engine ("coming soon") |
| Custom roles | Only the five built-in roles | Roles stored in the database |
| Exports | Only user-history export; no record export, no PDF | Excel/CSV record export through the permission engine, PDF |
| API keys / webhooks | None | Scoped API keys, signed webhooks |
| Messenger | Polling, not real-time | WebSocket / SSE push |
| Plan limits | Pricing page lists limits (projects, members, audit retention) that are **not enforced** in code | Plans + limits + billing (Phase 7) |
| Audit retention | Kept forever | Retention per plan, scheduled purge |
| Frontend bundle | One chunk > 500 kB warning | Further code splitting |

## 3. Production readiness (Phase 7) — required before live customer data

- Production configuration: real `SECRET_KEY` and `CREDENTIALS_ENCRYPTION_KEYS` from a
  secret manager, key-rotation runbook, `COOKIE_SECURE=true`, strict `CORS_ORIGINS`.
- Serve the built frontend (static, CDN) instead of the Vite dev server; HTTPS
  everywhere (reverse proxy / load balancer), HSTS.
- Managed PostgreSQL for metadata with automated backups and restore tests; Redis with
  persistence where needed.
- Observability for AAP itself: metrics, tracing, uptime alerts, log shipping.
- Real email provider (SPF/DKIM/DMARC) instead of Mailpit.
- CI green on GitHub (backend, frontend, E2E), dependency and container scanning.
- External security review / penetration test, load testing.
- Hosting decision and deployment guide (cloud, region, data residency).

## 4. Public website — content to confirm before launch

- **Pricing** (`frontend/src/features/site/pricing-page.tsx`, `PRICES`): Starter free,
  Team $49/month ($41/month billed yearly), Enterprise custom. Placeholders — confirm
  amounts, currency (USD vs MAD/EUR) and plan limits.
- **Terms of service and privacy policy** (`site.legal.*` in the locale files) are
  plain-language drafts describing how AAP actually behaves. They are **not legal
  advice**: have a lawyer review them, add the legal entity name, address,
  jurisdiction/governing law, data-protection contact and applicable law (e.g. Moroccan
  law 09-08, GDPR for EU customers), and the exact retention periods.
- **Contact**: `CONTACT_EMAIL` (default `contact@aap.example.com`) must point to a real
  inbox; the "reply within two business days" promise must match reality.
- **Trust page** only states facts that are implemented today, plus an honest
  "where we are" list (no certifications yet, AI in development, PostgreSQL only).
  Update it when that changes; never add claims that are not true.
- No customer logos or testimonials are shown; add them only with real customers'
  permission.

## 5. Embedding the admin panel in a customer's own application

**Today: not possible.** The panel runs at AAP's own address; every API response sends
`X-Frame-Options: DENY` (anti-clickjacking), and every user needs an AAP account.

Options, from simplest to most integrated:

1. **Link / custom domain** — customer links to AAP from their app; later a white-label
   subdomain (`admin.customer.com`) with their logo and colors.
2. **Embedded iframe** — per-organization allow-list of parent origins
   (`Content-Security-Policy: frame-ancestors`), short-lived signed embed tokens or SSO
   (OIDC/SAML) so their users don't log in twice, cookies compatible with third-party
   contexts.
3. **SDK / web components** — `<aap-table resource="...">` components or a React SDK
   calling the AAP API with scoped API keys; the permission engine still decides.
4. **Self-hosted deployment** — the whole stack in the customer's infrastructure
   (Enterprise).

All options keep the golden rule: the backend permission engine is the final
authority; embedding must never widen what a user can see or do.

## 6. Open product decisions

- Should the platform developer also soft-delete users (today: super admin only)?
- Messenger real-time push vs. polling.
- Which database adapter comes after PostgreSQL.
- Pricing, currency and plan limits (section 4).
- Which embedding option to offer first (section 5).
