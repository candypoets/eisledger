"""The observed prepared-with-blockers failure must reach bounded feedback.

No live runtime or Odoo: model outputs are scripted, but the real final-result
validator, feedback adapter and same-session workflow are exercised together.
"""
import copy
import json

import pytest
from pydantic import ValidationError

from eisledger import agent_runner, codex_workflow
from test_agent_runner import result
from test_codex_workflow import SESSION, setup_run


def blocked_candidate():
    candidate = result()
    candidate['status'] = 'needs_client_input'
    candidate['summary']['missing_information'] = ['Source for one bank entry']
    candidate['reply']['body'] = 'Partial drafts exist; a bank entry needs its source.'
    row = candidate['filing_preparations'][0]
    row['blockers'] = [{'code': 'source_missing', 'message': 'Source for one bank entry'}]
    for check in row['checks']:
        if check['code'] in {'records_complete', 'reconciled'}:
            check['status'] = 'blocked'
    annual = copy.deepcopy(row)
    annual.update(kind='year_end', scope='annual accounts', date_from='2026-01-01',
                  date_to='2026-12-31', period_basis='calendar_year')
    candidate['filing_preparations'].append(annual)
    return candidate


def test_feedback_preserves_rejected_candidate_and_only_returns_static_errors(tmp_path):
    path = tmp_path / 'final.json'
    candidate = blocked_candidate()
    candidate['filing_preparations'][0]['blockers'][0]['message'] = 'PRIVATE_SOURCE_DATA'
    path.write_text(json.dumps(candidate))
    original = path.read_bytes()
    errors = agent_runner._final_validation_feedback(path)
    assert errors == [
        {'code': 'value_error', 'location': ['filing_preparations', index],
         'message': 'Prepared package requires exact period and no blockers'}
        for index in range(2)
    ]
    assert 'PRIVATE_SOURCE_DATA' not in json.dumps(errors)
    assert path.read_bytes() == original
    assert not (tmp_path / 'result-repair.json').exists()
    with pytest.raises(ValidationError):
        agent_runner._validate_final_with_repair(path)


@pytest.mark.parametrize('correct_after', [1, 2, None])
def test_real_feedback_resumes_same_session_without_restarting_accounting(
        tmp_path, monkeypatch, correct_after):
    job, calls, build, _ = setup_run(tmp_path, monkeypatch)
    fake_run = codex_workflow.subprocess.run
    rejected = blocked_candidate()
    corrected = copy.deepcopy(rejected)
    for row in corrected['filing_preparations']:
        row['state'] = 'needs_input'
    candidates = []

    def run(command, **kwargs):
        from pathlib import Path
        completed = fake_run(command, **kwargs)
        path = Path(command[command.index('--output-last-message') + 1])
        if path.name not in {'codex-process.json', 'codex-reconcile.json'}:
            candidates.append(path)
            correction = len(candidates) - 1
            value = corrected if correct_after is not None and correction >= correct_after else rejected
            path.write_text(json.dumps(value))
        return completed

    monkeypatch.setattr(codex_workflow.subprocess, 'run', run)
    if correct_after is None:
        with pytest.raises(RuntimeError, match='correction limit exhausted'):
            codex_workflow.run_workflow(job, tmp_path, 'Accounting job', build,
                validation_feedback=agent_runner._final_validation_feedback, strategy="three-pass-baseline")
        assert len(calls) == 5
        assert not (job / 'codex-final.before-correction.json').exists()
    else:
        final = codex_workflow.run_workflow(job, tmp_path, 'Accounting job', build,
            validation_feedback=agent_runner._final_validation_feedback, strategy="three-pass-baseline")
        actual = agent_runner._validate_final_with_repair(final)
        assert actual == corrected
        assert len(calls) == 3 + correct_after
        assert json.loads((job / 'codex-final.before-correction.json').read_text()) == rejected
        for before, after in zip(rejected['filing_preparations'], actual['filing_preparations']):
            assert before['artifacts'] == after['artifacts']
            assert before['blockers'] == after['blockers']
            assert before['checks'] == after['checks']
        assert actual['summary']['odoo_records'] == rejected['summary']['odoo_records']
    phases = json.loads((job / 'codex-workflow.json').read_text())['passes']
    assert [p['phase'] for p in phases[:3]] == ['process', 'reconcile', 'verify']
    assert all(p['phase'].startswith('correct-') for p in phases[3:])
    assert phases[2]['validation_errors'][0]['location'] == ['filing_preparations', 0]
    assert all('resume' in cmd and cmd[-2] == SESSION for cmd, _ in calls[3:])
    budgets = [kwargs['timeout'] for _, kwargs in calls]
    assert all(a > b for a, b in zip(budgets, budgets[1:]))
    assert not (job / 'result.json').exists()  # No intermediate candidate delivered.


def test_schema_feedback_sanitizes_non_readiness_contract_errors(tmp_path):
    candidate = blocked_candidate()
    candidate['summary']['odoo_records'] = 'INVALID_PRIVATE_DATA'
    path = tmp_path / 'final.json'; path.write_text(json.dumps(candidate))
    errors = agent_runner._final_validation_feedback(path)
    assert any(e['code'] == 'list_type' and e['location'] == ['summary', 'odoo_records'] for e in errors)
    assert 'INVALID_PRIVATE_DATA' not in json.dumps(errors)
