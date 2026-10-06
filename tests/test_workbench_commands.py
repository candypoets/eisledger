"""Whole-batch local failures, native equivalence and durable unknown outcomes."""
import copy
import hashlib
import io
import json
from pathlib import Path
import sys

import pytest

from eisledger import odoo_cli, jev_helpers
from eisledger.accounting_workbench import MODEL, transport_contract
from eisledger.workbench_commands import WorkCommandError, compile_commands, run_commands
from eisledger.workbench_recipes import compile_records


SOURCE = {'source_id': 7, 'source_path': 'inbox/source.pdf', 'sha256': 'a' * 64}
INVOICE = "invoice inv-v1 --source 7 --type in_refund --partner 16 --currency 126 --invoice-date 2026-05-31 --date 2026-06-01 --copy-span ref s7-embedded 12 1 9 --post --total 117 --tax-total 17\nline --name 'Exact source line' --qty 1 --price 100 --account 411 --tax 51\n"
MATCH = 'match bank-v1 --source 7 --bank 1 --counterpart 10 --items 7 --account 23 --partner 14 --partial\n'


def setup_job(tmp_path):
    job = tmp_path / 'job'
    job.mkdir()
    source = tmp_path / SOURCE['source_path']
    source.parent.mkdir()
    source.write_bytes(b'Original source evidence')
    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    # Manifest source identity is ordinal, not an attachment's arbitrary ID.
    attachments = [{} for _ in range(6)] + [{'source_id': 99, 'source_path': SOURCE['source_path'], 'sha256': checksum}]
    (job / 'document-extraction.json').write_text(json.dumps({'attachments': attachments}))
    return job, checksum


def test_multiline_refund_compiles_equivalent_native_inputs_actions_and_all_line_checks():
    text = INVOICE + "line --name 'Second source line' --qty 2 --price 0 --account 412 --no-tax\n"
    plan = compile_commands(text, [SOURCE])
    recipe = plan['records'][0]
    assert recipe['values']['ref'] == {'$source': {'text': 's7-embedded', 'line': 12, 'start': 1, 'end': 9}}
    assert recipe['expected'] == {'state': 'posted', 'amount_total': 117, 'amount_tax': 17}
    operation, = compile_records(plan)
    assert operation['steps'][1]['method'] == 'action_post'
    inputs=operation['steps'][0]['args'][0]
    assert all(inputs[key]==value for key,value in recipe['values'].items())
    assert operation['verify'][0]['expected']['lu_due_date_basis']=='unknown'
    assert operation['verify'][0]['expected']['lu_verified_due_date'] is False
    assert len(operation['verify']) == 3
    assert [check['expected']['tax_ids'] for check in operation['verify'][1:]] == [[51], []]
    assert operation['verify'][2]['expected']['price_unit'] == 0
    assert len(operation['verify'][0]['expected']['invoice_line_ids']) == 2
    assert all('price_total' in check['fields'] for check in operation['verify'][1:])
    assert 'amount_residual' not in operation['verify'][0]['expected']


@pytest.mark.parametrize('flag,basis,field,value', [
    ('--due-date 2026-06-30','date','lu_source_due_date','2026-06-30'),
    ('--payment-term 4','payment_term','lu_source_payment_term_id',4),
    ('--due-unknown','unknown','lu_source_due_date',False)])
def test_invoice_deadline_flags_keep_source_provenance(flag,basis,field,value):
    plan=compile_commands(INVOICE.replace('--post','--post '+flag),[SOURCE])
    operation,=compile_records(plan)
    inputs=operation['steps'][0]['args'][0]
    assert inputs[field]==value
    assert operation['verify'][0]['expected']['lu_due_date_basis']==basis
    if basis!='unknown':
        assert json.loads(inputs['lu_due_date_sources_json'])==[{'reference':SOURCE['source_path'],'sha256':SOURCE['sha256']}]


@pytest.mark.parametrize('flags', ['--due-date 2026-06-30 --payment-term 4',
                                  '--due-unknown --id invoice_payment_term_id 4'])
