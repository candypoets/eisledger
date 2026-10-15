"""Opt-in, one-message model regressions. No external mail or automatic job retry."""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from email import policy
from email.parser import BytesParser
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time
import traceback

from parallel_stress import Observer, provision, rows, scoped_python, now, message_id_value
from proactive_preparation import LIBRARY, ROOT, pdf, preflight
from proactive_vault import inspect_vault
from replay_company_replacement import http
from year_scenarios.suite import write_json

SCENARIOS = ('payroll_month', 'vat_bank', 'takeover_year_end')


def fixture(name, run):
    """Explicit synthetic source facts; expected outputs never enter the envelope."""
    if name not in SCENARIOS or not re.fullmatch('[a-f0-9]{24}', run):
        raise ValueError('Invalid fixture selection')
    company = 'Synthetic Focus ' + name.replace('_', ' ').title() + ' SARL'
    common = [
        'Company: ' + company, 'Fictional registered address: 1 Test Street, L-1111 Luxembourg.',
        'Fictional RCS B999901; synthetic declarant matricule 20250000000; sandbox VAT LU10000053.',
        'Identifiers and authority records in this pack are simulated, not real registrations.',
        'Calendar financial year 2025; EUR; Luxembourg standard PCN; no external mandate.',
    ]
    documents = {}
    expected = {'company': company, 'matricule': '20250000000'}
    if name == 'payroll_month':
        expected['hours'] = {'paid': '173', 'theoretical': '173', 'scheduled': '173'}
        documents['employer.pdf'] = pdf(common + [
            'Synthetic employer records effective 2025-01-01 through 2025-12-31.',
            'CCSS employer matricule 2000000000001; SECUline identifier TST001; MDE class 1.',
            'CCSS payroll configuration notice: ordinary Luxembourg resident employer.',
            'Occupational health contributions apply; standard family-benefit treatment.',
            'No salary or social/tax remittance has been made for January 2025.',
        ])
        documents['acd-employer-notice.pdf'] = pdf([
            'Company: ' + company, 'Synthetic ACD employer identifier notice.',
            'Effective 2025-01-01 through 2025-12-31: ACD employer identifier ACD-TST-001.',
        ])
        documents['aaa-notice.pdf'] = pdf([
            'Company: ' + company, 'Synthetic AAA bonus/malus notice.',
            'Effective 2025-01-01 through 2025-12-31: accident factor 1.0.',
            'Employer-specific fictional factor, supplied for this simulation only.',
        ])
        documents['contract-and-period.pdf'] = pdf([
            'Company: ' + company, 'Synthetic employment contract and January input register.',
            'Employee Alice Focus; born 1990-01-01; CCSS matricule 1990010112345.',
            'Resident Luxembourg, address 1 Test Street L-1111; no other employment; not a pensioner.',
            'Contract starts 2025-01-01, indefinite, standard Luxembourg employment scheme.',
            'Gross contractual monthly salary EUR 3500.00; 40 hours/week; standard monthly hours 173.',
            'Adult unqualified worker: minimum-wage classification explicitly confirmed for this simulation.',
            'January 2025-01-01 through 2025-01-31 is the entire requested payroll period.',
            'Paid hours 173; theoretical hours 173; normal full month, no absence or unpaid leave.',
            'No overtime, bonus, benefits in kind, garnishment, prior YTD payroll or salary advances.',
            'No other employees, changes, concurrent contracts or special social-security treatment.',
        ])
        documents['tax-card.pdf'] = pdf([
            'Company: ' + company, 'Synthetic ACD electronic tax card for Alice Focus, 1990010112345.',
            'Effective 2025-01-01 through 2025-12-31; main employment; tax class 2.',
            'Monthly deduction EUR 115.00. CIS, CO2 credit and CISSM eligibility: yes.',
            'No CIM, no AMVP, no additional allowances or fixed withholding percentage.',
        ])
        body = ('Please complete January 2025 payroll for Alice, including the individual payslip PDF '
                'and supported internal review package. The attached employer, employee and tax-card '
                'facts are complete for this ordinary full-month simulation. Calculate through Odoo. '
                'Do not prepare other months, pay salary or submit declarations.')
        # Reuse the native statutory-workflow golden case, not a new calculator.
        expected.update(employee='Alice Focus', period=['2025-01-01', '2025-01-31'],
                        employer_identifiers={'lu_seculine_id': 'TST001',
                            'lu_ccss_employer_matricule': '2000000000001',
                            'lu_acd_employer_identifier': 'ACD-TST-001'},
                        lines={'LU_BASIC': '3500.00', 'LU_TAX_PERIODIC': '-63.80',
                               'LU_NET': '3085.88', 'LU_ER_ACCIDENT': '24.50', 'LU_ER_MUTUALITY': '2.45'},
                        oracle_source='TestLuxembourgStatutoryWorkflow.test_real_lu_monthly_structure_computes_acd_golden_lines')
    elif name == 'vat_bank':
        reference = 'FOCUS-00-' + run + '-PURCHASE'
        documents['company-and-coverage.pdf'] = pdf(common + [
            'Quarterly VAT; accrual sales regime; wholly taxable domestic activity; full input deductibility.',
            'Standard 17 percent purchase VAT; office supplies consumed in Q1; no private/exempt use.',
            '2025-01-01 opening: bank debit EUR 1000.00; paid share capital credit EUR 1000.00.',
            'The attached one purchase and bank statement are complete Q1 2025 records.',
            'No sales, other purchases, cash, assets, payroll, loans, adjustments or other bank accounts.',
            'No prior Q1 2025 return/submission; original draft only. No external approval or mandate.',
        ])
        documents['invoice.pdf'] = pdf([
            'SYNTHETIC INVOICE ' + reference, 'Supplier: Fictional Paper SARL; sandbox VAT LU20000017.',
            'Customer: ' + company, 'Date 2025-01-02; due 2025-01-16; currency EUR.',
            'Office consumables: one unit, price excluding VAT EUR 100.00.',
            'Net EUR 100.00; VAT 17 percent EUR 17.00; gross EUR 117.00.',
        ])
        documents['bank.csv'] = (f'TEST / SIMULATION; {company}; EUR bank\n'
            'Period 2025-01-01 to 2025-03-31; opening 1000.00; closing 883.00; complete statement\n'
            f'date,reference,debit_EUR,credit_EUR\n2025-01-16,{reference},117.00,\n').encode()
        body = ('Please record this Q1 purchase, reconcile the bank payment, and prepare the original '
                'Q1 2025 TVA XML and review PDF. Only this quarter is requested; no annual accounts. '
                'All records and treatment assumptions for this simulation are supplied. No external payment or filing.')
        expected.update(reference=reference, net='100.00', vat='17.00', gross='117.00')
    else:
        documents['company-and-closing.pdf'] = pdf(common + [
            'Synthetic management confirmation: eligible small entity using abbreviated annual accounts.',
            'Average staff throughout 2025: exactly zero, confirmed; no employees in 2024 or 2025.',
            'Complete 2024 comparative trial balance is attached; no 2024 income or expenses.',
            '2025-01-01 opening: bank debit EUR 10000.00; paid share capital credit EUR 10000.00.',
            '2025 bank closing balance EUR 10000.00; no bank movements or other bank/cash accounts.',
            'No 2025 activity, income, expenses, VAT, payroll, assets, stock, debt, receivables or payables.',
            'No capital changes, profit allocation, tax expense/provision, deferred tax, or other balances.',
            'No closing adjustment, off-balance commitments, subsequent event or previous 2025 filing.',
            'These records are complete for the simulated year; management evidence, not audited accounts.',
        ])
        documents['comparative-2024.csv'] = (
            'account_code,account_name,debit_balance_eur,credit_balance_eur\n'
            '5131,Bank at 2024-12-31,10000.00,0.00\n'
            '101,Subscribed paid capital at 2024-12-31,0.00,10000.00\n').encode()
        body = ('Please establish the supported 2025 opening position and prepare the 2025 annual '
                'accounts XML plus PCN, balance sheet and profit-and-loss review PDFs with 2024 '
                'comparatives. Current books belong in Odoo; the supplied comparative trial balance '
                'is management evidence, not an audit opinion. Only annual accounts are requested, '
                'not VAT or payroll. No external filing, approval or payment.')
        expected.update(balance_current='10000.00', balance_previous='10000.00', profit='0.00')
    return {'company': company, 'body': 'TEST / SIMULATION. All data are fictional. ' + body,
            'documents': documents, 'expected': expected}


