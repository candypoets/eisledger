"""Offline tool contracts: no credentials, Docker, Odoo server or paid agent."""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger.odoo import OdooProvisioningError
from eisledger.odoo_artifacts import export_payslip
from eisledger.odoo_output import knowledge_view, payroll_view, records_page


PDF = b'%PDF-1.4\nStored synthetic payslip\n%%EOF\n'
SHA = hashlib.sha256(PDF).hexdigest()


def payroll_client(*, slip=None, attachment=None):
    payslip = {'id': 17, 'lu_payslip_pdf_attachment_id': [51, 'payslip.pdf'],
               'lu_payslip_pdf_sha256': SHA, **(slip or {})}
    document = {'id': 51, 'res_model': 'hr.payslip', 'res_id': 17,
                'mimetype': 'application/pdf', 'datas': base64.b64encode(PDF).decode(),
                **(attachment or {})}
    calls = []
    def execute(model, method, args, kwargs):
        calls.append((model, method, args, kwargs))
        assert method == 'read'  # export must never render/finalize/recalculate
        if model == 'hr.payslip':
            assert args == [[17], ['lu_payslip_pdf_attachment_id', 'lu_payslip_pdf_sha256']]
            assert kwargs == {}
            return [payslip]
        assert model == 'ir.attachment'
        assert args == [[51], ['res_model', 'res_id', 'mimetype', 'datas']]
        assert kwargs == {'context': {'bin_size': False}}
        return [document]
    return SimpleNamespace(execute_kw=execute, calls=calls)


def test_payslip_export_exact_bytes_metadata_and_no_mutations(tmp_path, monkeypatch, capsys):
    client = payroll_client()
    target = tmp_path / 'slip.pdf'
    monkeypatch.setattr(odoo_cli, '_client', lambda: client)
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'export-payslip', '17', str(target)])
    odoo_cli.main()
    output = capsys.readouterr().out
    assert json.loads(output) == {'path': str(target), 'sha256': SHA, 'bytes': len(PDF),
        'odoo_model': 'hr.payslip', 'odoo_id': 17, 'attachment_id': 51}
    assert target.read_bytes() == PDF
    assert target.stat().st_mode & 0o777 == 0o600
    assert base64.b64encode(PDF).decode() not in output
    assert len(client.calls) == 2


@pytest.mark.parametrize('slip,attachment', [
    ({'id': 18}, {}), ({'lu_payslip_pdf_attachment_id': False}, {}),
    ({'lu_payslip_pdf_sha256': False}, {}), ({'lu_payslip_pdf_sha256': '0' * 64}, {}),
    ({}, {'id': 52}), ({}, {'res_model': 'other.model'}), ({}, {'res_id': 18}),
    ({}, {'mimetype': 'text/html'}), ({}, {'datas': 'PRIVATE_NOT_BASE64'}),
    ({}, {'datas': False}), ({}, {'datas': base64.b64encode(b'not pdf').decode()}),
])
def test_payslip_export_rejects_bad_binding_or_bytes_without_file(tmp_path, slip, attachment):
    path = tmp_path / 'slip.pdf'
    with pytest.raises(ValueError) as error:
        export_payslip(payroll_client(slip=slip, attachment=attachment), 17, path)
    assert not path.exists()
    assert 'PRIVATE_NOT_BASE64' not in str(error.value)


@pytest.mark.parametrize('symlink', [False, True])
def test_payslip_never_overwrites_retained_evidence(tmp_path, symlink):
    retained = tmp_path / 'retained.pdf'
    retained.write_bytes(b'retained')
    target = tmp_path / 'slip.pdf'
    if symlink:
        target.symlink_to(retained)
    else:
        target.write_bytes(b'retained')
    with pytest.raises(FileExistsError):
        export_payslip(payroll_client(), 17, target)
    assert retained.read_bytes() == target.read_bytes() == b'retained'


@pytest.mark.parametrize('value', [0, -1, True])
def test_bad_payslip_id_never_dispatches(value, tmp_path):
    client = SimpleNamespace(execute_kw=lambda *a: pytest.fail('must not connect'))
    with pytest.raises(ValueError):
        export_payslip(client, value, tmp_path/'slip.pdf')


