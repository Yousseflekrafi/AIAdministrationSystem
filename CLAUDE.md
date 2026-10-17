# AAP — notes for coding agents

- `docs/SPECIFICATION.md` is the source of truth; `docs/ROADMAP.md` tracks phase status.
  Update the roadmap at the end of each phase and never mark untested work as done.
- Golden rule: the backend permission engine is the final authority. The LLM only
  produces a `StructuredIntent` (`backend/app/ai/intent.py`) and never sees credentials,
  hidden columns or forbidden resources.
- Build phase by phase (spec §54): implement → test → verify → fix → document.
- `docs/ROLES.md` is the confirmed role matrix (customer roles and platform staff).
  Customer data access always goes through `app/permissions/engine.py` →
  `app/queries/planner.py` → `app/queries/validator.py` → `app/queries/executor.py`.
- Records, export and Ask AI endpoints are router factories over a `DataContext`
  (`app/records/context.py`): members and embedded visitors (`app/embed/`) share one
  code path. Add data features there, never as a separate path for embeds.

## Commands

- Backend (from `backend/`): `uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest`
  (pytest needs PostgreSQL; see `docs/DEVELOPMENT.md`).
- Frontend (from `frontend/`): `npm run lint && npm run format:check && npm run typecheck && npm test && npm run build`
- Stack: `docker compose up`; E2E (from `e2e/`): `npx playwright test`.

## Conventions

- Errors: raise `AppError` subclasses (`app/core/exceptions.py`); the envelope carries a request ID.
- Tenant-scoped routes go through `get_org_context` / `get_project_context`; other tenants get 404.
- State changes call `record_audit`. Never log or return secrets.
- Model changes need an Alembic migration (a test enforces it).
- UI strings go in all three locale files (en/fr/ar); use logical CSS utilities for RTL.
- Add tests with every new security boundary.
