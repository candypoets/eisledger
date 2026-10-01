"""Manual paid HTTP acceptance; never imported by pytest.

EISLEDGER_RUN_HTTP_ACCEPTANCE=1 .venv/bin/python acceptance/replay_company_replacement.py
Uses preserved client scenario evidence, fresh sender/IDs and the test orchestrator.
Retains the isolated test tenant for review; never deletes a database.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import threading
import time
from urllib.request import Request, urlopen
from email import policy
from email.parser import BytesParser

BASE = "http://127.0.0.1:18083"


def http(path, payload=None):
    request = Request(BASE + path, data=json.dumps(payload).encode() if payload else None,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def snapshot(tenant):
    assert re.fullmatch(r"tnt_[a-f0-9]+", tenant)
    code = """
import json,sys
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
t=sys.argv[1]
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json'))
print(json.dumps({'company':c.execute_kw('res.company','search_read',[[]],{'fields':['name','vat','company_registry']}),
 'moves':c.execute_kw('account.move','search_read',[[]],{'fields':['name','ref','state','move_type','amount_total','amount_tax'],'order':'id'})}))
"""
    result = subprocess.run(["docker", "exec", "eisledger-orchestrator-test-1",
                             "python", "-c", code, tenant], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("Test-tenant Odoo snapshot failed; inspect locally without exposing credentials")
    return json.loads(result.stdout)


def verify_preservation(report):
    """Read only this run's test evidence; return no mail bodies or bearer links."""
    tenant = report['tenant_id']
    assert re.fullmatch(r'tnt_[a-f0-9]+', tenant)
    root = Path('/srv/eisledger-test/tenants') / tenant / 'workspace'
    control = sqlite3.connect('file:/srv/eisledger-test/control/eisledger.sqlite3?mode=ro', uri=True)
    control.row_factory = sqlite3.Row
    source = sqlite3.connect('file:/srv/eisledger/control/eisledger.sqlite3?mode=ro', uri=True)
    attachment_count = 0
    prior_reply = None
    replies = http('/v1/clients/' + tenant + '/outbox')
    for step in report['steps']:
        message = control.execute('SELECT * FROM messages WHERE external_message_id=? AND tenant_id=?',
                                  (step['message_id'], tenant)).fetchone()
        assert message is not None
        inbound = BytesParser(policy=policy.default).parsebytes((root / message['raw_path']).read_bytes())
        assert str(inbound['Message-ID']) == step['message_id']
        if prior_reply:
            assert str(inbound['In-Reply-To']) == prior_reply
        reply = next((r for r in replies if r['job_id'] == step['job_id']), None)
        assert reply is not None
        outbound = BytesParser(policy=policy.default).parsebytes((root / reply['raw_path']).read_bytes())
        assert str(outbound['In-Reply-To']) == step['message_id']
        prior_reply = reply['external_message_id']
        attachments = json.loads(message['attachments_json'])
        assert len(attachments) == step['attachment_count']
        source_id = {'establish_coiffure': 62, '66': 66, '67': 67, '68': 68}.get(step['label'])
        expected = []
        if source_id:
            row = source.execute('SELECT attachments_json FROM messages WHERE id=? AND tenant_id=?',
                                 (source_id, 'tnt_7981433caca954a7bb8d')).fetchone()
            source_root = Path('/srv/eisledger/tenants/tnt_7981433caca954a7bb8d/workspace')
            expected = [hashlib.sha256((source_root / a['stored_path']).read_bytes()).hexdigest()
                        for a in json.loads(row[0])]
        actual = [hashlib.sha256((root / a['stored_path']).read_bytes()).hexdigest() for a in attachments]
        assert actual == expected, 'Replayed attachment bytes differ from source'
        attachment_count += len(actual)
    assert control.execute('SELECT COUNT(*) FROM jobs WHERE tenant_id=?', (tenant,)).fetchone()[0] == len(report['steps'])
    assert control.execute("SELECT COUNT(*) FROM jobs WHERE tenant_id=? AND status IN ('queued','running')",
                           (tenant,)).fetchone()[0] == 0
    return {'raw_inbound_outbound': 'passed', 'reply_threading': 'passed',
            'source_attachment_checksums': 'passed', 'attachments_checked': attachment_count,
            'job_count': len(report['steps']), 'active_jobs': 0}


