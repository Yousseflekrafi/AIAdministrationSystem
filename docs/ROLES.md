# Roles and permissions

Confirmed with the product owner on 2026-10-14. Enforced by the backend: the UI only
hides what the API would refuse anyway. Every row below has an automated test
(`backend/tests/test_rbac.py`, `test_permission_engine.py`, `test_resources.py`,
`test_records.py`, `test_monitoring.py`, `test_platform_admin.py`, `e2e/tests/roles.spec.ts`).

## 1. Platform staff (the AAP back office)

Platform roles are a flag on the user (`users.platform_role`), separate from any
customer organization. The back office lives at `/admin`.

| Back office section | Super admin | Platform developer |
|---|:-:|:-:|
| Overview: totals, sign-ups, unhealthy connections, failures, service health | ✓ | ✓ |
| Organizations: every company with owner, members, projects, connections, status | ✓ | ✓ |
| Organization detail: members, projects, connection metadata and health, activity | ✓ | ✓ |
| Track a connection (run a health check with its stored credentials) | ✓ | ✓ |
| Suspend / reactivate an organization | ✓ | — |
| Users: list, status, verification, last sign-in | ✓ | ✓ |
| User history: detail, companies, 30-day activity chart, full event history with date/time, status and action filters | ✓ | ✓ |
| Export a user's history (Excel or CSV): everything matching the filters, or only ticked rows | ✓ | ✓ |
| Deactivate / reactivate a user, sign them out everywhere | ✓ | — |
| Soft delete / restore a user (hidden and signed out, history kept; blocked for a company's only owner) | ✓ | — |
| Global audit & security log | ✓ | ✓ |
| System: environment, services, AI model, rate limits | ✓ | ✓ |
| Sign-ups / sign-ins drill-down: click a day → who, their companies and roles, link to details | ✓ | ✓ |
| Inbox: public contact-form messages, dashboard, reply by email, archive | ✓ | — |
| Failed / denied drill-down: click a day → each event with action, reason, company, project, user, IP, request ID | ✓ | ✓ |
| Connection health drill-down: click a status → each connection with company, project, host/database, tables served, last error, owner | ✓ | ✓ |
| Alert a company (email + in-app banner to owners / technical team / everyone) and resolve alerts | ✓ | — |
| Message a company owner from the back office (support conversation) | ✓ | — |
| AI conversations: every Ask AI question, safety flags, threads, review (reviewed / dismissed / escalated) | ✓ | — |
| Embeds & billing: every company's embed keys, monthly usage per company, CSV for invoicing | ✓ | — |
| Archive (GED): archived inbox messages, resolved alerts, closed AI reviews, platform files (contracts, invoices, billing reports) linked to a company | ✓ | — |
| Reviews: approve or reject customer reviews before they appear on the home page | ✓ | — |
| AI model diagnostics (status) | ✓ | ✓ |
| AI model test question and model download | ✓ | — |

**Reviews:** company owners and admins can write one review of AAP per company
(Account page); it is public only after super admin approval, and editing it sends it
back to moderation.

**Documents (GED) for customers:** every member sees "My AI conversations" — only
their own questions, never colleagues' (owners included) — and can download one as
Markdown. Shared files: all roles read and download; owner, admin, developer and
analyst upload; the uploader or an owner/admin edits and deletes.

Customers see active alerts addressed to their role as a banner at the top of the app
(owners: owner alerts; owners, admins and developers: technical alerts; everyone: company
alerts). A connection that was healthy and starts failing raises a technical alert
automatically, and it resolves itself when the connection recovers.

What platform staff **never** see: database usernames or passwords (encrypted or not),
and customer data rows. AI conversation review shows questions and a one-line outcome
summary, never the rows that were returned. The back-office module does not import the records layer at
all, and staff are not members of customer organizations. Staff accounts cannot be
deactivated from the back office.

## 1b. Messenger

Private 1:1 chats. The server decides who can talk to whom and re-checks it on every
message (a chat closes if, say, the owner loses the owner role). Platform staff can't
read company chats; message bodies are never logged or audited.

| Conversation | Who | Look |
|---|---|---|
| Platform team | super admin ↔ platform developer (or another super admin); two platform developers cannot chat | primary (indigo) tint |
| Support | super admin ↔ owner of a company, scoped to that company; works while the company is suspended | amber tint |
| Company | any two members of the same active company | neutral |

Members other than the owner cannot reach platform staff; platform developers cannot
reach customers. Messages: 1–4,000 characters, 30 per minute per user. Refresh is
by polling (every 4 s in an open chat) for now.

## 2. Customer roles — platform pages and actions

| Capability | Owner | Admin | Developer | Analyst | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| See organization, projects, members | ✓ | ✓ | ✓ | ✓ | ✓ |
| Rename organization | ✓ | ✓ | — | — | — |
| Delete organization | ✓ | — | — | — | — |
| Add / remove members, change roles | ✓ | ✓ (below admin) | — | — | — |
| Create / edit project | ✓ | ✓ | ✓ | — | — |
| Delete project | ✓ | ✓ | — | — | — |
| Database connections: add, test, edit, delete | ✓ | ✓ | ✓ | — | — |
| See connection details (host, database, user — never the password) | ✓ | ✓ | ✓ | — | — |
| Read the database structure | ✓ | ✓ | ✓ | — | — |
| Configure tables, columns, operations | ✓ | ✓ | ✓ | — | — |
| Monitoring: connection health, failures, security events (own company only) | ✓ | ✓ | ✓ | — | — |
| Audit logs (own company only) | ✓ | ✓ | ✓ | — | — |
| Team activity feed (all company events) | ✓ | ✓ | ✓ | — | — |
| Recent data changes on readable tables, live table cards, analytics | ✓ | ✓ | ✓ | ✓ | ✓ |
| Embed keys: create (role ≤ own), preview, revoke | ✓ | ✓ | — | — | — |

## 3. Customer roles — data in the generated tables

A role's rights are always capped by the table's configuration: if `users` allows only
GET and PUT, nobody can delete users, not even the owner.

| Data action | Owner | Admin | Developer | Analyst | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| Read rows (search, filter, sort, pages) | ✓ | ✓ | ✓ | ✓ | ✓ |
| Create a row (POST) | ✓ | ✓ | ✓ | — | — |
| Edit editable columns (PUT) | ✓ | ✓ | ✓ | — | — |
| Delete a row (DELETE, confirmation dialog) | ✓ | ✓ | — | — | — |
| Bulk delete (preview + type `DELETE`) | ✓ | ✓ | — | — | — |
| Sensitive columns | shown | shown | shown | masked (`j***@example.com`) | masked |
| Filter / sort / search on sensitive columns | ✓ | ✓ | ✓ | — | — |
| Hidden columns | never sent to anyone | | | | |
| Export (CSV / Excel, current filters) | ✓ | ✓ | ✓ | ✓ | — |
| Ask AI | reads with the same rights as above; changes come back as a prefilled form to confirm, only if the role may make them | | | | |
| Sum / average / min / max in Analytics | ✓ | ✓ | ✓ | ✓ (not on masked columns) | ✓ (not on masked columns) |
| Row-level restrictions (ABAC, e.g. `country = Morocco`) | coming soon | | | | |

Embedded visitors (see [`EMBEDDING.md`](EMBEDDING.md)) get exactly the rights of the role
chosen on the embed key (its column above), limited to that key's tables.

### Demo database (seeded)

| Table | Owner / Admin | Developer | Analyst | Viewer |
|---|---|---|---|---|
| users (GET, PUT) | read, edit name/plan/status | read, edit | read, email masked | read, email masked |
| orders (GET) | read | read | read | read |
| products (GET, POST, PUT, DELETE) | read, create, edit, delete | read, create, edit | read | read |
| payments | not configured → invisible | | | |
| internal_logs | not configured → invisible | | | |

## 4. Development accounts

`docker compose up` runs the idempotent seed (`python -m app.seed`, or `make seed`).
It refuses to run when `ENVIRONMENT=production`. All accounts use `SEED_PASSWORD`
(default `Demo-Password-2026!`).

| Email | Role | Organization |
|---|---|---|
| superadmin@aap.example.com | Super admin | — (back office) |
| platform-dev@aap.example.com | Platform developer | — (back office) |
| owner@acme.example.com | Owner | Acme — project "Back office" on the demo database |
| admin@acme.example.com | Admin | Acme |
| developer@acme.example.com | Developer | Acme |
| analyst@acme.example.com | Analyst | Acme |
| viewer@acme.example.com | Viewer | Acme |
| owner@globex.example.com | Owner | Globex (isolation demo) |

Emails use `example.com` subdomains because reserved TLDs such as `.test` and
`.local` are rejected by email validation.
