import copy
import json

import pytest

from test_agent_runner import result
from eisledger.agent_runner import _validate_final_with_repair


def aggregate():
    value = result()
    value['status'] = 'needs_client_input'
    row = value['filing_preparations'][0]
    row.update(date_from='2025-01-01', date_to='2025-09-30', state='needs_input',
               artifacts=[], blockers=[{'code': 'missing_receipts', 'message': 'Please supply receipts for Q1-Q3'}])
    return value


def test_one_local_repair_preserves_accounting_and_original_bytes(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, 'run', lambda *a, **kw: pytest.fail('Must not launch any runtime'))
    value = aggregate(); original = copy.deepcopy(value)
    path = tmp_path / 'codex-final.json'; path.write_text(json.dumps(value))
    raw = path.read_bytes()
    repaired = _validate_final_with_repair(path)
    assert path.read_bytes() == raw
    assert repaired['reply'] == original['reply']
    assert repaired['summary']['odoo_records'] == original['summary']['odoo_records']
    rows = repaired['filing_preparations']
    assert [(r['date_from'], r['date_to']) for r in rows] == [
        ('2025-01-01','2025-03-31'), ('2025-04-01','2025-06-30'), ('2025-07-01','2025-09-30')]
    assert all(r['state'] == 'needs_input' and not r['artifacts'] for r in rows)
    assert all(c['status'] == 'unknown' for r in rows for c in r['checks'])
    assert json.loads((tmp_path / 'result-repair.json').read_text())['attempts'] == 1


@pytest.mark.parametrize('mutation', ['ready', 'artifact', 'external', 'date', 'money_shape'])
def test_unsafe_or_unrelated_invalid_results_fail_closed(tmp_path, mutation):
    value = aggregate(); row = value['filing_preparations'][0]
    if mutation == 'ready': row['state'] = 'prepared'
    elif mutation == 'artifact': row['artifacts'] = result()['filing_preparations'][0]['artifacts']
    elif mutation == 'external': row['external_evidence'] = [{'untrusted': True}]
    elif mutation == 'date': row['date_from'] = '2025-01-02'
    else: value['summary']['odoo_records'] = 'invalid'
    path = tmp_path / 'codex-final.json'; path.write_text(json.dumps(value))
    with pytest.raises(ValueError): _validate_final_with_repair(path)
    assert not (tmp_path / 'result-repair.json').exists()


def test_valid_result_does_not_attempt_repair(tmp_path):
    path = tmp_path / 'codex-final.json'; path.write_text(json.dumps(result()))
    _validate_final_with_repair(path)
    assert not (tmp_path / 'result-repair.json').exists()
