"""Failed syntax stays local; uncertain native work never becomes a syntax retry."""
import json
import sys

import pytest

from eisledger import odoo_cli
from eisledger.source_identifiers import SourceSelectorSyntaxError


def apply_selector(tmp_path, monkeypatch, selector, *, mixed=False):
    job = tmp_path / 'job'
    job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setattr(odoo_cli, '_source_catalog', lambda: {
        'texts': {'s1-embedded': {'lines': ['Company: A; Company: B']}}})
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('No authentication or RPC allowed'))
    reference = {'$source': selector, **({'extra': 'PRIVATE_CONTENT'} if mixed else {})}
    path = tmp_path / 'input.json'
    payload = json.dumps({'operations': [{'value': reference}]})
    path.write_text(payload)
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'apply', str(path)])
    return job, path, payload


@pytest.mark.parametrize('selector,mixed', [
    ('PRIVATE_CONTENT', False),
    ({'text': 's1-embedded', 'line': 1, 'offset': 2}, False),
    ({'text': 's1-embedded', 'line': True}, False),
    ({'text': 's1-embedded', 'line': 1, 'after': ''}, False),
    ({'text': 's1-embedded', 'line': 1, 'separator': '|', 'column': True}, False),
    ({'text': 's1-embedded', 'line': 1}, True),
])
def test_real_apply_source_syntax_is_bounded_failed_and_never_dispatched(tmp_path, monkeypatch, capsys, selector, mixed):
    job, path, payload = apply_selector(tmp_path, monkeypatch, selector, mixed=mixed)
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2
    output = capsys.readouterr()
    diagnostic = json.loads(output.err)
    assert output.out == '' and len(output.err.encode()) < 700
    assert diagnostic['error'] == 'invalid_source_selector'
    assert diagnostic['ledger_dispatch'] == 'not_called' and diagnostic['retried'] is False
    assert 'PRIVATE_CONTENT' not in output.err and 'Traceback' not in output.err
    assert diagnostic['help_argv'][:3] == ['eisledger-odoo', 'workbench-help', 'inspect']
    rows = [json.loads(line) for file in (job / 'odoo-calls').glob('*.jsonl') for line in file.read_text().splitlines()]
    assert [row['status'] for row in rows] == ['started', 'failed']
    assert rows[-1]['ledger_dispatch'] == 'not_called'
    assert path.read_text() == payload


@pytest.mark.parametrize('selector,reason', [
    ('missing:L1:T1', 'outside retained text'),
    ({'text': 's1-embedded', 'line': 1, 'after': 'Company: '}, 'ambiguous'),
    ({'text': 's1-embedded', 'line': 1, 'start': 0, 'end': 9999}, 'outside'),
])
def test_source_fact_absence_ambiguity_or_bounds_are_not_syntax_repair(tmp_path, monkeypatch, capsys, selector, reason):
    job, _, _ = apply_selector(tmp_path, monkeypatch, selector)
    with pytest.raises(ValueError, match=reason) as error:
        odoo_cli.main()
    assert not isinstance(error.value, SourceSelectorSyntaxError)
    assert capsys.readouterr().err == ''
    rows = [json.loads(line) for file in (job / 'odoo-calls').glob('*.jsonl') for line in file.read_text().splitlines()]
    assert rows[-1]['status'] == 'failed' and rows[-1]['ledger_dispatch'] == 'not_called'


def test_syntax_after_uncertain_dispatch_keeps_original_exception_and_receipt(tmp_path, monkeypatch, capsys):
    job = tmp_path / 'job'
    job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'apply', 'unused.json'])
    failure = SourceSelectorSyntaxError('Invalid source token handle; copy a source-text reference')
    def uncertain():
        raise failure
    monkeypatch.setattr(odoo_cli, '_main', lambda: odoo_cli.CURRENT.get().rpc('native_operation', uncertain))
    with pytest.raises(SourceSelectorSyntaxError) as error:
        odoo_cli.main()
    assert error.value is failure and capsys.readouterr().err == ''
    rows = [json.loads(line) for file in (job / 'odoo-calls').glob('*.jsonl') for line in file.read_text().splitlines()]
    assert [row['status'] for row in rows] == ['started', 'rpc_started', 'rpc_uncertain', 'failed']
    assert 'ledger_dispatch' not in rows[-1]
