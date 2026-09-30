#!/bin/sh
# Least-privilege role AAP uses to connect to the demo database. Not a superuser,
# cannot create objects, only DML on existing tables. AAP's resource configuration
# narrows this further (e.g. payments and internal_logs are forbidden by config).
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v db="$POSTGRES_DB" -v app_password="${DEMO_APP_PASSWORD:-aap_app_dev_password}" <<'SQL'
CREATE ROLE aap_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO aap_app;
GRANT USAGE ON SCHEMA public TO aap_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO aap_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO aap_app;
ALTER ROLE aap_app SET statement_timeout = '15s';
SQL
