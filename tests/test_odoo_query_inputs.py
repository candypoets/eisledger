"""Native selectors and saved reads: isolated mocked RPC, no ledger calculations."""
import hashlib
import json
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger.odoo_query_inputs import native_filters
from eisledger.odoo_receipts import feedback, summaries


@pytest.fixture
def environment(tmp_path, monkeypatch):
    workspace, job = tmp_path / 'workspace', tmp_path / 'job'
    workspace.mkdir(); job.mkdir()
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(workspace))
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    return workspace, job


def invoke(monkeypatch, *argv):
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', *argv])
    odoo_cli.main()


def test_selectors_preserve_literals_types_order_and_native_semantics():
    assert native_filters([
        ['ref', '=', 'text:00017'], ['name', 'ilike', 'text:Acme: services'],
        ['partner_id', '=', 'int:17'], ['reconciled', '=', 'bool:false'],
        ['amount_residual', '>=', 'number:-12.50'], ['id', 'in', 'ids:17,18'],
        ['partner_id.name', 'not ilike', 'text:false'], ['parent_id', 'child_of', 'ids:3,8'],
    ]) == [
        ['ref', '=', '00017'], ['name', 'ilike', 'Acme: services'],
        ['partner_id', '=', 17], ['reconciled', '=', False],
        ['amount_residual', '>=', -12.5], ['id', 'in', [17, 18]],
        ['partner_id.name', 'not ilike', 'false'], ['parent_id', 'child_of', [3, 8]],
    ]


@pytest.mark.parametrize('selector', [
    ['active', '=', 'bool:False'], ['partner_id', '=', 'int:17.0'],
    ['partner_id', '=', 'int:true'], ['id', 'in', 'ids:17,17'],
    ['id', 'in', 'ids:0,17'], ['id', 'in', 'ids:'], ['id', '=', 'ids:17'],
    ['id', 'in', 'int:17'], ['name', 'invented', 'text:private'],
    ['name()', '=', 'text:private'], ['name..id', '=', 'int:17'],
    ['amount', '=', 'number:NaN'], ['amount', '=', 'number:Infinity'],
    ['amount', '=', 'number:1e309'], ['amount', '=', 'number:0.1234567890123456789'],
    ['amount', '=', 'number:17+18'], ['amount', '=', 'number:true'],
])
def test_bad_filter_fails_locally_without_echoing_private_value(environment, monkeypatch, capsys, selector):
    workspace, job = environment
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('No credentials or RPC on invalid selectors'))
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, 'records', 'account.move', '--fields', 'ref', '--where', *selector)
    assert error.value.code == 2
    diagnostic = json.loads(capsys.readouterr().err)
    assert diagnostic['ledger_dispatch'] == 'not_called' and not diagnostic['retried']
    assert diagnostic['help_argv'] == ['eisledger-odoo', 'records', '--help']
    assert 'private' not in diagnostic['reason']
    receipt, = summaries(job, workspace)
    assert receipt['ledger_rpc_proven_not_called'] and not feedback(job, workspace)


@pytest.mark.parametrize('options', [
    ['--where', 'id', '=', 'int:17', '--domain-json', '[]'],
    ['--where', 'id', '=', 'int:17', '--domain-file', 'missing.json'],
    ['--field', '/records/0/state'],
    ['--save', 'internal/native.json', '--field', 'not-a-pointer'],
])
def test_mixed_domain_or_unretained_projection_is_local(environment, monkeypatch, capsys, options):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('Must not connect'))
    with pytest.raises(SystemExit):
        invoke(monkeypatch, 'records', 'account.move', '--fields', 'state', *options)
    assert json.loads(capsys.readouterr().err)['ledger_dispatch'] == 'not_called'


