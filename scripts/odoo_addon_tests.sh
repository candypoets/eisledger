#!/bin/sh
# Run repository Odoo addon tests in a disposable Odoo built from this checkout.
#
#   sh scripts/odoo_addon_tests.sh [module ...]
#
# Builds the Odoo and bootstrap images (Dockerfile.odoo) under a private tag,
# starts a throwaway PostgreSQL and a fresh tenant-shaped database on an
# internal network, provisions it with the real bootstrap entrypoint (base,
# company seed, account, l10n_lu and docker/odoo-bootstrap/modules.txt), checks
# the default exact-reference reconcile rule, then runs each module's tests
# with --test-enable --stop-after-init. Everything it starts is removed on
# exit; the built images are kept for reuse.
#
# Only uses names with the EISLEDGER_CHECK_PREFIX (default eisledger-prd-check);
# it never touches another compose project's containers, volumes or networks.
# Logs are written to $EISLEDGER_CHECK_LOG_DIR (default: a new temp directory).
set -eu

prefix="${EISLEDGER_CHECK_PREFIX:-eisledger-prd-check}"
case "$prefix" in
  eisledger-prd-check*) ;;
  *) echo "EISLEDGER_CHECK_PREFIX must start with eisledger-prd-check" >&2; exit 64 ;;
esac
repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
odoo_image="$prefix-odoo:local"
bootstrap_image="$prefix-odoo-bootstrap:local"
network="$prefix-net"
db_container="$prefix-db"
data_volume="$prefix-data"
modules="${*:-eisledger_bank_reconcile eisledger_lu_payroll}"
log_dir="${EISLEDGER_CHECK_LOG_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/$prefix-logs.XXXXXX")}"
secrets_dir=$(mktemp -d "${TMPDIR:-/tmp}/$prefix-secrets.XXXXXX")
mkdir -p "$log_dir"

cleanup() {
  for name in $(docker ps -aq --filter "name=^/$prefix-"); do
    docker rm -f "$name" >/dev/null 2>&1 || true
  done
  docker volume rm "$data_volume" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf "$secrets_dir"
}
trap cleanup EXIT INT TERM
cleanup_preexisting() {
  if docker ps -aq --filter "name=^/$prefix-" | grep -q .; then
    echo "removing leftover $prefix-* containers" >&2
  fi
  for name in $(docker ps -aq --filter "name=^/$prefix-"); do
    docker rm -f "$name" >/dev/null
  done
  docker volume rm "$data_volume" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
}
cleanup_preexisting

if [ "${EISLEDGER_CHECK_SKIP_BUILD:-0}" != 1 ]; then
  echo "== build $odoo_image and $bootstrap_image"
  docker build -q -f "$repo/Dockerfile.odoo" --target odoo -t "$odoo_image" "$repo" >/dev/null
  docker build -q -f "$repo/Dockerfile.odoo" --target bootstrap -t "$bootstrap_image" "$repo" >/dev/null
fi

# Tenant-shaped database name and bootstrap secrets (throwaway values).
tenant_id="tnt_$(od -An -N10 -tx1 /dev/urandom | tr -d ' \n')"
database="acct_$tenant_id"
password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
chmod 0755 "$secrets_dir"
cat >"$secrets_dir/odoo.env" <<EOF
ODOO_DB_HOST=$db_container
ODOO_DB_PORT=5432
ODOO_DB_USER=odoo
ODOO_DB_PASSWORD=$password
POSTGRES_DB=postgres
EOF
cat >"$secrets_dir/tenant.json" <<EOF
{"version": 1, "tenant_id": "$tenant_id", "url": "http://odoo:8069",
 "database": "$database",
 "username": "agent+$tenant_id@eisledger.internal", "password": "check-$password",
 "admin_username": "admin+$tenant_id@eisledger.internal", "admin_password": "admin-$password",
 "company": {"name": "Eisledger addon check S.a r.l.", "email": "check@example.invalid"}}
EOF
chmod 0644 "$secrets_dir/odoo.env" "$secrets_dir/tenant.json"

echo "== start $db_container on internal network $network"
# Explicit subnet: the host's default address pools may be exhausted.
subnet_created=""
for octet in ${EISLEDGER_CHECK_SUBNET_OCTETS:-0 16 32 48 64 80 96 112}; do
  if docker network create --internal --subnet "10.249.$((octet / 256)).$((octet % 256))/28" \
    "$network" >/dev/null 2>&1; then
    subnet_created=1
    break
  fi