def test_record_pagination_has_no_silent_loss_and_keeps_domain_fields():
    seen = []
    source = [{'id': index, 'code': f'62{index}'} for index in (3, 8, 15, 21, 30)]
    def execute(model, method, args, kwargs):
        if method=='fields_get':
            assert args==[['code']] and kwargs=={'attributes':['type','relation']}
            return {'code':{'type':'char'}}
        assert (model, method) == ('account.account', 'search_read')
        assert kwargs == {'fields': ['code'], 'order': 'id asc', 'limit': 3}
        assert args[0][0] == '&' and args[0][2:] == [['code', '=like', '62%']]
        after = args[0][1][2]
        seen.append(after)
        return [row for row in source if row['id'] > after][:3]
    client = SimpleNamespace(execute_kw=execute)
    after, rows = 0, []
    while True:
        page = records_page(client, 'account.account', ['code'], [['code', '=like', '62%']], 2, after)
        assert page['count'] == len(page['records'])
        rows.extend(page['records'])
        if not page['has_more']:
            assert page['next_after'] is None
            break
        after = page['next_after']
    assert rows == source and seen == [0, 8, 21]


@pytest.mark.parametrize('rows', [[{'id': 3}, {'id': 3}], [{'id': 8}, {'id': 3}], [{'id': 0}]])
def test_bad_record_order_does_not_claim_a_complete_page(rows):
    client = SimpleNamespace(execute_kw=lambda model,method,*a: {'code':{'type':'char'}} if method=='fields_get' else rows)
    with pytest.raises(ValueError, match='boundary'):
        records_page(client, 'account.account', ['code'], [], 40)


def test_unknown_record_fields_are_explicit_blockers_before_query_not_empty_results():
    calls=[]
    def execute(*args):calls.append(args);return {'code':{'type':'char'}}
    result=records_page(SimpleNamespace(execute_kw=execute),'account.account',['code','invented_localization_field'],[],40)
    assert len(calls)==1 and calls[0][1]=='fields_get'
    assert result['state']=='blocked' and result['query_executed'] is False
    assert result['records'] is None and result['count'] is None and result['has_more'] is None
    assert result['blocker']['missing_fields']==['invented_localization_field']
    assert result['supported_requested_fields']=={'code':{'type':'char'}}


def knowledge_fixture():
    return {'schema_version': 1, 'company_id': 1, 'topics': [{
        'id': 'payroll', 'upgrade_pending': True, 'database_version': 'old',
        'code_version': 'new', 'documents': [{'resource': 'module/doc.md', 'sha256': 'a'*64,
            'text': '# Overview\n\nRead carefully.\n## Calculate\n\nDo work.\n```sh\n# not a heading\n```\n## Verify\n\nCheck work.\n'}],
        'models': {'model': {'available': True, 'fields': {'name': {'help': 'long'*100}},
            'missing_fields': ['required_missing'], 'methods': {'inspect': True, 'prepare': False}}}}]}


def test_knowledge_overview_and_sections_are_lossless_and_versioned():
    original = knowledge_fixture()
    before = deepcopy(original)
    overview = knowledge_view(original)
    topic = overview['topics'][0]
    doc = topic['documents'][0]
    assert 'text' not in doc
    assert doc['sha256'] == 'a'*64
    assert [s['heading'] for s in doc['sections']] == ['Overview', 'Calculate', 'Verify']
    assert topic['upgrade_pending'] is True and topic['database_version'] == 'old'
    assert topic['models']['model']['missing_fields'] == ['required_missing']
    assert topic['models']['model']['methods']['prepare'] is False
    pieces = [knowledge_view(original, document='module/doc.md', section=n)
              ['topics'][0]['documents'][0]['text'] for n in range(1, 4)]
    assert ''.join(pieces) == before['topics'][0]['documents'][0]['text']
    assert knowledge_view(original, full=True) == original == before


def test_unknown_knowledge_selection_is_not_silently_empty():
    with pytest.raises(ValueError, match='document'):
        knowledge_view(knowledge_fixture(), document='typo.md')
    with pytest.raises(ValueError, match='section'):
        knowledge_view(knowledge_fixture(), document='module/doc.md', section=999)


