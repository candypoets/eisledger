#!/bin/sh
# One live run of the staged pipeline: real Codex sessions against a disposable Odoo.
#
#   sudo sh scripts/pipeline_live_check.sh [out-dir]
#
# Starts a throwaway PostgreSQL + Odoo (images built from this checkout's
# Dockerfile.odoo) on a private internal network, provisions one tenant database
# with the real bootstrap entrypoint, builds the agent image, writes a synthetic
# simulation-mode job (one purchase invoice PDF, one bank statement PDF, company
# facts in the mail body) with the orchestrator's WorkspaceManager, and runs it
# through runtime.DockerAgentRuntime exactly as the orchestrator does (root ->
# runner 10001, sessions 10003, the tenant secret mounted). Then it prints the
# story statuses and the Odoo records the job left. Uses real Codex usage.
#
# Needs root (file ownership as in production) and a Codex login file to copy
# (EISLEDGER_LIVE_AUTH, default /srv/eisledger-test/codex/auth.json; only copied).
# Every container, volume and network is named $EISLEDGER_LIVE_PREFIX-* (default
# eisledger-prd-live) and removed on exit; images and the out dir are kept.
#
#   EISLEDGER_LIVE_SKIP_BUILD=1      reuse the images
#   EISLEDGER_LIVE_ODOO_IMAGE        default eisledger-prd-check-odoo:local (scripts/odoo_addon_tests.sh)
#   EISLEDGER_LIVE_BOOTSTRAP_IMAGE   default eisledger-prd-check-odoo-bootstrap:local
#   EISLEDGER_AGENT_TIMEOUT_SECONDS  per session (default 900)
#   EISLEDGER_PIPELINE_TIMEOUT_SECONDS whole job (default 3000)
set -eu

prefix="${EISLEDGER_LIVE_PREFIX:-eisledger-prd-live}"
case "$prefix" in
  eisledger-prd-live*) ;;
  *) echo "EISLEDGER_LIVE_PREFIX must start with eisledger-prd-live" >&2; exit 64 ;;
esac
repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="${1:-$(mktemp -d "${TMPDIR:-/tmp}/$prefix.XXXXXX")}"
mkdir -p "$out"
out=$(CDPATH= cd -- "$out" && pwd)
odoo_image="${EISLEDGER_LIVE_ODOO_IMAGE:-eisledger-prd-check-odoo:local}"
bootstrap_image="${EISLEDGER_LIVE_BOOTSTRAP_IMAGE:-eisledger-prd-check-odoo-bootstrap:local}"
agent_image="$prefix-agent:local"
network="$prefix-net"
egress="$prefix-egress"
db_container="$prefix-db"
odoo_container="$prefix-odoo"
data_volume="$prefix-filestore"
python="$repo/.venv/bin/python"
export EISLEDGER_AGENT_TIMEOUT_SECONDS="${EISLEDGER_AGENT_TIMEOUT_SECONDS:-900}"
export EISLEDGER_PIPELINE_TIMEOUT_SECONDS="${EISLEDGER_PIPELINE_TIMEOUT_SECONDS:-3000}"
# No company research service in this stack; the company story uses the mail.
export EISLEDGER_COMPANY_RESEARCH_URL="${EISLEDGER_COMPANY_RESEARCH_URL:-http://company-research.invalid:8080}"

[ "$(id -u)" = 0 ] || { echo "run as root (production file ownership)" >&2; exit 64; }

