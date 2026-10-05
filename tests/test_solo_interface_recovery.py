"""Observed interface failures reproduced with temporary sources and mock Odoo."""
import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

from eisledger import odoo_cli
from eisledger.accounting_workbench import select_fields
from eisledger.source_identifiers import select, resolve_sources, resolve_work_sources
from eisledger.workbench_commands import compile_commands, run_commands, WorkCommandError
from eisledger.workbench_help import TOPICS, brief_help, help_contract
from eisledger.workbench_views import candidate_view
from eisledger.odoo import OdooProvisioningError


def test_every_brief_help_section_resolves_to_its_actual_contract_without_rpc(monkeypatch, capsys):
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: pytest.fail('No RPC'))
    for topic in TOPICS:
        monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'workbench-help', topic, '--brief'])
        odoo_cli.main()
        brief = json.loads(capsys.readouterr().out)
        assert brief['topic'] == topic and len(json.dumps(brief).encode()) < 1800
        assert select_fields(help_contract(topic), brief['sections'])


@pytest.mark.parametrize('first,limit', [(0, 10), (1, 180), (1, 0)])
def test_source_excerpt_bounds_fail_locally_with_copyable_limits(monkeypatch, capsys, first, limit):
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: pytest.fail('No RPC'))
    monkeypatch.setattr(odoo_cli, '_source_catalog', lambda: pytest.fail('No source pull'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--source', 's1-embedded',
        '--first', str(first), '--limit', str(limit)])
    with pytest.raises(SystemExit):
        odoo_cli.main()
    output = capsys.readouterr()
    assert '1..100' in output.err + output.out
    assert 'Traceback' not in output.err + output.out


def test_exact_text_and_identifier_selection_preserve_layout_and_type_boundaries():
    snapshot = {'texts': {'s1-embedded': {'lines': ['       2026-03-16 | Déblocage 00123 | 12000.00',
        'Supplier: Société 00123 S.à r.l.; invoice: AS-001', '   ' ]}}}
    full = {'text': 's1-embedded', 'line': 1}
    assert select(snapshot, full) == snapshot['texts']['s1-embedded']['lines'][0]
    # Identifiers still cannot silently include padding or be trimmed by helper.
    with pytest.raises(ValueError, match='whitespace'):
        select(snapshot, {**full, 'start': 0, 'end': 17})
    with pytest.raises(ValueError, match='nonblank'):
        select(snapshot, {'text': 's1-embedded', 'line': 3})
    snapshot['texts']['s1-embedded']['lines'].append(' X' * 3000)
    with pytest.raises(ValueError, match='4KiB'):
        select(snapshot, {'text': 's1-embedded', 'line': 4})


def test_work_delimiters_copy_complete_fields_without_offset_counting():
    source = {'source_id': 1, 'source_path': 'inbox/a.pdf', 'sha256': 'a' * 64}
    snapshot = {'texts': {'s1-embedded': {'lines': ['Company: Société 00123 S.à r.l.',
        'Supplier: Société 00123; invoice: AS-001', '00123 | Société ÉT | exact reference']}}}
    commands = '''record party --source 1 --model res.partner --create --copy-after name s1-embedded 1 'Company: '
record second --source 1 --model res.partner --create --copy-between name s1-embedded 2 'Supplier: ' '; invoice:'
record bank --source 1 --model account.bank.statement.line --create --copy-column payment_ref s1-embedded 3 ' | ' 3
'''
    plan = resolve_sources(compile_commands(commands, [source]), snapshot)
    assert [r['values'] for r in plan['records']] == [{'name': 'Société 00123 S.à r.l.'},
        {'name': 'Société 00123'}, {'payment_ref': 'exact reference'}]
    ambiguous = copy.deepcopy(snapshot)
    ambiguous['texts']['s1-embedded']['lines'][0] += '; Company: Other'
    with pytest.raises(ValueError, match='ambiguous'):
        resolve_work_sources(compile_commands(commands, [source]), ambiguous)


def test_bad_copy_reports_field_and_retains_batch_without_dispatch(tmp_path):
    job = tmp_path / 'job'; job.mkdir()
    source = tmp_path / 'inbox/a.pdf'; source.parent.mkdir(); source.write_bytes(b'original')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    (job / 'document-extraction.json').write_text(json.dumps({'attachments': [{'source_path': 'inbox/a.pdf', 'sha256': digest}]}))
    snapshot = {'texts': {'s1-embedded': {'lines': ['PRIVATE SOURCE VALUE']}}}
    commands = b'record a --source 1 --model res.partner --create --text name First\nrecord b --source 1 --model res.partner --create --copy-after name s1-embedded 1 Missing\n'
    calls = []
    with pytest.raises(WorkCommandError, match='/1/steps/0/args/0/name') as error:
        run_commands(commands, job, tmp_path, 'internal/run', lambda: calls.append(True),
                     lambda value: resolve_work_sources(value, snapshot))
    assert not calls and 'PRIVATE' not in str(error.value)
    assert (tmp_path / 'internal/run/commands.txt').read_bytes() == commands
    assert json.loads((tmp_path / 'internal/run/failure.json').read_text())['ledger_dispatch'] == 'not_called'


