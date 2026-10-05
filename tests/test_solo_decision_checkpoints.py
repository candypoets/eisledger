"""Early judgments and archive identity reuse, with no model or live Odoo."""
import copy
import hashlib
import json
import sys

import pytest

from eisledger import odoo_cli
from eisledger.workbench_commands import WorkCommandError, run_commands
from eisledger.workbench_decision_record import record
from eisledger.workbench_decisions import compose
from test_workbench_decisions import fixture, COMMANDS

DOC = COMMANDS.splitlines()[0] + '\n'


def test_early_decisions_archive_once_and_finish_only_adds_scope_outcomes(tmp_path):
    job, root, bundle = fixture(tmp_path)
    early = record(job, root, DOC.encode(), 'internal/early')
    assert early['remaining_source_ids'] == [] and early['readiness'] == 'unassessed'
    archive = early['archives'][0]
    assert archive['path'] == 'archive/purchase_invoices/2026/001-invoice.pdf'
    assert (root / archive['path']).read_bytes() == (root / 'inbox/invoice.pdf').read_bytes()
    delta = record(job, root, b"note comparison 'Native posting observed later'\n", 'internal/early-next',
                   previous=early['decisions']['path'], previous_sha256=early['decisions']['sha256'])
    final = compose(job, root, bundle['bundle']['path'], '\n'.join(COMMANDS.splitlines()[1:]).encode(),
                    'internal/final', previous=delta['decisions']['path'], previous_sha256=delta['decisions']['sha256'])
    assert final['valid']
    audit = json.loads((root / final['audit']['path']).read_text())
    assert audit['documents'][0]['archive_path'] == archive['path']
    assert audit['documents'][0]['facts']['reference']['value'] == '000123/26'
    assert audit['documents'][0]['native_receipts'][0]['key'] == 'invoice-v1'
    assert json.loads((root / final['decisions']['path']).read_text())['previous'] == delta['decisions']
    # Final scope checks never come from the source-only checkpoint.
    with pytest.raises(WorkCommandError, match='scopes'):
        compose(job, root, bundle['bundle']['path'], b'review actual\nstatus needs_client_input\nreply --subject test --body internal/reply.txt\n',
                'internal/no-scope', previous=early['decisions']['path'], previous_sha256=early['decisions']['sha256'])


@pytest.mark.parametrize('change', ['intake', 'source', 'text', 'archive', 'checkpoint', 'evidence'])
def test_source_checkpoints_refuse_stale_identity_and_evidence(tmp_path, change):
    job, root, _ = fixture(tmp_path)
    text = DOC
    if change == 'evidence':
        text += "exception allocation --source 1 --owner client --message confirm --evidence internal/receipts.json\n"
    early = record(job, root, text.encode(), 'internal/early')
    if change == 'intake': (job / 'job.json').write_text('{"message":{"message_id":"other"}}')
    if change == 'source': (root / 'inbox/invoice.pdf').write_bytes(b'changed')
    if change == 'text': (job / 'document-extraction/invoice.txt').write_text('changed')
    if change == 'archive': (root / early['archives'][0]['path']).write_bytes(b'changed')
    if change == 'checkpoint': (root / early['decisions']['path']).write_text('{}')
    if change == 'evidence': (root / 'internal/receipts.json').write_text('{}')
    with pytest.raises(WorkCommandError):
        record(job, root, b'note additional observed\n', 'internal/delta', previous=early['decisions']['path'],
               previous_sha256=early['decisions']['sha256'])
    assert json.loads((root / 'internal/delta/failure.json').read_text())['ledger_dispatch'] == 'not_called'


@pytest.mark.parametrize('text', [DOC.replace('--pages 1', '--pages 3'),
    DOC.replace('--unreadable 2', '--unreadable 1'), DOC.replace('s1-embedded:L1:T2','missing:L1:T2'),
    "scope S1 --state prepared --assessment ready\n", DOC.replace('purchase_invoices/2026','wrong/2026')])
def test_early_invalid_review_or_fact_copies_no_bytes(tmp_path, text):
    job, root, _ = fixture(tmp_path)
    with pytest.raises(WorkCommandError):
        record(job, root, text.encode(), 'internal/rejected')
    assert not (root / 'archive').exists()


def test_cli_early_record_has_no_native_client(tmp_path, monkeypatch, capsys):
    job, root, _ = fixture(tmp_path)
    (root / 'internal/input.txt').write_text(DOC)
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda *a, **k: pytest.fail('No RPC'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'decide', '--record', str(root / 'internal/input.txt'), '--output','internal/record'])
    odoo_cli.main()
    output = json.loads(capsys.readouterr().out)
    assert output['recorded_sources'] == [1] and output['ledger_dispatch'] == 'not_called'


def test_authority_archive_is_bound_and_verified_before_mock_native_dispatch(tmp_path):
    job, root, _ = fixture(tmp_path)
    calls = []
    def client():
        class Native:
            def execute_kw(self, model, method, args, kwargs):
                calls.append(args)
                values = args[0][0]['steps'][0]['args'][0]
                assert values['archive_path'] == 'archive/contracts/2026/001-invoice.pdf'
                assert hashlib.sha256((root / values['archive_path']).read_bytes()).hexdigest() == values['source_sha256']
                return {'receipts': []}
        return Native()
    command = b'record authority --source 1 --model eisledger.authority.document --create --archive contracts/2026 --text source_message_id fixture\n'
    run_commands(command, job, root, 'internal/work', client, lambda value: value)
    assert len(calls) == 1
    assert (root / 'internal/work/provenance.json').exists()


def test_manual_authority_hash_mismatch_rejects_whole_batch_before_rpc_or_archive(tmp_path):
    job, root, _ = fixture(tmp_path)
    command = ('record a --source 1 --model eisledger.authority.document --create --archive contracts/2026\n'
               'record b --source 1 --model eisledger.authority.document --create --text archive_path archive/contracts/2026/b.pdf '
               '--text source_sha256 ' + 'b'*64 + '\n').encode()
    with pytest.raises(WorkCommandError, match='exact selected original'):
        run_commands(command, job, root, 'internal/bad', lambda: pytest.fail('No authentication/RPC'), lambda value: value)
    assert not (root / 'archive').exists()
    assert (root / 'internal/bad/commands.txt').read_bytes() == command


def test_partial_source_checkpoint_reports_remaining_without_implicit_dispositions(tmp_path):
    from eisledger.source_identifiers import snapshot_sources, save_catalog, CATALOG
    job, root, _ = fixture(tmp_path)
    manifest = json.loads((job / 'document-extraction.json').read_text())
    other = copy.deepcopy(manifest['attachments'][0])
    other.update(source_path='inbox/other.pdf', sha256=hashlib.sha256(b'other').hexdigest())
    (root / other['source_path']).write_bytes(b'other')
    manifest['attachments'].append(other)
    (job / 'document-extraction.json').write_text(json.dumps(manifest))
    (job / CATALOG).unlink()
    save_catalog(snapshot_sources(job / 'document-extraction.json', root), job)
    result = record(job, root, DOC.encode(), 'internal/partial')
    assert result['recorded_sources'] == [1] and result['remaining_source_ids'] == [2]
    checkpoint = json.loads((root / result['decisions']['path']).read_text())
    assert set(checkpoint['decisions']['documents']) == {'1'}
    assert not checkpoint['decisions']['scopes'] and checkpoint['decisions']['status'] is None
