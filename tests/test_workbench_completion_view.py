"""Joined completion facts keep evidence, freshness and operator judgments distinct."""
from copy import deepcopy
import hashlib
import json
import sys

import pytest

from eisledger import accounting_workbench, odoo_cli, workbench_working_drafts
from eisledger.workbench_completion import register
from eisledger.workbench_completion_view import MAX_VIEW_BYTES, brief
from eisledger.workbench_decision_record import record
from eisledger.workbench_decisions import compose, prepare
from eisledger.workbench_commands import WorkCommandError
from eisledger.workbench_inspect import saved_projection
from test_workbench_decisions import COMMANDS, fixture
from test_workbench_working_drafts import pdf


def evidence(root, path):
    return {'path': path, 'sha256': hashlib.sha256((root / path).read_bytes()).hexdigest()}


def working_report(root, native, name='draft'):
    native = deepcopy(native)
    (root / 'reports').mkdir(exist_ok=True)
    snapshot = {'kind': native['kind'], 'scope': native['scope'], 'filing_ready': False,
                'company': 'Test Company', 'currency': 'EUR', 'basis': 'Native partial draft',
                'coverage': 'posted_ledger_only', 'completeness': 'unassessed', 'as_of': '2026-10-05',
                'rows': [{'code': '001', 'current': '0.00', 'previous': '0.00', 'label': 'Native field'}]}
    paths = ['reports/' + name + '.json', 'reports/' + name + '.pdf']
    (root / paths[0]).write_text(json.dumps(snapshot)); (root / paths[1]).write_bytes(pdf())
    native.update(state='draft', readiness='needs_input', working_calculation_succeeded=True,
        working_artifacts=[{**evidence(root, path), 'provisional': True,
            'odoo_model': native['model'], 'odoo_id': native['record_id']} for path in paths],
        working_draft={'snapshot_sha256': evidence(root, paths[0])['sha256'],
                       'pdf_sha256': evidence(root, paths[1])['sha256'], 'row_count': 1})
    return native


def prepared_working(tmp_path):
    job, root, _ = fixture(tmp_path)
    native = json.loads((root / 'internal/settlement.json').read_bytes())
    native['reports'][0] = working_report(root, native['reports'][0])
    (root / 'internal/working-settlement.json').write_text(json.dumps(native))
    result = prepare(job, root, 'internal/working-settlement.json', ['internal/receipts.json'], 'internal/joined')
    return job, root, native, result


def test_one_native_settlement_returns_local_checks_and_finish_syntax(tmp_path, monkeypatch, capsys):
    job, root, native, _ = prepared_working(tmp_path)
    register(job, root, evidence(root, 'internal/receipts.json'))
    calls = []
    class Client:
        def execute_kw(self, model, method, args, kwargs):
            calls.append((model, method))
            return deepcopy(native)
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda **kwargs: Client())
    monkeypatch.setattr(accounting_workbench, 'deliver_settlement', lambda client, result, workspace: result)
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'settle', '--current', '--prepare', 'internal/cli'])
    odoo_cli.main()
    completion = json.loads(capsys.readouterr().out)['completion']
    assert calls == [(accounting_workbench.MODEL, 'settle')]
    view = completion['view']; row = view['reports'][0]
    assert row['native_calculation_succeeded'] is True and row['native_readiness'] == 'needs_input'
    assert row['working_copy']['mechanical_checks_passed'] is True
    assert row['working_copy']['snapshot']['row_count'] == 1 and row['working_copy']['pdf_pages'] == 1
    assert row['working_copy']['identity_checks'] == {'company': 'unassessed', 'currency': 'unassessed'}
    assert row['visual_review'] == 'unassessed' and row['filing_readiness'] == 'operator_unassessed'
    assert row['native_blockers'] == ['N1'] and len(row['files']) == 2
    assert completion['command_shapes']['scope'] and completion['command_shapes']['document']
    assert completion['compose_argv'][:2] == ['eisledger-odoo', 'decide']
    bundle = json.loads((root / completion['bundle']['path']).read_bytes())
    scaffold = json.loads((root / bundle['scaffold']['path']).read_bytes())
    assert all(check['status'] == 'unknown' for scope in scaffold['filing_preparations'] for check in scope['checks'])