def test_conflicting_invoice_deadline_inputs_fail_before_native_dispatch(flags):
    with pytest.raises(ValueError):
        compile_commands(INVOICE.replace('--post','--post '+flags),[SOURCE])


def test_generic_bank_import_payroll_report_configuration_and_journal_child_have_no_inferred_inputs():
    text = '''record bank --source 7 --model account.bank.statement.line --create --text date 2026-05-31 --number amount -117 --text payment_ref 'Source ref' --id journal_id 6 --id partner_id 16
record payroll --source 7 --model hr.payslip --ids 21 --text name 'Source payroll period' --action compute_sheet --read state
record report --source 7 --model lu.annual.accounts --ids 9,10 --boolean average_staff_confirmed true --number average_staff 0
record entry --source 7 --model account.move --create --text move_type entry --text date 2026-05-31 --id journal_id 6 --action action_post --expect-text state posted
child --field line_ids --model account.move.line --text name 'Exact salary source input' --id account_id 51 --number debit 100 --number credit 0
child --field line_ids --model account.move.line --text name 'Exact other salary input' --id account_id 52 --number debit 0 --number credit 100
'''
    plan = compile_commands(text, [SOURCE])
    operations = compile_records(plan)
    assert operations[0]['verify'][0]['expected']['amount'] == -117
    assert operations[1]['steps'][0]['args'][0] == [21]
    assert operations[1]['steps'][1]['method'] == 'compute_sheet'
    assert operations[2]['steps'][0]['args'][0] == [9, 10]
    assert operations[2]['verify'][0]['expected'] == {'average_staff_confirmed': True, 'average_staff': 0}
    assert len(operations[3]['verify']) == 3
    assert 'amount_total' not in operations[3]['verify'][0]['expected']


@pytest.mark.parametrize('suffix', [
    'record later --source 999 --model res.partner --create --text name Later',
    'record later --source 7 --model res.partner --create --text name First --text name Second',
    'record later --source 7 --model res.partner --create --number value 1+2',
    'record later --source 7 --model res.partner --create --number value NaN',
    'record later --source 7 --model res.partner --create --number value 1e999',
    'record later --source 7 --model res.partner --create --number value 17.0000000000000001',
    'record later --source 7 --model res.partner --ids 1,1 --text name Later',
    'record later --source 7 --model res.partner --create --action _private --text name Later',
    'record later --source 7 --model res.partner --create --model hr.employee --text name Later',
    'record later --source 7 --model res.partner --create --text name "unfinished',
    'record later --source 7 --model res.partner --create --guess something',
    MATCH,
])
def test_bad_later_command_retains_failed_input_and_calls_no_client(tmp_path, suffix):
    job, _ = setup_job(tmp_path)
    calls = []
    # No selectors needed for this local validation proof.
    text = 'record first --source 7 --model res.partner --create --text name First\n' + suffix
    with pytest.raises(WorkCommandError):
        run_commands(text.encode(), job, tmp_path, 'internal/run', lambda: calls.append(True), lambda value: value)
    assert calls == []
    assert (tmp_path / 'internal/run/commands.txt').read_text() == text
    failed = json.loads((tmp_path / 'internal/run/failure.json').read_text())
    assert failed['ledger_dispatch'] == 'not_called' and not failed['retried']
    assert not (tmp_path / 'internal/run/receipts.json').exists()


