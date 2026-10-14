#!/bin/sh
set -eu

api_network="${EISLEDGER_ODOO_API_NETWORK:-eisledger-odoo-api}"
egress_network="${EISLEDGER_AGENT_EGRESS_NETWORK:-eisledger-agent-egress}"
odoo_container="${EISLEDGER_ODOO_CONTAINER:-odoo-app}"
codex_home="${EISLEDGER_HOST_CODEX_HOME:-/srv/eisledger/codex}"
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if ! docker network inspect "$api_network" >/dev/null 2>&1; then
  docker network create --driver bridge --internal "$api_network" >/dev/null
fi

if ! docker network inspect "$egress_network" >/dev/null 2>&1; then
  docker network create --driver bridge "$egress_network" >/dev/null
fi

# A compose-managed Odoo (profile "odoo") joins the API network itself; only a
# legacy external Odoo container needs connecting here.
if docker inspect "$odoo_container" >/dev/null 2>&1 && ! docker inspect "$odoo_container" \
  --format '{{json .NetworkSettings.Networks}}' | grep -q '"'"$api_network"'"'; then
  docker network connect "$api_network" "$odoo_container"
fi

docker network inspect "$api_network" \
  --format 'Odoo API network {{.Name}} internal={{.Internal}} containers={{len .Containers}}'
docker network inspect "$egress_network" \
  --format 'Agent egress network {{.Name}} internal={{.Internal}} containers={{len .Containers}}'

install -d -m 0700 -o 10001 -g 10001 "$codex_home"
if [ ! -f "$codex_home/config.toml" ]; then
  cp "$script_dir/../docker/codex/config.toml" "$codex_home/config.toml"
  chown 10001:10001 "$codex_home/config.toml"
  chmod 0600 "$codex_home/config.toml"
fi

if [ -f "$codex_home/auth.json" ]; then
  echo "Eisledger Codex profile: authenticated"
else
  echo "Eisledger Codex profile: login required"
fi
