# AAP — where we are and what comes next

*Written 17 October 2026. Branch: `claude/eager-newton-ayivwb`.*

AAP (AI Administration Platform) turns a company's own database into a secure admin
panel in minutes. The company connects its database, picks the tables, columns and
operations its team may use, and AAP generates the tables, forms, charts and an AI
assistant. The backend permission engine stays the final authority. The AI only
proposes a structured request, and every change is audited.

---

## 1. What "Phase 5" means

The work follows the build phases of the specification (`docs/SPECIFICATION.md` §54).
Their status is tracked in `docs/ROADMAP.md`:

| Phase | Topic | Status |
|---|---|---|
| 0 | Project skeleton, Docker stack, CI | ✅ done |
| 1 | Accounts, organizations, projects, roles, audit | ✅ done |
| 2 | Database connections, schema discovery, resource configuration | ✅ done (PostgreSQL) |
| 3 | Generated admin interface (tables, forms, filters, bulk actions) | ✅ done |
| 4 | Security: permission engine, masking, SQL validator, monitoring, back office | 🟡 mostly done |
| **5** | **AI: "Ask AI" in natural language** | 🟡 built and tested; still needs evaluation on the real model |
| 6 | Extensions: charts, exports, messenger, embedding, inbox, billing… | 🟡 mostly done |
| 7 | Production readiness: load and security testing, observability, deployment | ⬜ not started |

**Phase 5 = the AI phase.** Ask AI exists: in the sidebar, inside every table, with
answers as records, charts or change proposals. The "Planned for Phase 5" badge on
the project page was left over from before Phase 5 was built; it is now removed.

---

## 2. What has been built

### Platform foundation
- Sign-up, sign-in, email verification, password reset. Short-lived tokens plus a
  rotating refresh cookie (HttpOnly, with reuse detection) and Argon2id password
  hashing.
- Organizations, members and five roles: owner, admin, developer, analyst, viewer
  (`docs/ROLES.md`). Projects, team management, and a session list per device.
- English, French and Arabic (right-to-left), light and dark themes, a Ctrl+K
  command palette.

### Customer databases
- PostgreSQL connections with encrypted passwords that are never sent to the browser,
  the AI or the logs. Health checks and protection against requests to internal
  addresses (SSRF).
- Schema discovery, and resources configured column by column (visible, editable,
  masked, filterable).
- Generated tables and forms: paging, sorting, search, typed filters, create, edit,
  delete, bulk delete with a preview, and CSV/Excel export.
- Every data request follows the same path: permission engine → planner → SQL
  validator → executor. Changes and denials are audited (field names only, never
  values).

### Alive pages and analytics
- Live resource cards: record count, 14-day sparkline, weekly change, items needing
  attention, last change and who made it.
- Dashboard KPIs, an activity feed, and the Analytics page (group by,
  count/sum/avg/min/max).
- Charts on every page, with a bar/line switch, a table view, light/dark and RTL
  support.

### AI (Phase 5)
- Ask AI in plain language, from the sidebar or inside a table. Questions are **free
  text**: the suggested chips are shortcuts, not required.
- The model (Ollama, `qwen2.5:7b`, running locally) only sees the table and the
  columns this user may use. It returns a validated `StructuredIntent`, never SQL.
- It never changes data on its own: changes are proposals that open the normal form
  for the user to confirm.
- AI history per user, with conversation threads and "ask again"; questions are kept
  for 90 days.
- Safety checks in English, French and Arabic: self-harm, violence, prompt injection,
  requests for passwords, SQL injection, abuse, sexual content.
  - A self-harm question gets a support message and no AI or data query.
  - The safety contact gets an email.
  - The super admin reviews flagged questions on the "AI conversations" page.

### Embedding in the customer's own app
- Embed keys, one-time tokens, an allow-list of sites, a preview and `embed.js`
  (`docs/EMBEDDING.md`).

### Super admin back office
- Overview, organizations, users with full history and export, messages, audit log,
  system status.
- Clickable drill-downs:
  - sign-ups and sign-ins per day → who;
  - failed or denied events per day → what, which company, which user, request ID;
  - connection health → which database, company, tables and error, with "check now".
- Company alerts: email plus an in-app banner, sent to owners, the technical team or
  everyone. An alert is raised automatically when a working connection breaks, and
  resolved when it recovers. "Message owner" opens a support chat.
- Contact inbox: messages from the public website, reply by email, archive.
- Embeds & billing: an email when a company creates an embed key, the list of every
  key with its usage, and monthly usage per company as CSV for invoices.
