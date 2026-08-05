#!/usr/bin/env bash
# Reproducible proof: the same breakout, against a privileged connection vs the
# read-only role. This is the script to record (asciinema) for the README.
#
# Requires: a running PostgreSQL and admin (superuser) access via $PGADMINUSER.
#   PGHOST=/tmp PGADMINUSER=postgres ./scripts/prove_it.sh
set -euo pipefail

PSQL_ADMIN=(psql -U "${PGADMINUSER:-postgres}" -v ON_ERROR_STOP=0)
DB=slcg_proof

echo "### Setting up a throwaway database ..."
"${PSQL_ADMIN[@]}" -q -c "DROP DATABASE IF EXISTS $DB;" >/dev/null 2>&1 || true
"${PSQL_ADMIN[@]}" -q -c "CREATE DATABASE $DB;" >/dev/null
"${PSQL_ADMIN[@]}" -q -d "$DB" -f "$(dirname "$0")/../sql/demo_schema.sql" >/dev/null
"${PSQL_ADMIN[@]}" -q -d "$DB" -v db="$DB" -f "$(dirname "$0")/../sql/01_setup_readonly_role.sql" >/dev/null
"${PSQL_ADMIN[@]}" -q -d "$DB" -c "GRANT SELECT ON ALL TABLES IN SCHEMA public TO slcg_readonly;" >/dev/null

echo
echo "### [1] The breakout against a PRIVILEGED connection (vulnerable pattern):"
"${PSQL_ADMIN[@]}" -d "$DB" <<'SQL'
BEGIN READ ONLY; SELECT count(*) FROM orders; COMMIT; DROP TABLE orders;
SQL
echo -n "    orders table now: "
"${PSQL_ADMIN[@]}" -d "$DB" -tAc "SELECT coalesce(to_regclass('public.orders')::text,'DESTROYED');"

echo
echo "### [2] The same breakout against slcg_readonly (this project):"
psql -U slcg_readonly -d "$DB" -v ON_ERROR_STOP=0 <<'SQL'
BEGIN READ ONLY; SELECT count(*) FROM customers; COMMIT; DROP TABLE customers;
SQL
echo -n "    customers table now: "
"${PSQL_ADMIN[@]}" -d "$DB" -tAc "SELECT coalesce(to_regclass('public.customers')::text,'DESTROYED');"

echo
echo "### [3] Even after disabling read-only, the privilege layer blocks writes:"
psql -U slcg_readonly -d "$DB" -v ON_ERROR_STOP=0 <<'SQL'
SET default_transaction_read_only = off;
INSERT INTO customers (email, full_name) VALUES ('mallory@evil.com','Mallory');
SQL

echo
echo "### Cleanup"
"${PSQL_ADMIN[@]}" -q -c "DROP DATABASE IF EXISTS $DB;" >/dev/null
echo "done."
