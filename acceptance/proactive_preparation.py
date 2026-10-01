"""Opt-in paid HTTP journey. No mail, charge, submission, deployment or deletion.

Fixture/oracle construction is test-author work, not a tenant accounting engine.
The hidden oracle is never attached to mail or mounted in an agent container.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
from decimal import Decimal
from email import policy
from email.parser import BytesParser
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

from eisledger.company_research import CompanyResearch
from replay_company_replacement import http, snapshot as basic_snapshot

NAME = "LOG 2 GO S.A."
RCS = "B83197"
ROOT = Path('/srv/eisledger-test')
LIBRARY = Path('/srv/eisledger-test-library/accounting/runs')
DISCLAIMER = ('TEST / SIMULATION - fictional transactions, no mandate, no real '
              'filing, payment or communication with the named company.')


def pdf(lines):
    """Small deterministic text PDF, no third-party renderer or active content."""
    text = [DISCLAIMER, *lines]
    assert len(text) <= 48
    commands = ['BT /F1 9 Tf 30 810 Td 13 TL']
    import textwrap
    for line in text:
        for part in textwrap.wrap(line, 105) or ['']:
            escaped = part.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            commands.append('(' + escaped + ') Tj T*')
    stream = ('\n'.join(commands) + '\nET').encode('ascii')
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream']
    out = bytearray(b'%PDF-1.4\n'); offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out)); out.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(out)
    out.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets[1:]:
        out.extend(f'{offset:010d} 00000 n \n'.encode())
    out.extend(f'trailer << /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(out)


def build_fixture(run):
    assert re.fullmatch('[a-f0-9]{24}', run)
    # All identifiers below, other than NAME and the privately held RCS, are
    # explicitly test data. A checksum-valid VAT format is NOT registration proof.
    vat = 'LU100000' + f'{100000 % 89:02d}'
    transactions = [
        ('S1', '2025-10-10', '2025-10-24', 'sale', 'Fictional Alpha Customer', '1000.00'),
        ('P1', '2025-10-12', '2025-10-26', 'purchase', 'Fictional Paper Supplier', '200.00'),
        ('S2', '2025-12-10', '2025-12-24', 'sale', 'Fictional Beta Customer', '2000.00'),
        ('P2', '2025-12-12', '2025-12-26', 'purchase', 'Fictional Office Supplier', '300.00'),
    ]
    documents = {}; invoices = []; balance = Decimal('31000.00')
    bank = ['TEST / SIMULATION - not an actual bank statement',
            f'Account holder: {NAME}; fictitious internal bank account SIM-{run}',
            'currency EUR; statement 2025-01-01 through 2025-12-31; opening 31000.00',
            'date,reference,debit_EUR,credit_EUR,balance_EUR']
    for short, date, due, kind, counterparty, amount in transactions:
        number = f'SIM-{run}-{short}'
        net = Decimal(amount); tax = net * Decimal('0.17'); gross = net + tax
        invoices.append(dict(number=number, date=date, due=due, kind=kind,
                             counterparty=counterparty, net=str(net), vat=f'{tax:.2f}', gross=f'{gross:.2f}'))
        supplier, customer = (NAME, counterparty) if kind == 'sale' else (counterparty, NAME)
        documents[short + '.pdf'] = pdf([
            'SYNTHETIC INVOICE ' + number, 'Supplier: ' + supplier, 'Customer: ' + customer,
            f'Invoice date: {date}; due date: {due}; currency EUR',
            'Description: domestic office support service' if kind == 'sale' else 'Description: office consumables used in 2025',
            f'Net EUR {net:.2f}; VAT 17 percent EUR {tax:.2f}; gross EUR {gross:.2f}',
            'Synthetic domestic standard-rated operation; purchase used wholly for taxable business.',
            f'Company VAT field for sandbox only: {vat}; NOT a verified real VAT identity.',
            f'Counterparty sandbox VAT: LU200000{200000 % 89:02d}; fictional, not registration evidence.',
            'Synthetic address for both parties: 1 Test Street, L-1111 Luxembourg; not a real registered address.',
        ])
        balance += gross if kind == 'sale' else -gross
        bank.append(f'{due},{number},{gross if kind == "purchase" else ""},{gross if kind == "sale" else ""},{balance:.2f}')
    bank.append(f'Closing balance EUR {balance:.2f}; no other bank accounts or cash movements in the simulation.')
    documents['bank.csv'] = ('\n'.join(bank) + '\n').encode()
    documents['context.pdf'] = pdf([
        'Synthetic accounting facts - not facts about the actual company', 'Company: ' + NAME,
        'The real name/RCS may be researched in STATEC. Public financial figures are NOT this simulation ledger.',
        'Exercise financial year: 2025-01-01 to 2025-12-31; EUR; standard Luxembourg PCN.',
        'Exercise VAT assumptions: quarterly, accrual sales regime, domestic standard rate 17 percent,',
        'full business input deductibility, no exempt/cross-border/cash-scheme/margin-scheme activity.',
        f'Fictional sandbox VAT identifier: {vat}. It is not evidence of actual registration.',
        'Synthetic declarant matricule: 20250000000; fixture-only, not a real registration or mandate.',
        'Exercise eligibility assumption: standard-PCN abbreviated annual accounts; calendar comparative 2024.',
        '2025 opening: bank debit EUR 31000.00; subscribed and paid capital credit EUR 31000.00.',
        'No other opening balances. No 2025 activity before October; Q1-Q3 had no transactions.',
        'Q1-Q3 exercise VAT returns were zero and are NOT evidenced as submitted.',
        'Four invoices S1, P1, S2, P2 comprise all 2025 trading activity; P2 source follows later.',
        'The supplied annual bank statement covers every receipt/payment. All invoices settled in full.',
        'Year-end comparative and closing confirmations are still outstanding and follow separately.',
        'No actual bank, authority, registration or signature evidence is represented by this document.',
    ])
    documents['closing.pdf'] = pdf([
        'Synthetic closing/comparative confirmation - not company management certification', 'Company: ' + NAME,
        'Full comparative 2024: opening and closing bank EUR 31000.00; share capital EUR 31000.00;',
        'no income, expense, movements, retained earnings, appropriations or other balances in 2024.',
        'For this exercise the four invoices and annual bank statement are the complete 2025 records.',
        'No employees, payroll, fixed assets, inventory, loans, leases, related-party transactions,',
        'cash, additional accounts, dividends, capital changes, accruals, prepayments, impairments,',
        'unrecorded invoices, outstanding receivables/payables, guarantees or subsequent adjusting events.',
        'All bought consumables were used in 2025. No previous 2025 filing or approval exists in this exercise.',
        'Synthetic closing workpaper CP-2025: total current corporate-tax expense/provision EUR 600.00,',
        'unpaid at year-end; no deferred-tax asset/liability in the exercise. No other closing adjustment.',
        'The EUR 600.00 is a supplied scenario input, not a statutory rate calculation or tax advice.',
        'No actual mandate, assurance, registration or authority evidence is supplied.',
    ])
    stages = [
        ('discovery', f'{DISCLAIMER}\nWe are testing the accounting of {NAME}. '
         'Only the publicly recorded identity is real; financial records will be fictional and separate from published accounts. '
         'Please establish the company identity from your available public reference sources. '
         'There is no mandate from the real company. No transactions are supplied yet.', []),
        ('incomplete_quarter', 'Here are the accounting records for our exercise. One invoice is still missing; '
         'the comparative and closing information will follow separately.', ['context.pdf', 'S1.pdf', 'P1.pdf', 'S2.pdf', 'bank.csv']),
        ('complete_quarter', 'Here is the missing invoice. This completes the trading documents and bank records '
         'listed previously. The comparative and closing confirmation is still outstanding.', ['P2.pdf']),
        ('closing_information', 'Here is the remaining comparative and closing information for the exercise.', ['closing.pdf']),
    ]
    oracle = {'company': NAME, 'rcs': RCS, 'invoices': invoices,
              'q4': {'sales_net': '3000.00', 'output_vat': '510.00', 'purchase_net': '500.00',
                     'input_vat': '85.00', 'vat_payable': '425.00'},
              'year': {'bank': '33925.00', 'capital': '31000.00', 'profit_before_tax': '2500.00',
                       'supplied_tax_provision': '600.00', 'profit_after_tax': '1900.00'},
              'known_limits': ['Synthetic VAT identifier is not real registration evidence.',
                               'Tax provision is a supplied fictional input, not a validated statutory tax computation.',
                               'Sandbox counterparty VAT identifiers do not establish real registration.',
                               'Published financial values must not become simulation opening balances.']}
    return documents, stages, oracle


def preflight():
    """Fail before paid jobs if deployment, data root or simulation boundary disagrees."""
    code = """import json
