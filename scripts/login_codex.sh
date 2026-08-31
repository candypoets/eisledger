#!/bin/sh
set -eu

codex_home="${EISLEDGER_HOST_CODEX_HOME:-/srv/eisledger/codex}"
egress_network="${EISLEDGER_AGENT_EGRESS_NETWORK:-eisledger-agent-egress}"
agent_image="${EISLEDGER_AGENT_IMAGE:-eisledger-agent:local}"

if [ ! -d "$codex_home" ]; then
  echo "Run ./scripts/setup_odoo_boundary.sh first." >&2
  exit 1
fi

exec docker run --rm -it \
  --user 10001:10001 \
  --network "$egress_network" \
  --env CODEX_HOME=/run/codex \
  --volume "$codex_home:/run/codex:rw" \
  --entrypoint codex \
  "$agent_image" login --device-auth
