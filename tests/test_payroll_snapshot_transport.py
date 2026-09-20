"""Transport equality must not depend on Odoo's datetime JSON encoder."""
import importlib.util
import json
from datetime import date, datetime
from pathlib import Path


def test_rpc_snapshot_matches_immutable_payload_without_ignoring_fields():
    path = Path(__file__).resolve().parents[1] / 'odoo_addons/eisledger_lu_payroll/services/fingerprints.py'
    spec = importlib.util.spec_from_file_location('payroll_fingerprints', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    native = {'accounting': {'date': date(2025, 1, 31), 'balanced': True},
              'declaration_artifacts': [{'id': 4, 'prepared_at': datetime(2026, 9, 20, 12, 34, 56)}]}
    package = json.loads(module.canonical_json(native))
    transported = json.loads(json.dumps(module.canonical_snapshot(native)))
    assert transported == package
    assert transported['declaration_artifacts'][0]['prepared_at'] == '2026-09-20T12:34:56'
    transported['declaration_artifacts'][0]['id'] = 5
    assert transported != package  # Actual drift still fails the full comparison.
