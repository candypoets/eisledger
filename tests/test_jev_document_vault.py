"""The experimental publisher must produce documents the real Vault discovers."""
import json
from pathlib import Path
import subprocess

from eisledger.service import EisledgerService
from eisledger.vault import VaultProjectionBuilder
from test_service import settings


def test_state_machine_archive_is_visible_without_codex(tmp_path: Path):
    output = tmp_path / "demo"
    subprocess.run(
        ["node", "--experimental-sqlite", "experiments/jev/workflows/document_intake_demo.mjs",
         "--out", str(output)],
        cwd=Path(__file__).resolve().parents[1], check=True, capture_output=True, text=True,
    )
    result = json.loads((output / "result.json").read_text())
    service = EisledgerService(settings(output))
    # Use the actual ownership and document-discovery paths, without an Odoo,
    # mailbox, Codex or paid model call.
    service.workspaces.prepare_vault_view(result["tenantId"])
    builder = VaultProjectionBuilder(service.settings, service.store)
    documents, downloads = builder._documents({"id": result["tenantId"]})
    assert len(documents) == 1
    document = documents[0]
    assert document["category"] == "bank_statements"
    assert "year" not in document
    archived = next(node["output"] for node in result["nodes"] if node["id"] == "archive")
    assert document["sha256"] == archived["sha256"]
    assert downloads[document["handle"]]["path"] == archived["path"]
    assert archived["path"].startswith("archive/bank_statements/undated/")
    assert all("internal/" not in item["path"] and "inbox/" not in item["path"] for item in downloads.values())