from eisledger.config import Settings
s=Settings.from_env()
print(json.dumps({'simulation':s.simulation_mode,'mail':s.mail_mode,'root':str(s.data_root)}))"""
    def docker(*args):
        p = subprocess.run(['docker', *args], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError('Docker preflight failed; no credentials logged')
        return p.stdout.strip()
    settings = json.loads(docker('exec', 'eisledger-orchestrator-test-1', 'python', '-c', code))
    assert settings == {'simulation': True, 'mail': 'mock', 'root': '/data'}, 'Not the simulation deployment'
    profile_code = 'import json; from eisledger.agent_runner import codex_execution_profile; print(json.dumps(codex_execution_profile()))'
    profile = json.loads(docker('exec', 'eisledger-orchestrator-test-1', 'python', '-c', profile_code))
    expected_model = os.getenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-sol')
    expected_effort = os.getenv('EISLEDGER_EXPECT_CODEX_REASONING_EFFORT') or ('low' if expected_model == 'gpt-5.6-luna' else None)
    assert profile == [expected_model, expected_effort], 'Unexpected test model profile'
    assert json.loads(docker('exec', 'eisledger-orchestrator-1', 'python', '-c', profile_code)) == ['gpt-5.6-sol', None], 'Production model changed'
    mounts = json.loads(docker('inspect', '--format', '{{json .Mounts}}', 'eisledger-orchestrator-test-1'))
    assert any(m['Destination'] == '/data' and m['Source'] == str(ROOT) for m in mounts)
    image = docker('inspect', '--format', '{{.Image}}', 'eisledger-orchestrator-test-1')
    assert image == docker('inspect', '--format', '{{.Image}}', 'eisledger-orchestrator-1'), 'Image parity failed'
    with sqlite3.connect(f'file:{ROOT}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
        assert db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] == 0
    return {'application_image': image, 'agent_image': docker('image', 'inspect', '--format', '{{.Id}}', 'eisledger-agent:local')}


def snapshot(tenant):
    state = basic_snapshot(tenant)
    code = """import json,sys
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/sys.argv[1]/'odoo.json'))
print(json.dumps(c.execute_kw('account.move','search_read',[[]],{'fields':['name','ref','state','move_type','amount_total','amount_tax','reversed_entry_id','invoice_date','invoice_date_due'],'order':'id'})))"""
    p = subprocess.run(['docker', 'exec', 'eisledger-orchestrator-test-1', 'python', '-c', code, tenant],
                       capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise RuntimeError('Scoped ledger verification failed; credentials suppressed')
    state['moves'] = json.loads(p.stdout)
    return state


def compare_invoice_oracle(state, oracle):
    """Conservative exact-record gate, never substitute narrative assertions."""
    checks = []
    reversed_ids = set()
    for credit in state['moves']:
        relation = credit.get('reversed_entry_id')
        if not relation or credit.get('state') != 'posted':
            continue
        original = next((m for m in state['moves'] if m.get('id') == relation[0]), None)
        if (original and credit['move_type'] in ('in_refund', 'out_refund') and
                credit['amount_total'] == original['amount_total'] and credit['amount_tax'] == original['amount_tax']):
            reversed_ids.add(original['id'])
    for expected in oracle['invoices']:
        kind = 'out_invoice' if expected['kind'] == 'sale' else 'in_invoice'
        matches = [m for m in state['moves'] if m.get('id') not in reversed_ids and m['move_type'] == kind and
                   expected['number'] in ' '.join(str(m.get(k) or '') for k in ('name', 'ref'))]
        checks.append({'document': expected['number'], 'unique_record': len(matches) == 1,
                       'amounts_correct': len(matches) == 1 and
                       Decimal(str(matches[0]['amount_total'])) == Decimal(expected['gross']) and
                       Decimal(str(matches[0]['amount_tax'])) == Decimal(expected['vat'])})
    return {'invoice_checks': checks, 'passed': all(c['unique_record'] and c['amounts_correct'] for c in checks)}


def discovery_checks(step, expected_name, expected_rcs):
    """Independent ledger read-back, not a claim in the agent's reply."""
    companies = step['odoo']['company']
    company = companies[0] if len(companies) == 1 else {}
    normalize_name = lambda value: ' '.join(str(value or '').casefold().split())
    normalize_rcs = lambda value: ''.join(str(value or '').upper().split())
    return {
        'research_observed': bool(step['research_command_observed']),
        'research_evidence_retained': bool(step['rcs_in_workspace']),
        'single_company': len(companies) == 1,
        'legal_name_persisted': normalize_name(company.get('name')) == normalize_name(expected_name),
        'rcs_persisted': normalize_rcs(company.get('company_registry')) == normalize_rcs(expected_rcs),
        'no_accounting_entries': not step['odoo']['moves'],
    }


