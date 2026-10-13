#!/bin/sh
# Run from the repository root. Updates production and test from one build.
set -eu
docker compose build orchestrator agent-image vault odoo-bootstrap-image
# The review gateways (profile "review") share the vault image and deploy with it.
review=$(docker compose config --services | grep -qx review && echo 'review review-test' || true)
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