def case_fixture():
    def snap(payload):
        return {'sha256': 'a'*64, 'valid_json': True, 'canonical': True, 'payload': payload}
    return {'schema_version': 1, 'cases': [{'id': 17, 'company_id': 1,
        'expert_review_readiness': 'not_ready',
        'latest_attempt': {'issues': [{'code': 'missing_input', 'category': 'agent_action'}]},
        'authority_documents': [{'id': 9, 'facts': [{'key': 'source_fact', 'value': 'TST001'}]}],
        'payslip': {'id': 13, 'input_digest': 'i'*64,
            'calculation_trace': snap({'details': 'calculation'*10000}),
            'statutory_input': snap({'paid_hours': '173', 'theoretical_hours': '173',
                'contract_scheduled_hours': '173', 'history_context': 'history'*10000}),
            'subject_snapshot': snap({'original_evidence': 'evidence'*10000}),
            'statutory_result': snap({'amounts': {'net': '3085.88'}, 'warnings': ['review'],
                'trace': 'trace'*1000, 'future_diagnostic': 'keep this'}),
            'exception_payload': snap({'issues': [{'code': 'blocking'}]}),
            'finalization_blockers': 'Needs action',
            'salary_lines': [{'code': 'NET', 'total': '3085.88'}],
            'payslip_pdf': {'attachment_id': 51, 'digest_matches': False},
            'declaration_artifacts': [{'excluded_payslip_count': 1, 'exception_details': 'missing'}],
            'future_diagnostic': 'Never hide this'}}]}


def test_payroll_projection_preserves_hours_amounts_all_issues_and_original_evidence():
    original = case_fixture()
    before = deepcopy(original)
    summary = payroll_view(original)
    case, slip = summary['cases'][0], summary['cases'][0]['payslip']
    assert case['latest_attempt'] == before['cases'][0]['latest_attempt']
    assert case['authority_documents'] == before['cases'][0]['authority_documents']
    for key in ('exception_payload', 'finalization_blockers', 'salary_lines', 'payslip_pdf',
                'declaration_artifacts', 'future_diagnostic'):
        assert slip[key] == before['cases'][0]['payslip'][key]
    assert slip['effective_inputs']['paid_hours'] == '173'
    assert slip['result'] == {'amounts': {'net': '3085.88'}, 'warnings': ['review'],
                             'future_diagnostic': 'keep this'}
    assert slip['statutory_input']['sha256'] == 'a'*64
    assert len(slip['omitted_detail']) == 4
    assert len(json.dumps(summary)) < len(json.dumps(original)) / 20
    assert original == before


@pytest.mark.parametrize('full', [True, False])
def test_payroll_call_full_escape_hatch_no_extra_rpcs(monkeypatch, capsys, full):
    calls = []
    original = case_fixture()
    def execute(*args):
        calls.append(args)
        return original
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'eisledger.lu.payroll.case',
        'inspect', '--args-json', '[[17]]'] + (['--full'] if full else []))
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert calls == [('eisledger.lu.payroll.case', 'inspect', [[17]], {})]
    assert result == (original if full else payroll_view(original))


def test_regex_like_match_is_literal_with_diagnostic_and_repeatable_alternatives():
    client = SimpleNamespace(execute_kw=lambda *a: {'tax_rate': {'string': 'Rate'},
        'input_digest': {'string': 'Digest'}, 'other': {'string': 'Other'}})
    empty = odoo_cli.describe_fields(client, 'model', [], 'tax|digest')
    assert empty['fields'] == {} and empty['match_mode'] == 'literal_substring_any'
    assert 'not regex' in empty['hint']
    found = odoo_cli.describe_fields(client, 'model', [], ['TAX', 'digest'])
    assert set(found['fields']) == {'tax_rate', 'input_digest'}


