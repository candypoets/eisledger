# Accounting workflow atlas

The public landing page at https://docs.eisledger.com is a self-hosted Mermaid
canvas for accounting review. It needs no account and loads no CDN assets.

- Drag to pan; wheel/pinch or +/− to zoom; Fit or F to see the whole graph.
- The minimap moves the viewport. Arrow keys pan. Nodes support keyboard activation.
- Click any step for its full conditions, outcomes and accounting edge cases.
- The side-panel “Explore” link opens the related workflow; Back returns.
- Search looks through workflow titles, node titles and explanations.
- Review notes stay only in the browser’s local storage. Export notes to Markdown
  before clearing browser data or moving devices. Nothing is sent to a server.
- Fullscreen includes both the canvas and explanation panel. Mobile has navigation
  and detail drawers.

## Documentation ownership

`workflows.mjs` is the reviewed accounting narrative: nodes, alternatives, details,
coverage labels, source references and challenge cases. `graph.mjs` produces the
Mermaid source. `ACCOUNTANT_WALKTHROUGH.md` is generated from the same data, so its
graphs and explanations agree with the viewer. Do not edit the generated guide.

Tenant workflow, experimental and declared-only labels describe reachability and
implementation, not accounting certification. Update them when wiring changes.
No data is loaded from tenant workspaces or live Odoo.

`STATE_MACHINE.md` is the retained technical reference snapshot. Its viewer is at
`reference.html`. It may describe an earlier source state; do not silently use its
old coverage claims instead of checking current code. `snapshot.json` includes
branch/base commit, working-tree source hashes and a content digest for the atlas.
An uncommitted worktree is intentionally represented by source hashes, not just HEAD.

When changing a branch, inspect its listed source files and update every affected
business decision, exception, resumption path and concrete example. Condensed
nodes must explain their gates in the side panel. The walkthrough describes
reviewed business behavior; it is not a claim that all possible accounting cases
are implemented. The build checks missing nodes, links, alternatives and sources.

## Build and check without changing the public site

From the repository root:

```sh
npm --prefix docs ci --ignore-scripts --no-audit --no-fund
npm --prefix docs run build
python3 -m http.server 8765 --bind 127.0.0.1 --directory docs/.build
```

In another terminal, with Playwright and Chromium installed:

```sh
uv run --with playwright python scripts/check_docs.py http://127.0.0.1:8765
```

The check renders every graph and exercises navigation, zoom, pan, keyboard,
fullscreen, browser notes/export, responsive layout and the retained reference.
It does not connect to Odoo or send email. Build output is staged in `.build`,
not in the live `dist` mount.

## Publish the static documentation

```sh
npm --prefix docs run publish
docker compose -f docs/compose.yaml up -d
docker compose -f docs/compose.yaml exec -T docs nginx -t
docker compose -f docs/compose.yaml exec -T docs nginx -s reload
uv run --with playwright python scripts/check_docs.py https://docs.eisledger.com
```

Publishing checks that listed implementation sources have not changed since the
build. It first saves the previous `dist` in `.releases/<timestamp>/dist`, copies
hashed assets, and atomically replaces entry pages inside the stable bind-mounted
directory. Old hashed assets remain available to browsers with an older page.
The nginx reload is needed when nginx configuration changes.

To roll back, copy the saved release contents back **into** `docs/dist` (do not
replace the directory, because Docker binds its inode). Restore the matching
nginx configuration if it changed and reload nginx. Keep backup releases private;
the service mounts only `dist` and its nginx configuration.

This service is separate from the accounting orchestrators. Documentation
publication does not deploy application/agent changes. Those changes still
require the repository’s paired `sh scripts/deploy.sh` procedure.
