#!/bin/sh
set -eu

stage() {
  printf 'EISLEDGER_BOOTSTRAP_STAGE=%s\n' "$1" >&2
}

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

stage database_check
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
  # Odoo discovers CLI commands before parsing shell arguments. Supply the
  # candidate-first path before "shell", otherwise the default config can put
  # /mnt/extra-addons ahead of the bundled version in Python's import path.
  printf '%s\n' "$1" | odoo \
    --addons-path=/opt/eisledger-addons,/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons \
    shell \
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
  stage database_create
  odoo_run "base,eisledger_company_seed"
else
  stage company_seed
  odoo_run "eisledger_company_seed"
fi

stage accounting_modules
odoo_run "account,l10n_lu,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_authority_evidence,eisledger_lu_payroll,eisledger_agent_access"
if [ "$mode" = "ensure" ]; then
  # --init installs modules added after the tenant was first provisioned but
  # deliberately does not upgrade an already-installed module.  Apply managed
  # Eisledger schema/data revisions explicitly on every controlled resume.
  stage managed_module_update
  odoo_run "eisledger_company_seed,l10n_lu_ecdf_base,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_authority_evidence,eisledger_lu_payroll,eisledger_agent_access" "update"
fi
stage agent_user
odoo_shell "from odoo.addons.eisledger_agent_access.hooks import configure_agent_user; configure_agent_user(env); env.cr.commit()"
# Configure only this tenant's allocator credential on both create and ensure.
# Keep the values in the mounted bootstrap file, never shell arguments or logs.
stage allocator_configuration
odoo_shell "import json, os; cfg = json.load(open(os.environ['EISLEDGER_TENANT_CONFIG'])); assert cfg['database'] == env.cr.dbname; assert cfg['database'] == 'acct_' + cfg['tenant_id']; allocator = cfg.get('ecdf_allocator'); params = env['ir.config_parameter'].sudo(); allocator and params.set_param('l10n_lu_ecdf.allocator_mode', 'shared'); allocator and params.set_param('l10n_lu_ecdf.allocator_token', allocator['token']); allocator and params.set_param('l10n_lu_ecdf.allocator_url', allocator['url']); env.cr.commit()"
stage complete
echo "tenant Odoo database initialized"
