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
