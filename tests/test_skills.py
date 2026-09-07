from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_repository_agent_context_is_valid() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_agent_context.py"), str(ROOT)],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_fiscal_year_paths_are_category_first_and_never_guessed() -> None:
    paths = [
        ROOT / "agent_context" / "AGENTS.md",
        ROOT / "skills" / "luxembourg-accounting" / "SKILL.md",
        ROOT / "skills" / "odoo-accounting" / "SKILL.md",
        ROOT / "skills" / "luxembourg-accounting" / "references" / "evidence-archive.md",
    ]
    policy = " ".join(
        " ".join(path.read_text(encoding="utf-8").split()) for path in paths
    )
    assert "/workspace/archive/<category>/<fiscal-year>/" in policy
    assert "/workspace/reports/<category>/<fiscal-year>/" in policy
    assert "/workspace/archive/<category>/undated/" in policy
    assert "/workspace/reports/<category>/undated/" in policy
    assert "Never guess" in policy
    assert "Needs dating" in policy
    assert "/workspace/archive/<year>/Q<quarter>/" not in policy


def test_payroll_paths_require_year_and_period() -> None:
    paths = [
        ROOT / "agent_context" / "AGENTS.md",
        ROOT / "skills" / "luxembourg-accounting" / "references" / "payroll.md",
        ROOT / "skills" / "odoo-accounting" / "references" / "luxembourg-payroll.md",
    ]
    policy = " ".join(path.read_text(encoding="utf-8") for path in paths)
    assert "/workspace/archive/payroll_social/<fiscal-year>/<period>/" in policy
    assert "/workspace/reports/payroll_social/<fiscal-year>/<period>/" in policy
    assert "/workspace/reports/payroll_social/<fiscal-year>/YYYY-MM/" in policy
    assert "/workspace/reports/payroll_social/<fiscal-year>/annual/" in policy
    assert "required, not optional" in policy


def test_profit_allocation_uses_allocated_year_and_agm_amounts() -> None:
    runtime = (ROOT / "agent_context" / "AGENTS.md").read_text(encoding="utf-8")
    reference = (
        ROOT
        / "skills"
        / "luxembourg-accounting"
        / "references"
        / "profit-allocation-dividends.md"
    ).read_text(encoding="utf-8")
    policy = f"{runtime} {reference}"
    assert "annual_accounts/<allocated-fiscal-year>/profit_allocation/" in policy
    assert "following calendar year" in policy
    assert (
        "Only the preserved AGM minutes may establish dividend and withholding amounts"
        in policy
    )
    assert "Never derive or back-solve either amount" in policy
