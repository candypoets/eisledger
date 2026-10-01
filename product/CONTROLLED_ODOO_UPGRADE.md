# Controlled Odoo upgrade rehearsal and result repair

## Response repair

The agent wrapper performs at most one local structural repair after strict final
result validation fails. It can split an unresolved periodic-TVA assessment that
spans 2–4 complete quarters into exact individual quarters. It accepts only
`needs_input` assessments with blockers, no artifacts, no correction and no
external-submission evidence. Aggregate passed checks become unknown; no
individual readiness is inferred. All other errors still fail closed.

No additional Codex invocation, ledger access or accounting operation is involved.
The original `codex-final.json` remains unchanged. A successful repair writes
`codex-final.repaired.json` and `result-repair.json` with the original digest and
exact structural changes. The repaired result must pass the full existing contract.
Already failed historical jobs are not automatically retried or redelivered.

## Addon rehearsal

```sh
EISLEDGER_RUN_ODOO_UPGRADE_TEST=1 .venv/bin/python acceptance/stage_odoo_upgrade.py
```

This intentionally targets only the retained LOG 2 GO simulation tenant
`tnt_faf44b6b33f4864a5d89`. It proves its identity through the test control store,
simulation flag, exact synthetic sender, provisioning marker and job context,
and refuses while that tenant has queued/running jobs.

The command builds a uniquely tagged candidate bootstrap image from this tree,
with pinned Odoo/Python dependencies and candidate addons at `/opt/eisledger-addons`.
It dumps the synthetic ledger, creates a cryptographically unique
`eisledger_upgrade_<run>` database from template0, restores the dump, and upgrades
the disposable copy in a non-serving `--stop-after-init --no-http` process.
Only the synthetic tenant's filestore is copied. No existing client database is
used as a template. No Docker socket is mounted into the validation container.

Validation checks preservation of the invoice/journal summary digest and the
required annual/periodic models and generator methods. These are upgrade/capability
checks, not proof that every filing output is correct. Logs and source backups are
private under `/srv/eisledger-test-library/accounting/runs/odoo-upgrade-<run>/`.
`report.json` contains no connection passwords. A newer PostgreSQL restore client
may emit `SET transaction_timeout = 0`; the harness removes only that unsupported
session setting and preserves strict errors for every schema/data statement.

Cleanup targets only the database created by that run, and only if it was absent
beforehand and is the sole inventory addition. Otherwise it is quarantined. The
postcondition checks the original database inventory and original test-ledger
digest. Source dumps, copied test filestores, candidate images and evidence are
retained privately, not removed with broad Docker cleanup.

## Serving rollout boundary

This is a staging rehearsal, **not** a serving-addon rollout. The shared Odoo
server still mounts `/root/odoo-docker/odoo-addons`, while a candidate image gives
its bundled addons precedence. Updating a database with one code version and
serving it with another is unsafe. Merely rebuilding an Eisledger image does not
synchronize the separate serving addons.

Odoo CLI subcommand discovery happens before normal shell argument parsing. The
bootstrap and rehearsal therefore put `--addons-path=...` **before** `shell`.
Supplying it only after `shell` can load the old default-config directory first,
even when the upgrade command used candidate code. Validate the imported module's
actual file path as well as model/method availability; version labels alone are
insufficient.

Do not replace shared serving code and assume old client schemas are compatible.
Serving the upgraded test ledger without migrating client databases requires an
explicitly approved isolated test-serving path, or demonstrated compatibility plus
a controlled shared-server maintenance plan. The existing instruction against
starting another Odoo server is not overridden by the rehearsal command.

## Verified rehearsal, 2026-09-14

Candidate `eisledger-odoo-upgrade:55ff779338d105407352a8d3`, image
`sha256:bdce2f8642d2a6d1cd58ac9f6d6feb746e6ec6c711ab508df0d1ec84330a3af7`,
passed the disposable-copy upgrade and model/method checks with TVA 17.0.10.0.1
and annual accounts 17.0.3.0.1. The accounting-summary digest was unchanged.
Exact candidate cleanup passed; the protected inventory and source ledger digest
matched their pre-run values. Earlier failed rehearsal copies were also removed.
Private dumps, filestore copies, logs and candidate images are retained.

Report: `/srv/eisledger-test-library/accounting/runs/odoo-upgrade-55ff779338d105407352a8d3/report.json`.
The serving addons and production bootstrap image tag were not promoted. No
existing client or original test database was upgraded. The response-repair
change was deployed through `scripts/deploy.sh` with paired image parity; 905
ordinary tests passed. A saved copy of the actual failed final result now validates
through the local repair, without replaying its already-posted accounting.

## Authorized shared rollout, later on 2026-09-14

The user subsequently authorized upgrading the existing client databases because
the deployment is still in its test phase, while explicitly retaining one Odoo
server. That superseded the rehearsal-only restriction for this maintenance run.

Preparation command:

```sh
EISLEDGER_UPGRADE_SHARED_ODOO=1 .venv/bin/python scripts/prepare_shared_odoo_upgrade.py
```

It builds the dependency-pinned serving image, exports the previously validated
candidate addons, discovers exact installed-module targets, pauses both
orchestrators and Odoo, and verifies custom-format backups of every target using
the PostgreSQL server's matching restore utility. It also preserves roles, the
serving addon tree, filestore/data, configuration and both control stores. Secrets
and backups remain under a private root-only backup directory.

The preparation deliberately leaves services paused. Set the existing Odoo
Compose service image to the image reported by preparation, then activate only
that prepared run:

```sh
.venv/bin/python scripts/activate_shared_odoo_upgrade.py \
  /root/odoo-docker/backups/shared-upgrade-9267a0676f078b5502bae93c
```

Activation preserves replaced addon directories, upgrades only installed managed
modules in each proved database, checks account-move and journal-line fingerprints
and the required generator interfaces, then promotes the matching bootstrap image.
It never starts another serving Odoo. Failure leaves services paused for review;
there is no automatic destructive rollback or blind rerun.

This run upgraded **29 databases**, including `exampleco`, with unchanged accounting
fingerprints and database inventory. TVA is 17.0.10.0.1 and annual accounts is
17.0.3.0.1. Backup/evidence root:
`/root/odoo-docker/backups/shared-upgrade-9267a0676f078b5502bae93c`.
The per-database verification report is `maintenance/report.json` there.

The existing `/root/odoo-docker/docker-compose.yml` now selects
`eisledger-odoo-serving:upgrade-9267a0676f078b5502bae93c`, removes development hot
reload, and declares the already-used external `eisledger-odoo-api` network so
recreation preserves agent connectivity. PostgreSQL remains on its original
private network. The server was recreated once, then both Eisledger environments
were resumed with `sh scripts/deploy.sh`; image parity and public vault HTTPS
health passed. Serving and bootstrap addon versions match. No databases were
deleted or reset in this shared rollout.

For rollback, pause intake first and inspect any writes since reopening. Restore
the matching database backups, addon tree, data/configuration and previous serving
image together; never pair restored schemas with mismatched code. Do not
automatically restore the pre-upgrade snapshots after client traffic resumes.
