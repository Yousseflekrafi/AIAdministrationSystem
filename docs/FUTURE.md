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
| PostgreSQL and MySQL / MariaDB only | SQL Server and MongoDB unsupported (MongoDB shown as "coming soon") | More adapters behind `DatabaseEngine`; MongoDB needs a document model, not the SQL planner |
| MySQL details | `prefer` SSL mode connects without TLS; statement timeout covers all statements on MariaDB but only SELECTs on MySQL (`max_execution_time`) | Per-engine SSL options; write timeouts via the server's `lock_wait_timeout` |
| Composite primary keys | Such tables are read-only | Multi-column record addressing |
| `verify-ca` / `verify-full` | Use the system CA store; no custom CA upload | Per-connection CA certificate (encrypted) |
| AI ("Ask AI") | Built and tested with a fake model; not yet evaluated against the real `qwen2.5:7b` | Run the §47 evaluation dataset on a machine with Ollama and the model pulled |
| ABAC row rules | e.g. "analyst only sees country = Morocco" impossible | Row predicates in the permission engine ("coming soon") |
| Custom roles | Only the five built-in roles | Roles stored in the database |
| Exports | Records (CSV/Excel) and user history; no PDF | PDF reports |
| API keys / webhooks | Embed keys only | General scoped API keys, signed webhooks |
| Messenger | Polling, not real-time | WebSocket / SSE push |
| Plan limits | Pricing page lists limits (projects, members, audit retention) that are **not enforced** in code | Plans + limits + billing (Phase 7) |
| Audit retention | Kept forever | Retention per plan, scheduled purge |
| Invoicing | Embed usage per company and a CSV exist; invoices are prepared by hand | Plan prices + automatic invoices (e.g. Stripe), usage-based embed billing |
| AI safety | Keyword/regex classifier (en/fr/ar): misses paraphrases, can over-flag | Add a small local moderation model; evaluate with a labelled dataset |
| AI history purge | Runs when someone asks a question | Scheduled job (with the audit purge) |
| Documents (GED) | Files stored in PostgreSQL (10 MB each); no versions, previews or antivirus scan | Object storage (S3-compatible), versions, previews, ClamAV scan, quotas per plan |
| Company alerts | Email + in-app banner; no SMS / push | Optional SMS or mobile push for critical alerts |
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

**Available.** Settings → *Embed in your app*: embed keys (role, tables, allowed sites),
one-time tokens minted by the customer's server, an origin-checked iframe session,
preview inside AAP, and `embed.js` to mount the panel. Full guide and security model:
[`EMBEDDING.md`](EMBEDDING.md).

Still to do:

- Production web server must send the frame headers (nginx example in the guide).
- Single sign-on (OIDC/SAML) as an alternative to minted tokens.
- White-label theming (logo, colors) beyond light/dark; custom domain
  (`admin.customer.com`).
- React SDK / web components on top of the embed API.
- Self-hosted deployment for Enterprise.

## 6. Open product decisions

- Should the platform developer also soft-delete users (today: super admin only)?
- Messenger real-time push vs. polling.
- Which database adapter comes after PostgreSQL.
- Pricing, currency and plan limits (section 4).
- Embedding: SSO or white-label first (section 5).
- Who reads flagged AI conversations besides the super admin (e.g. a dedicated safety
  role), and the crisis-line numbers to show per country in the support message.
- Embed pricing: per active key, per session, or per visitor (the usage report has all three).
