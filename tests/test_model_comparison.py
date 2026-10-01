"""No Docker/network/paid jobs: model comparison control and fixture contracts."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'acceptance'))
import model_comparison as comparison


def test_default_is_three_job_plan_without_live_actions(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['comparison'])
    monkeypatch.setattr(comparison, 'execute', lambda: pytest.fail('paid execution'))
    comparison.main()
    plan = json.loads(capsys.readouterr().out)
    assert plan['executed'] is False and plan['jobs'] == 3
    assert plan['profiles'] == [['luna-low', 'gpt-5.6-luna', 'low'],
        ['luna-max', 'gpt-5.6-luna', 'max'], ['sol-low', 'gpt-5.6-sol', 'low']]


def test_requires_both_explicit_gates_before_live_preflight(monkeypatch):
    monkeypatch.setenv('EISLEDGER_RUN_MODEL_COMPARISON', '1')
    monkeypatch.delenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', raising=False)
    monkeypatch.setattr(comparison, 'idle', lambda: pytest.fail('live preflight'))
    with pytest.raises(ValueError): comparison.execute()


def test_usage_counts_all_completed_passes_but_not_tool_output(tmp_path, monkeypatch):
    monkeypatch.setattr(comparison.focused, 'ROOT', tmp_path)
    job = tmp_path / 'jobs' / 'job_test'; job.mkdir(parents=True)
    (job / 'codex-events.jsonl').write_text('\n'.join(json.dumps(event) for event in [
        {'type': 'turn.completed', 'usage': {'input_tokens': 12, 'cached_input_tokens': 4, 'output_tokens': 5}},
        {'type': 'turn.failed', 'usage': {'input_tokens': 999}},
        {'type': 'item.completed', 'item': {'aggregated_output': 'private data'}},
        {'type': 'turn.completed', 'usage': {'input_tokens': 7, 'cached_input_tokens': 2, 'output_tokens': 3}},
    ]))
    assert comparison.usage('job_test') == dict(input_tokens=19, cached_input_tokens=6, output_tokens=8, completed_turns=2)
    assert comparison.usage('job_absent') == {'available': False}