@pytest.mark.parametrize('change', ['missing_source', 'hash', 'escaped', 'existing', 'symlink'])
def test_source_and_output_guards_before_rpc_and_no_overwrite(tmp_path, change):
    job, checksum = setup_job(tmp_path)
    text = 'record first --source 7 --model res.partner --create --text name First'
    if change == 'missing_source':
        (tmp_path / SOURCE['source_path']).unlink()
    elif change == 'hash':
        (tmp_path / SOURCE['source_path']).write_text('Changed evidence')
    elif change == 'escaped':
        text = f'record first --evidence ../outside.pdf {checksum} --model res.partner --create --text name First'
    elif change == 'existing':
        (tmp_path / 'internal/run').mkdir(parents=True)
        (tmp_path / 'internal/run/keep').write_text('Previous unknown outcome')
    elif change == 'symlink':
        (tmp_path / 'elsewhere').mkdir()
        (tmp_path / 'internal').symlink_to(tmp_path / 'elsewhere', target_is_directory=True)
    calls = []
    with pytest.raises((WorkCommandError, ValueError, FileExistsError)):
        run_commands(text.encode(), job, tmp_path, 'internal/run', lambda: calls.append(True), lambda value: value)
    assert calls == []
    if change == 'existing':
        assert (tmp_path / 'internal/run/keep').read_text() == 'Previous unknown outcome'


class Client:
    def __init__(self):
        self.calls = []

    def execute_kw(self, model, method, args, kwargs):
        self.calls.append((model, method, args, kwargs))
        assert model == MODEL and method == 'apply'
        receipts = []
        for op in args[0]:
            assert len(op['verify']) == 1
            record = {'id': 17, **op['verify'][0]['expected'], 'native_output': 'ODOO ONLY'}
            receipts.append({'key': op['key'], 'state': 'verified',
                'request_sha256': transport_contract().digest(op), 'sources': copy.deepcopy(op['sources']),
                'readbacks': [{'model': op['verify'][0]['model'], 'records': [record]}]})
        return {'receipts': receipts}


def test_cli_text_stdin_retains_exact_bytes_and_native_evidence_without_json_authoring(tmp_path, monkeypatch, capsys):
    job, checksum = setup_job(tmp_path)
    client = Client()
    text = "record first --source 7 --model res.partner --create --text name 'Exact source name' --read native_output\n"
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: client)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(text))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'work', '-', '--output', 'internal/run'])
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert len(client.calls) == 1
    assert result['input']['sha256'] == hashlib.sha256(text.encode()).hexdigest()
    assert result['source_hashes'] == {SOURCE['source_path']: checksum}
    assert result['receipt_summaries'][0]['readbacks'][0]['records'] == [{'id': 17, 'native_output': 'ODOO ONLY'}]
    assert (tmp_path / result['input']['path']).read_bytes() == text.encode()
    native = json.loads((tmp_path / result['saved']['path']).read_text())
    assert native['receipts'][0]['readbacks'][0]['records'][0]['name'] == 'Exact source name'
    assert (tmp_path / 'internal/run/commands.txt').stat().st_mode & 0o777 == 0o600


def test_cli_local_rejection_is_compact_and_no_rpc_or_classification_retry(tmp_path, monkeypatch, capsys):
    job, _ = setup_job(tmp_path)
    calls = []
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: calls.append(True))
    monkeypatch.setattr(sys, 'stdin', io.StringIO('record x --source 7 --model res.partner --create --number x 1+2'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'work', '-', '--output', 'internal/run'])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2 and calls == []
    output = capsys.readouterr()
    assert output.out == ''
    diagnostic = json.loads(output.err)
    assert diagnostic['ledger_dispatch'] == 'not_called' and not diagnostic['retried']
    assert len(output.err) < 1024


def test_uncertain_bank_dispatch_stops_without_replaying_prior_checkpoint(tmp_path, monkeypatch):
    job, _ = setup_job(tmp_path)
    called = []
    def match_bank(client, selection, workspace):
        called.append(selection['key'])
        if selection['key'] == 'second':
            raise TimeoutError('Lost response after native invocation')
        return {'status': 'internal_helper_limit', 'owner': 'internal', 'reason': 'unproven shape', 'mutation_performed': False}
    monkeypatch.setattr(jev_helpers, 'match_bank', match_bank)
    text = MATCH + MATCH.replace('bank-v1', 'second').replace('--bank 1 ', '--bank 2 ').replace('--counterpart 10 ', '--counterpart 20 ')
    text += MATCH.replace('bank-v1', 'third').replace('--bank 1 ', '--bank 3 ').replace('--counterpart 10 ', '--counterpart 30 ')
    with pytest.raises(TimeoutError):
        run_commands(text.encode(), job, tmp_path, 'internal/run', lambda: object(), lambda value: value)
    assert called == ['bank-v1', 'second']
    assert json.loads((tmp_path / 'internal/run/match-001.json').read_text())['outcome']['owner'] == 'internal'
    assert not (tmp_path / 'internal/run/match-002.json').exists()
    failure = json.loads((tmp_path / 'internal/run/failure.json').read_text())
    assert failure['phase'] == 'native_dispatch_outcome_uncertain' and failure['keys'] == ['bank-v1', 'second', 'third']
    assert not failure['retried']


