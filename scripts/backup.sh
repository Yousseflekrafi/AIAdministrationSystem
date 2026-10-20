#!/usr/bin/env bash
# Back up AAP's database (accounts, companies, settings, audit log, encrypted connection
# passwords and uploaded documents) to BACKUP_DIR, keep BACKUP_KEEP_DAYS days, and copy
# it off the server with rclone when BACKUP_RCLONE_REMOTE is set.
#
#   ./scripts/backup.sh
#   crontab: 0 3 * * * /opt/aap/app/scripts/backup.sh >> /opt/aap/backups/backup.log 2>&1
set -euo pipefail

cd "$(dirname "$0")/.."
ENV_FILE=.env.prod
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE is missing" >&2; exit 1; }
get() { grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2-; }

BACKUP_DIR=$(get BACKUP_DIR); BACKUP_DIR=${BACKUP_DIR:-/opt/aap/backups}
KEEP_DAYS=$(get BACKUP_KEEP_DAYS); KEEP_DAYS=${KEEP_DAYS:-14}
REMOTE=$(get BACKUP_RCLONE_REMOTE)
DB_USER=$(get POSTGRES_USER); DB_USER=${DB_USER:-aap}
DB_NAME=$(get POSTGRES_DB); DB_NAME=${DB_NAME:-aap}

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
FILE="$BACKUP_DIR/aap-$(date -u +%Y%m%d-%H%M%S).dump"

docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U "$DB_USER" -d "$DB_NAME" --format=custom > "$FILE.partial"
mv "$FILE.partial" "$FILE"
chmod 600 "$FILE"
echo "$(date -u +%FT%TZ) backup written: $FILE ($(du -h "$FILE" | cut -f1))"

find "$BACKUP_DIR" -name 'aap-*.dump' -mtime +"$KEEP_DAYS" -delete

if [ -n "$REMOTE" ]; then
  command -v rclone >/dev/null || { echo "BACKUP_RCLONE_REMOTE is set but rclone is not installed" >&2; exit 1; }
  rclone copy "$FILE" "$REMOTE"
  echo "$(date -u +%FT%TZ) copied to $REMOTE"
fi
