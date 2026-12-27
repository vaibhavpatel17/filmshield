#!/bin/sh
# Runs once on an empty data volume. The application connects as a role that owns no tables.
set -e
psql -v ON_ERROR_STOP=1 -v app_password="$APP_DB_PASSWORD" -v owner="$POSTGRES_USER" \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE filmshield_app LOGIN PASSWORD :'app_password';
GRANT USAGE ON SCHEMA public TO filmshield_app;
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO filmshield_app;
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO filmshield_app;
SQL