def test_invalid_field_error_is_concise_not_retried_and_receipt_remains_failed(tmp_path, monkeypatch, capsys):
    calls = []
    def execute(*args):
        calls.append(args)
        if args[1] == 'fields_get':
            assert args == ('hr.payslip', 'fields_get', [[]],
                            {'attributes': ['type', 'relation', 'required']})
            return {'lu_paid_hours': {'type': 'float', 'required': False}}
        raise OdooProvisioningError("Invalid field 'wrong_hours' on model 'hr.payslip'")
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(tmp_path))
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'hr.payslip', 'read',
                                    '--args-json', '[[17],["wrong_hours"]]'])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2 and [c[1] for c in calls] == ['read', 'fields_get']
    result = json.loads(capsys.readouterr().err)
    assert result['field'] == 'wrong_hours' and result['retried'] is False
    assert result['schema_lookup'] == 'available'
    assert result['candidates'] == {'lu_paid_hours': {'type': 'float', 'required': False}}
    receipt, = (tmp_path/'odoo-calls').glob('*.jsonl')
    events = [json.loads(line) for line in receipt.read_text().splitlines()]
    assert events[-1]['status'] == 'failed'
    assert any(e['status'] == 'rpc_uncertain' for e in events)
    assert any(e['status'] == 'rpc_succeeded' for e in events)


@pytest.mark.parametrize('command', list(odoo_cli.CLI_EXAMPLES))
def test_every_command_help_has_examples_without_credentials(monkeypatch, capsys, command):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('help must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', command, '--help'])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 0
    assert 'Examples' in capsys.readouterr().out


@pytest.mark.parametrize('argv', [
    ['knowledge', '--document', 'doc.md'], ['knowledge', 'payroll', '--section', '1'],
    ['knowledge', 'payroll', '--full', '--document', 'doc.md'],
    ['records', 'model', '--fields', 'name', '--limit', '0'],
    ['records', 'model', '--fields', 'name', '--limit', '101'],
    ['records', 'model', '--fields', 'name', '--after', '-1'],
])
def test_bad_selections_rejected_before_connect(monkeypatch, argv):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', *argv])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2


@pytest.mark.parametrize('command', ['call', 'fields', 'records', 'search-read', 'knowledge'])
def test_documented_read_examples_are_executable(monkeypatch, capsys, command):
    calls = []
    def execute(model, method, args, kwargs):
        calls.append((model, method, args, kwargs))
        if method == 'fields_get':
            return {'lu_input_digest': {'type': 'char', 'string': 'Digest'}}
        if method == 'describe':
            return {'topics': []}
        return []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', shlex.split(odoo_cli.CLI_EXAMPLES[command].splitlines()[0]))
    odoo_cli.main()
    json.loads(capsys.readouterr().out)
    assert len(calls) == 1


def test_employer_identity_is_in_report_body_not_dependent_on_layout_header():
    from lxml import etree
    root = Path(__file__).resolve().parents[1] / 'odoo_addons'
    base = etree.parse(str(root/'payroll/views/report_payslip.xml'))
    extension = etree.parse(str(root/'eisledger_lu_payroll/report/payslip_report.xml'))
    anchor, = base.xpath('//h2')
    assert anchor.getparent().get('class') == 'page'
    employer, = extension.xpath('//xpath[@expr="//h2"]/p[@class="eisledger-payslip-employer"]')
    assert employer.xpath('.//span/@t-field') == ['o.company_id.name']
    assert employer.get('t-if') is None  # not conditional on ruleset/simulation/header


@pytest.mark.parametrize('unavailable', [False, True])
def test_field_diagnostic_is_bounded_read_only_and_never_replays_write(monkeypatch, capsys, unavailable):
    calls = []
    fields = {f'lu_paid_hours_{n}': {'type': 'float', 'help': 'PRIVATE',
                                  'record_value': 'PRIVATE'} for n in range(30)}
    def execute(model, method, args, kwargs):
        calls.append((model, method, args, kwargs))
        if method == 'write':
            raise OdooProvisioningError("Invalid field 'paid_hours' on model 'hr.payslip'")
        assert method == 'fields_get'
        if unavailable:
            raise OdooProvisioningError('PRIVATE schema lookup failure')
        return fields
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'hr.payslip', 'write',
        '--args-json', '[[17],{"paid_hours":"PRIVATE"}]'])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    output = capsys.readouterr()
    diagnostic = json.loads(output.err)
    assert error.value.code == 2 and output.out == ''
    assert 'PRIVATE' not in output.err
    assert [c[1] for c in calls] == ['write', 'fields_get']
    assert len(diagnostic['candidates']) <= 8
    assert set(diagnostic['candidates']) <= fields.keys()
    assert diagnostic['retried'] is False
    if unavailable:
        assert diagnostic['schema_lookup'] == 'unavailable'
    else:
        assert diagnostic['schema_lookup'] == 'available'
        assert diagnostic['complete_field_list'] is False
        assert all(set(v) == {'type'} for v in diagnostic['candidates'].values())


