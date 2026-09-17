"""Agent ergonomics without an Odoo connection, credentials or filesystem overwrite."""
import base64
import hashlib
import json
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli


PDF = b'%PDF-1.4\nsynthetic test bytes\n%%EOF\n'
DIGEST = hashlib.sha256(PDF).hexdigest()
XML_DIGEST = 'a' * 64


def pdf_client(statement=None, **overrides):
    record = {'id': 7, 'pdf_file': base64.b64encode(PDF).decode(),
              'pdf_sha256': DIGEST, 'xml_sha256': XML_DIGEST,
              'annual_statement_pdfs': {statement: {'data': base64.b64encode(PDF).decode(),
                                                    'sha256': DIGEST}}}
    record.update(overrides)
    def execute(model, method, args, kwargs):
        assert (model, method, args[0]) == ('ecdf.filing.version', 'read', [7])
        assert kwargs == {'context': {'bin_size': False}}
        assert args[1] == (['xml_sha256', 'annual_statement_pdfs'] if statement
                           else ['xml_sha256', 'pdf_file', 'pdf_sha256'])
        return [record]
    return SimpleNamespace(execute_kw=execute)


@pytest.mark.parametrize('statement', [None, 'pcn', 'balance', 'pnl'])
def test_export_reads_exact_cached_bytes_and_reports_version_provenance(tmp_path, statement):
    target = tmp_path / 'review.pdf'
    result = odoo_cli.export_pdf(pdf_client(statement), 7, target, statement)
    assert target.read_bytes() == PDF
    assert target.stat().st_mode & 0o777 == 0o600
    assert result == {'path': str(target), 'bytes': len(PDF), 'sha256': DIGEST,
                      'xml_sha256': XML_DIGEST, 'odoo_model': 'ecdf.filing.version',
                      'odoo_id': 7, 'statement': statement}


@pytest.mark.parametrize('overrides', [
    {'id': 8}, {'pdf_file': False}, {'pdf_sha256': False}, {'xml_sha256': False},
    {'pdf_file': 'DO_NOT_ECHO'}, {'pdf_sha256': 'b' * 64},
    {'pdf_file': base64.b64encode(b'not a PDF').decode(),
     'pdf_sha256': hashlib.sha256(b'not a PDF').hexdigest()},
])
def test_export_rejects_bad_content_before_writing(tmp_path, overrides):
    target = tmp_path / 'review.pdf'
    with pytest.raises(ValueError) as error:
        odoo_cli.export_pdf(pdf_client(**overrides), 7, target)
    assert not target.exists()
    assert 'DO_NOT_ECHO' not in str(error.value)


@pytest.mark.parametrize('cache', [False, {}, {'balance': {}}, {'balance': 'unexpected'}])
def test_missing_annual_cache_is_not_generated_or_substituted(tmp_path, cache):
    with pytest.raises(ValueError, match='Rendered PDF'):
        odoo_cli.export_pdf(pdf_client('balance', annual_statement_pdfs=cache),
                            7, tmp_path/'review.pdf', 'balance')
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('symlink', [False, True])
def test_export_refuses_existing_file_and_symlink(tmp_path, symlink):
    retained = tmp_path / 'retained.pdf'; retained.write_bytes(b'original')
    target = tmp_path / 'review.pdf'
    if symlink:
        target.symlink_to(retained)
    else:
        target.write_bytes(b'original')
    with pytest.raises(FileExistsError):
        odoo_cli.export_pdf(pdf_client(), 7, target)
    assert retained.read_bytes() == target.read_bytes() == b'original'


def test_pdf_command_emits_only_metadata(tmp_path, monkeypatch, capsys):
    target = tmp_path / 'balance.pdf'
    monkeypatch.setattr(odoo_cli, '_client', lambda: pdf_client('balance'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'export-pdf', '7', str(target),
                                    '--statement', 'balance'])
    odoo_cli.main()
    output = capsys.readouterr().out
    assert json.loads(output)['statement'] == 'balance'
    assert 'synthetic test bytes' not in output


def test_named_field_discovery_does_not_guess_or_fetch_record_data(monkeypatch, capsys):
    def execute(model, method, args, kwargs):
        assert (model, method, args) == ('example.model', 'fields_get', [['source_mode', 'missing']])
        assert 'selection' in kwargs['attributes'] and 'help' in kwargs['attributes']
        return {'source_mode': {'type': 'selection', 'selection': [['odoo_ledger', 'Ledger']]}}
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'fields', 'example.model', 'source_mode', 'missing'])
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result['missing'] == ['missing']
    assert result['fields']['source_mode']['selection'][0][0] == 'odoo_ledger'


@pytest.mark.parametrize('query,expected', [(None, ['period_start', 'preparation_state', 'name']),
                                         ('PERIOD', ['period_start']), ('unavailable', [])])
def test_field_directory_finds_real_names_without_guessing(monkeypatch, capsys, query, expected):
    def execute(model, method, args, kwargs):
        assert (model, method, args) == ('example.model', 'fields_get', [[]])
        assert kwargs == {'attributes': ['string', 'type', 'required', 'relation', 'selection']}
        return {'period_start': {'type': 'date', 'string': 'Period start'},
                'preparation_state': {'type': 'selection', 'string': 'Preparation state',
                                      'required': True, 'selection': [['draft', 'Draft']]},
                'name': {'type': 'char', 'string': 'Name'}}
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'fields', 'example.model'] +
                        (['--match', query] if query else []))
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert list(result['fields']) == expected
    assert result['missing'] == []
    if 'preparation_state' in expected:
        assert result['fields']['preparation_state']['selection'] == [['draft', 'Draft']]
        assert result['fields']['preparation_state']['required'] is True


def test_mixed_field_directory_and_named_mode_rejected_before_connect(monkeypatch):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'fields', 'example.model', 'name', '--match', 'date'])
    with pytest.raises(SystemExit) as exc:
        odoo_cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize('alias', ['search-read', 'search_read'])
@pytest.mark.parametrize('explicit', [False, True])
def test_search_alias_only_calls_search_read(monkeypatch, capsys, alias, explicit):
    calls = []
    args = [[['name', '=', 'Example']]] if explicit else [[]]
    kwargs = {'fields': ['name'], 'limit': 2} if explicit else {}
    def execute(model, method, actual_args, actual_kwargs):
        calls.append((model, method, actual_args, actual_kwargs))
        return [{'id': 23, 'name': 'Example'}]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    argv = ['eisledger-odoo', alias, 'res.partner']
    if explicit:
        argv += ['--args-json', json.dumps(args), '--kwargs-json', json.dumps(kwargs)]
    monkeypatch.setattr(sys, 'argv', argv)
    odoo_cli.main()
    assert calls == [('res.partner', 'search_read', args, kwargs)]
    assert json.loads(capsys.readouterr().out) == [{'id': 23, 'name': 'Example'}]


@pytest.mark.parametrize('option,value', [('--args-json', '{}'), ('--kwargs-json', '[]'),
                                         ('--args-json', 'not-json')])
def test_search_alias_invalid_json_does_not_connect(monkeypatch, option, value):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'search_read', 'res.partner', option, value])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2
