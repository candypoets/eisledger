"""Recoverable completion preserves native results and exact current evidence."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
import sys

import pytest

from eisledger import accounting_workbench, odoo_cli
from eisledger.workbench_completion import register, receipts, snapshot
from test_workbench_decisions import fixture


def ref(root, path):
    return {'path': path, 'sha256': hashlib.sha256((root / path).read_bytes()).hexdigest()}


def test_current_job_index_retains_blocked_outcomes_and_rejects_changed_receipts(tmp_path):
    job, root, _ = fixture(tmp_path, blocked=True)
    selected = ref(root, 'internal/receipts.json')
    register(job, root, selected)
    register(job, root, selected)
    assert receipts(job, root) == [selected['path']]
    assert snapshot(job, root) == [selected]
    (root / selected['path']).write_text('{}')
    with pytest.raises(ValueError):
        receipts(job, root)
    with pytest.raises(ValueError):
        register(job, root, ref(root, selected['path']))


def test_parallel_registration_does_not_lose_independent_receipts_or_cross_jobs(tmp_path):
    job, root, _ = fixture(tmp_path)
    original = (root / 'internal/receipts.json').read_bytes()
    refs = []
    for i in range(6):
        path = f'internal/receipts-{i}.json'
        (root / path).write_bytes(original)
        refs.append(ref(root, path))
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda item: register(job, root, item), refs))
    assert set(receipts(job, root)) == {row['path'] for row in refs}
    (job / 'job.json').write_text(json.dumps({'message': {'message_id': '<different-intake>'}}))
    assert receipts(job, root) == []


def test_indexed_unknown_native_response_cannot_create_verified_completion_facts(tmp_path):
    job, root, _ = fixture(tmp_path)
    (root / 'internal/unknown.json').write_text(json.dumps({'receipts': [{'state': 'verified'}]}))
    register(job, root, ref(root, 'internal/unknown.json'))
    from eisledger.workbench_completion import prepare
    with pytest.raises(ValueError):
        prepare(job, root, 'internal/settlement.json', receipts(job, root), 'internal/unknown-finish')


@pytest.mark.parametrize('command', ['settle', 'status'])
def test_cli_native_success_survives_partial_export_without_recomputation(tmp_path, monkeypatch, capsys, command):
    job, root, _ = fixture(tmp_path, blocked=True)
    register(job, root, ref(root, 'internal/receipts.json'))
    native = json.loads((root / 'internal/settlement.json').read_text())
    second = deepcopy(native['reports'][0]); second['record_id'] = 2
    second['scope'].update(period_start='2026-04-01', period_end='2026-06-30')
    native['reports'].append(second)
    calls = []
    class Client:
        def execute_kw(self, model, method, args, kwargs):
            calls.append(method)
            assert model == accounting_workbench.MODEL and method == command
            return deepcopy(native) if method == 'settle' else {'drafts': deepcopy(native['reports']), 'drafts_has_more': False}
    def deliver(client, result, workspace):
        row = result['reports'][0]
        if row['record_id'] == 1:
            raise ValueError('Exact native PDF checksum changed')
        row['working_artifacts'] = []
        row['export_check_observed'] = True
        return result
    monkeypatch.setattr(accounting_workbench, 'deliver_settlement', deliver)
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda **kwargs: Client())
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    argv = ['eisledger-odoo', command]
    argv += ['--current', '--prepare', 'internal/finish'] if command == 'settle' else ['--deliver', '--save', 'internal/recovered.json']
    monkeypatch.setattr(sys, 'argv', argv)
    odoo_cli.main()
    output = json.loads(capsys.readouterr().out)
    assert calls == [command]
    assert output['delivery_state'] == 'partial'
    assert len(output['export_errors']) == 1
    retained = json.loads((root / output['settlement']['path']).read_text())
    raw = json.loads((root / output['native_observation']['path']).read_text())
    assert 'export_errors' not in raw
    assert retained['reports'][1]['export_check_observed'] is True
    assert retained['reports'][0]['blockers'] == native['reports'][0]['blockers']
    if command == 'settle':
        completion = output['completion']
        assert completion['receipt_file_count'] == 1 and len(completion['scopes']) == 2
        assert completion['outcomes']['O1']['key'] == 'invoice-blocked'
        assert any(row['code'] == 'native_report_export_failed' for row in completion['native_blockers'].values())
        bundle = json.loads((root / completion['bundle']['path']).read_text())
        scaffold = json.loads((root / bundle['scaffold']['path']).read_text())
        assert all(check['status'] == 'unknown' for case in scaffold['filing_preparations'] for check in case['checks'])


def test_changed_index_fails_completion_preflight_before_native_call(tmp_path, monkeypatch):
    job, root, _ = fixture(tmp_path)
    register(job, root, ref(root, 'internal/receipts.json'))
    (root / 'internal/receipts.json').write_text('{}')
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda **kwargs: pytest.fail('No native dispatch'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'settle', '--prepare', 'internal/finish'])
    with pytest.raises(ValueError):
        odoo_cli.main()
