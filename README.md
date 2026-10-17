# AAP — AI Administration Platform

> Connect your database. Define what your team can access and do. AAP builds the
> administration layer for you.

AAP turns an existing PostgreSQL database into a configurable, secure administration
interface with natural-language interaction. **The customer defines the boundaries;
AI operates inside them.** The backend permission engine, never the LLM, is the
security authority.

- Specification (source of truth): [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md)
- Status and roadmap: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- Limitations, production checklist and open decisions: [`docs/FUTURE.md`](docs/FUTURE.md)
- Embedding AAP in your own application: [`docs/EMBEDDING.md`](docs/EMBEDDING.md)
- Architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- Security model: [`docs/SECURITY.md`](docs/SECURITY.md)
- Development guide: [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)

## Current status

Phases 0–3 are implemented and tested: authentication, organizations, projects,
PostgreSQL connections, schema introspection, resource configuration, the generated
admin panel (tables, filters, forms, CRUD, bulk delete), the permission engine with
sensitive-column masking, company monitoring, and the platform back office. The AI
query pipeline (Phase 5) is next. Sections of the UI for later phases are visibly
marked "Coming soon".

- Roles and what each one sees: [`docs/ROLES.md`](docs/ROLES.md)

## Quick start

```bash
docker compose up
```

Then open http://localhost:5173 and sign in with a seeded account (for example
`owner@acme.example.com` / `Demo-Password-2026!` — all accounts are in
[`docs/ROLES.md`](docs/ROLES.md)), or create your own. Verification emails arrive in
Mailpit at http://localhost:8025.

## Stack

React · TypeScript · Vite · TanStack Query · Zustand · Tailwind CSS · Radix/shadcn-style
components · i18next (en/fr/ar, RTL) — FastAPI · SQLAlchemy 2 (async) · Alembic ·
Pydantic · PostgreSQL · Redis — Ollama (local models, behind a provider abstraction) —
Docker Compose.

## Repository layout

```
backend/    FastAPI application, Alembic migrations, pytest suite
frontend/   React application, Vitest suite
e2e/        Playwright end-to-end tests (run against the Compose stack)
infra/      Demo customer database schema, seed data and least-privilege role
docs/       Specification, roadmap, architecture, security, development guide
```

Common tasks: `make help`.
