import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger.odoo_receipts import CommandReceipt, RecordedClient, feedback, review, summaries


@pytest.fixture
def paths(tmp_path, monkeypatch):
    job, workspace = tmp_path / 'job', tmp_path / 'workspace'
    job.mkdir(); workspace.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(workspace))
    return job, workspace


def call(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', *args])
    odoo_cli.main()


def failed(job):
    receipt = CommandReceipt(job)
    receipt.event('rpc_started', operation='res.company.write')
    receipt.event('rpc_uncertain', operation='res.company.write')
    receipt.event('failed'); receipt.output.close()
    return receipt.id


def successful(job):
    receipt = CommandReceipt(job)
    receipt.event('rpc_started', operation='res.company.read')
    receipt.event('rpc_succeeded', operation='res.company.read')
    receipt.event('succeeded'); receipt.output.close()
    return receipt.id


def test_generic_call_output_unchanged_and_private_values_not_copied(paths, monkeypatch, capsys):
    job, workspace = paths
    result = {'private_result': 'secret-result'}
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=lambda *a: result))
    call(monkeypatch, 'call', 'res.company', 'write', '--args-json', '[[1],{"password":"secret-argument"}]')
    assert json.loads(capsys.readouterr().out) == result
    rows = summaries(job, workspace)
    assert len(rows) == 1 and not rows[0]['failed_or_uncertain']
    path, = (job / 'odoo-calls').iterdir()
    assert path.stat().st_mode & 0o777 == 0o600
    assert 'secret-' not in path.read_text()
    assert not feedback(job, workspace)


def test_missing_record_field_is_a_visible_predispatch_blocker_not_a_failed_native_query(paths,monkeypatch,capsys):
    job,workspace=paths;calls=[]
    def execute(*args):
        calls.append(args);assert args[1]=='fields_get';return {'code':{'type':'char'}}
    monkeypatch.setattr(odoo_cli,'_client',lambda:SimpleNamespace(execute_kw=execute))
    call(monkeypatch,'records','account.account','--fields','code','invented_field')
    result=json.loads(capsys.readouterr().out);assert result['state']=='blocked' and result['records'] is None
    assert result['blocker']['missing_fields']==['invented_field'] and not result['query_executed']
    row,=summaries(job,workspace)
    assert row['blocked_pre_dispatch'] and not row['failed_or_uncertain'] and row['rpc_succeeded']==1
    assert row['operations']==['account.account.fields_get'] and not feedback(job,workspace)
    assert len(calls)==1 and row['review'] is None


@pytest.mark.parametrize('failed_method',['fields_get','search_read'])
def test_record_preflight_never_hides_native_metadata_or_dispatched_query_failures(paths,monkeypatch,capsys,failed_method):
    job,workspace=paths;calls=[]
    def execute(*args):
        calls.append(args[1])
        if args[1]==failed_method:raise RuntimeError('Native transport outcome uncertain')
        return {'code':{'type':'char'}}
    monkeypatch.setattr(odoo_cli,'_client',lambda:SimpleNamespace(execute_kw=execute))
    with pytest.raises(RuntimeError):call(monkeypatch,'records','account.account','--fields','code')
    row,=summaries(job,workspace)
    assert row['failed_or_uncertain'] and not row['blocked_pre_dispatch'] and feedback(job,workspace)
    assert calls==(['fields_get'] if failed_method=='fields_get' else ['fields_get','search_read'])


def test_malformed_json_is_recorded_before_authentication(paths, monkeypatch, capsys):
    job, workspace = paths
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not authenticate'))
    with pytest.raises(SystemExit):
        call(monkeypatch, 'call', 'res.company', 'write', '--args-json', '{secret-input')
    row, = summaries(job, workspace)
    assert row['failed_or_uncertain'] and row['rpc_started'] == 0
    assert row['ledger_rpc_proven_not_called']
    assert not feedback(job, workspace)
    assert 'secret-input' not in next((job / 'odoo-calls').iterdir()).read_text()
    assert 'secret-input' not in capsys.readouterr().err


def test_shell_success_does_not_hide_failed_cli(paths):
    job, workspace = paths
    script = 'import sys; from eisledger.odoo_cli import main; sys.argv=["cli","call","res.company","write","--args-json","{"]; main()'
    # Exactly the observed failure mode: a later command makes the shell exit 0.
    import shlex
    result = subprocess.run(f'{shlex.quote(sys.executable)} -c {shlex.quote(script)}; true',
                            shell=True, capture_output=True)
    assert result.returncode == 0
    assert len(summaries(job, workspace)) == 1
    row, = summaries(job, workspace)
    assert row['failed_or_uncertain'] and row['ledger_rpc_proven_not_called']
    assert not feedback(job, workspace)


