"""Faults at the operator/delivery boundary: no live ledger and no operation replay."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import agent_runner, job_recovery
from eisledger.client_notices import notice
from eisledger.odoo_query_inputs import recover_untyped_filters, metadata_filters
from eisledger.workbench_artifacts import save_private
from eisledger.workbench_completion import register


def test_legacy_query_recovery_preserves_operator_and_leading_zero_literal():
    argv = recover_untyped_filters(['records', 'account.account', '--fields', 'code',
                                   '--where', 'code', 'ilike', '001%'])
    assert argv == ['eisledger-odoo', 'records', 'account.account', '--fields', 'code', '--like', 'code', '001%']
    assert metadata_filters([('code', 'ilike', ['001%'])], {'code': {'type': 'char'}}) == [['code', 'ilike', '001%']]
    assert recover_untyped_filters(['records', 'x', '--where', 'code', '=like', '001%']) is None
    assert recover_untyped_filters(['records', 'x', '--where', 'partner_id.name', '=', '001']) is None


def test_validation_feedback_hides_rejected_values_and_unknown_keys(tmp_path, monkeypatch):
    from eisledger.contracts import Reply
    path = tmp_path / 'candidate.json'; path.write_text('{}')
    def reject(_):
        Reply.model_validate({'subject': 'ok', 'body': 19, 'private-token-do-not-echo': 'secret'})
    monkeypatch.setattr(agent_runner, '_validate_final_with_repair', reject)
    issues = agent_runner._final_validation_feedback(path)
    encoded = json.dumps(issues)
    assert 'secret' not in encoded and 'private-token' not in encoded and '19' not in encoded
    assert {row['code'] for row in issues} == {'string_type', 'extra_forbidden'}
    assert issues[1]['location'] == ['<unknown-field>']


def recovery_setup(tmp_path):
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    job_dir = tmp_path / 'job'; job_dir.mkdir()
    job = {'id': 'job_test', 'tenant': {'id': 'tenant_test', 'odoo_database': 'db_test'},
           'message': {'message_id': 'message_test'}}
    (job_dir / 'job.json').write_text(json.dumps(job))
    receipt = {'key': 'invoice-source-1', 'state': 'verified', 'request_sha256': 'a' * 64,
        'sources': [{'reference': 'archive/source.pdf', 'sha256': 'b' * 64}],
        'readbacks': [{'model': 'account.move', 'records': [{'id': 17, 'state': 'posted', 'ref': '0001'}]}]}
    ref = save_private(workspace, workspace / 'internal/receipt.json', {'receipts': [receipt]})
    register(job_dir, workspace, ref)
    class Client:
        calls = []
        def execute_kw(self, model, method, args, kwargs):
            self.calls.append((model, method, args, kwargs))
            assert method == 'status'  # Posting/replay is never invoked.
            return {'operations': [{k: receipt[k] for k in ('key', 'state', 'request_sha256')} | {'receipt': receipt}]}
    return job_dir, workspace, job, receipt, ref, Client()


def test_late_invalid_handoff_preserves_native_work_without_accepting_candidate(tmp_path):
    job_dir, workspace, job, receipt, ref, client = recovery_setup(tmp_path)
    (job_dir / 'codex-final.json').write_text('{"unsupported_claim":"all work done"}')
    evidence = job_recovery.preserve(job_dir, workspace, job, client, RuntimeError('correction exhausted'))
    recovery = json.loads((workspace / evidence['path']).read_bytes())
    assert recovery['accepted_result'] is False
    assert recovery['operations'][0]['records'] == [{'model': 'account.move', 'ids': [17]}]
    assert 'unsupported_claim' not in json.dumps(recovery)
    assert len(client.calls) == 1 and client.calls[0][1] == 'status'
    result = job_recovery.load(job_dir, workspace, job['id'], job['tenant']['id'])
    assert result['verified_operation_count'] == 1
    assert not (job_dir / 'result.json').exists()
    with pytest.raises(ValueError, match='attribution'):
        job_recovery.load(job_dir, workspace, job['id'], 'other_tenant')


def test_uncertain_native_status_is_not_promoted_or_replayed(tmp_path):
    job_dir, workspace, job, receipt, ref, client = recovery_setup(tmp_path)
    client.execute_kw = lambda *args: {'operations': []}
    evidence = job_recovery.preserve(job_dir, workspace, job, client, ValueError('bad hash'))
    record = json.loads((workspace / evidence['path']).read_bytes())
    assert record['operations'] == []
    assert record['unresolved'][0]['code'] == 'native_outcome_unconfirmed'


def test_changed_receipt_and_changed_recovery_remain_unaccepted(tmp_path):
    job_dir, workspace, job, receipt, ref, client = recovery_setup(tmp_path)
    (workspace / ref['path']).write_text('{}')
    evidence = job_recovery.preserve(job_dir, workspace, job, client, ValueError('invalid handoff'))
    record = json.loads((workspace / evidence['path']).read_bytes())
    assert record['operations'] == [] and not client.calls
    (workspace / evidence['path']).write_text('{}')
    with pytest.raises(ValueError):
        job_recovery.load(job_dir, workspace, job['id'], job['tenant']['id'])


def test_notices_use_explicit_reply_locale_and_legacy_french_fallback():
    assert notice('report_delivery', {'language': 'fr'}).startswith('Certains projets')
    assert notice('report_delivery', {'body': 'Bonjour, voici votre bilan.'}).startswith('Certains projets')
    assert 'technischen Problems' in notice('processing_failed', text='Guten Tag, vielen Dank')


def test_notice_language_scores_markers_and_prefers_established_locale():
    from eisledger.client_notices import detect, language
    assert detect('Moien, merci villmools fir d Rechnung') == 'lb'
    assert detect('Hallo, anbei die Rechnung. Danke') == 'de'
    assert detect('Hello, merci for the invoices') == 'en'
    assert detect('Bonjour, voici mes factures.') == 'fr'
    assert detect('merci') is None and detect('12345 EUR') is None
    assert language({'language': 'de'}, 'Bonjour', default='fr') == 'de'
    assert language({}, 'Bonjour, merci', default='lb') == 'lb'
    assert language({}, 'merci') == 'en'
    for text in notice('processing_failed', {'language': 'en'}), notice('processing_failed', {'language': 'fr'}):
        assert 'operation' not in text.lower() and 'recovery' not in text.lower()
