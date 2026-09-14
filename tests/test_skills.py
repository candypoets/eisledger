from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_repository_agent_context_is_valid() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/validate_agent_context.py'), str(ROOT)],
        capture_output=True, check=False, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_canonical_archive_contract_preserves_existing_layout() -> None:
    policy = (ROOT / 'skills/luxembourg-accounting/references/evidence-archive.md').read_text()
    for path in (
        '/workspace/archive/<category>/undated/',
        '/workspace/reports/<category>/undated/',
        '/workspace/archive/payroll_social/<fiscal-year>/<period>/',
        '/workspace/reports/payroll_social/<fiscal-year>/<period>/',
        '/workspace/archive/annual_accounts/<allocated-fiscal-year>/profit_allocation/',
    ):
        assert path in policy
    assert 'following calendar year' in policy
    assert 'Needs dating' in policy
    assert '/workspace/archive/<year>/Q<quarter>/' not in policy
