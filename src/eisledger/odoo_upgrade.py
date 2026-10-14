"""Apply the current Odoo image's managed modules to every provisioned tenant.

Run while the installation's Odoo server is stopped, so no database is served by
different addon code than it was upgraded with. Never runs beside an active job.
"""
from __future__ import annotations

import argparse
import json

from .config import Settings
from .odoo import OdooProvisioner
from .store import Store
from .workspace import WorkspaceManager


def provisioned_tenants(store: Store, workspaces: WorkspaceManager) -> list[dict]:
    tenants = []
    for tenant in store.list_tenants():
        marker = workspaces.workspace(tenant["id"]) / "odoo" / "provisioning.json"
        try:
            state = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if state.get("mode") == "live" and state.get("ledger_created") is True:
            tenants.append(tenant)
    return tenants


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="List the tenants only")
    args = parser.parse_args()
    settings = Settings.from_env()
    store = Store(settings.database_path)
    workspaces = WorkspaceManager(
        settings.data_root, settings.host_data_root, settings.workspace_uid,
        settings.workspace_gid, settings.vault_reader_gid,
    )
    with store.connect() as db:
        active = db.execute(
            "SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
    if active:
        raise SystemExit(f"Refusing to upgrade Odoo while {active} job(s) are queued or running")
    odoo = OdooProvisioner(settings)
    failures = 0
    for tenant in provisioned_tenants(store, workspaces):
        if args.dry_run:
            print(json.dumps({"tenant": tenant["id"], "state": "planned"}), flush=True)
            continue
        try:
            odoo.upgrade(tenant, workspaces.workspace(tenant["id"]))
            print(json.dumps({"tenant": tenant["id"], "state": "upgraded"}), flush=True)
        except Exception as exc:
            failures += 1
            print(json.dumps({"tenant": tenant["id"], "state": "failed",
                              "stage": getattr(exc, "stage", None),
                              "diagnostic": getattr(exc, "diagnostic", str(exc))[-2000:]}), flush=True)
    if failures:
        raise SystemExit(f"{failures} tenant upgrade(s) failed")


if __name__ == "__main__":
    main()