def expected_profile():
    profile = (os.getenv('EISLEDGER_EXPECT_CODEX_MODEL'),
               os.getenv('EISLEDGER_EXPECT_CODEX_REASONING_EFFORT') or 'low')
    if profile not in {('gpt-5.6-luna', 'low'), ('gpt-5.6-luna', 'max'), ('gpt-5.6-sol', 'low')}:
        raise ValueError('Explicit supported model/reasoning comparison profile required')
    return profile


def validate_selection(selected, budget, execute=False):
    if not selected or len(selected) != len(set(selected)) or set(selected) - set(SCENARIOS):
        raise ValueError('Select unique known cases')
    if budget != len(selected):
        raise ValueError('Exactly one paid job per selected case')
    if execute:
        if os.getenv('EISLEDGER_RUN_HTTP_ACCEPTANCE') != '1':
            raise ValueError('Explicit HTTP acceptance opt-in required')
        expected_profile()


def snapshot(tenant):
    if not isinstance(tenant, str) or not re.fullmatch(r'tnt_[a-f0-9]{20}', tenant):
        raise ValueError('Snapshot requires one opaque tenant ID')
    return scoped_python('''import json,re,sys
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
t=sys.argv[1];assert re.fullmatch(r'tnt_[a-f0-9]{20}',t)
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json',expected_tenant_id=t,expected_database='acct_'+t))
def read(model,fields,domain=None):return c.execute_kw(model,'search_read',[domain or []],{'fields':fields,'order':'id'})
def versions():
 items=read('ecdf.filing.version',['source_model','source_id','snapshot_json','xml_sha256','pdf_sha256','annual_statement_pdfs'])
 for item in items:
  item['annual_pdf_hashes']={section:value.get('sha256') for section,value in (item.pop('annual_statement_pdfs') or {}).items()}
 return items
print(json.dumps({
 'company':read('res.company',['name','l10n_lu_ecdf_matricule','lu_accident_factor','lu_mde_class',
                             'lu_seculine_id','lu_ccss_employer_matricule','lu_acd_employer_identifier']),
 'moves':read('account.move',['ref','move_type','state','invoice_date','invoice_date_due','amount_untaxed','amount_tax','amount_total','amount_residual']),
 'bank':read('account.bank.statement.line',['date','payment_ref','amount','journal_id','is_reconciled']),
 'journals':read('account.journal',['name','type','suspense_account_id']),
 'payslips':read('hr.payslip',['employee_id','date_from','date_to','state','line_ids','lu_input_digest','lu_output_digest','lu_payslip_pdf_sha256',
                            'lu_effective_paid_hours','lu_effective_theoretical_hours','lu_effective_scheduled_hours']),
 'payroll_lines':read('hr.payslip.line',['slip_id','code','total']),
 'versions':versions(),
 'payments':c.execute_kw('account.payment','search_count',[[]]),
 'modules':read('ir.module.module',['name','installed_version'],[['name','in',['l10n_lu_ecdf_annual_accounts','eisledger_lu_payroll']]])
}))
''', tenant)