def test_source_checkpoint_is_visible_pinned_and_finishes_as_delta(tmp_path):
    job, root, _ = fixture(tmp_path)
    early = record(job, root, (COMMANDS.splitlines()[0] + '\nexception fees --owner client --source 1 '
        "--message 'Which printed fee applies: 50 or 80?'\n").encode(), 'internal/early')
    ref = early['decisions']
    result = prepare(job, root, 'internal/settlement.json', ['internal/receipts.json'], 'internal/pinned',
                     previous=ref['path'], previous_sha256=ref['sha256'])
    assert result['view']['source_decisions'] == ref and result['view']['recorded_source_count'] == 1
    assert result['view']['remaining']['source_ids'] == 0
    assert result['view']['recorded_exception_keys'] == ['fees']
    assert 'document' not in result['command_shapes']
    assert result['compose_argv'][-4:] == ['--previous', ref['path'], '--previous-sha256', ref['sha256']]
    delta = '\n'.join(line for line in COMMANDS.splitlines() if not line.startswith(('document ', 'exception ')))
    final = compose(job, root, result['bundle']['path'], delta.encode(), 'internal/final',
                    previous=ref['path'], previous_sha256=ref['sha256'])
    audit = json.loads((root / final['audit']['path']).read_bytes())
    assert audit['documents'][0]['reviewed_pages'] == [1]
    assert audit['exceptions'][0]['owner'] == 'client'


@pytest.mark.parametrize('change', ['checksum', 'source', 'unpaired'])
def test_invalid_checkpoint_rejected_before_native_dispatch(tmp_path, monkeypatch, change):
    job, root, _ = fixture(tmp_path)
    early = record(job, root, (COMMANDS.splitlines()[0] + '\n').encode(), 'internal/early')['decisions']
    sha = '0' * 64 if change == 'checksum' else early['sha256']
    if change == 'source': (root / 'inbox/invoice.pdf').write_bytes(b'changed original')
    argv = ['eisledger-odoo', 'settle', '--current', '--prepare', 'internal/cli', '--previous', early['path']]
    if change != 'unpaired': argv += ['--previous-sha256', sha]
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda **kwargs: pytest.fail('No native dispatch'))
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises((ValueError, SystemExit)): odoo_cli.main()
    assert not (root / 'internal/cli').exists()


def test_partial_missing_export_does_not_hide_healthy_scope_or_global_gaps(tmp_path):
    job, root, native, _ = prepared_working(tmp_path)
    missing = deepcopy(native['reports'][0]); missing['record_id'] = 2
    missing.pop('working_draft'); missing.pop('working_artifacts')
    native['reports'].append(missing)
    native['export_errors'] = [{'model': missing['model'], 'record_id': 2, 'reason': 'native_report_export_failed', 'detail': 'missing export'}]
    native['blockers'] = [{'reason': 'global_configuration_gap'}]
    (root / 'internal/partial.json').write_text(json.dumps(native))
    result = prepare(job, root, 'internal/partial.json', ['internal/receipts.json'], 'internal/partial-view')
    view = result['view']
    assert view['report_count'] == 2 and view['delivery_error_count'] == view['native_global_blocker_count'] == 1
    assert view['reports'][0]['working_copy']['mechanical_checks_passed'] is True
    assert view['reports'][1]['working_copy']['mechanical_checks_passed'] is False
    assert view['reports'][1]['working_copy']['issues'] and view['reports'][1]['working_copy']['export_errors']
    assert view['check_defaults'] == 'unknown'


def test_missing_pdf_parser_discloses_gap_without_losing_native_facts(tmp_path, monkeypatch):
    job, root, _, _ = prepared_working(tmp_path)
    def unavailable(*args, **kwargs): raise FileNotFoundError('pdfinfo unavailable')
    monkeypatch.setattr(workbench_working_drafts.subprocess, 'run', unavailable)
    result = prepare(job, root, 'internal/working-settlement.json', ['internal/receipts.json'], 'internal/no-parser')
    row = result['view']['reports'][0]
    assert row['native_calculation_succeeded'] is True
    assert row['working_copy']['mechanical_checks_passed'] is False
    assert 'pdfinfo unavailable' in row['working_copy']['issues'][0]['detail']
    assert row['visual_review'] == 'unassessed'
    assert len(row['files']) == 2  # Hash verification remains valid despite a parser gap.


