# syntax=docker/dockerfile:1
# Overridable so builds can use an internal mirror or a base image with a corporate CA.
ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE} AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir "uv>=0.8,<1"

WORKDIR /app
RUN groupadd --system aap && useradd --system --gid aap --home /app aap

COPY pyproject.toml uv.lock ./

# ---- development image (includes test/lint tooling, code mounted as a volume) ----
FROM base AS development
RUN uv sync --frozen --no-install-project
COPY . .
USER aap
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && if [ \"$SEED_DEMO_DATA\" = true ]; then python -m app.seed || echo 'Seed skipped'; fi && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"]

# ---- production image ----
FROM base AS production
RUN uv sync --frozen --no-install-project --no-dev
COPY . .
USER aap
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--workers", "2"]
