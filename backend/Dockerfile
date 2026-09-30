# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv

WORKDIR /app
RUN groupadd --system aap && useradd --system --gid aap --home /app aap

COPY pyproject.toml uv.lock ./

# ---- development image (includes test/lint tooling, code mounted as a volume) ----
FROM base AS development
RUN uv sync --frozen --no-install-project
COPY . .
USER aap
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"]

# ---- production image ----
FROM base AS production
RUN uv sync --frozen --no-install-project --no-dev
COPY . .
USER aap
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--workers", "2"]