def test_saved_native_page_projects_without_losing_full_values_or_coverage(environment, monkeypatch, capsys):
    workspace, job = environment
    calls = []
    large = {'source_literal': '00017', 'trace': 'retained private value ' * 2000}
    def execute(model, method, args, kwargs):
        calls.append((model, method, args, kwargs))
        if method == 'fields_get':
            return {'state': {'type': 'selection'}, 'ledger_snapshot_json': {'type': 'json'}}
        assert args == [['&', ['id', '>', 0], ['id', 'in', [17, 18]]]]
        assert kwargs == {'fields': ['state', 'ledger_snapshot_json'], 'order': 'id asc', 'limit': 2}
        return [{'id': 17, 'state': 'posted', 'ledger_snapshot_json': large},
                {'id': 18, 'state': 'draft', 'ledger_snapshot_json': {}}]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'account.move', '--fields', 'state', 'ledger_snapshot_json',
           '--where', 'id', 'in', 'ids:17,18', '--limit', '1', '--save', 'internal/moves.json',
           '--field', '/records/0/state')
    output = capsys.readouterr().out
    result = json.loads(output)
    assert result['/records/0/state'] == 'posted'
    assert result['count'] == 1 and result['has_more'] and result['next_after'] == 17
    assert 'retained private value' not in output
    saved = workspace / result['saved']['path']
    assert saved.stat().st_mode & 0o777 == 0o600
    assert result['saved']['sha256'] == hashlib.sha256(saved.read_bytes()).hexdigest()
    native = json.loads(saved.read_text())
    assert native['records'][0]['ledger_snapshot_json'] == large
    assert native['query'] == {'model': 'account.move', 'fields': ['state', 'ledger_snapshot_json'],
                              'domain': [['id', 'in', [17, 18]]], 'limit': 1, 'after': 0, 'context': {}}
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('Saved inspection must be local'))
    invoke(monkeypatch, 'inspect', '--saved', result['saved']['path'], '--sha256', result['saved']['sha256'],
           '--field', '/records/0/ledger_snapshot_json/source_literal')
    assert '00017' in capsys.readouterr().out
    assert len(calls) == 2 and not feedback(job, workspace)
    with pytest.raises(SystemExit):
        invoke(monkeypatch, 'records', 'account.move', '--fields', 'state', '--save', 'internal/moves.json')
    assert json.loads(capsys.readouterr().err)['ledger_dispatch'] == 'not_called'


def test_archived_read_is_explicit_and_continuation_preserves_selectors(environment, monkeypatch, capsys):
    def execute(model, method, args, kwargs):
        if method == 'fields_get': return {'name': {'type': 'char'}, 'active': {'type': 'boolean'}}
        assert args == [['&', ['id', '>', 17], ['id', 'in', [17, 177]]]]
        assert kwargs['context'] == {'active_test': False} and kwargs['order'] == 'id asc'
        return [{'id': 177, 'name': 'Native tax', 'active': False}]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'account.tax', '--fields', 'name', 'active',
           '--where', 'id', 'in', 'ids:17,177', '--include-inactive', '--after', '17')
    result = json.loads(capsys.readouterr().out)
    assert result['records'][0]['active'] is False and not result['has_more']


def test_missing_field_blocker_cannot_be_hidden_by_projection(environment, monkeypatch, capsys):
    def execute(model, method, args, kwargs):
        assert method == 'fields_get'
        return {'name': {'type': 'char'}}
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'account.tax', '--fields', 'name', 'missing',
           '--save', 'internal/blocked.json', '--field', '/records')
    result = json.loads(capsys.readouterr().out)
    assert result['state'] == 'blocked' and result['/records'] is None and result['has_more'] is None
    assert result['blocker']['missing_fields'] == ['missing'] and result['query_executed'] is False


def test_bad_saved_pointer_returns_retained_evidence_without_native_retry(environment, monkeypatch, capsys):
    workspace, job = environment
    calls = []
    def execute(model, method, args, kwargs):
        calls.append(method)
        return {'state': {'type': 'selection'}} if method == 'fields_get' else [{'id': 17, 'state': 'posted'}]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    with pytest.raises(SystemExit):
        invoke(monkeypatch, 'records', 'account.move', '--fields', 'state',
               '--save', 'internal/moves.json', '--field', '/records/0/guessed')
    diagnostic = json.loads(capsys.readouterr().err)
    assert diagnostic['error'] == 'invalid_saved_field' and diagnostic['ledger_dispatch'] == 'dispatched'
    assert '/records/0/state' in diagnostic['reason'] and not diagnostic['retried']
    assert (workspace / diagnostic['saved']['path']).exists()
    assert calls == ['fields_get', 'search_read']
    # A successful read is not confused with a proven zero-RPC rejection.
    receipt, = summaries(job, workspace)
    assert receipt['rpc_succeeded'] == 2 and not receipt['ledger_rpc_proven_not_called']