def test_rpc_failure_is_durable_before_dispatch_and_not_retried(paths, monkeypatch):
    job, workspace = paths
    calls = []
    def execute(*args):
        calls.append(args)
        row, = summaries(job, workspace)
        assert row['state'] == 'in_progress' and not row['failed_or_uncertain'] and row['rpc_started'] == 1
        raise TimeoutError('private-credential response lost')
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    with pytest.raises(TimeoutError): call(monkeypatch, 'call', 'res.partner', 'create')
    assert len(calls) == 1
    row, = summaries(job, workspace)
    assert row['rpc_succeeded'] == 0 and row['failed_or_uncertain']
    assert 'private-credential' not in next((job / 'odoo-calls').iterdir()).read_text()


def test_caught_rpc_error_still_needs_review_even_if_command_succeeds(paths):
    job, workspace = paths
    receipt = CommandReceipt(job)
    def fail(*args): raise ValueError('bad input')
    proxy = RecordedClient(SimpleNamespace(execute_kw=fail), receipt)
    with pytest.raises(ValueError): proxy.execute_kw('x', 'write', [], {})
    receipt.event('succeeded'); receipt.output.close()
    assert feedback(job, workspace)


def test_corrected_review_needs_readback_and_retained_audit(paths):
    job, workspace = paths
    bad = failed(job)
    audit = workspace / 'audit.md'; audit.write_text('Corrected contract journal; read back record 2.')
    with pytest.raises(ValueError): review(job, workspace, bad, 'corrected', audit)
    good = successful(job)
    result = review(job, workspace, bad, 'corrected', audit, good)
    assert result['agent_attributed'] is True
    assert not feedback(job, workspace)
    audit.write_text('Changed evidence')
    assert feedback(job, workspace)  # Cannot retain a stale audit assertion.


def test_public_final_check_catches_native_failure_before_handoff_and_never_reviews_itself(paths,monkeypatch,capsys):
    from eisledger.workbench_artifacts import result_scaffold
    job,workspace=paths
    result_scaffold({'reports':[]},workspace,'internal/result.json')
    path=workspace/'internal/result.json';value=json.loads(path.read_text())
    value['reply']={'subject':'Supported work','body':'Supported work complete; exact missing source fact retained.'}
    value['summary']['risks']=[];path.write_text(json.dumps(value))
    monkeypatch.setattr(odoo_cli,'_client',lambda:pytest.fail('Final preflight makes no RPC'))
    call(monkeypatch,'result-check','internal/result.json')
    assert json.loads(capsys.readouterr().out)['valid']
    bad=failed(job)
    with pytest.raises(SystemExit):call(monkeypatch,'result-check','internal/result.json')
    output=json.loads(capsys.readouterr().out)
    assert not output['valid'] and bad in str(output['issues']) and 'handoff' not in output
    assert len(feedback(job,workspace))==1
    audit=workspace/'internal/call-review.md';audit.write_text('Explicit native readback and unchanged supported result verified.')
    review(job,workspace,bad,'corrected',audit,successful(job))
    call(monkeypatch,'result-check','internal/result.json')
    assert json.loads(capsys.readouterr().out)['valid'] and not feedback(job,workspace)


def test_local_preflight_exclusion_never_hides_an_rpc_in_current_receipt(paths):
    from eisledger.odoo_receipts import CURRENT
    job,workspace=paths;receipt=CommandReceipt(job);token=CURRENT.set(receipt)
    try:
        assert not feedback(job,workspace,exclude_current_local_check=True)
        receipt.rpc_started=1;receipt.event('rpc_started',operation='x.write')
        assert feedback(job,workspace,exclude_current_local_check=True)
    finally:
        CURRENT.reset(token);receipt.event('failed');receipt.output.close()


@pytest.mark.parametrize('other_state', ['active', 'failed'])
def test_completed_freshness_exclusion_preserves_other_native_blockers(paths, other_state):
    from eisledger.odoo_receipts import CURRENT
    job, workspace = paths
    other = CommandReceipt(job)
    other.event('rpc_started', operation='account.move.write')
    if other_state == 'failed':
        other.event('rpc_uncertain', operation='account.move.write')
        other.event('failed')
    current = CommandReceipt(job)
    current.rpc_started = 1
    operation = 'eisledger.accounting.workbench.completion_validate'
    current.event('rpc_started', operation=operation)
    current.event('rpc_succeeded', operation=operation)
    token = CURRENT.set(current)
    try:
        issues = feedback(job, workspace, exclude_current_local_check=True,
                          exclude_current_completed_operations=(operation,))
        assert other.id in str(issues)
        assert current.id not in str(issues)
    finally:
        CURRENT.reset(token)
        current.event('succeeded'); current.output.close()
        other.output.close()