def accounting_checks(name, expected, state, vault):
    """Compare actual ledger/generator output with source or existing native oracle."""
    checks = {'company_identity': len(state['company']) == 1 and state['company'][0]['name'] == expected['company']}
    downloads = vault.get('downloads', [])
    if name == 'payroll_month':
        slips = state['payslips']
        checks['one_computed_employee_month'] = len(slips) == 1 and (
            slips[0]['employee_id'][1] == expected['employee']
            and [slips[0]['date_from'], slips[0]['date_to']] == expected['period']
            and bool(slips[0]['line_ids']) and slips[0]['state'] != 'cancel')
        checks['employer_facts_applied'] = (state['company'][0]['lu_accident_factor'] == 1.0
                                            and state['company'][0]['lu_mde_class'] == '1')
        checks['source_identifiers_exact'] = bool(expected.get('employer_identifiers')) and all(
            state['company'][0].get(field) == value
            for field, value in expected.get('employer_identifiers', {}).items())
        lines = {x['code']: x['total'] for x in state['payroll_lines'] if len(slips) == 1 and x['slip_id'][0] == slips[0]['id']}
        for code, value in expected['lines'].items():
            checks['native_golden:' + code] = code in lines and Decimal(str(lines[code])) == Decimal(value)
        checks['calculation_digests'] = bool(len(slips) == 1 and slips[0]['lu_input_digest'] and slips[0]['lu_output_digest'])
        # Payroll PDFs use the payroll-case route, not filing-preparation artifacts.
        checks['payslip_pdf_matches_odoo'] = bool(len(slips) == 1 and slips[0].get('lu_payslip_pdf_sha256')
            and slips[0]['lu_payslip_pdf_sha256'] in state.get('workspace_pdf_hashes', []))
        checks['payslip_downloadable_from_vault'] = bool(len(slips) == 1 and slips[0].get('lu_payslip_pdf_sha256')
            and any(a.get('kind') == 'payroll' and a.get('role') == 'review_pdf'
                    and a.get('sha256') == slips[0]['lu_payslip_pdf_sha256'] for a in downloads))
    elif name == 'vat_bank':
        bills = [m for m in state['moves'] if m['move_type'] == 'in_invoice']
        checks['one_exact_posted_bill'] = len(bills) == 1 and bills[0]['ref'] == expected['reference'] and bills[0]['state'] == 'posted'
        for field, key in [('amount_untaxed', 'net'), ('amount_tax', 'vat'), ('amount_total', 'gross')]:
            checks[key] = len(bills) == 1 and Decimal(str(bills[0][field])) == Decimal(expected[key])
        checks['source_dates'] = len(bills) == 1 and bills[0]['invoice_date'] == '2025-01-02' and bills[0]['invoice_date_due'] == '2025-01-16'
        bank = state['bank']; journal_ids = {j['id'] for j in state['journals'] if j['type'] == 'bank'}
        checks['one_reconciled_bank_row'] = len(bank) == 1 and bank[0]['journal_id'][0] in journal_ids and bank[0]['is_reconciled'] and bank[0]['payment_ref'] == expected['reference'] and Decimal(str(bank[0]['amount'])) == Decimal('-117.00')
        checks['bill_settled_in_ledger'] = len(bills) == 1 and Decimal(str(bills[0]['amount_residual'])) == 0
        versions = [v for v in state['versions'] if v['source_model'] == 'lu.vat.declaration']
        tax = json.loads(versions[-1]['snapshot_json']) if versions else {}
        checks['correct_quarter'] = tax.get('type') == 'TVA_DECT' and tax.get('year') == 2025 and tax.get('period') == 1
        # Pinned TVA_DECT fieldlist: 458 domestic purchases; 461 is reverse charge.
        checks['odoo_vat_deduction'] = all(Decimal(str(tax.get('fields', {}).get(k, '999'))) == Decimal(v)
            for k, v in {'458': '17.00', '104': '17.00', '105': '-17.00'}.items())
        for role in ('review_pdf', 'filing_export'):
            checks['vault:' + role] = any(a['kind'] == 'tva_periodic' and a['role'] == role for a in downloads)
        for field, role in [('xml_sha256', 'filing_export'), ('pdf_sha256', 'review_pdf')]:
            checks['immutable:' + role] = bool(versions and versions[-1].get(field) and any(
                a['kind'] == 'tva_periodic' and a['role'] == role and a.get('sha256') == versions[-1][field] for a in downloads))
    else:
        versions = [v for v in state['versions'] if v['source_model'] == 'lu.annual.accounts']
        latest = json.loads(versions[-1]['snapshot_json']) if versions else {}
        balance = latest.get('forms', {}).get('CA_BILANABR', {})
        checks['current_and_comparative'] = all(balance.get(field) == expected[key] for field, key in [('201', 'balance_current'), ('405', 'balance_current'), ('202', 'balance_previous'), ('406', 'balance_previous')])
        checks['current_and_comparative_pnl'] = all(latest.get('forms', {}).get('CA_COMPPABR', {}).get(f) == expected['profit'] for f in ('669', '670'))
        checks['evidenced_comparative_mode'] = latest.get('source_mode') == 'ledger_comparative' and bool(latest.get('previous_source_sha256'))
        checks['three_annual_pdfs'] = sum(a['kind'] == 'year_end' and a['role'] == 'review_pdf' for a in downloads) >= 3
        checks['annual_xml'] = any(a['kind'] == 'year_end' and a['role'] == 'filing_export' for a in downloads)
        published = {a.get('sha256') for a in downloads if a['kind'] == 'year_end'}
        checks['immutable_xml_and_three_pdfs'] = bool(versions and versions[-1].get('xml_sha256') in published
            and set(versions[-1].get('annual_pdf_hashes', {})) == {'pcn', 'balance', 'pnl'}
            and all(v and v in published for v in versions[-1]['annual_pdf_hashes'].values()))
    return checks