def test_complex_json_domains_keep_original_native_logic(environment, monkeypatch, capsys):
    domain = ['|', ['name', '=', 'A'], ['name', '=', 'B']]
    def execute(model, method, args, kwargs):
        if method == 'fields_get': return {'name': {'type': 'char'}}
        assert args == [['&', ['id', '>', 0], *domain]]
        assert 'context' not in kwargs
        return []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'res.partner', '--fields', 'name', '--domain-json', json.dumps(domain))
    assert json.loads(capsys.readouterr().out)['count'] == 0


def test_unknown_cli_flag_is_compact_and_does_not_echo_values(environment, monkeypatch, capsys):
    workspace, job = environment
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('Must not connect'))
    with pytest.raises(SystemExit):
        invoke(monkeypatch, 'records', 'res.partner', '--fields', 'name', '--bogus', 'PRIVATE VALUE' * 1000)
    error = capsys.readouterr().err
    diagnostic = json.loads(error)
    assert len(error) < 600 and 'PRIVATE' not in error and 'usage:' not in error
    assert diagnostic['ledger_dispatch'] == 'not_called' and '--bogus' in diagnostic['reason']
    assert diagnostic['help_argv'] == ['eisledger-odoo', 'records', '--help']


def test_post_rpc_argument_error_is_not_mislabeled_as_zero_rpc(environment, monkeypatch, capsys):
    workspace, job = environment
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=lambda *a: {'topics': []}))
    with pytest.raises(SystemExit):
        invoke(monkeypatch, 'knowledge', 'payroll', '--document', 'missing.md')
    diagnostic = json.loads(capsys.readouterr().err)
    assert diagnostic['ledger_dispatch'] == 'dispatched'
    receipt, = summaries(job, workspace)
    assert receipt['rpc_succeeded'] == 1 and not receipt['ledger_rpc_proven_not_called']


def test_text_membership_preserves_string_values_and_csv_quoting():
    assert native_filters([['code', 'in', 'texts:FR,DE,IE'],
                           ['name', 'not in', 'texts:"Acme, SA", false,00017']]) == [
        ['code', 'in', ['FR', 'DE', 'IE']], ['name', 'not in', ['Acme, SA', ' false', '00017']]]


@pytest.mark.parametrize('operator,value', [('=', 'FR,DE'), ('in', ''), ('in', 'FR,,DE'),
    ('in', 'FR\nDE'), ('in', '"FR,DE'), ('child_of', 'FR,DE')])
def test_invalid_text_lists_fail_without_guessing(operator, value):
    with pytest.raises(ValueError):
        native_filters([['code', operator, 'texts:' + value]])


def test_native_simple_filters_validate_metadata_once_and_preserve_text(environment, monkeypatch, capsys):
    workspace, _ = environment
    calls = []
    def execute(model, method, args, kwargs):
        calls.append((method, args, kwargs))
        if method == 'fields_get':
            return {'id': {'type': 'integer'}, 'code': {'type': 'char'}, 'parent_id': {'type': 'many2one'},
                    'active': {'type': 'boolean'}}
        assert args == [['&', ['id', '>', 0], ['parent_id', '=', 13], ['active', '=', False], ['code', 'in', ['001', 'false']]]]
        return [{'id': 7, 'code': '001'}]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'res.country', '--fields', 'id', 'code', '--in', 'code', '001', 'false',
           '--eq', 'parent_id', '13', '--eq', 'active', 'false', '--save', 'internal/country.json')
    result = json.loads(capsys.readouterr().out)
    assert [c[0] for c in calls] == ['fields_get', 'search_read']
    assert result['records'] == [{'id': 7, 'code': '001'}]
    retained = json.loads((workspace / result['saved']['path']).read_text())
    assert retained['query']['domain'] == result['resolved_domain']


@pytest.mark.parametrize('kind,value', [('many2one','abc'), ('many2one','0'), ('integer','1+2'),
    ('boolean','False'), ('date','2026-02-30'), ('date','2026-1-1'), ('float','NaN'),
    ('float','0.1234567890123456789'), ('selection','invented'), ('json','anything')])
def test_invalid_simple_filter_never_dispatches_record_query(environment, monkeypatch, capsys, kind, value):
    calls = []
    def execute(model, method, args, kwargs):
        calls.append(method)
        assert method == 'fields_get'
        return {'id': {'type': 'integer'}, 'target': {'type': kind, 'selection': [['actual','Actual']]}}
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'test.model', '--fields', 'id', '--eq', 'target', value)
    result = json.loads(capsys.readouterr().out)
    assert result['query_executed'] is False and result['records'] is None
    assert result['blocker']['reason'] == 'invalid_native_filter' and calls == ['fields_get']