def test_compose_pending_native_review_leaves_destination_untouched_for_correction(paths,monkeypatch,capsys):
    from eisledger.workbench_artifacts import result_scaffold
    job,workspace=paths
    monkeypatch.chdir(workspace)
    result_scaffold({'reports':[]},workspace,'internal/scaffold.json')
    scaffold=json.loads((workspace/'internal/scaffold.json').read_text())
    decisions={'status':'work_complete','reply':{'subject':'Supported work','body':'Sources checked; exact limitations retained.'},
        'summary':{**scaffold['summary'],'risks':[]},'cases':[]}
    (workspace/'internal/decisions.json').write_text(json.dumps(decisions))
    monkeypatch.setattr(odoo_cli,'_client',lambda:pytest.fail('Composition makes no RPC'))
    bad=failed(job)
    with pytest.raises(SystemExit):call(monkeypatch,'result-compose','internal/scaffold.json','internal/decisions.json','--output','internal/final.json')
    result=json.loads(capsys.readouterr().out)
    assert not result['valid'] and not result['output_written'] and bad in str(result['issues'])
    assert not (workspace/'internal/final.json').exists()
    audit=workspace/'internal/review.md';audit.write_text('Explicit native readback and unchanged supported outcomes verified.')
    review(job,workspace,bad,'corrected',audit,successful(job))
    call(monkeypatch,'result-compose','internal/scaffold.json','internal/decisions.json','--output','internal/final.json')
    assert json.loads(capsys.readouterr().out)['valid'] and (workspace/'internal/final.json').exists()


def test_prior_success_is_not_a_correction_readback(paths):
    job, workspace = paths
    prior = successful(job)
    bad = failed(job)
    audit = workspace / 'audit'; audit.write_text('Prior read is not a verification after failure.')
    with pytest.raises(ValueError): review(job, workspace, bad, 'corrected', audit, prior)


def test_configured_missing_job_directory_refuses_unjournalled_rpc(paths, monkeypatch):
    job, _ = paths
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job / 'missing'))
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('no RPC'))
    with pytest.raises(ValueError): call(monkeypatch, 'context')


@pytest.mark.parametrize('outcome', ['unresolved', 'not-applicable'])
def test_honest_blocker_or_irrelevant_probe_does_not_force_accounting_retry(paths, outcome):
    job, workspace = paths
    bad = failed(job)
    audit = workspace / 'audit.md'; audit.write_text('Precise cause, scope and retained evidence checked.')
    review(job, workspace, bad, outcome, audit)
    assert not feedback(job, workspace)
    assert summaries(job, workspace)[0]['failed_or_uncertain']  # Never relabel success.


def test_review_and_inspection_create_no_recursive_receipts(paths, monkeypatch, capsys):
    job, workspace = paths
    bad = failed(job)
    audit = workspace / 'audit.md'; audit.write_text('Irrelevant discovery probe; intended record verified.')
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('no RPC'))
    call(monkeypatch, 'receipt-review', bad, '--outcome', 'not-applicable', '--audit', str(audit))
    call(monkeypatch, 'receipts')
    assert len(summaries(job, workspace)) == 1
    assert not feedback(job, workspace)
    capsys.readouterr()


def test_out_of_workspace_audit_or_other_job_cannot_dispose_failure(paths, tmp_path):
    job, workspace = paths
    bad = failed(job)
    external = tmp_path / 'outside'; external.write_text('not tenant audit')
    with pytest.raises(ValueError): review(job, workspace, bad, 'unresolved', external)
    (workspace / 'link').symlink_to(external)
    with pytest.raises(ValueError): review(job, workspace, bad, 'unresolved', Path('link'))
    audit = workspace / 'audit'; audit.write_text('audit')
    with pytest.raises(ValueError): review(job, workspace, 'f' * 32, 'unresolved', audit)


def test_interrupted_rpc_and_corrupt_receipts_fail_closed(paths):
    job, workspace = paths
    receipt = CommandReceipt(job); receipt.event('rpc_started', operation='x.create'); receipt.output.close()
    assert feedback(job, workspace)
    (job / 'odoo-calls' / (receipt.id + '.jsonl')).write_text('{partial')
    assert 'unreadable' in feedback(job, workspace)[0]