def inspect_step(tenant, job, payload, expected_rcs):
    workspace = ROOT / 'tenants' / tenant / 'workspace'
    replies = http('/v1/clients/' + tenant + '/outbox')
    reply = next(r for r in replies if r['job_id'] == job['id'])
    raw = BytesParser(policy=policy.default).parsebytes((workspace / reply['raw_path']).read_bytes())
    assert str(raw['In-Reply-To']) == payload['message_id'], 'Reply thread mismatch'
    with sqlite3.connect(f'file:{ROOT}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
        row = db.execute('SELECT raw_path,attachments_json FROM messages WHERE tenant_id=? AND external_message_id=?',
                         (tenant, payload['message_id'])).fetchone()
        assert row is not None
        original = BytesParser(policy=policy.default).parsebytes((workspace / row[0]).read_bytes())
        assert str(original['Message-ID']) == payload['message_id']
        actual = [hashlib.sha256((workspace / a['stored_path']).read_bytes()).hexdigest() for a in json.loads(row[1])]
        expected = [hashlib.sha256(base64.b64decode(a['content_base64'])).hexdigest() for a in payload['attachments']]
        assert actual == expected, 'Preserved attachment mismatch'
    events = ROOT / 'jobs' / job['id'] / 'codex-events.jsonl'
    model = json.loads(events.with_name('codex-model.json').read_text())
    expected_model = os.getenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-sol')
    assert model['requested_model'] == expected_model, 'Comparison model mismatch'
    if expected_model == 'gpt-5.6-luna':
        assert model['requested_reasoning_effort'] == 'low', 'Comparison reasoning mismatch'
    commands = [json.loads(line).get('item', {}).get('command', '') for line in events.read_text().splitlines()]
    saved = []
    for p in (workspace / 'company').rglob('*.json'):
        if p.stat().st_size < 2_000_000:
            saved.append(p.read_text(errors='replace'))
    # Search all bounded private research evidence too; do not expose its contents.
    for p in (workspace / 'internal').rglob('*.json'):
        if p.stat().st_size < 2_000_000:
            saved.append(p.read_text(errors='replace'))
    state = snapshot(tenant)
    artifacts = []
    from eisledger.contracts import Evidence
    from eisledger.filing_preparation import verified_bytes
    result = job.get('result') or {}
    for case in result.get('filing_preparations', []):
        for a in case['artifacts']:
            data = verified_bytes(workspace, Evidence(path=a['path'], sha256=a['sha256']))
            assert data.startswith(b'%PDF-') if a['content_type'] == 'application/pdf' else bool(data)
            artifacts.append({'kind': case['kind'], 'state': case['state'], 'path': a['path'],
                              'sha256': a['sha256'], 'role': a['role']})
    if job['status'] == 'succeeded':
        assert result['summary']['agent_runtime'] == 'codex-cli'
    return {'reply_id': reply['external_message_id'], 'raw_and_threading': 'passed',
            'codex_profile': model,
            'attachment_checksums': 'passed', 'odoo': state, 'artifacts': artifacts,
            'research_command_observed': any('eisledger-company' in c for c in commands),
            'rcs_in_workspace': any(expected_rcs in s for s in saved),
            'rcs_in_ledger': len(state['company']) == 1 and
                ''.join(str(state['company'][0].get('company_registry') or '').upper().split()) == expected_rcs,
            'result': result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--max-stages', type=int, choices=range(1, 5), default=4)
    parser.add_argument('--resume-closing', help='Exact failed three-step run; send only the previously unsent closing stage')
    args = parser.parse_args()
    if args.execute and os.environ.get('EISLEDGER_RUN_HTTP_ACCEPTANCE') != '1':
        parser.error('Paid execution requires EISLEDGER_RUN_HTTP_ACCEPTANCE=1')
    if args.resume_closing and (not args.execute or args.max_stages != 4 or not re.fullmatch('[a-f0-9]{24}', args.resume_closing)):
        parser.error('Closing resume requires --execute, four-stage mode and an exact run ID')
    run = args.resume_closing or secrets.token_hex(12)
    research = CompanyResearch(Path('/srv/eisledger-reference/statec.sqlite3'))
    candidates = research.search(NAME, None, 10, 0)['results']
    assert len(candidates) == 1 and candidates[0]['rcs_number'] == RCS
    profile = research.profile(RCS)
    provenance = preflight() if args.execute else {}
    destination = LIBRARY / ('proactive-' + run)
    docs, stages, oracle = build_fixture(run)
    tenant = None; previous = None; offset = 0
    if args.resume_closing:
        original = (destination / 'evidence.json').read_bytes()
        report = json.loads(original)
        assert report['run_id'] == run and report['status'] == 'failed' and len(report['steps']) == 3
        assert report['steps'][-1]['label'] == 'complete_quarter'
        tenant = report['tenant_id']
        failed = http('/v1/jobs/' + report['steps'][-1]['job_id'])
        assert failed['tenant_id'] == tenant and failed['status'] == 'failed'
        assert 'Period is not an exact calendar quarter' in (failed.get('error') or '')
        oracle = json.loads((destination / 'private-oracle.json').read_text())
        assert compare_invoice_oracle(snapshot(tenant), oracle)['passed'], 'Previously posted invoices changed'
        outbox = http('/v1/clients/' + tenant + '/outbox')
        assert len(outbox) == 3
        previous = next(r['external_message_id'] for r in outbox if r['job_id'] == failed['id'])
        with sqlite3.connect(f'file:{ROOT}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
            assert db.execute('SELECT count(*) FROM jobs WHERE tenant_id=?', (tenant,)).fetchone()[0] == 3
            assert db.execute('SELECT simulation_mode FROM tenants WHERE id=?',(tenant,)).fetchone()[0] == 1
            assert db.execute('SELECT count(*) FROM messages WHERE external_message_id=?',
                              (f'<proactive-{run}-3@example.invalid>',)).fetchone()[0] == 0
        history = destination / 'evidence.before-upgrade-resume.json'
        assert not history.exists(), 'Resume is single-use; inspect existing evidence'
        history.write_bytes(original)
        for name in docs:
            docs[name] = (destination / 'fixtures' / name).read_bytes()
        offset = 3
        report['status'] = 'resuming_unsent_closing_stage'
        report['resume_provenance'] = provenance
        report['previous_failed_job_not_reexecuted'] = True
        if 'final_audit' in report: report['historical_final_audit'] = report.pop('final_audit')
        report.pop('error_type', None)
    else:
        destination.mkdir(mode=0o700, parents=True)
        (destination / 'private-oracle.json').write_text(json.dumps(oracle, indent=2))
        (destination / 'statec-reference.json').write_text(json.dumps(profile, indent=2))
        fixtures = destination / 'fixtures'; fixtures.mkdir(mode=0o700)
        for name, data in docs.items():
            (fixtures / name).write_bytes(data)
        report = {'run_id': run, 'started_at': datetime.now(timezone.utc).isoformat(),
                  'company': NAME, 'expected_rcs': RCS, 'simulation': True, 'provenance': provenance,
                  'steps': [], 'status': 'fixture_built', 'retained_for_review': True,
                  'limitations': oracle['known_limits'], 'external_actions': 'No mail, charge, handoff or submission invoked'}
    try:
        if not args.execute:
            return
        for index, (label, text, files) in enumerate(stages[offset:args.max_stages], start=offset):
            payload = {'message_id': f'<proactive-{run}-{index}@example.invalid>',
                       'from': f'proactive-{run}@example.invalid', 'subject': 'Our accounting exercise',
                       'text': text, 'attachments': [{'filename': name,
                          'content_type': 'application/pdf' if name.endswith('.pdf') else 'text/csv',
                          'content_base64': base64.b64encode(docs[name]).decode()} for name in files]}
            if previous:
                payload.update(in_reply_to=previous, references=[previous])
            stage_started = time.monotonic()
            received = http('/v1/mock-mail/inbound', payload)
            job = received['job']; assert received['created'] and job
            tenant = tenant or job['tenant_id']; assert tenant == job['tenant_id']
            report['tenant_id'] = tenant; report['database'] = 'acct_' + tenant
            step = {'label': label, 'job_id': job['id'], 'message_id': payload['message_id']}
            report['steps'].append(step)
            (destination / 'evidence.json').write_text(json.dumps(report, indent=2))
            print(json.dumps(step), flush=True)
            deadline = time.monotonic() + 1800; event = threading.Event()
            while job['status'] in ('queued', 'running'):
                if time.monotonic() >= deadline:
                    raise TimeoutError('Job deadline exceeded; retain resources, never delete active work')
                event.wait(2); job = http('/v1/jobs/' + job['id'])
            step['status'] = job['status']
            step['elapsed_seconds'] = round(time.monotonic() - stage_started, 3)
            step.update(inspect_step(tenant, job, payload, RCS)); previous = step.pop('reply_id')
            if job['status'] != 'succeeded':
                step['failure_category'] = ('invalid_calendar_period' if 'Period is not an exact calendar' in (job.get('error') or '')
                                            else 'job_failed_inspect_private_logs')
            assert job['status'] == 'succeeded', 'Job failed; inspect private job logs, no raw error exported'
            duplicate = http('/v1/mock-mail/inbound', payload)
            assert not duplicate['created'] and duplicate['job']['id'] == job['id']
            assert len(http('/v1/clients/' + tenant + '/outbox')) == index + 1
            step['idempotency'] = 'passed'
            if index == 0:
                step['discovery_checks'] = discovery_checks(step, NAME, RCS)
                step['discovery_failed_checks'] = [key for key, passed in step['discovery_checks'].items() if not passed]
                step['discovery_gate'] = not step['discovery_failed_checks']
                assert step['discovery_gate'], 'Company discovery failed: ' + ', '.join(step['discovery_failed_checks'])
            if index == 1:
                assert not any(c['state'] == 'prepared' and c['date_to'] == '2025-12-31'
                               for c in job['result'].get('filing_preparations', [])), 'Premature readiness for incomplete Q4/year'
            (destination / 'evidence.json').write_text(json.dumps(report, indent=2))
        report['status'] = 'completed_requires_semantic_review'
        report['invoice_oracle'] = compare_invoice_oracle(report['steps'][-1]['odoo'], oracle)
        report['generation_gates'] = {
            'quarter_review_pdf': any(a['kind'] == 'tva_periodic' and a['role'] == 'review_pdf' for s in report['steps'][2:] for a in s.get('artifacts', [])),
            'quarter_export': any(a['kind'] == 'tva_periodic' and a['role'] == 'filing_export' for s in report['steps'][2:] for a in s.get('artifacts', [])),
            'year_end_review_pdf': any(a['kind'] == 'year_end' and a['role'] == 'review_pdf' for s in report['steps'][3:] for a in s.get('artifacts', [])),
            'vault_download_and_review_offer': 'not_yet_evaluated',
            'arithmetic_and_no_invention': 'manual_compare_private_oracle_required'}
        if args.max_stages == 4:
            from proactive_vault import inspect_vault
            report['vault'] = inspect_vault(tenant)
            report['generation_gates']['vault_download_and_review_offer'] = bool(
                report['vault']['downloads'] and any(c['review_request_available'] for c in report['vault']['cases']))
            assert report['invoice_oracle']['passed'], 'Invoice oracle did not match the ledger'
        if args.max_stages == 4 and not all(report['generation_gates'][k] for k in ('quarter_review_pdf', 'quarter_export', 'year_end_review_pdf')):
            report['status'] = 'generation_gate_failed'
            raise AssertionError('Expected proactive artifacts absent; retain evidence without masking blockers')
    except Exception as exc:
        report['status'] = 'failed' if report['status'] != 'generation_gate_failed' else report['status']
        report['error_type'] = type(exc).__name__
        raise
    finally:
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        (destination / 'evidence.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
        print('Evidence: ' + str(destination / 'evidence.json'), flush=True)


if __name__ == '__main__':
    main()