def test_source_bound_requests_are_retained_before_uncertain_native_call(tmp_path):
    job, _ = setup_job(tmp_path)
    class Unknown:
        def execute_kw(self, *args):
            assert (tmp_path / 'internal/run/request.json').exists()
            raise TimeoutError('Lost outcome')
    with pytest.raises(TimeoutError):
        run_commands(b'record first --source 7 --model res.partner --create --text name First', job, tmp_path,
                     'internal/run', Unknown, lambda value: value)
    assert json.loads((tmp_path / 'internal/run/failure.json').read_text())['keys'] == ['first']


def test_explicit_evidence_and_no_ref_keep_unknown_identifiers_without_inventing(tmp_path):
    job, checksum = setup_job(tmp_path)
    text = INVOICE.replace('--source 7', f'--evidence {SOURCE["source_path"]} {checksum}').replace('--copy-span ref s7-embedded 12 1 9', '--no-ref')
    plan = compile_commands(text, [])
    assert 'ref' not in plan['records'][0]['values']
    assert plan['records'][0]['sources'] == [{'reference': SOURCE['source_path'], 'sha256': checksum}]


def test_text_is_never_shell_expanded_or_executed():
    plan = compile_commands("record x --source 7 --model res.partner --create --text name '$(touch SHOULD_NOT_EXIST) `uname`'", [SOURCE])
    assert plan['records'][0]['values']['name'] == '$(touch SHOULD_NOT_EXIST) `uname`'


def test_large_source_integer_literal_is_not_silently_changed():
    value = 9007199254740993
    plan = compile_commands(f'record x --source 7 --model res.partner --create --number source_value {value}', [SOURCE])
    assert plan['records'][0]['values']['source_value'] == value
    assert type(plan['records'][0]['values']['source_value']) is int


def test_untrusted_unknown_flag_diagnostic_is_bounded():
    with pytest.raises(WorkCommandError) as error:
        compile_commands('record x --source 7 --model res.partner --create --unknown ' + 'x' * 10000, [SOURCE])
    assert len(str(error.value)) < 600


@pytest.mark.parametrize('selector,line', [
    ('--copy amount s7-text:L1:T1', '17.50'),
    ('--copy-line amount s7-text 1', '17.50'),
    ('--copy-span amount s7-text 1 2 7', 'X 17.50 end'),
    ("--copy-after amount s7-text 1 'amount='", 'amount=17.50'),
    ("--copy-between amount s7-text 1 'amount=' ';'", 'amount=17.50;'),
    ("--copy-column amount s7-text 1 ',' 2", 'date,17.50,ref'),
])
def test_numeric_copy_selectors_feed_identical_native_input_and_readback(tmp_path, selector, line):
    from eisledger.source_identifiers import resolve_work_sources
    job, checksum = setup_job(tmp_path)
    snapshot = {'texts': {'s7-text': {'lines': [line]}}}
    original = copy.deepcopy(snapshot)
    text = f'record bank --source 7 --model account.bank.statement.line --create {selector} --as-number amount'
    client = Client()
    run_commands(text.encode(), job, tmp_path, 'internal/run', lambda: client,
                 lambda v: resolve_work_sources(v, snapshot))
    operation, = client.calls[0][2][0]
    assert operation['steps'][0]['args'][0]['amount'] == 17.5
    assert operation['verify'][0]['expected']['amount'] == 17.5
    assert type(operation['verify'][0]['expected']['amount']) is float
    assert operation['sources'] == [{'reference': SOURCE['source_path'], 'sha256': checksum}]
    assert snapshot == original
    assert (tmp_path/'internal/run/commands.txt').read_text() == text
    plan = json.loads((tmp_path/'internal/run/plan.json').read_text())
    assert plan['records'][0]['values']['amount']['$as'] == 'number'
    assert '$source' in plan['records'][0]['values']['amount']