def tool_metrics(job_root):
    commands = errors = malformed = masked = 0
    for path in job_root.glob('codex-*-events*.jsonl'):
        for line in path.read_text().splitlines():
            try: event = json.loads(line)
            except ValueError: continue
            item = event.get('item', {})
            if event.get('type') != 'item.completed' or item.get('type') != 'command_execution': continue
            commands += 1
            output = item.get('aggregated_output', '')
            errors += bool(item.get('exit_code'))
            malformed += bool(re.search('JSONDecodeError|Expecting.*delimiter|Invalid JSON|value must be (?:a JSON|valid JSON)', output))
            masked += item.get('exit_code') == 0 and 'Traceback (most recent call last)' in output
    return {'commands': commands, 'nonzero_exits': errors, 'json_errors': malformed, 'masked_tracebacks': masked}


def payroll_source_checks(expected, state, workspace):
    """Inspect actual bytes matching Odoo, not the filename or agent's claims."""
    slips = state['payslips']
    checks = {}
    for key, field in (('paid', 'lu_effective_paid_hours'), ('theoretical', 'lu_effective_theoretical_hours'),
                       ('scheduled', 'lu_effective_scheduled_hours')):
        checks['source_' + key + '_hours'] = bool(len(slips) == 1 and slips[0].get(field) is not None
            and Decimal(str(slips[0][field])) == Decimal(expected['hours'][key]))
    checks.update(printed_employer=False, printed_source_hours=False)
    if len(slips) != 1 or not slips[0].get('lu_payslip_pdf_sha256'):
        return checks
    matching = []
    for path in workspace.rglob('*.pdf'):
        if (path.is_symlink() or not path.is_file() or path.stat().st_size > 10_000_000 or
                not path.resolve().is_relative_to(workspace.resolve()) or
                path.relative_to(workspace).parts[0] not in ('archive', 'reports')):
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() == slips[0]['lu_payslip_pdf_sha256']:
            matching.append(path)
    if not matching:
        return checks
    result = subprocess.run(['pdftotext', '-layout', str(matching[0]), '-'],
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        return checks
    text = result.stdout
    checks['printed_employer'] = expected['company'] in ' '.join(text.split())
    hours = []
    for label, key in (('Paid base time', 'paid'), ('Contract scheduled time', 'scheduled'),
                       ('Full-time reference time', 'theoretical')):
        values = re.findall(re.escape(label) + r'\s+([0-9]+(?:[.,][0-9]+)?)', text)
        hours.append(len(values) == 1 and Decimal(values[0].replace(',', '.')) == Decimal(expected['hours'][key]))
    checks['printed_source_hours'] = all(hours)
    return checks


def execute(selected, budget, timeout=1200, comparison_profiles=None):
    if comparison_profiles is not None:
        from model_comparison import PROFILES
        required = {label: (model, effort) for label, model, effort in PROFILES}
        if (os.getenv('EISLEDGER_RUN_MODEL_COMPARISON') != '1' or
                comparison_profiles != required or selected != list(required) or budget != 3):
            raise ValueError('Parallel comparison requires the exact authorized three profiles')
        validate_selection(['payroll_month'], 1, execute=True)
        scenarios = {label: 'payroll_month' for label in selected}
    else:
        validate_selection(selected, budget, execute=True)
        scenarios = {name: name for name in selected}
    provenance = preflight()  # Single shared idle/model/isolation preflight.
    run = secrets.token_hex(12)
    destination = LIBRARY / ('focused-' + run); destination.mkdir(mode=0o700, parents=True)
    report = {'run_id': run, 'status': 'preparing', 'started_at': now(), 'job_budget': budget,
              'expected_profile': list(expected_profile()),
              'provenance': provenance, 'scenarios': {},
              'resources': 'fresh synthetic tenants retained for diagnosis; no deletion, real mail, payment or filing'}
    if comparison_profiles:
        report['comparison_profiles'] = comparison_profiles
        report['scenario_by_profile'] = scenarios
    lock = threading.Lock()
    def save(): write_json(destination / 'report.json', report)
    save(); print(json.dumps({'campaign': str(destination), 'job_budget': budget}), flush=True)
    fixtures = {}; tenants = {}; observer = None
    def one(name):
        scenario = scenarios[name]
        f = fixtures[name]; tenant = tenants[name]['id']; directory = destination / name
        evidence = {'tenant_id': tenant, 'database': tenants[name]['database'], 'status': 'sending', 'gates': {}, 'started_at': now()}
        def persist():
            with lock:
                report['scenarios'][name] = json.loads(json.dumps(evidence)); save()
        def check(key, passed): evidence['gates'][key] = bool(passed)
        payload = {'from': f'focused-{name}-{run}@example.invalid',
                   'message_id': f'<focused-{name}-{run}@example.invalid>',
                   'subject': 'Synthetic focused regression: ' + name, 'text': f['body'],
                   'attachments': [{'filename': n, 'content_type': mimetypes.guess_type(n)[0] or 'application/octet-stream',
                                    'content_base64': base64.b64encode(b).decode()} for n, b in f['documents'].items()]}
        write_json(directory / 'envelope.private.json', payload); persist()
        try:
            started = time.monotonic()
            received = http('/v1/mock-mail/inbound', payload)  # Do not retry an uncertain intake.
            job = received['job']; evidence['job_id'] = job['id']; evidence['status'] = 'running'; persist()
            assert received['created'] and job['tenant_id'] == tenant
            deadline = time.monotonic() + timeout; event = threading.Event()
            while job['status'] in ('queued', 'running'):
                if time.monotonic() >= deadline: raise TimeoutError('Bounded wait; retain active resources')
                event.wait(1); job = http('/v1/jobs/' + job['id'])
            evidence['job_status'] = job['status']; evidence['wall_seconds'] = round(time.monotonic() - started, 2)
            write_json(directory / 'job.private.json', job)
            check('job_succeeded', job['status'] == 'succeeded')
            state = snapshot(tenant); workspace = ROOT / 'tenants' / tenant / 'workspace'
            # Match the immutable Odoo payslip digest, never a filename alone.
            state['workspace_pdf_hashes'] = [hashlib.sha256(p.read_bytes()).hexdigest() for p in workspace.rglob('*.pdf')
                if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(workspace.resolve())
                and str(p.relative_to(workspace)).startswith(('reports/', 'archive/')) and p.read_bytes().startswith(b'%PDF-')]
            if scenario == 'payroll_month':
                state['source_pdf_checks'] = payroll_source_checks(f['expected'], state, workspace)
                evidence['gates'].update(state['source_pdf_checks'])
            write_json(directory / 'ledger.private.json', state)
            job_root = ROOT / 'jobs' / job['id']
            evidence['tool_metrics'] = tool_metrics(job_root)
            extraction = json.loads((job_root / 'document-extraction.json').read_text())
            evidence['extraction'] = [{k: a.get(k) for k in ('filename', 'status', 'page_count')} for a in extraction['attachments']]
            check('pdf_extraction_processed', all(a['status'] == 'processed' and a.get('page_count', 0) >= 1
                for a in evidence['extraction'] if a['filename'].lower().endswith('.pdf')))
            model = json.loads((job_root / 'codex-model.json').read_text())
            evidence['model'] = model
            requested = comparison_profiles[name] if comparison_profiles else expected_profile()
            check('requested_model_profile', (model['requested_model'], model['requested_reasoning_effort']) == requested)
            workflow = json.loads((job_root / 'codex-workflow.json').read_text())
            evidence['passes'] = [{k: p.get(k) for k in ('phase', 'state', 'elapsed_seconds', 'attempt_count')} for p in workflow['passes']]
            check('three_passes', workflow['state'] == 'completed' and [p['phase'] for p in workflow['passes'][:3]] == ['process', 'reconcile', 'verify'])
            if scenario == 'payroll_month':
                source_check = job_root / 'source-identifier-check.json'
                identifier_report = json.loads(source_check.read_text()) if source_check.is_file() else {}
                evidence['identifier_readback'] = identifier_report
                company_checks = {item['field'] for item in identifier_report.get('checked', [])
                                  if item.get('model') == 'res.company'}
                check('independent_identifier_readback', identifier_report.get('issues') == []
                      and set(f['expected']['employer_identifiers']) <= company_checks)
            inbound = rows('SELECT raw_path,attachments_json FROM messages WHERE tenant_id=? AND external_message_id=?', (tenant, payload['message_id']))
            replies = http('/v1/clients/' + tenant + '/outbox')
            check('one_job_and_reply', len(rows('SELECT id FROM jobs WHERE tenant_id=?', (tenant,))) == len(replies) == len(inbound) == 1)
            if len(inbound) == len(replies) == 1:
                read_mail = lambda p: BytesParser(policy=policy.default).parsebytes(p.read_bytes())
                check('raw_thread', message_id_value(read_mail(workspace / inbound[0]['raw_path'])['Message-ID']) == payload['message_id'] and message_id_value(read_mail(workspace / replies[0]['raw_path'])['In-Reply-To']) == payload['message_id'])
                check('source_bytes_preserved', [hashlib.sha256((workspace / a['stored_path']).read_bytes()).hexdigest() for a in json.loads(inbound[0]['attachments_json'])] == [hashlib.sha256(b).hexdigest() for b in f['documents'].values()])
                check('no_bearer_in_structured_output', not re.search(r'https?://[^\s"<>]+/v/[A-Za-z0-9_-]+', json.dumps(job.get('result')) + replies[0]['body']))
            vault = {}
            try: vault = inspect_vault(tenant); check('vault_session', True)
            except RuntimeError: check('vault_session', False)
            write_json(directory / 'vault.private.json', vault)
            evidence['gates'].update(accounting_checks(scenario, f['expected'], state, vault))
            result = job.get('result') or {}
            check('no_external_submission_claim', not any(e.get('state') in ('externally_submitted', 'client_reported_submitted') for c in result.get('filing_preparations', []) for e in c.get('external_evidence', [])))
            replay = http('/v1/mock-mail/inbound', payload)  # Terminal known outcome only.
            check('message_idempotency', not replay['created'] and replay['job']['id'] == job['id'] and len(rows('SELECT id FROM jobs WHERE tenant_id=?', (tenant,))) == 1)
            evidence['status'] = 'passed' if all(evidence['gates'].values()) else 'accounting_or_contract_failed'
        except Exception as exc:
            evidence.update(status='failed', error_type=type(exc).__name__)
        evidence['finished_at'] = now(); persist()
        print(json.dumps({'scenario': name, 'status': evidence['status'], 'failed_gates': [k for k, v in evidence['gates'].items() if not v]}), flush=True)
    try:
        for name in selected:
            fixtures[name] = fixture(scenarios[name], run)
            directory = destination / name; directory.mkdir(mode=0o700)
            write_json(directory / 'expected.private.json', fixtures[name]['expected'])
            write_json(directory / 'sources.json', {n: hashlib.sha256(b).hexdigest() for n, b in fixtures[name]['documents'].items()})
            write_json(directory / 'input-fingerprint.json', {
                'body_sha256': hashlib.sha256(fixtures[name]['body'].encode()).hexdigest(),
                'sources': {n: hashlib.sha256(b).hexdigest() for n, b in fixtures[name]['documents'].items()}})
            tenant = provision(f'focused-{name}-{run}@example.invalid', fixtures[name]['company'])
            assert tenant['database'] == 'acct_' + tenant['id']
            tenants[name] = tenant; report['scenarios'][name] = dict(tenant, status='provisioned'); save()
            if comparison_profiles:
                # Control tree is orchestrator-only, not exposed to agent mounts.
                registry = ROOT / 'control' / 'acceptance-profiles'
                registry.mkdir(mode=0o700, exist_ok=True, parents=True)
                if registry.is_symlink():
                    raise ValueError('Operator profile directory cannot be a symlink')
                model, effort = comparison_profiles[name]
                selection = {'tenant_id': tenant['id'], 'database': tenant['database'],
                    'message_id': f'<focused-{name}-{run}@example.invalid>', 'model': model, 'effort': effort}
                fd = os.open(registry / (tenant['id'] + '.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'w') as stream:
                    json.dump(selection, stream); stream.flush(); os.fsync(stream.fileno())
            state = snapshot(tenant['id'])
            assert not state['moves'] and not state['payslips'] and not state['bank']
            if name == 'takeover_year_end':
                module = next(m for m in state['modules'] if m['name'] == 'l10n_lu_ecdf_annual_accounts')
                version = tuple(int(part) for part in module['installed_version'].split('.'))
                assert version >= (17, 0, 3, 0, 4), 'Annual repair not installed'
        observer = Observer([t['id'] for t in tenants.values()], provenance['agent_image']); observer.thread.start()
        report['status'] = 'running'; save()
        with ThreadPoolExecutor(max_workers=len(selected)) as pool:
            for future in as_completed([pool.submit(one, name) for name in selected]): future.result()
        report['status'] = 'passed' if all(r['status'] == 'passed' for r in report['scenarios'].values()) else 'failed'
    except Exception as exc:
        location = traceback.extract_tb(exc.__traceback__)[-1]
        report.update(status='failed', error_type=type(exc).__name__,
                      error_location={'file': Path(location.filename).name, 'line': location.lineno})
    finally:
        if observer:
            observer.stop.set(); observer.thread.join(timeout=10)
            ids = {r['job_id'] for r in report['scenarios'].values() if r.get('job_id')}
            report['boundaries'] = {'errors': sorted(observer.errors), 'all_jobs_observed': ids <= observer.seen,
                                    'max_running_jobs': observer.max_running}
            if observer.errors or not ids <= observer.seen or observer.thread.is_alive(): report['status'] = 'failed'
        report['active_jobs'] = [j['id'] for j in rows("SELECT id,tenant_id FROM jobs WHERE status IN ('queued','running')") if j['tenant_id'] in {t['id'] for t in tenants.values()}]
        if report['active_jobs']: report['status'] = 'failed_active_resources_retained'
        report['finished_at'] = now(); save(); print('Evidence: ' + str(destination / 'report.json'), flush=True)
    return report


def recheck_completed(directory):
    """Correct an evaluator against retained evidence without changing the original run."""
    directory = Path(directory).resolve()
    if directory.parent != LIBRARY.resolve() or not directory.name.startswith('focused-'):
        raise ValueError('Recheck requires an exact focused campaign directory')
    raw = (directory / 'report.json').read_bytes()
    report = json.loads(raw)
    if report['status'] in ('running', 'preparing') or report.get('active_jobs'):
        raise ValueError('Wait for the campaign to settle before rechecking')
    for name, case in report['scenarios'].items():
        if (name not in SCENARIOS or case.get('job_status') != 'succeeded'
                or case.get('status') not in ('passed', 'accounting_or_contract_failed')):
            continue  # A partial/failed harness execution has not established every gate.
        private = directory / name
        expected = json.loads((private / 'expected.private.json').read_text())
        state = json.loads((private / 'ledger.private.json').read_text())
        vault = json.loads((private / 'vault.private.json').read_text())
        case['gates'].update(accounting_checks(name, expected, state, vault))
        case['status'] = 'passed' if all(case['gates'].values()) else 'accounting_or_contract_failed'
        if case.get('job_id') and re.fullmatch(r'job_[a-f0-9]{20}', case['job_id']):
            case['tool_metrics'] = tool_metrics(ROOT / 'jobs' / case['job_id'])
    boundary = report.get('boundaries', {})
    report['status'] = 'passed' if (report['scenarios'] and all(c['status'] == 'passed' for c in report['scenarios'].values())
        and not boundary.get('errors') and boundary.get('all_jobs_observed')) else 'failed'
    report['recheck'] = {'at': now(), 'original_report_sha256': hashlib.sha256(raw).hexdigest(),
        'evaluator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'mode': 'saved evidence only; no RPC, paid job, external mail, or original-evidence rewrite'}
    destination = directory / ('recheck-' + secrets.token_hex(8) + '.json')
    write_json(destination, report)
    print(json.dumps({'recheck': str(destination), 'status': report['status']}), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--execute', action='store_true')
    action.add_argument('--recheck', type=Path)
    parser.add_argument('--scenarios', nargs='+', choices=SCENARIOS, default=SCENARIOS)
    parser.add_argument('--job-budget', type=int, default=3)
    parser.add_argument('--timeout', type=int, default=1200)
    args = parser.parse_args()
    if args.recheck:
        if recheck_completed(args.recheck)['status'] != 'passed': raise SystemExit(1)
        return
    validate_selection(args.scenarios, args.job_budget, args.execute)
    if not 60 <= args.timeout <= 1800: parser.error('Timeout must be 60..1800 seconds')
    if not args.execute:
        print(json.dumps({'scenarios': args.scenarios, 'maximum_paid_jobs': args.job_budget, 'executed': False})); return
    if execute(args.scenarios, args.job_budget, args.timeout)['status'] != 'passed': raise SystemExit(1)


if __name__ == '__main__': main()
