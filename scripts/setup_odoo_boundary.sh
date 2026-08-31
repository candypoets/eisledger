#!/bin/sh
set -eu

api_network="${EISLEDGER_ODOO_API_NETWORK:-eisledger-odoo-api}"
odoo_container="${EISLEDGER_ODOO_CONTAINER:-odoo-app}"

if ! docker network inspect "$api_network" >/dev/null 2>&1; then
  docker network create --driver bridge --internal "$api_network" >/dev/null
fi

if ! docker inspect "$odoo_container" \
  --format '{{json .NetworkSettings.Networks}}' | grep -q '"'"$api_network"'"'; then
  docker network connect "$api_network" "$odoo_container"
fi

docker network inspect "$api_network" \
  --format 'Odoo API network {{.Name}} internal={{.Internal}} containers={{len .Containers}}'