@pytest.mark.parametrize('literal', ['1,234','1+2','NaN','Infinity','1e999','17.0000000000000001',' 17.50 '])
def test_bad_later_numeric_copy_rejects_entire_batch_before_client(tmp_path, literal):
    from eisledger.source_identifiers import resolve_work_sources
    job, _ = setup_job(tmp_path)
    snapshot = {'texts': {'s7-text': {'lines': [literal]}}}
    text = ('record first --source 7 --model res.partner --create --text name Supported\n'
            'record bank --source 7 --model account.bank.statement.line --create '
            '--copy-line amount s7-text 1 --as-number amount')
    calls = []
    with pytest.raises(WorkCommandError, match='Source copy at /1/steps/0/args/0/amount'):
        run_commands(text.encode(),job,tmp_path,'internal/run',lambda:calls.append(True),
                     lambda v:resolve_work_sources(v,snapshot))
    assert calls == []
    assert json.loads((tmp_path/'internal/run/failure.json').read_text())['ledger_dispatch']=='not_called'


@pytest.mark.parametrize('flags', [
    '--as-number absent',
    '--number amount 17.50 --as-number amount',
    '--copy-line amount s7-text 1 --as-number amount --as-number amount',
    '--copy-line amount s7-text 1 --as-number amount --expect-number amount 18',
])
def test_numeric_modifier_requires_one_copy_without_conflicting_expectation(flags):
    with pytest.raises(WorkCommandError):
        compile_commands('record bank --source 7 --model account.bank.statement.line --create '+flags,[SOURCE])


def test_plain_copy_preserves_identifier_and_numeric_copy_preserves_sign():
    from eisledger.source_identifiers import resolve_work_sources
    snapshot={'texts':{'s7-text':{'lines':['001234;-1500.00']}}}
    plan=compile_commands("record bank --source 7 --model account.bank.statement.line --create --copy-column payment_ref s7-text 1 ';' 1 --copy-column amount s7-text 1 ';' 2 --as-number amount",[SOURCE])
    operation,=resolve_work_sources(compile_records(plan),snapshot)
    assert operation['steps'][0]['args'][0]=={'payment_ref':'001234','amount':-1500.0}
    assert operation['verify'][0]['expected']=={'payment_ref':'001234','amount':-1500.0}


def test_oversized_input_is_rejected_without_claiming_complete_retention(tmp_path):
    from eisledger.workbench_commands import MAX_INPUT_BYTES
    job, _ = setup_job(tmp_path)
    called = []
    with pytest.raises(WorkCommandError, match='4MiB'):
        run_commands(b'x' * (MAX_INPUT_BYTES + 100), job, tmp_path, 'internal/run',
                     lambda: called.append(True), lambda v: v)
    assert called == []
    failure = json.loads((tmp_path / 'internal/run/failure.json').read_text())
    assert failure['input']['complete_input'] is False
    assert (tmp_path / failure['input']['path']).stat().st_size == MAX_INPUT_BYTES + 1


@pytest.mark.parametrize('state', ['unknown', 'printed', 'conflicting'])
def test_explicit_unresolved_dependency_allows_draft_but_not_posting(state):
    conditions = {'deduction': {'state': state, 'scope': 'Company August 2026 purchase deduction', 'reason': 'Entitlement unresolved'}}
    text = INVOICE.replace('--post', '--post --depends-on deduction')
    with pytest.raises(WorkCommandError, match='Unresolved dependency deduction'):
        compile_commands(text, [SOURCE], conditions=conditions)
    draft = compile_commands(text.replace('--post', '--draft'), [SOURCE], conditions=conditions)
    assert draft['records'][0]['actions'] == []
    # Filing frequency is independent of posting unless deliberately selected.
    assert compile_commands(INVOICE, [SOURCE], conditions={'frequency': conditions['deduction']})['records'][0]['actions'] == ['action_post']