def main():
    if os.environ.get("EISLEDGER_RUN_HTTP_ACCEPTANCE") != "1":
        raise SystemExit("Requires EISLEDGER_RUN_HTTP_ACCEPTANCE=1 (paid Codex jobs)")
    resume = os.environ.get('EISLEDGER_HTTP_REPLAY_RESUME')
    retry_final = os.environ.get('EISLEDGER_HTTP_REPLAY_RETRY_FINAL') == '1'
    assert not retry_final or resume, 'Final retry requires the exact existing run'
    if resume and not re.fullmatch(r'[a-f0-9]{24}', resume):
        raise SystemExit('Resume requires the exact 24-character run ID')
    run = resume or secrets.token_hex(12)
    destination = Path('/srv/eisledger-test-library/accounting/runs') / ('company-boundary-' + run)
    if resume:
        report = json.loads((destination / 'evidence.json').read_text())
        path_failure = report['status'] == 'failed_final_evidence_path_validation'
        expected_steps = (4 if path_failure else 5) if retry_final else 1
        assert report['run_id'] == run and len(report['steps']) == expected_steps
        assert report['steps'][0]['label'] == 'establish_coiffure'
        assert report['status'] in ({'failed_final_reply_contract', 'failed_final_evidence_path_validation'} if retry_final else {'failed'})
    else:
        destination.mkdir(mode=0o700)
        report = {"run_id": run, "steps": [], "retained_for_review": True}
    source = sqlite3.connect('file:/srv/eisledger/control/eisledger.sqlite3?mode=ro', uri=True)
    source.row_factory = sqlite3.Row
    # Preserve the original attachments, but exclude quoted historical agent replies
    # and their old bearer URLs from the controlled replay.
    def original(number):
        row = dict(source.execute('SELECT * FROM messages WHERE id=? AND tenant_id=?',
                   (number, 'tnt_7981433caca954a7bb8d')).fetchone())
        text = re.split(r'\n\s*From: Eisledger', row['body'], maxsplit=1)[0]
        text = re.sub(r'https://vault\.eisledger\.example/\S+', '[removed historical link]', text)
        attachments = []
        root = Path('/srv/eisledger/tenants/tnt_7981433caca954a7bb8d/workspace')
        for item in json.loads(row['attachments_json']):
            data = (root / item['stored_path']).read_bytes()
            attachments.append({'filename': item['filename'], 'content_type': item['content_type'],
                                'content_base64': base64.b64encode(data).decode()})
        return text, attachments
    initial, _ = original(61)
    _, initial_attachments = original(62)
    simulation = (
        'This is a controlled fictional accounting simulation in our dedicated test '
        'environment. Please establish Coiffure Étoile as the original company and '
        'process the supplied 25 invoices as simulation records. The fictional nature '
        'of the names and transactions and the future invoice dates are intentional. '
        'Do not represent the fictional VAT number as valid, bypass its validation, '
        'invent missing due dates, or claim genuine registration or filing authority. '
        'Keep all work clearly labelled as simulation. Continue supported bookkeeping '
        'and record the remaining exceptions. This simulation scope applies to the '
        'following conversation too.\n\n'
    )
    scenarios = [('establish_coiffure', simulation + initial, initial_attachments)]
    for number in (66, 67, 68):
        text, attachments = original(number)
        scenarios.append((str(number), text, attachments))
    previous = None
    baseline = None
    tenant = None
    offset = 0
    if resume:
        tenant = report['tenant_id']
        original_job = http('/v1/jobs/' + report['steps'][0]['job_id'])
        assert original_job['tenant_id'] == tenant and original_job['status'] == 'succeeded'
        outbox = http('/v1/clients/' + tenant + '/outbox')
        if retry_final:
            last = report['steps'][-1]
            failed = http('/v1/jobs/' + last['job_id'])
            assert failed['tenant_id'] == tenant and failed['status'] == 'failed'
            expected_error = 'canonical tenant-relative path' if path_failure else 'Payroll needs_client_input'
            assert expected_error in (failed.get('error') or '')
            assert len(outbox) == expected_steps and last['label'] == '68'
            baseline = report['steps'][0 if path_failure else 1]['odoo']
            assert snapshot(tenant) == baseline, 'Original baseline changed since failure'
            previous = next(row['external_message_id'] for row in outbox if row['job_id'] == failed['id'])
            offset = expected_steps
            scenarios = [scenarios[-1]]
            report['retry_reason'] = ('Orchestrator-owned simulation mode and safe evidence-path normalization'
                                     if path_failure else 'Removed payroll boolean and whole-job payroll assumptions')
        else:
            assert len(outbox) == 1 and outbox[0]['job_id'] == original_job['id']
            previous = outbox[0]['external_message_id']
            offset = 1
            scenarios[0] = ('confirm_simulation', simulation +
                            'Please use the ZIP preserved with my preceding email.', [])
            report['fixture_clarification'] = 'Explicit simulation intent after source answer-key ambiguity'
    try:
        for index, (label, text, attachments) in enumerate(scenarios, start=offset):
            payload = {'message_id': f'<company-{run}-{index}@example.invalid>',
                       'from': f'company-{run}@example.invalid', 'subject': 'Accounting for my company',
                       'text': text, 'attachments': attachments}
            if previous:
                payload.update(in_reply_to=previous, references=[previous])
            received = http('/v1/mock-mail/inbound', payload)
            job = received['job']
            assert job and received['created'], 'Fresh intake did not create a job'
            tenant = tenant or job['tenant_id']
            assert job['tenant_id'] == tenant, 'Tenant changed'
            report['tenant_id'] = tenant
            report['database'] = 'acct_' + tenant
            report['steps'].append({'label': label, 'job_id': job['id'],
                                    'message_id': payload['message_id'],
                                    'attachment_count': len(attachments)})
            print(json.dumps({'step': label, 'job_id': job['id'], 'tenant_id': tenant}), flush=True)
            deadline = time.monotonic() + 1800
            event = threading.Event()
            while job['status'] in ('queued', 'running'):
                if time.monotonic() >= deadline:
                    raise TimeoutError('Job deadline exceeded; tenant retained, do not delete active work')
                event.wait(2)
                job = http('/v1/jobs/' + job['id'])
            if job['status'] != 'succeeded':
                error = job.get('error') or ''
                report['steps'][-1]['status'] = job['status']
                report['steps'][-1]['odoo'] = snapshot(tenant)
                report['blocker'] = ('test_codex_login_expired' if
                    'token_expired' in error or 'refresh token' in error
                    else 'accounting_job_failed_inspect_private_logs')
                raise RuntimeError('Accounting job failed; see redacted evidence')
            state = snapshot(tenant)
            result = job['result']
            report['steps'][-1].update(status=job['status'], result=result, odoo=state)
            assert result['summary']['agent_runtime'] == 'codex-cli'
            outbox = http('/v1/clients/' + tenant + '/outbox')
            assert len(outbox) == index + 1, 'Unexpected reply count'
            reply = next(row for row in outbox if row['job_id'] == job['id'])
            assert reply['body'] == result['reply']['body'], 'Reply replaced'
            previous = reply['external_message_id']
            if baseline is None:
                assert 'Coiffure' in state['company'][0]['name'], 'Original company not established'
                assert state['moves'], 'Original accounting history missing'
                baseline = state
            else:
                assert state == baseline, 'Replacement mutated original company or accounting history'
            report['steps'][-1]['isolation_gate'] = 'passed'
            (destination / 'evidence.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
        replay = http('/v1/mock-mail/inbound', payload)
        assert not replay['created'] and replay['job']['id'] == job['id']
        assert len(http('/v1/clients/' + tenant + '/outbox')) == offset + len(scenarios)
        report['idempotency'] = 'passed'
        report['preservation'] = verify_preservation(report)
        report['status'] = 'structural_gates_passed_semantic_review_required'
    except Exception as error:
        report['status'] = 'failed'
        report['error_type'] = type(error).__name__
        raise
    finally:
        # Structured replies contain no issued footer token; never persist outbox raw MIME.
        (destination / 'evidence.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
        print('Evidence: ' + str(destination / 'evidence.json'), flush=True)


if __name__ == '__main__':
    main()
