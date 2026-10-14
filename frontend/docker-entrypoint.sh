#!/bin/sh
# Keeps the container's node_modules volume in sync with package-lock.json.
#
# In development node_modules lives in a Docker volume so the host's own
# node_modules (other OS/arch) never leaks in. Docker keeps that volume across
# image rebuilds, so after a dependency change it would still hold the old
# packages. Comparing a hash of the lockfile catches that and reinstalls.
set -e

HASH_FILE=node_modules/.aap-lock-hash
CURRENT=$(sha256sum package-lock.json | cut -d' ' -f1)

if [ ! -f "$HASH_FILE" ] || [ "$(cat "$HASH_FILE")" != "$CURRENT" ]; then
  echo "package-lock.json changed: installing dependencies..."
  npm install --no-audit --no-fund
  echo "$CURRENT" > "$HASH_FILE"
fi

exec "$@"