def test_tax_section_keeps_reporting_mapping_unknowns_and_exact_original():
    native = {'candidate_context': {'company_id': 1, 'selection': {'tax_ids': [23]},
        'taxes': {'records': [{'id': 23, 'price_include': False}], 'has_more': False},
        'reporting': {'state': 'unknown', 'reason': 'installed report unavailable'},
        'signed_tags': {'records': [{'id': 5, 'name': '+17'}]},
        'repartitions': {'records': [{'id': 8, 'tag_ids': [5]}]},
        'fiscal_mappings': {'state': 'unknown', 'coverage': {'state': 'unknown'}},
        'accounts': {'records': [{'id': 50, 'name': 'unrelated' * 1000}]},
        'partners': {'records': [{'id': 40}]}, 'history': {'votes': []}}}
    original = copy.deepcopy(native)
    view = candidate_view(native, {'path': 'internal/native.json', 'sha256': 'a' * 64}, 10, ['taxes'])
    assert 'accounts' not in view['candidate_context']
    assert view['candidate_context']['reporting'] == native['candidate_context']['reporting']
    assert view['candidate_context']['fiscal_mappings']['coverage']['state'] == 'unknown'
    assert view['candidate_context']['repartitions']['record_view']['rows'] == [[8, [5]]]
    assert view['candidate_context']['signed_tags']['record_view']['rows'] == [[5, '+17']]
    assert '/candidate_context/accounts' in [v['exact_pointer'] for v in view['omitted_sections']]
    assert not view['missing_selected_sections'] and native == original


def test_native_authority_contract_excludes_generated_fields_and_preserves_typed_fact_inputs():
    inputs = help_contract('authority')['inputs']
    assert 'source_key' not in inputs['document_accepted']
    assert {'source_message_id', 'source_sha256', 'archive_path', 'received_at'} <= set(inputs['document_required'])
    assert 'facts' in inputs['document_accepted']
    assert 'document_id' not in inputs['fact_accepted']
    assert not {'fact_digest', 'canonical_value_json', 'value_present'} & set(inputs['fact_accepted'])
    assert inputs['fact_value_fields']['text'] == 'value_text'


def test_tax_only_cli_saves_full_native_observation_before_narrow_output(tmp_path, monkeypatch, capsys):
    job = tmp_path / 'job'; job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    native = {'candidate_context': {'company_id': 1, 'taxes': {'records': [{'id': 23}], 'has_more': False},
        'reporting': {'state': 'unknown'}, 'accounts': {'records': [{'id': 50}]}}}
    calls = []
    class Client:
        def execute_kw(self, model, method, args, kwargs):
            calls.append((model, method, args, kwargs))
            return copy.deepcopy(native)
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase',
        '--tax-ids', '23', '--save', 'internal/native.json'])
    odoo_cli.main()
    value = json.loads(capsys.readouterr().out)
    assert value['selected_sections'] == ['taxes']
    assert 'accounts' not in value['candidate_context']
    assert json.loads((tmp_path / 'internal/native.json').read_text()) == native
    assert len(calls) == 1
    assert calls[0][2][0]['candidate_context']['mapping_selection'] == {'scope': 'selected_taxes'}


@pytest.mark.parametrize('message, expected', [
    ('Unknown or unavailable knowledge topic. Run knowledge without a topic.', 'unknown_knowledge_topic'),
    ('Operation key reused with different source-bound inputs', 'operation_key_conflict'),
])
def test_recognized_rpc_errors_are_compact_but_remain_failed_receipts(tmp_path, monkeypatch, capsys, message, expected):
    job = tmp_path / 'job'; job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    calls = []
    class Client:
        def execute_kw(self, *args, **kwargs):
            calls.append(True)
            raise OdooProvisioningError(message)
    # Use the normal recording wrapper to prove the dispatched call is retained.
    monkeypatch.setattr(odoo_cli, '_client', lambda **kwargs: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'knowledge', 'missing'])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    output = capsys.readouterr()
    response = json.loads(output.err)
    assert error.value.code == 2 and response['error'] == expected
    assert response['ledger_dispatch'] == 'rpc_called' and not response['retried']
    assert 'Traceback' not in output.err and len(calls) == 1
    from eisledger.odoo_receipts import summaries
    receipt, = summaries(job, tmp_path)
    assert receipt['failed_or_uncertain'] and receipt['rpc_started'] == 1
    assert not receipt['ledger_rpc_proven_not_called']


@pytest.mark.parametrize('selector', ['1', 's999-embedded'])
def test_unknown_text_selector_returns_actual_recovery_argv_without_rpc(selector, monkeypatch, capsys):
    monkeypatch.setattr(odoo_cli, '_source_catalog', lambda: {'texts': {
        's1-embedded': {'lines': ['PRIVATE ORIGINAL TEXT']},
        's1-ocr-1': {'lines': ['PRIVATE OCR TEXT']}}})
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda *a, **k: pytest.fail('No RPC'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--source', selector, '--literal', 'PRIVATE'])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2
    output = capsys.readouterr()
    diagnostic = json.loads(output.err)
    assert diagnostic['available_text_ids'] == ['s1-embedded', 's1-ocr-1']
    assert diagnostic['recovery_argv'][0] == ['eisledger-odoo','inspect','--source','s1-embedded','--tokens']
    assert diagnostic['ledger_dispatch'] == 'not_called'
    assert 'PRIVATE' not in output.err and 'Traceback' not in output.err
