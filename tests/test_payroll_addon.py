from __future__ import annotations

import ast
import importlib.util
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADDONS = ROOT / "odoo_addons"


def _load_fingerprints():
    path = ADDONS / "eisledger_lu_payroll" / "services" / "fingerprints.py"
    spec = importlib.util.spec_from_file_location("eisledger_payroll_fingerprints", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _manifest(module: str) -> dict:
    return ast.literal_eval((ADDONS / module / "__manifest__.py").read_text(encoding="utf-8"))


def test_community_payroll_dependencies_are_vendored_and_pinned() -> None:
    upstream = (ADDONS / "OCA_PAYROLL_UPSTREAM.md").read_text(encoding="utf-8")
    assert "7971c8cd711e5dff8ebade472a186134d39d86ad" in upstream
    assert _manifest("payroll")["license"] == "LGPL-3"
    assert _manifest("payroll_account")["license"] == "LGPL-3"
    assert _manifest("payroll_account")["depends"] == ["payroll", "account"]
    assert (ADDONS / "OCA_PAYROLL_LICENSE").is_file()


def test_luxembourg_addon_uses_community_payroll_without_a_prevalidation_gate() -> None:
    manifest = _manifest("eisledger_lu_payroll")
    assert manifest["depends"] == [
        "payroll_account",
        "l10n_lu",
        "eisledger_authority_evidence",
    ]
    assert "data/lu_payroll_structure.xml" in manifest["data"]
    statutory_data = (
        ADDONS / "eisledger_lu_payroll" / "data" / "lu_payroll_structure.xml"
    ).read_text(encoding="utf-8")
    assert "LU_MONTHLY" in statutory_data
    assert "LU_NET" in statutory_data
    bootstrap = (ROOT / "docker" / "odoo-bootstrap" / "entrypoint.sh").read_text(
        encoding="utf-8"
    )
    modules = (ROOT / "docker" / "odoo-bootstrap" / "modules.txt").read_text(
        encoding="utf-8"
    ).split()
    # Installed on create and updated on every controlled resume.
    assert "eisledger_lu_payroll" in modules
    assert 'odoo_run "eisledger_company_seed,l10n_lu_ecdf_base,$managed_modules" "update"' in bootstrap
    assert "l10n_lu_hr_payroll" not in bootstrap + " ".join(modules)
    payslip_model = (
        ADDONS / "eisledger_lu_payroll" / "models" / "hr_payslip.py"
    ).read_text(encoding="utf-8")
    assert "_optional_lu_ruleset" in payslip_model
    assert "exactly one active" not in payslip_model
    assert "independently validated" not in payslip_model
    statutory_model = (
        ADDONS / "eisledger_lu_payroll" / "models" / "lu_engine.py"
    ).read_text(encoding="utf-8")
    assert "calculate_payroll" in statutory_model
    assert "needs_client_input" in statutory_model


def test_repository_policy_defines_agent_led_payroll() -> None:
    policy_paths = [
        ROOT / "AGENTS.md",
        ROOT / "agent_context" / "AGENTS.md",
        ROOT / "product" / "PRD.md",
        ADDONS / "eisledger_lu_payroll" / "knowledge" / "payroll.md",
        ROOT / "skills" / "odoo-accounting" / "SKILL.md",
        ADDONS / "eisledger_lu_payroll" / "knowledge" / "luxembourg-payroll.md",
    ]
    policy = " ".join(
        " ".join(path.read_text(encoding="utf-8").split()) for path in policy_paths
    )
    assert "primary accounting operator" in policy
    assert "administrator-equivalent access" in policy
    assert "every supported employee" in policy
    assert "activation gate" in policy
    assert "never a calculation gate" in policy
    assert "before external submission" in policy
    assert "blocker for one employee" in policy


def test_payroll_fingerprints_are_canonical_and_deterministic() -> None:
    fingerprints = _load_fingerprints()
    first = {
        "date": date(2026, 1, 31),
        "amount": Decimal("3000.00"),
        "rate": 8.5,
        "lines": [{"code": "BASIC", "total": 3000.0}],
    }
    reordered = {
        "lines": [{"total": 3000.0, "code": "BASIC"}],
        "rate": Decimal("8.5"),
        "amount": Decimal("3000.00"),
        "date": date(2026, 1, 31),
    }
    assert fingerprints.canonical_json(first) == fingerprints.canonical_json(reordered)
    assert fingerprints.canonical_digest(first) == fingerprints.canonical_digest(reordered)
    assert len(fingerprints.canonical_digest(first)) == 64


def test_payroll_fingerprint_rejects_uncontrolled_values() -> None:
    fingerprints = _load_fingerprints()
    with pytest.raises(TypeError, match="Unsupported fingerprint value"):
        fingerprints.canonical_digest({"unsafe": object()})


def test_new_payroll_xml_is_well_formed() -> None:
    module = ADDONS / "eisledger_lu_payroll"
    for relative in _manifest("eisledger_lu_payroll")["data"]:
        if relative.endswith(".xml"):
            ET.parse(module / relative)


def test_authority_evidence_is_an_email_archive_projection() -> None:
    manifest = _manifest("eisledger_authority_evidence")
    assert manifest["depends"] == ["hr"]
    module = ADDONS / "eisledger_authority_evidence"
    model = (module / "models" / "authority_document.py").read_text(
        encoding="utf-8"
    )
    assert "ingest_document" in model
    assert "source_message_id" in model
    assert "archive_path" in model
    assert "source_sha256" in model
    assert 'parts[0] != "archive"' in model
    assert "fields.Binary" not in model
    for relative in manifest["data"]:
        if relative.endswith(".xml"):
            ET.parse(module / relative)


def test_payroll_case_separates_client_agent_and_expert_work() -> None:
    manifest = _manifest("eisledger_lu_payroll")
    assert "views/payroll_case_views.xml" in manifest["data"]
    case_model = (
        ADDONS / "eisledger_lu_payroll" / "models" / "payroll_case.py"
    ).read_text(encoding="utf-8")
    for marker in (
        "prepare_maximally",
        "client_document",
        "agent_action",
        "professional_review",
        "ready_for_expert_review",
    ):
        assert marker in case_model
