# Jeff instance on this worktree

This worktree runs the `eisledger-jeff` Compose project through
`compose.yaml:compose.jeff.yaml`. Its ignored `.env` symlink points to the
durable, mode-0600 `/srv/eisledger-jeff/config/compose.env`, which contains
the project name and host paths. Run Compose commands and `sh scripts/deploy.sh`
from this worktree root so that file is loaded.

Production orchestrator: `127.0.0.1:18085`; HTTP test: `127.0.0.1:18087`.
Production vault: `https://vault.eisledger.com` (also loopback port 18086);
test vault: loopback port 18088. Production and test have separate data roots
and Codex profiles under `/srv/eisledger-jeff` and
`/srv/eisledger-jeff-test`. They share the app, agent, and vault image builds.
The `eisledger` Compose project and `/srv/eisledger` are independent.

Jeff uses live provisioning for **new opaque tenant databases**. The bootstrap
image is `eisledger-jeff-odoo-bootstrap:local`. Its HTTP Odoo service is
`odoo-jeff` on the internal `eisledger-odoo-api` network. Both use the custom
modules from this worktree, copied to `/srv/eisledger-jeff/odoo-addons`; they
share the existing Odoo PostgreSQL server and filestore, but not the main
Odoo HTTP process. The Jeff Odoo configuration at
`/srv/eisledger-jeff/odoo-config/odoo.conf` disables database listing and
background cron jobs. Do not use an existing client database as a template.

When changing Odoo modules, copy `odoo_addons/` to the Jeff add-on directory,
build `odoo-bootstrap-image`, and restart `odoo-jeff` as one coordinated
rollout. Installed tenant modules need a deliberate Odoo upgrade as well;
replacing files alone does not migrate existing registries. Deploy application,
agent, and vault updates together with `sh scripts/deploy.sh`, which verifies
production/test image parity. The script does not update Odoo artifacts.

Production mail uses `imap_smtp` for `jeff@eisledger.com`; HTTP test mail remains
mock. The mailbox password is in the durable environment file, outside Git.
IMAP and SMTP authentication were verified without sending a message. The
first poll quarantined the provider's welcome email because it lacked a
Message-ID; no tenant or job was created. Keep credentials out of Git and
tenant workspaces. Jeff has since accepted authenticated Gmail messages and
created an isolated EXAMPLECO tenant. The Jev credential is stored separately at
`/srv/eisledger-jeff/config/typesafe.key`, with its path in the durable env.
The OpenRouter invoice-field credential is stored separately at
`/srv/eisledger-jeff/config/openrouter.key`, with mode 0600 and its path in the
same durable environment file.
The agent image pins Codex CLI 0.156.1 and uses `gpt-6-sol` for correspondence.
