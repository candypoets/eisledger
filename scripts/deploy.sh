#!/bin/sh
# Run from the repository root. Updates production and test from one build.
set -eu
services=$(docker compose config --services)
has() { printf '%s\n' "$services" | grep -qx "$1"; }

docker compose build orchestrator agent-image vault odoo-bootstrap-image
# Installation-owned Odoo (profile "odoo"): one image carries every addon.
if has odoo; then
  docker compose build odoo
  # Refuse before stopping anything while a job is queued or running.
  for service in orchestrator orchestrator-test; do
    docker compose run --rm --no-deps "$service" eisledger-odoo-upgrade --dry-run >/dev/null
  done
  docker compose up -d --wait odoo-db
  # Upgrade every tenant database with the new addon code while nothing serves
  # it and no job can start, then serve it with exactly that code.
  docker compose stop orchestrator orchestrator-test odoo
  for service in orchestrator orchestrator-test; do
    docker compose run --rm --no-deps "$service" eisledger-odoo-upgrade
  done
  docker compose up -d --wait odoo
fi
# The review gateways (profile "review") share the vault image and deploy with it.
review=$(has review && echo 'review review-test' || true)
docker compose up -d --wait orchestrator orchestrator-test vault vault-test company-research ecdf-allocator $review
pairs="'orchestrator orchestrator-test' 'vault vault-test' 'orchestrator company-research' 'orchestrator ecdf-allocator'"
[ -z "$review" ] || pairs="$pairs 'vault review' 'vault review-test'"
eval "set -- $pairs"
for pair in "$@"; do
  set -- $pair
  live_id=$(docker compose ps -q "$1")
  test_id=$(docker compose ps -q "$2")
  live_image=$(docker inspect --format '{{.Image}}' "$live_id")
  test_image=$(docker inspect --format '{{.Image}}' "$test_id")
  if [ "$live_image" != "$test_image" ]; then
    echo "Image mismatch: $1 and $2" >&2
    exit 1
  fi
  echo "$1 / $2: $live_image"
done
if has odoo; then
  # Tenant bootstrap must extend the serving image's exact layers (same addons).
  serving=$(docker inspect --format '{{.Image}}' "$(docker compose ps -q odoo)")
  # The bootstrap image belongs to the build-only profile.
  bootstrap=$(docker compose --profile build-only config --images | grep -- '-odoo-bootstrap:' | head -n 1)
  serving_layers=$(docker image inspect --format '{{range .RootFS.Layers}}{{.}} {{end}}' "$serving")
  bootstrap_layers=$(docker image inspect --format '{{range .RootFS.Layers}}{{.}} {{end}}' "$bootstrap")
  case "$bootstrap_layers" in
    "$serving_layers"*) echo "odoo / odoo-bootstrap: $serving" ;;
    *) echo "Image mismatch: odoo and odoo-bootstrap" >&2; exit 1 ;;
  esac
fi