@pytest.mark.parametrize('changed', ['pdf', 'inspection', 'view', 'registration'])
def test_changed_completion_evidence_fails_locally_before_archive(tmp_path, changed):
    job, root, _, result = prepared_working(tmp_path)
    if changed == 'pdf': (root / 'reports/draft.pdf').write_bytes(b'changed PDF')
    elif changed == 'registration': register(job, root, evidence(root, 'internal/receipts.json'))
    else:
        ref = result['view']['artifact_inspection'] if changed == 'inspection' else result['view']['evidence']
        (root / ref['path']).write_text('{}')
    with pytest.raises(WorkCommandError):
        compose(job, root, result['bundle']['path'], COMMANDS.encode(), 'internal/rejected')
    assert not (root / 'archive').exists()
    failure = json.loads((root / 'internal/rejected/failure.json').read_bytes())
    assert failure['ledger_dispatch'] == 'not_called'


def test_pinned_source_checkpoint_change_invalidates_joined_view(tmp_path):
    job, root, _ = fixture(tmp_path)
    ref = record(job, root, (COMMANDS.splitlines()[0] + '\n').encode(), 'internal/early')['decisions']
    result = prepare(job, root, 'internal/settlement.json', ['internal/receipts.json'], 'internal/pinned',
                     previous=ref['path'], previous_sha256=ref['sha256'])
    original_archives = {p.relative_to(root): p.read_bytes() for p in (root / 'archive').rglob('*') if p.is_file()}
    (root / ref['path']).write_text('{}')
    with pytest.raises(WorkCommandError):
        compose(job, root, result['bundle']['path'], COMMANDS.encode(), 'internal/rejected')
    assert {p.relative_to(root): p.read_bytes() for p in (root / 'archive').rglob('*') if p.is_file()} == original_archives


def test_mixed_filing_package_and_working_copy_keep_native_indices(tmp_path):
    job, root, native, _ = prepared_working(tmp_path)
    full = deepcopy(native['reports'][0]); full['record_id'] = 9
    full.pop('working_draft'); full.pop('working_artifacts')
    full['version_id'] = 11; full['artifacts'] = {'snapshot_sha256': 'c' * 64}
    (root / 'reports/filing.xml').write_text('<retained-native-export/>')
    full['delivered_artifacts'] = [evidence(root, 'reports/filing.xml')]
    native['reports'].insert(0, full)
    (root / 'internal/mixed.json').write_text(json.dumps(native))
    result = prepare(job, root, 'internal/mixed.json', ['internal/receipts.json'], 'internal/mixed-view')
    rows = result['view']['reports']
    assert rows[0]['handle'] == 'S1' and rows[0]['working_copy'] is None
    package = rows[0]['filing_package']
    assert package['hashes_verified'] is True and package['content_inspection'] == 'unassessed'
    assert package['inspection_argv'][1] == 'artifact-check'
    assert rows[1]['handle'] == 'S2' and rows[1]['native_pointer'] == '/reports/1'
    assert rows[1]['working_copy']['inspection_pointer'] == '/reports/0'
    inspection = json.loads((root / result['view']['artifact_inspection']['path']).read_bytes())
    assert [r['native_report_index'] for r in inspection['reports']] == [1]


def test_registered_work_during_local_preparation_rejects_bundle(tmp_path, monkeypatch):
    from eisledger import workbench_completion_view
    job, root, _, _ = prepared_working(tmp_path)
    original = workbench_completion_view.working_draft_check
    def changed(*args, **kwargs):
        result = original(*args, **kwargs)
        register(job, root, evidence(root, 'internal/receipts.json'))
        return result
    monkeypatch.setattr(workbench_completion_view, 'working_draft_check', changed)
    with pytest.raises(ValueError, match='changed during completion'):
        prepare(job, root, 'internal/working-settlement.json', ['internal/receipts.json'], 'internal/race')
    assert not (root / 'internal/race/bundle.json').exists()


