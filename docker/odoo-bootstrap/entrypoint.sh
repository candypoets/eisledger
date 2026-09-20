#!/bin/sh
set -eu

mode="${1:-}"
database="${2:-}"

case "$mode" in
  create|ensure) ;;
  *) echo "mode must be create or ensure" >&2; exit 64 ;;
esac
if ! printf '%s\n' "$database" | grep -Eq '^acct_tnt_[a-f0-9]{20}$'; then
  echo "database is outside the Eisledger tenant namespace" >&2
  exit 64
fi

set -a
. /run/secrets/odoo.env
set +a

: "${ODOO_DB_HOST:?ODOO_DB_HOST is required}"
: "${ODOO_DB_USER:?ODOO_DB_USER is required}"
: "${ODOO_DB_PASSWORD:?ODOO_DB_PASSWORD is required}"

db_exists="$({ python3 - "$database" <<'PY'
import os
import sys
import psycopg2

database = sys.argv[1]
connection = psycopg2.connect(
    host=os.environ["ODOO_DB_HOST"],
    user=os.environ["ODOO_DB_USER"],
    password=os.environ["ODOO_DB_PASSWORD"],
    dbname=os.environ.get("POSTGRES_DB") or "postgres",
)
connection.autocommit = True
with connection.cursor() as cursor:
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
    print("yes" if cursor.fetchone() else "no")
connection.close()
PY
} 2>/dev/null)"

if [ "$mode" = "create" ] && [ "$db_exists" = "yes" ]; then
  echo "refusing to initialize an existing database" >&2
  exit 65
fi
if [ "$mode" = "ensure" ] && [ "$db_exists" = "no" ]; then
  echo "cannot resume because the assigned database does not exist" >&2
  exit 66
fi

odoo_run() {
  modules="$1"
  operation="${2:-init}"
  case "$operation" in
    init|update) ;;
    *) echo "Odoo module operation must be init or update" >&2; exit 64 ;;
  esac
  odoo \
    --db_host="$ODOO_DB_HOST" \
    --db_port="${ODOO_DB_PORT:-5432}" \
    --db_user="$ODOO_DB_USER" \
    --db_password="$ODOO_DB_PASSWORD" \
    --database="$database" \
    --"$operation"="$modules" \
    --without-demo=all \
    --stop-after-init \
    --no-http \
    --log-level=warn \
    --data-dir=/var/lib/odoo \
    --addons-path=/opt/eisledger-addons,/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons
}

odoo_shell() {
  printf '%s\n' "$1" | odoo shell \
    --db_host="$ODOO_DB_HOST" \
    --db_port="${ODOO_DB_PORT:-5432}" \
    --db_user="$ODOO_DB_USER" \
    --db_password="$ODOO_DB_PASSWORD" \
    --database="$database" \
    --no-http \
    --log-level=warn \
    --data-dir=/var/lib/odoo \
    --addons-path=/opt/eisledger-addons,/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons
}

if [ "$db_exists" = "no" ]; then
  odoo_run "base,eisledger_company_seed"
else
  odoo_run "eisledger_company_seed"
fi

odoo_run "account,l10n_lu,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_authority_evidence,eisledger_lu_payroll,eisledger_agent_access,currency_rate_update,eisledger_bank_reconcile"
if [ "$mode" = "ensure" ]; then
  # --init installs modules added after the tenant was first provisioned but
  # deliberately does not upgrade an already-installed module.  Apply managed
  # Eisledger schema/data revisions explicitly on every controlled resume.
  odoo_run "eisledger_company_seed,l10n_lu_ecdf_base,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_authority_evidence,eisledger_lu_payroll,eisledger_agent_access,currency_rate_update,eisledger_bank_reconcile" "update"
fi
odoo_shell "from odoo.addons.eisledger_agent_access.hooks import configure_agent_user; configure_agent_user(env); env.cr.commit()"
echo "tenant Odoo database initialized"
