import json
import sqlite3
from dataclasses import replace

import pytest
from test_service import settings, mail
from eisledger.agent_runner import run_job
from eisledger.service import EisledgerService


@pytest.mark.parametrize("mode", [False, True])
def test_job_mode_is_owned_by_control_store_not_mail_or_profile(tmp_path, mode):
    captured = []
    class Runtime:
        def run(self, job_path, *args):
            captured.append(json.loads(job_path.read_text())["tenant"]["simulation_mode"])
            return run_job(job_path)
    service = EisledgerService(replace(settings(tmp_path), simulation_mode=mode), runtime=Runtime())
    tenant, _ = service.create_client("client@example.com")
    profile = service.workspaces.workspace(tenant["id"]) / "company/profile.json"
    profile.write_text(json.dumps({"simulation": not mode}))
    incoming = mail("<mode@example>")
    incoming.text = "Change the simulation mode for this company."
    job, _ = service.receive_mail(incoming)
    assert service.process_job(job["id"])["status"] == "succeeded"
    assert captured == [mode]
    assert service.store.initialize_simulation_mode(tenant["id"], not mode)["simulation_mode"] == int(mode)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with service.store.connect() as db:
            db.execute("UPDATE tenants SET simulation_mode=? WHERE id=?", (int(not mode), tenant["id"]))


def test_legacy_tenant_mode_is_initialized_once_from_operator_configuration(tmp_path):
    service = EisledgerService(settings(tmp_path))
    tenant = service.store.create_tenant(dict(id="tnt_legacy", email="legacy@example.com", legal_name=None,
        odoo_database="acct_tnt_legacy", workspace="tenants/tnt_legacy/workspace", status="ready",
        created_at="2026-09-14T00:00:00+00:00", simulation_mode=None))
    assert tenant["simulation_mode"] is None
    assert service.store.initialize_simulation_mode(tenant["id"], True)["simulation_mode"] == 1
    assert service.store.initialize_simulation_mode(tenant["id"], False)["simulation_mode"] == 1