def test_many_reports_have_bounded_exact_local_continuation(tmp_path):
    job, root, native, _ = prepared_working(tmp_path)
    native['reports'] = [{**deepcopy(native['reports'][0]), 'record_id': i} for i in range(1, 41)]
    for row in native['reports']:
        row.pop('working_draft'); row.pop('working_artifacts')
    (root / 'internal/many.json').write_text(json.dumps(native))
    result = prepare(job, root, 'internal/many.json', ['internal/receipts.json'], 'internal/many-view')
    view = result['view']
    assert len(json.dumps(view, ensure_ascii=False).encode()) <= MAX_VIEW_BYTES
    assert view['report_count'] == len(result['scopes']) == 40 and view['has_more']
    assert view['next_after'] == len(view['reports'])
    assert view['continuation_argv'][-1] == str(view['next_after'])
    ref = view['evidence']
    more = saved_projection(root, ref['path'], ['/reports'], ref['sha256'], rows=True, after=view['next_after'])
    assert more['array_view']['rows'][0]['handle'] == 'S' + str(view['next_after'] + 1)


def test_oversized_report_kept_exact_in_private_view_without_clipped_cells(tmp_path):
    _, root, _, result = prepared_working(tmp_path)
    ref = result['view']['evidence']
    view = json.loads((root / ref['path']).read_bytes())
    view['reports'][0]['working_copy']['snapshot']['basis'] = 'X' * 30000
    compact = brief(view, ref)
    assert len(json.dumps(compact).encode()) <= MAX_VIEW_BYTES
    assert compact['reports'] == [] and compact['has_more'] and compact['next_after'] == 0
    assert view['reports'][0]['working_copy']['snapshot']['basis'] == 'X' * 30000


def test_empty_settlement_has_no_invented_checks_or_inspection(tmp_path):
    job, root, _ = fixture(tmp_path)
    (root / 'internal/empty.json').write_text('{"reports": []}')
    result = prepare(job, root, 'internal/empty.json', ['internal/receipts.json'], 'internal/empty-view')
    assert result['view']['reports'] == [] and result['view']['report_count'] == 0
    assert result['view']['artifact_inspection'] is None
    assert result['view']['check_defaults'] == 'unknown' and result['view']['remaining']['source_ids'] == 1


def test_empty_intake_still_returns_native_scopes_for_assessment(tmp_path):
    from eisledger.source_identifiers import snapshot_sources, save_catalog
    _, root, _ = fixture(tmp_path)
    job = tmp_path / 'empty-job'; job.mkdir()
    (job / 'job.json').write_text('{"message": {"message_id": "<empty>"}}')
    (job / 'document-extraction.json').write_text('{"attachments": []}')
    save_catalog(snapshot_sources(job / 'document-extraction.json', root), job)
    result = prepare(job, root, 'internal/settlement.json', [], 'internal/no-intake')
    assert result['documents'] == [] and result['view']['remaining']['source_ids'] == 0
    assert result['view']['report_count'] == 1 and result['view']['remaining']['scope_handles'] == 1
    assert result['view']['reports'][0]['native_calculation_succeeded'] is None
    assert result['view']['reports'][0]['filing_readiness'] == 'operator_unassessed'


def test_accounting_completion_checks_native_inputs_without_report_generation(tmp_path, monkeypatch, capsys):
    job, root, _ = fixture(tmp_path)
    register(job, root, evidence(root, 'internal/receipts.json'))
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    from types import SimpleNamespace
    calls=[]
    def execute(model, method, args, kwargs):
        calls.append(method)
        assert method == 'completion_check'
        return {'schema_version':1, 'fingerprint':'a'*64, 'state':'checked', 'issues':[], 'providers':[], 'mutations':False, 'reports_generated':False}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda **kwargs: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'decide', '--prepare', '--output', 'internal/automatic'])
    odoo_cli.main()
    prepared = json.loads(capsys.readouterr().out)
    assert prepared['view']['reporting_mode'] == 'automatic'
    assert calls == ['completion_check']
    assert prepared['scopes'] == {} and prepared['view']['report_count'] == 0
    assert not {'scope', 'check', 'native'} & prepared['command_shapes'].keys()
    commands = '\n'.join(line for line in COMMANDS.splitlines() if not line.startswith(('scope ', 'native ', 'check ')))
    final = compose(job, root, prepared['bundle']['path'], commands.encode(), 'internal/automatic-finish')
    result = json.loads((root / final['handoff']['result_path']).read_bytes())
    assert result['filing_preparations'] == []
    assert result['summary']['odoo_records'][0]['reference'] == '000123/26'