- AI conversations: KPIs, flagged questions, threads, and review (reviewed /
  dismissed / escalated).

### Public website
- Home, how it works, pricing, why trust us, contact, terms and privacy, in 3
  languages with animations. The privacy policy explains how AI questions are stored.

### Quality
- About 280 backend tests on a real PostgreSQL database, 44 frontend tests, and
  Playwright end-to-end tests.
- Linting, formatting and type checks on both sides. Each security boundary has its
  own tests.

---

## 3. "The AI doesn't answer my questions"

Your Monitoring page shows two kinds of failure:

| What the log says | What it means | What to do |
|---|---|---|
| `model_unavailable` | AAP could not get an answer from Ollama: the model is not downloaded, Ollama is not running, or the answer took longer than the 60-second limit. That limit is easy to hit on a CPU-only PC, because the first question has to load a ~5 GB model into memory. | Run `docker compose up ollama-init` once to download the model, check `docker compose ps` shows `ollama` healthy, then ask again. |
| `invalid_output` | The model answered, but its answer did not match the format AAP accepts, even after one automatic retry. | Rephrase more simply ("how many orders per status?"). Smaller or quantized models do this more often. |

**Fixed today:**
- The timeout is now **120 s** (`OLLAMA_TIMEOUT_SECONDS`).
- The model **stays loaded for 30 minutes** between questions (`OLLAMA_KEEP_ALIVE`),
  so only the first question is slow.
- The log now records the **exact cause**: `timeout`, `unreachable`,
  `model_not_found`, `bad_response`, or which field of the answer was invalid.
- The person asking now sees a clear message ("the model is loading, try again in a
  minute", "the model is not installed…") instead of a generic error.

**Still to do:** run the evaluation set (spec §47) against the real `qwen2.5:7b` and
tune the prompt on the questions that fail. It could not be done here because the
build environment cannot run the real model.

---

## 4. Plan — what comes next, in order

### Next (in progress)
1. **Clickable details on every chart, for every role.**
   - Customer dashboard: new records → the records of that day; activity → events of
     that day; data changes → which records changed; team by role → the members.
   - Monitoring: security events and top problems.
   - Audit log, analytics explorer.
   - Back office: organization and user activity, inbox per day and topic, AI
     questions per day.
   - Each event will show names and a plain-language explanation with what to do,
     instead of IDs and codes.
2. **GED — electronic document management.**
   - *Companies (all roles):* a Documents area with the user's own AI conversations
     (open, read, download) and shared files (upload, folders, tags, search,
     download). Viewers read only; uploaders, owners and admins can delete. Every
     action is audited.
   - *Super admin:* an Archive with archived inbox messages (archiving moves them out
     of the inbox; restore brings them back), resolved alerts, closed AI reviews,
     monthly billing reports, and platform files (contracts, invoices) linked to a
     company.
3. **MySQL / MariaDB support.** When adding a connection: choose PostgreSQL or MySQL
   (MongoDB shown as "coming soon"). This needs a MySQL driver, MySQL schema
   discovery, the planner and validator checked for the MySQL dialect, and the demo
   and tests run on MySQL too. It will only be offered once it is tested end to end.
4. **Reviews on the home page.** A "What our customers say" section with ratings, fed
   by a review form for signed-in company owners. Reviews are moderated by the super
   admin before they appear, never invented.

### After that
5. AI evaluation on the real model, with prompt tuning; optional GPU setting.
6. Row-level rules (ABAC), e.g. "this analyst only sees country = Morocco".
7. Custom roles stored in the database.
8. Plans, enforced limits and automatic invoices (e.g. Stripe), building on the usage
   reports.
9. Real-time messenger (WebSocket) instead of polling; PDF export; general API keys
   and webhooks.
10. Phase 7 — production readiness: load and security tests, monitoring of AAP itself,
    backups, a deployment guide, a secret manager.

### Decisions waiting for you
- The **project name** (lists were proposed; nothing is renamed until you choose).
- Prices, currency and plan limits on the pricing page.
- Embed pricing: per key, per session or per visitor.
- Crisis-line numbers to show per country in the AI support message.

---

*Detailed documents: `docs/ROADMAP.md` (status), `docs/SECURITY.md` (security model),
`docs/ROLES.md` (who can do what), `docs/FUTURE.md` (limitations and open decisions),
`docs/EMBEDDING.md` (embedding).*
