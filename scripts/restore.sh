#!/usr/bin/env bash
# Restore AAP's database from a backup made by scripts/backup.sh.
# The current data is REPLACED. The backend is stopped during the restore.
#
#   ./scripts/restore.sh /opt/aap/backups/aap-20261020-030000.dump
#
# Use the same CREDENTIALS_ENCRYPTION_KEYS as when the backup was made, or saved
# customer connections can't be decrypted.
set -euo pipefail

cd "$(dirname "$0")/.."
ENV_FILE=.env.prod
FILE=${1:-}
[ -f "$FILE" ] || { echo "Usage: $0 <backup.dump>" >&2; exit 1; }
get() { grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2-; }
DB_USER=$(get POSTGRES_USER); DB_USER=${DB_USER:-aap}
DB_NAME=$(get POSTGRES_DB); DB_NAME=${DB_NAME:-aap}
COMPOSE=(docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml)

read -r -p "This replaces all current AAP data with $FILE. Type 'restore' to continue: " answer
[ "$answer" = "restore" ] || { echo "Cancelled."; exit 1; }

"${COMPOSE[@]}" stop backend frontend
"${COMPOSE[@]}" exec -T postgres pg_restore -U "$DB_USER" -d "$DB_NAME" --clean --if-exists --no-owner < "$FILE"
"${COMPOSE[@]}" run --rm backend alembic upgrade head
"${COMPOSE[@]}" up -d --wait
echo "Restored from $FILE."