done
[ -n "$subnet_created" ] || { echo "could not create network $network" >&2; exit 1; }
docker volume create "$data_volume" >/dev/null
docker run -d --name "$db_container" --network "$network" \
  -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD="$password" -e POSTGRES_DB=postgres \
  postgres:15-alpine >/dev/null
i=0
until docker exec "$db_container" pg_isready -U odoo -d postgres >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -lt 60 ] || { echo "PostgreSQL did not start" >&2; exit 1; }
  sleep 1
done
sleep 2

odoo_mounts="-v $secrets_dir/odoo.env:/run/secrets/odoo.env:ro -v $secrets_dir/tenant.json:/run/secrets/tenant.json:ro -v $data_volume:/var/lib/odoo"

echo "== bootstrap $database (base, company seed, account, l10n_lu, modules.txt)"
# shellcheck disable=SC2086
if ! docker run --rm --name "$prefix-bootstrap" --network "$network" $odoo_mounts \
  -e EISLEDGER_TENANT_CONFIG=/run/secrets/tenant.json \
  "$bootstrap_image" create "$database" >"$log_dir/bootstrap.log" 2>&1; then
  tail -60 "$log_dir/bootstrap.log" >&2
  echo "bootstrap FAILED (log: $log_dir/bootstrap.log)" >&2
  exit 1
fi
echo "bootstrap ok"

odoo_cmd() {
  # shellcheck disable=SC2086
  docker run -i --rm --name "$prefix-$1" --network "$network" $odoo_mounts \
    -e EISLEDGER_TENANT_CONFIG=/run/secrets/tenant.json \
    --entrypoint odoo "$odoo_image" \
    --addons-path=/opt/eisledger-addons,/usr/lib/python3/dist-packages/odoo/addons \
    $2 \
    --addons-path=/opt/eisledger-addons,/usr/lib/python3/dist-packages/odoo/addons \
    --db_host="$db_container" --db_port=5432 --db_user=odoo --db_password="$password" \
    --database="$database" --data-dir=/var/lib/odoo --no-http
}

echo "== reconcile rule check"
printf '%s\n' "
companies = env['res.company'].search([])
for company in companies:
    rules = env['account.reconcile.model'].search([('company_id', '=', company.id), ('rule_type', '=', 'invoice_matching'), ('unique_matching', '=', True), ('match_text_location_reference', '=', True)])
    print('EISLEDGER_RULE_CHECK', company.name, company.chart_template, 'rules=%s' % rules.mapped('name'))
    data = env['ir.model.data'].search([('module', '=', 'eisledger_bank_reconcile'), ('name', '=like', 'unique_reference_match%')])
    owned = env['account.reconcile.model'].browse(data.mapped('res_id')).exists().filtered(lambda rule: rule.company_id == company)
    print('EISLEDGER_RULE_XMLID', company.name, 'default_rule_present=%s' % bool(owned), data.mapped('complete_name'))
" | odoo_cmd shell "shell --log-level=warn" >"$log_dir/rule_check.log" 2>&1 || true
status=0
grep EISLEDGER_RULE "$log_dir/rule_check.log" || { tail -40 "$log_dir/rule_check.log" >&2; status=1; }
if ! grep -q "default_rule_present=True" "$log_dir/rule_check.log" \
  || grep -q "default_rule_present=False" "$log_dir/rule_check.log"; then
  echo "default exact-reference reconcile rule MISSING" >&2
  status=1
fi
for module in $modules; do
  echo "== tests $module"
  log="$log_dir/test_$module.log"
  odoo_cmd "test-$module" "-u $module --test-enable --stop-after-init --without-demo=all --log-level=test --test-tags /$module" </dev/null >"$log" 2>&1 || true
  started=$(grep -c "Starting .*\.test_" "$log" || true)
  failures=$(grep -cE "^[0-9: ,-]+ [0-9]+ (ERROR|CRITICAL) .*(FAIL|ERROR):" "$log" || true)
  summary=$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$log" | tail -1 || true)
  if [ -n "$summary" ]; then
    echo "$module: ${summary#*: }"
  else
    echo "$module: $started tests started, no failure summary (all passed or load error)"
  fi
  if grep -qE "(ERROR|CRITICAL) .*(FAIL|ERROR):|Failed to load registry|failed to load|Traceback" "$log" || [ "$failures" -gt 0 ]; then
    grep -E "(FAIL|ERROR):|Traceback|Error:" "$log" | head -40
    status=1
  fi
done

echo "logs: $log_dir"
exit "$status"
