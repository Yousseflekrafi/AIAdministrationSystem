#!/usr/bin/env bash
# Deploy or update AAP on this server: pull the code, back up the database, build,
# migrate, restart, and check health. Safe to run again at any time.
#
#   ./scripts/deploy.sh            # deploy the current branch
#   ./scripts/deploy.sh --no-pull  # deploy the code as it is on disk
set -euo pipefail

cd "$(dirname "$0")/.."
ENV_FILE=.env.prod
COMPOSE=(docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml)

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[ -f "$ENV_FILE" ] || fail "$ENV_FILE is missing. Run: cp .env.prod.example .env.prod, then fill it in."
grep -qE '^[A-Z_]+=<' "$ENV_FILE" && fail "$ENV_FILE still has <placeholders>. Fill in every value first."
grep -qE '^DOMAIN=aap\.example\.com$' "$ENV_FILE" && fail "Set DOMAIN in $ENV_FILE to your own domain."
chmod 600 "$ENV_FILE"
command -v docker >/dev/null || fail "Docker is not installed (see beforeDeploy.md, step A3)."

if [ "${1:-}" != "--no-pull" ] && [ -d .git ]; then
  say "Pulling the latest code"
  git pull --ff-only
fi

say "Checking the configuration"
"${COMPOSE[@]}" config --quiet

if "${COMPOSE[@]}" ps --status running --services 2>/dev/null | grep -qx postgres; then
  say "Backing up the database before updating"
  ./scripts/backup.sh
fi

say "Building images"
"${COMPOSE[@]}" build --pull

say "Starting the database and Redis"
"${COMPOSE[@]}" up -d --wait postgres redis

say "Applying database migrations"
"${COMPOSE[@]}" run --rm backend alembic upgrade head

say "Starting AAP"
"${COMPOSE[@]}" up -d --wait --remove-orphans

say "Checking health"
DOMAIN=$(grep -E '^DOMAIN=' "$ENV_FILE" | cut -d= -f2- | cut -d, -f1 | tr -d ' ')
for i in $(seq 1 30); do
  if curl -fsS "https://$DOMAIN/api/v1/health/ready" >/dev/null 2>&1; then
    printf '\033[1;32m✓ AAP is up: https://%s\033[0m\n' "$DOMAIN"
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 2
done
"${COMPOSE[@]}" ps
fail "https://$DOMAIN/api/v1/health/ready does not answer yet. Check: ${COMPOSE[*]} logs backend caddy"
