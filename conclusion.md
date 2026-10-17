# AAP — where we are and what comes next

*Updated 17 October 2026 (evening). Branch: `claude/eager-newton-ayivwb`.*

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
| 2 | Database connections, schema discovery, resource configuration | ✅ done (PostgreSQL, MySQL / MariaDB) |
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

The AI runs on **your** machine (Ollama). I cannot run the real model in my build
environment, so the app now tells you exactly what is wrong:

**Back office → System → "AI model"** shows:
- whether Ollama answers, and its version;
- whether the model (`qwen2.5:7b`) is downloaded and loaded in memory;
- a **"Run a test question"** button, which asks the model a real question about a
  made-up table and shows how long it took. If it fails, it shows the exact cause and
  what to do;
- a **"Download qwen2.5:7b"** button (with progress) when the model is missing.

| What you see | What to do |
|---|---|
| "Ollama server not reachable" | `docker compose up -d ollama`, then `docker compose ps` |
| "Model … is not installed" | the **Download** button, or `docker compose up ollama-init` |
| "No answer in time" | the PC is too slow for a 7B model: set `OLLAMA_MODEL=qwen2.5:3b` (or `1.5b`) in `.env` and restart the backend; with an NVIDIA GPU, enable the GPU block in `docker-compose.yml`; or raise `OLLAMA_TIMEOUT_SECONDS` |
| "Wrong format" | try again or another model; the log shows which field was wrong |

**Also fixed:**
- The output schema sent to Ollama is lighter, so CPU decoding is much faster.
- The context window is set to 8,192 tokens, so tables with many columns are no
  longer cut off.
- The system prompt now includes worked examples.
- The model stays loaded for 30 minutes after each question.
- The timeout is 120 seconds.

Questions are free text. The suggested chips are only shortcuts.

---

## 4. Done since the first version of this file

- **Clickable details on every chart, for every role.** Each event shows its name, the
  target by name (connection, table, user…) and, for failures, what happened and what
  to do. Bars and days open the matching records.
- **GED.** Companies get Documents (their own AI conversations, plus shared files with
  folders, tags and search). The super admin gets an Archive (archived inbox, resolved
  alerts, closed AI reviews, platform files and monthly billing reports).
- **MySQL / MariaDB connections**, tested end to end against a real MariaDB server and
  in CI. MongoDB is shown as "coming soon".
- **AI answers in words.** A coloured summary card with highlighted numbers and an
  ordered list, plus a Text / Table-or-Chart switch.
- **Customer reviews on the home page**, written by company owners and admins and
  approved by the super admin. They are never invented.

## 5. Plan — what comes next

1. Real-model evaluation: run the question set against `qwen2.5:7b` on a machine with
   Ollama and tune the prompt on the failures (needs your machine or a server).
2. Row-level rules (ABAC), e.g. "this analyst only sees country = Morocco".
3. Custom roles stored in the database.
4. Plans, enforced limits and automatic invoices (Stripe), building on the usage
   reports and the archive.
5. Documents: versions, previews, antivirus scan, object storage.
6. Real-time messenger (WebSocket), PDF export, general API keys and webhooks.
7. SQL Server, then MongoDB (MongoDB needs a document model, not the SQL planner).
8. Phase 7 — production readiness: load and security tests, monitoring of AAP itself,
   backups, a deployment guide, a secret manager.

### Decisions waiting for you
- The **project name** (nothing is renamed until you choose).
- Prices, currency and plan limits; embed pricing (per key, per session or per visitor).
- Crisis-line numbers to show per country in the AI support message.

---

*Detailed documents: `docs/ROADMAP.md` (status), `docs/SECURITY.md` (security model),
`docs/ROLES.md` (who can do what), `docs/FUTURE.md` (limitations and open decisions),
`docs/EMBEDDING.md` (embedding).*
