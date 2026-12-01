#!/usr/bin/env bash
# Connect an Odoo database to the copy of the old ERP (the database "ibdb", made by ibdb_mirror.py).
#
# What it does, in this order:
#   1. In the database ibdb: a read-only role "ibdb_ro" that can read the schema "ibdb" and nothing else (not "ibdb_private").
#      Its password is made once and kept in a file that only root reads (never printed, never in the repository).
#   2. In the Odoo database: the extension postgres_fdw, a server that points to the database ibdb of the same PostgreSQL
#      server, and in the schema "ibdb" one foreign table for each table of the copy.
# Running it again is safe: the foreign tables are made again, the copy itself is not touched.
#
# Usage:  odoo_setup.sh ODOO_DATABASE        (for example: odoo_setup.sh ibdb_ui)
# The PostgreSQL role odoo must be a superuser (it is in the container odoo_db), because only a superuser may create the extension.
set -euo pipefail

ODOO_DB="${1:?name of the Odoo database}"
HOST="${CHECK_HOST:-unraid}"
PG="${IBDB_PG_CONTAINER:-odoo_db}"
PWFILE="${IBDB_PW_FILE:-/mnt/user/appdata/odoo/ibdb_ro.pw}"

ssh "$HOST" bash -s -- "$PG" "$ODOO_DB" "$PWFILE" <<'REMOTE'
set -euo pipefail
PG="$1"; ODOO_DB="$2"; PWFILE="$3"
psql_in() { docker exec -i "$PG" psql -U odoo -v ON_ERROR_STOP=1 -q "$@"; }

if [[ ! -s "$PWFILE" ]]; then
  umask 077
  openssl rand -hex 24 > "$PWFILE"
fi
PW="$(cat "$PWFILE")"

psql_in -d ibdb <<SQL
SET client_min_messages = warning;
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ibdb_ro') THEN CREATE ROLE ibdb_ro LOGIN; END IF;
END \$\$;
ALTER ROLE ibdb_ro PASSWORD '$PW';
REVOKE ALL ON SCHEMA ibdb_private FROM ibdb_ro;
GRANT CONNECT ON DATABASE ibdb TO ibdb_ro;
GRANT USAGE ON SCHEMA ibdb TO ibdb_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA ibdb TO ibdb_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE odoo IN SCHEMA ibdb GRANT SELECT ON TABLES TO ibdb_ro;
SQL

psql_in -d "$ODOO_DB" <<SQL
SET client_min_messages = warning;
CREATE EXTENSION IF NOT EXISTS postgres_fdw;
DROP SCHEMA IF EXISTS ibdb CASCADE;
DROP SERVER IF EXISTS ibdb_srv CASCADE;
CREATE SERVER ibdb_srv FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host 'localhost', port '5432', dbname 'ibdb', fetch_size '1000');
CREATE USER MAPPING FOR CURRENT_USER SERVER ibdb_srv OPTIONS (user 'ibdb_ro', password '$PW');
CREATE SCHEMA ibdb;
IMPORT FOREIGN SCHEMA ibdb FROM SERVER ibdb_srv INTO ibdb;
SQL
psql_in -d "$ODOO_DB" -Atc "SELECT count(*) || ' foreign tables in schema ibdb' FROM information_schema.foreign_tables WHERE foreign_table_schema = 'ibdb'"
REMOTE