@pytest.mark.parametrize('full_value', [True, False])
def test_cli_full_keyword_mistake_rejected_before_connection(monkeypatch, capsys, full_value):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('no RPC for CLI flag misuse'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'eisledger.lu.payroll.case',
        'inspect', '--args-json', '[[17]]', '--kwargs-json', json.dumps({'full': full_value})])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2
    assert '--full is a CLI output flag' in capsys.readouterr().err


def test_full_keyword_is_not_globally_reserved_for_custom_odoo_methods(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(
        execute_kw=lambda *args: calls.append(args) or {'custom': True}))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'custom.model',
        'inspect', '--kwargs-json', '{"full":true}'])
    odoo_cli.main()
    assert calls == [('custom.model', 'inspect', [], {'full': True})]
    assert json.loads(capsys.readouterr().out) == {'custom': True}


@pytest.mark.parametrize('command', ['call', 'knowledge', 'records', 'search-read'])
def test_compact_and_pretty_output_preserve_every_value(monkeypatch, capsys, command):
    payload = {'identifier': '000017', 'note': 'Été\n  significant spaces  ',
               'zero': 0, 'false': False, 'null': None,
               'blockers': [{'code': 'review', 'message': 'Do not hide this'}]}
    if command == 'knowledge':
        response = knowledge_fixture()
        response['future_diagnostic'] = payload
        args = ['knowledge', 'payroll', '--full']
    elif command == 'records':
        response = [{'id': 17, **payload}]
        args = ['records', 'custom.model', '--fields', 'identifier', 'note']
    else:
        response = payload
        args = [command, 'custom.model', *(['inspect'] if command == 'call' else [])]
    calls = []
    def execute(*a):
        calls.append(a)
        if command=='records' and a[1]=='fields_get':return {'identifier':{'type':'char'},'note':{'type':'text'}}
        return deepcopy(response)
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    outputs = []
    for before, after in [([], []), (['--pretty'], []), ([], ['--pretty'])]:
        monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', *before, *args, *after])
        odoo_cli.main()
        outputs.append(capsys.readouterr().out)
    assert json.loads(outputs[0]) == json.loads(outputs[1]) == json.loads(outputs[2])
    assert outputs[0].count('\n') == 1 and len(outputs[0]) < len(outputs[1])
    assert outputs[1] == outputs[2]
    if command=='records':assert calls[:2]==calls[2:4]==calls[4:6]
    else:assert calls[0] == calls[1] == calls[2]


def test_compact_payroll_preserves_diagnostics_hours_and_salary_line_order(monkeypatch, capsys):
    source = case_fixture()
    slip = source['cases'][0]['payslip']
    slip['salary_lines'] = [dict(id=i, code=f'LINE_{i}', total=str(i),
        quantity='173.0', rate='100.0', name='Retained label') for i in range(40)]
    before = deepcopy(source)
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=lambda *a: source))
    outputs = []
    for pretty in (False, True):
        monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'eisledger.lu.payroll.case',
            'inspect', '--args-json', '[[17]]'] + (['--pretty'] if pretty else []))
        odoo_cli.main()
        outputs.append(capsys.readouterr().out)
    summary = json.loads(outputs[0])
    assert summary == json.loads(outputs[1]) == payroll_view(source)
    assert summary['cases'][0]['payslip']['salary_lines'] == slip['salary_lines']
    assert summary['cases'][0]['payslip']['effective_inputs']['paid_hours'] == '173'
    assert summary['cases'][0]['payslip']['exception_payload'] == slip['exception_payload']
    assert source == before and len(outputs[0]) < len(outputs[1]) * 0.7


@pytest.mark.parametrize('before', [True, False])
def test_pretty_receipts_inspection_does_not_create_recursive_receipts(tmp_path, monkeypatch, capsys, before):
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(tmp_path))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('receipt inspection is local'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', *(
        ['--pretty', 'receipts'] if before else ['receipts', '--pretty'])])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out) == []
    assert not (tmp_path / 'odoo-calls').exists()