def test_interrupted_before_rpc_without_terminal_proof_remains_uncertain(paths):
    job,workspace=paths
    receipt=CommandReceipt(job);receipt.output.close()
    row,=summaries(job,workspace)
    assert not row['ledger_rpc_proven_not_called'] and row['failed_or_uncertain']
    assert feedback(job,workspace)


def test_symlink_receipt_directory_refused_before_rpc(paths, tmp_path, monkeypatch):
    job, _ = paths
    external = tmp_path / 'external'; external.mkdir()
    (job / 'odoo-calls').symlink_to(external, target_is_directory=True)
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('no RPC'))
    with pytest.raises(ValueError): call(monkeypatch, 'context')
    assert not list(external.iterdir())


def test_multiple_commands_keep_separate_receipts(paths):
    from concurrent.futures import ThreadPoolExecutor
    job, workspace = paths
    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(lambda _: successful(job), range(24)))
    assert len(set(ids)) == len(summaries(job, workspace)) == 24


def test_concurrent_read_snapshot_does_not_create_review_loop(paths):
    from eisledger.workbench_views import pending_view
    job, workspace = paths
    one, two = CommandReceipt(job), CommandReceipt(job)
    one.event('rpc_started', operation='account.move.read')
    snapshot = pending_view(summaries(job, workspace), {'path': 'old.json', 'sha256': 'a' * 64})
    assert snapshot['pending_count'] == 0 and snapshot['running_count'] == 2
    assert 'still running' in feedback(job, workspace)[0]
    waiting = review(job, workspace, one.id, 'unresolved', Path('absent-audit'))
    assert waiting['outcome'] == 'wait_for_completion' and not waiting['review_written']
    one.event('rpc_succeeded', operation='account.move.read')
    one.event('succeeded'); one.output.close()
    two.event('succeeded'); two.output.close()
    for receipt in (one, two):
        for outcome in ('not-applicable', 'unresolved'):
            result = review(job, workspace, receipt.id, outcome, Path('absent-audit'))
            assert result['outcome'] == 'no_review_needed' and not result['review_written']
    assert not (job / 'odoo-call-reviews').exists() and not feedback(job, workspace)


def test_active_partial_journal_line_does_not_hide_interruption(paths):
    job, workspace = paths
    receipt = CommandReceipt(job)
    receipt.event('rpc_started', operation='account.move.create')
    receipt.output.write('{"status":'); receipt.output.flush()
    row, = summaries(job, workspace)
    assert row['state'] == 'in_progress' and row['rpc_succeeded'] == 0
    receipt.output.close()
    assert 'unreadable' in feedback(job, workspace)[0]


def test_process_death_releases_running_lock_but_not_uncertain_mutation(paths):
    job, workspace = paths
    script = ('import os; from pathlib import Path; from eisledger.odoo_receipts import CommandReceipt; '
              'r=CommandReceipt(Path(os.environ["EISLEDGER_JOB_DIR"])); '
              'r.event("rpc_started", operation="account.move.create"); os._exit(0)')
    subprocess.run([sys.executable, '-c', script], check=True)
    row, = summaries(job, workspace)
    assert row['state'] == 'failed_or_uncertain' and row['rpc_started'] == 1
    assert row['rpc_succeeded'] == 0 and feedback(job, workspace)


def test_completed_read_only_calls_before_a_local_failure_need_no_review(paths):
    from eisledger.odoo_receipts import read_only
    job, workspace = paths
    receipt = CommandReceipt(job)
    receipt.event('rpc_started', operation='eisledger.accounting.workbench.completion_validate')
    receipt.event('rpc_succeeded', operation='eisledger.accounting.workbench.completion_validate')
    receipt.event('failed'); receipt.output.close()
    row, = summaries(job, workspace)
    assert not row['failed_or_uncertain'] and row['state'] == 'read_only_completed_then_failed'
    assert not feedback(job, workspace)
    # A write that may have been dispatched still requires review.
    uncertain = failed(job)
    assert uncertain in ' '.join(feedback(job, workspace))
    assert read_only(['eisledger.accounting.workbench.completion_validate', 'account.move.search_read'])
    assert not read_only(['eisledger.accounting.workbench.completion_validate', 'eisledger.accounting.workbench.apply'])
    assert not read_only(['account.move.write']) and not read_only([])
