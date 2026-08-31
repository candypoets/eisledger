from __future__ import annotations

import json
from pathlib import Path


class OdooProvisioningDisabled(RuntimeError):
    pass


class OdooProvisioner:
    def __init__(self, mode: str):
        self.mode = mode

    def provision(self, tenant_id: str, workspace: Path) -> str:
        database = f"acct_{tenant_id.replace('-', '_')}"
        if self.mode == "mock":
            marker = workspace / "odoo" / "provisioning.json"
            marker.write_text(
                json.dumps(
                    {
                        "mode": "mock",
                        "database": database,
                        "ledger_created": False,
                        "note": "Live Odoo provisioning is intentionally disabled.",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            return database
        raise OdooProvisioningDisabled(
            "Live Odoo provisioning is not implemented. Set EISLEDGER_ODOO_PROVISIONER=mock."
        )