@pytest.mark.parametrize('extra', [('--in','code'), ('--eq','foo.bar','1'), ('--eq','id','1','--domain-json','[]')])
def test_simple_syntax_rejects_before_any_rpc(environment, monkeypatch, extra):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('No client for invalid local input'))
    with pytest.raises(SystemExit): invoke(monkeypatch, 'records','test.model','--fields','id', *extra)


def test_simple_and_typed_filters_compose_as_native_and(environment, monkeypatch, capsys):
    def execute(model,method,args,kwargs):
        if method=='fields_get': return {'id':{'type':'integer'},'name':{'type':'char'}}
        assert args==[['&',['id','>',0],['name','=','Exact'],['id','=',17]]]
        return []
    monkeypatch.setattr(odoo_cli,'_client',lambda:SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch,'records','res.partner','--fields','id','name','--eq','id','17','--where','name','=','text:Exact')
    assert json.loads(capsys.readouterr().out)['count']==0


def test_native_form_cli_saves_observations_without_source_claim(environment, monkeypatch, capsys):
    calls=[]
    def execute(model,method,args,kwargs):
        calls.append(method)
        return {'company_type':{'type':'selection','selection':[['person','Person'],['company','Company']]}} if method=='fields_get' else {'company_type':'person'}
    monkeypatch.setattr(odoo_cli,'_client',lambda:SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch,'form','res.partner','--save','internal/partner-form.json')
    result=json.loads(capsys.readouterr().out)
    assert calls==['fields_get','default_get']
    assert result['native_defaults']['company_type']=='person'
    assert result['result_handle'].startswith('internal/partner-form.json@')
    assert 'not source evidence' in result['semantics']


@pytest.mark.parametrize('argv,expected', [
    (('--where', 'code', '=like', '61%'), ['code', '=like', '61%']),
    (('--where', 'code =like 61%'), ['code', '=like', '61%']),
    (('--where', 'name ilike deposit'), ['name', 'ilike', 'deposit']),
    (('--where', 'name', 'not', 'ilike', 'deposit'), ['name', 'not ilike', 'deposit']),
    (('--where', 'name not ilike office support'), ['name', 'not ilike', 'office support']),
    (('--where', 'code', 'in', '001,false'), ['code', 'in', ['001', 'false']]),
    (('--where', 'deprecated', '=', 'false'), ['deprecated', '=', False]),
])
def test_untyped_where_takes_native_type_and_keeps_the_operator(environment, monkeypatch, capsys, argv, expected):
    seen = []
    def execute(model, method, args, kwargs):
        if method == 'fields_get':
            return {'id': {'type': 'integer'}, 'code': {'type': 'char'}, 'name': {'type': 'char'},
                    'deprecated': {'type': 'boolean'}}
        seen.append(args[0])
        return []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'account.account', '--fields', 'id', 'code', *argv)
    json.loads(capsys.readouterr().out)
    assert seen == [['&', ['id', '>', 0], expected]]


def test_oversized_limit_is_clamped_with_complete_paging(environment, monkeypatch, capsys):
    limits = []
    def execute(model, method, args, kwargs):
        if method == 'fields_get':
            return {'id': {'type': 'integer'}, 'code': {'type': 'char'}}
        limits.append(kwargs['limit'])
        return [{'id': i, 'code': str(i)} for i in range(1, kwargs['limit'] + 1)]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, 'records', 'account.account', '--fields', 'id', 'code', '--where', 'code =like 6%', '--limit', '200')
    result = json.loads(capsys.readouterr().out)
    assert limits and max(limits) <= 101
    assert result['limit'] == {'requested': 200, 'applied': 100,
                               'meaning': 'Page size is at most 100; follow next_after while has_more is true.'}
    assert result['has_more'] is True and result['next_after']


@pytest.mark.parametrize('where', [('partner_id.name', 'ilike', 'Acme'), ('code', 'between', '1'), ('code =like',),
                                   ('id', 'child_of', '17'), ('code', '=', '')])
def test_unsupported_untyped_where_fails_locally_with_guidance(environment, monkeypatch, capsys, where):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('No client for invalid local input'))
    with pytest.raises(SystemExit):
        invoke(monkeypatch, 'records', 'account.account', '--fields', 'id', '--where', *where)
    assert json.loads(capsys.readouterr().err)['ledger_dispatch'] == 'not_called'
