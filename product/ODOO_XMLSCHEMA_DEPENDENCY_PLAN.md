# Odoo exact-XSD validator dependency — platform handoff

2026-09-08, source/image preparation only. No production deployment.

## Confirmed pins and ownership

- `xmlschema==4.2.0`
- `elementpath==5.1.4`

Platform owns `pyproject.toml` dev dependencies and `uv.lock`, the shared
`docker/odoo-python-requirements.txt`, `Dockerfile.odoo-bootstrap`, and the new
repository-owned `Dockerfile.odoo-serving`. The requirements file pins wheel
SHA-256 hashes; both Dockerfiles use `--require-hashes --only-binary=:all:`.
The existing pinned Odoo base image digest remains unchanged. No addon code or
original XSD was changed by this dependency work. Odoo agent owns the addon
`external_dependencies` declaration and validator implementation.

Original official XSD bytes must remain unchanged. Fixing a validator engine
does not authorize removing brackets, rewriting Unicode categories, relaxing
patterns, or treating invalid data as valid. Strict validation against the
original schema is separate from authority submission/acceptance.

## Built isolated validation image

Tag: `eisledger-odoo-validation:xmlschema-4.2.0`.
Image ID: `sha256:8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7`.
Build: `docker build -f Dockerfile.odoo-serving -t eisledger-odoo-validation:xmlschema-4.2.0 .`
Build log: `/tmp/eisledger-odoo-xmlschema-build.log`.

No production tag was overwritten. This image contains dependencies, not a copy
of changing addon code; upcoming test containers must mount the frozen snapshot
read-only. Use this exact image ID for fresh/baseline/upgrade and HTTP PDF runs
in the dedicated integration environment. Do not accidentally reuse the old
stock Odoo image in prior runner scripts.

Verification: isolated `--network none` Python smoke check imported both exact
versions and validated bracketed `[\P{Cc}]+`: EUR passes, tab fails. Two host
tests passed for pin alignment and Unicode category semantics. This is dependency
readiness, **not** a completed annual filing/XSD integration run. Await the frozen
addon-source message before executing those tests.

## Planned serving/bootstrap rollout, not performed

1. Finish exact-original-XSD/fresh/upgrade/real-PDF validation with frozen addon
   code on the dependency-bearing image and record all artifact/source hashes.
2. Under a separately authorized maintenance rollout, build the serving artifact
   from `Dockerfile.odoo-serving` and bootstrap artifact from
   `Dockerfile.odoo-bootstrap`, with the same hash-pinned dependency file.
3. Coordinate the external Odoo Compose deployment to reference the tested
   serving image; current external configuration still references stock
   `odoo:17.0`. It has **not** been edited. An addon rsync alone cannot install
   these Python dependencies.
4. Apply the coordinated addon-tree, database-upgrade and registry-reload plan
   in `ODOO_OPERATIONAL_AUDIT_20260908.md`; drain work, back up state, prevent
   mixed schema/code, verify module and dependency versions before resuming.
5. App/agent/Vault deployment still uses `sh scripts/deploy.sh` and its separate
   prod/test parity checks. That script does not implement this Odoo rollout.

No serving restart/sync, client ledger/configuration changes, accounting job,
authority call or production pip install occurred. Runtime pip installation into
the existing serving container is not the deployment plan.