def test_supported_condition_preserves_native_request_and_unknown_handle_fails():
    text = INVOICE.replace('--post', '--post --depends-on eligibility')
    expected = compile_commands(INVOICE, [SOURCE])
    assert compile_commands(text, [SOURCE], conditions={'eligibility': {'state': 'supported'}}) == expected
    with pytest.raises(WorkCommandError, match='Unknown dependency'):
        compile_commands(text, [SOURCE])


def test_invoice_hold_preserves_independent_cash_and_declared_ownership_boundary():
    conditions = {'tax': {'state': 'unknown', 'reason': 'Invoice tax treatment unresolved'},
                  'bank_owner': {'state': 'supported', 'reason': 'Company statement holder evidenced'}}
    draft = INVOICE.replace('--post', '--draft --depends-on tax')
    cash = ('record cash --source 7 --model account.bank.statement.line --create '
            '--depends-on bank_owner --id journal_id 6 --text date 2026-05-31 '
            '--number amount 117 --text payment_ref source-cash --read move_id\n')
    plan = compile_commands(draft + cash, [SOURCE], conditions=conditions)
    operations = compile_records(plan)
    assert len(operations) == 2
    assert all(step['method'] != 'action_post' for step in operations[0]['steps'])
    assert operations[1]['steps'][0]['model'] == 'account.bank.statement.line'
    assert operations[1]['steps'][0]['args'][0]['amount'] == 117
    assert operations[1]['verify'][0]['expected']['payment_ref'] == 'source-cash'
    # Changing ownership affects bank import, not the independent invoice draft.
    conditions['bank_owner']['state'] = 'unknown'
    conditions['bank_owner']['reason'] = 'Statement holder is ambiguous'
    with pytest.raises(WorkCommandError, match='Unresolved dependency bank_owner'):
        compile_commands(cash, [SOURCE], conditions=conditions)
    assert compile_commands(draft, [SOURCE], conditions=conditions)['records'][0]['actions'] == []


def test_delimiter_copy_failure_returns_exact_local_inspection_without_rpc(tmp_path, monkeypatch, capsys):
    job, checksum = setup_job(tmp_path)
    snapshot = {'texts': {'s7-embedded': {'source_path': SOURCE['source_path'], 'source_sha256': checksum,
        'channel': 'embedded', 'page': None, 'lines': ['Actual name: Source Company']}}}
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setattr(odoo_cli, '_source_catalog', lambda: snapshot)
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: pytest.fail('Copy failure must be before RPC'))
    monkeypatch.setattr(sys, 'stdin', io.StringIO(
        "record company --source 7 --model res.company --ids 1 --copy-after name s7-embedded 1 'Guessed prefix: '\n"))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'work', '-', '--output', 'internal/failed-copy'])
    with pytest.raises(SystemExit) as stopped:
        odoo_cli.main()
    assert stopped.value.code == 2
    diagnostic = json.loads(capsys.readouterr().err)
    assert diagnostic['ledger_dispatch'] == 'not_called' and not diagnostic['retried']
    assert diagnostic['recovery_argv'] == ['eisledger-odoo', 'inspect', '--source', 's7-embedded',
        '--first', '1', '--limit', '1', '--tokens']
    assert 'Source Company' not in diagnostic['reason']
    monkeypatch.setattr(sys, 'argv', diagnostic['recovery_argv'])
    odoo_cli.main()
    recovered = json.loads(capsys.readouterr().out)
    assert recovered['lines'][0]['text'] == 'Actual name: Source Company'
    assert recovered['lines'][0]['tokens']
    assert (tmp_path / 'internal/failed-copy/commands.txt').exists()