cleanup() {
  # Only our own names; never another compose project's resources.
  for name in $(docker ps -aq --filter "name=^/$prefix-"); do
    docker rm -f "$name" >/dev/null 2>&1 || true
  done
  for name in $(docker ps -aq --filter "label=com.eisledger.job" --filter "ancestor=$agent_image"); do
    docker rm -f "$name" >/dev/null 2>&1 || true
  done
  docker volume rm "$data_volume" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  docker network rm "$egress" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM
cleanup

if [ "${EISLEDGER_LIVE_SKIP_BUILD:-0}" != 1 ]; then
  echo "== build images"
  docker build -q -f "$repo/Dockerfile.odoo" --target odoo -t "$odoo_image" "$repo" >/dev/null
  docker build -q -f "$repo/Dockerfile.odoo" --target bootstrap -t "$bootstrap_image" "$repo" >/dev/null
  docker build -q -f "$repo/Dockerfile.agent" -t "$agent_image" "$repo" >/dev/null
fi

# Explicit subnets: the host's default address pools may be exhausted.
make_network() {   # name, internal flag, third octet candidates
  for octet in $3; do
    if docker network create $2 --subnet "10.248.$octet.0/28" "$1" >/dev/null 2>&1; then
      return 0
    fi
  done
  echo "could not create network $1" >&2
  exit 1
}
echo "== networks"
make_network "$network" --internal "${EISLEDGER_LIVE_NET_OCTETS:-10 11 12 13 14 15}"
make_network "$egress" "" "${EISLEDGER_LIVE_EGRESS_OCTETS:-20 21 22 23 24 25}"

echo "== job files in $out"
"$python" "$repo/scripts/pipeline_live_check.py" prepare "$out" | tee "$out/prepare.json"
tenant_dir=$(ls -d "$out"/data/secrets/tenants/tnt_*)
database=$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["database"])' "$out/live.json")

password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
printf 'ODOO_DB_HOST=%s\nODOO_DB_PORT=5432\nODOO_DB_USER=odoo\nODOO_DB_PASSWORD=%s\nPOSTGRES_DB=postgres\n' \
  "$db_container" "$password" >"$out/odoo.env"
chmod 0644 "$out/odoo.env"

echo "== postgres"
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

echo "== bootstrap $database"
if ! docker run --rm --name "$prefix-bootstrap" --network "$network" \
  -v "$out/odoo.env:/run/secrets/odoo.env:ro" -v "$data_volume:/var/lib/odoo" \
  -v "$tenant_dir/bootstrap.json:/run/secrets/tenant.json:ro" \
  -e EISLEDGER_TENANT_CONFIG=/run/secrets/tenant.json \
  "$bootstrap_image" create "$database" >"$out/bootstrap.log" 2>&1; then
  tail -40 "$out/bootstrap.log" >&2
  exit 1
fi

echo "== odoo server (alias odoo on $network)"
docker run -d --name "$odoo_container" --network "$network" --network-alias odoo \
  --env-file "$out/odoo.env" -v "$data_volume:/var/lib/odoo" \
  --entrypoint /bin/sh "$odoo_image" -ec \
  'export HOST="$ODOO_DB_HOST" USER="$ODOO_DB_USER" PASSWORD="$ODOO_DB_PASSWORD";
   exec /entrypoint.sh odoo --addons-path=/opt/eisledger-addons,/usr/lib/python3/dist-packages/odoo/addons
   --data-dir=/var/lib/odoo --no-database-list --max-cron-threads=0 "--db-filter=^acct_tnt_[a-f0-9]{20}$"' >/dev/null
i=0
until docker run --rm --network "$network" --entrypoint python "$agent_image" -c \
  'import urllib.request as u; u.urlopen(u.Request("http://odoo:8069/web/webclient/version_info", data=b"{}", headers={"Content-Type": "application/json"}), timeout=3)' \
  >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -lt 60 ] || { docker logs --tail 40 "$odoo_container" >&2; echo "Odoo did not start" >&2; exit 1; }
  sleep 2
done

echo "== agent job (real Codex sessions)"
status=0
EISLEDGER_LIVE_AGENT_IMAGE="$agent_image" EISLEDGER_LIVE_NETWORK="$network" EISLEDGER_LIVE_EGRESS="$egress" \
  "$python" "$repo/scripts/pipeline_live_check.py" run "$out" || status=$?

echo "== outcome"
"$python" "$repo/scripts/pipeline_live_check.py" summary "$out" | tee "$out/summary.txt"

echo "== odoo records"
docker run --rm --network "$network" --user 10001:10001 \
  -v "$tenant_dir/odoo.json:/run/secrets/odoo.json:ro" \
  -v "$repo/scripts/pipeline_live_odoo.py:/run/live_odoo.py:ro" \
  --entrypoint python "$agent_image" /run/live_odoo.py /run/secrets/odoo.json \
  | tee "$out/odoo-records.json" || status=1
docker logs "$odoo_container" >"$out/odoo.log" 2>&1 || true
echo "out: $out"
exit "$status"
