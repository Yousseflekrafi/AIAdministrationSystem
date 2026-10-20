# AAP — AI Administration Platform

> Connect your database. Choose what your team may see and do. AAP builds the admin
> panel, the charts and an AI assistant for you, and stays inside your rules.

AAP turns a company's existing **PostgreSQL** or **MySQL / MariaDB** database into a
secure administration interface. The company decides which tables, columns and actions
each role can use. AAP then generates the tables, forms, filters, charts and exports,
plus an **Ask AI** assistant that answers questions in plain language (English, French
or Arabic).

**The golden rule:** the backend permission engine is the final authority, never the
AI. The AI only turns a question into a structured request. The backend checks it,
builds safe SQL, applies masking and audits the result. The AI never sees database
passwords, hidden columns or forbidden tables.

---

## Contents

1. [What AAP does](#1-what-aap-does)
2. [Who uses it: roles](#2-who-uses-it-roles)
3. [How it works](#3-how-it-works)
4. [Run it on your computer](#4-run-it-on-your-computer)
5. [Step by step: company owner](#5-step-by-step-company-owner)
6. [Step by step: super admin](#6-step-by-step-super-admin)
7. [Stack and repository layout](#7-stack-and-repository-layout)
8. [Development commands](#8-development-commands)
9. [Deployment](#9-deployment)
10. [Documentation](#10-documentation)

---

## 1. What AAP does

| Area | What you get |
|---|---|
| **Connections** | PostgreSQL and MySQL / MariaDB (MongoDB coming soon). Passwords are encrypted and never sent to the browser, the AI or the logs. Health checks and protection against requests to internal addresses (SSRF). |
| **Generated admin panel** | For every table you enable: paging, sorting, search, typed filters, create, edit, delete, bulk delete with a preview, and CSV / Excel export. |
| **Column control** | Each column can be visible, hidden, editable, filterable or **masked** (e.g. `j***@mail.com`), per role. |
| **Alive dashboards** | Record counts, 14-day trends, items needing attention, an activity feed and an Analytics page (group by, count / sum / avg / min / max). Every chart is clickable and shows the events behind it. |
| **Ask AI** | Free-text questions, from the sidebar or inside any table. Answers arrive as a coloured summary in words, a table or a chart. Changes are only *proposed*: they open the normal form for a person to confirm. Runs on a hosted AI provider (**Groq**, **Anthropic** or any OpenAI-compatible API) with just an API key, or on a local model (Ollama) in private mode. The model never receives data rows or credentials. |
| **AI safety** | Questions are checked for self-harm, violence, prompt injection, password requests, SQL injection and abuse in 3 languages. Flagged questions go to the super admin for review. |
| **Documents (GED)** | Each user's AI conversations, plus shared files with folders, tags and search. |
| **Security** | Monitoring, a full audit log (field names only, never values), denials recorded, sessions per device, rate limits. |
| **Embedding** | Put AAP tables and Ask AI inside your own application with embed keys and one-time tokens (`docs/EMBEDDING.md`). |
| **Team** | Five roles, a messenger with the platform support team and in-app alerts. |
| **Back office** | The platform's own super admin space: companies, users, health, the contact inbox, AI review, embed billing, reviews, archive and system diagnostics. |
| **Public website** | Home, how it works, pricing, trust, contact, terms and privacy, plus customer reviews approved by the super admin. |
| **Languages** | English, French and Arabic (right to left), light and dark themes, a `Ctrl+K` command palette. |

---

## 2. Who uses it: roles

**Company roles** (inside one organization; full matrix in [`docs/ROLES.md`](docs/ROLES.md)):

| Role | Typical person | Can do |
|---|---|---|
| **Owner** | Founder or manager | Everything, including billing, deleting the organization and managing owners |
| **Admin** | IT manager | Manage the team, connections, tables, permissions and embed keys |
| **Developer** | Technical staff | Configure connections and tables, read and write data |
| **Analyst** | Business analyst | Read data, analytics, export and Ask AI |
| **Viewer** | Anyone else | Read the data they were given |

**Platform staff** (the people who run AAP itself):

| Role | Can do |
|---|---|
| **Super admin** | The whole back office: companies, users, alerts, inbox, AI review, billing, reviews, archive |
| **Platform developer** | Read-only health, logs, monitoring and security events |

Platform staff **never** see customer data rows or customer database passwords. They
only see metadata: names, counts, health and audit events.

---

## 3. How it works

```
 Browser (React)  ──HTTPS──▶  nginx  ──/api──▶  FastAPI backend ──▶ AAP database (PostgreSQL)
                                                     │  │  └──────▶ Redis (rate limits, cache)
                                                     │  └─────────▶ AI provider (Groq / Anthropic / OpenAI, or local Ollama)
                                                     ▼
                     Customer database (PostgreSQL / MySQL), through:
        permission engine → query planner → SQL validator → executor
```

Every data request, from a table, an export, Ask AI or an embed, follows the same path:

1. The **permission engine** checks the role: may this person read or write this
   table, and which columns?
2. The **planner** builds parameterised SQL with only the allowed columns.
3. The **validator** rejects anything unsafe (only one statement, known tables only).
4. The **executor** runs it with a timeout, masks sensitive columns and writes the
   audit log.

For Ask AI, the model only receives the names of the tables and columns this user may
use. It returns a `StructuredIntent` (never SQL), and the four steps above run as
usual.

---

## 4. Run it on your computer

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker
Engine and Compose) and about 4 GB of free RAM.

For Ask AI, get a free API key at https://console.groq.com (or use Anthropic or
OpenAI) and put it in a `.env` file at the root of the project:

```bash
git clone <this repository> aap
cd aap
cp .env.example .env
# edit .env:  LLM_PROVIDER=groq   and   LLM_API_KEY=<your key>
docker compose up
```

Everything else works without a key; only Ask AI needs it. The first start takes a few
minutes while the images build. Then open:

| URL | What |
|---|---|
| http://localhost:5173 | The app (public website, `/app` for companies, `/admin` for the back office) |
| http://localhost:8025 | Mailpit: every email the app sends (verification, alerts, replies) |
| http://localhost:8000/api/docs | API documentation (development only) |

**Demo accounts** (password `Demo-Password-2026!`):

| Email | Role |
|---|---|
| `superadmin@aap.example.com` | Super admin (back office) |
| `platform-dev@aap.example.com` | Platform developer |
| `owner@acme.example.com` | Owner of the demo company Acme |
| `admin@`, `developer@`, `analyst@`, `viewer@acme.example.com` | The other Acme roles |
| `owner@globex.example.com` | Owner of a second company (to see tenant isolation) |

Acme is already connected to a demo customer database with about 12,000 users, orders
and products.

> **AI not answering?** Go to **Back office → System → AI model** and press "Run a
> test question". It says exactly what's wrong (missing or rejected key, unknown model,
> rate limit…) and what to do.
>
> **Private mode (AI on your own machine, ~6 GB RAM):** set `LLM_PROVIDER=ollama` in
> `.env`, then run `docker compose --profile ollama up`.

---

## 5. Step by step: company owner

This is the path a new company follows, from sign-up to a working admin panel.

### Step 1: Create your account
1. Open the website and click **Get started** (or go to `/auth/register`).
2. Enter your name, email and a strong password.
3. Confirm your email with the link you receive. Locally, it arrives in Mailpit.

### Step 2: Create your organization
On your first sign-in, the onboarding screen asks for your **company name**. You become
its **owner**.

### Step 3: Create a project
**Projects → New project.** A project groups one database and its configuration (for
example "Production shop" or "CRM").

### Step 4: Connect your database
Inside the project: **Add connection**.
1. Choose **PostgreSQL** or **MySQL / MariaDB**.
2. Enter the host, port, database name, user and password.
   - Use a **dedicated, least-privilege database user**: read-only if you only want to
     read, with `INSERT/UPDATE/DELETE` only on the tables you want editable.
   - The database must be reachable from the AAP server (open the firewall for the
     AAP server's IP address).
3. **Save**, then click **Test** on the connection card. The password is encrypted and
   never shown again.

### Step 5: Choose your tables and columns
In the project, click **Add resource**. AAP reads the database schema and lists every
table (with its approximate row count). For each table you want in AAP:
1. Choose the table and give it a display name ("Customers").
2. Choose the **allowed operations**: read, create, update, delete. Roles can never go
   beyond these: developers cannot delete, and analysts and viewers only read.
3. For each column, choose: visible, editable, filterable, or **masked** (emails,
   phones, IBANs…).

Anything you don't add does not exist for your users or for the AI.

### Step 6: Invite your team
**Settings → Team.** Your colleague first creates an AAP account (Step 1). Then you add
them by email and pick their role (admin, developer, analyst or viewer). You can change
or remove roles at any time.

### Step 7: Use the data
- **Data:** open a table, then filter, sort, search, edit, bulk delete or export it.
  The cards at the top show trends and items needing attention.
- **Overview and Analytics:** KPIs and charts. Click any bar or point to see the
  records or events behind it.
- **Ask AI:** type any question, e.g. *"How many orders per month this year?"* or
  *"Customers in Casablanca who signed up last week"*. You get a summary in words, with
  a switch to show a table or chart. If you ask for a change, AAP opens a pre-filled
  form that you confirm yourself.

### Step 8: Keep an eye on security
- **Security → Monitoring:** sign-ins, failures, denied actions and connection health.
- **Security → Audit logs:** who did what, when, from which IP address, with a request
  ID.
- **Alerts:** if a connection breaks, or the platform sends a notice, a banner appears
  and the owners get an email.

### Step 9 (optional): More
- **Documents:** your AI conversations and shared files.
- **Settings → Embed in your app:** create an embed key, allow your website's domain
  and paste the snippet (see [`docs/EMBEDDING.md`](docs/EMBEDDING.md)).
- **Messages:** chat with the AAP support team.
- **Settings → Account → Review AAP:** leave a review for the public website (shown
  after the super admin approves it).

---

## 6. Step by step: super admin

The super admin runs the platform. Sign in, then open **`/admin`** (the "Back office"
link appears in the user menu).

### Step 1: Get a super admin account
- **Locally:** use `superadmin@aap.example.com`.
- **In production:** the demo seed never runs. Create a normal account on the website,
  then promote it once in the database (see
  [`beforeDeploy.md`](beforeDeploy.md#step-7-create-the-first-super-admin)):
  ```sql
  UPDATE users SET platform_role = 'super_admin', email_verified_at = now()
  WHERE email = 'you@yourcompany.com';
  ```

### Step 2: Check platform health every day
**Overview:** sign-ups and sign-ins per day, failed or denied events, and connection
health. Click a day or a bar to see who, which company, what happened and the request
ID.

**System:** the status of the database, Redis and the AI.
- **AI model:** the active provider, whether the API key is accepted (or, for Ollama,
    whether the model is installed and loaded),
  **Run a test question** (shows the time taken and the exact cause of any failure),
  and **Download model**.

### Step 3: Manage companies and users
- **Organizations:** each company's members, projects, connections and health, plus
  its embed keys.
  - **Alert company:** sends an email and an in-app banner to the owners, the
    technical team or everyone.
  - **Message owner:** opens a support chat.
  - Alerts history.
- **Users:** search any user and see their full history. You can deactivate, restore
  or export them.

### Step 4: Answer people
- **Inbox:** messages from the public contact form. Reply by email, then archive.
- **Messages:** support chats with company members.

### Step 5: Review AI safety
**AI conversations:** KPIs and every flagged question (self-harm, injection, abuse…).
Open the thread, then mark it **reviewed**, **dismissed** or **escalated**. For
self-harm, the safety contact (`SAFETY_ALERT_EMAIL`) also receives an email
immediately.

### Step 6: Billing for embeds
**Embeds & billing:** every embed key of every company, with its usage. Choose a month
to see sessions, visitors and actions per company, then:
- **Download CSV**, to build invoices;
- **Save to archive**, to keep the report.

### Step 7: Moderate reviews
**Reviews:** approve or reject customer reviews. Only approved reviews appear on the
home page.

### Step 8: Audit and archive
- **Audit & security:** the platform-wide audit log.
- **Archive:** the archived inbox, resolved alerts, closed AI reviews, monthly billing
  reports and platform files.

---

## 7. Stack and repository layout

**Frontend:** React 19, TypeScript, Vite, TanStack Query, Zustand, Tailwind CSS v4,
Radix / shadcn-style components, ECharts, i18next (en / fr / ar, RTL).

**Backend:** FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2, PostgreSQL 16 (AAP's
own data, including documents), Redis 7, asyncpg / aiomysql for customer databases.

**AI:** a provider abstraction with Groq / OpenAI-compatible APIs, Anthropic, or Ollama
(`qwen2.5:7b`, Apache-2.0) for private mode.

**Tooling:** Docker Compose, uv, ruff, mypy, pytest, Vitest, Playwright, GitHub
Actions.

```
backend/    FastAPI app (app/), Alembic migrations, pytest suite
frontend/   React app (src/), nginx config for production, Vitest suite
e2e/        Playwright end-to-end tests (run against the Compose stack)
infra/      Demo customer database: schema, seed data and least-privilege role
docs/       Specification, roadmap, architecture, security, roles, embedding
```

---

## 8. Development commands

```bash
make help            # every shortcut
make up / make down  # start / stop the stack
make logs            # follow the logs
make migrate         # apply database migrations
make reset           # wipe volumes and start fresh
```

Checks (the same ones CI runs):

```bash
# backend/ (pytest needs PostgreSQL, see docs/DEVELOPMENT.md)
uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest

# frontend/
npm run lint && npm run format:check && npm run typecheck && npm test && npm run build

# e2e/ (with the stack running)
npx playwright test
```

---

## 9. Deployment

Start with [`DEPLOY.md`](DEPLOY.md): the big picture of a production setup on one VPS
(what runs where, why Docker, what Caddy is, the order of the steps, connecting your
domain).

```
your-domain.ma ──HTTPS──▶ VPS: Caddy ──▶ frontend (nginx) ──/api──▶ backend ──▶ postgres + redis
                                                                       └──▶ Groq / Anthropic API, Mailgun
```

Then [`beforeDeploy.md`](beforeDeploy.md) is a beginner-friendly, step-by-step guide with
commands for **Railway**, a **VPS**, **AWS**, **Docker Swarm** and **Kubernetes**. It
covers secrets, HTTPS, migrations, the first super admin, the AI API key, backups and
updates.

---

## 10. Documentation

| Document | Content |
|---|---|
| [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md) | Product specification (source of truth) |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phase status |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components and data flow |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Security model |
| [`docs/ROLES.md`](docs/ROLES.md) | Who can do what |
| [`docs/EMBEDDING.md`](docs/EMBEDDING.md) | Embedding AAP in your app |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Development guide |
| [`docs/FUTURE.md`](docs/FUTURE.md) | Limitations, production checklist, open decisions |
| [`conclusion.md`](conclusion.md) | Summary of what was built and what comes next |
| [`DEPLOY.md`](DEPLOY.md) | Deployment overview: architecture, Docker, Caddy, domain |
| [`beforeDeploy.md`](beforeDeploy.md) | How to deploy, step by step |
