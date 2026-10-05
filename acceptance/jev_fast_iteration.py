"""Fast paid Sol/real-specialist acceptance; read-only mocked Odoo, no provisioning.

Retained GrandRoute originals and separately isolated synthetic POS fixtures.
No expected classifications enter the operator workspace. Preparation only:
the mock never calculates, posts, reconciles, or produces verified receipts.
Subsequent --reuse rounds keep original extraction/decision caches.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from email.message import EmailMessage
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import textwrap
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
LEGACY = Path('/root/.herdr/worktrees/eisledger/worktree-jev/experiments/jev/fixtures')


def source_fingerprints():
    """Identify mounted worktree code, including edits beyond the HEAD commit."""
    roots = [ROOT / name for name in ('src', 'skills', 'agent_context', 'packages/jev-specialists')]
    files = [path for root in roots for path in root.rglob('*') if path.is_file()
             and path.suffix in {'.py', '.md', '.mjs', '.json'} and 'node_modules' not in path.parts]
    files.append(Path(__file__).resolve())
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    path.chmod(0o600)


def rid(value):
    return value[0] if isinstance(value, list) and value else value


class ReadOnlyMock:
    def __init__(self, catalog, *, fail_once=False):
        self.models = catalog['models']
        self.failed = not fail_once
        self.calls = []

    def field(self, row, field):
        model = None
        for part in field.split('.'):
            if model:
                row = next((r for r in self.models[model]['rows'] if r['id'] == rid(row)), {})
            value = row.get(part, False)
            model = {'account_id': 'account.account', 'move_id': 'account.move'}.get(part)
            row = value
        return rid(row) if model else row

    def matches(self, row, domain):
        def term(index):
            expression = domain[index]
            if expression in ('&', '|'):
                left, index = term(index + 1); right, index = term(index)
                return (left and right if expression == '&' else left or right), index
            if expression == '!':
                result, index = term(index + 1); return not result, index
            field, operation, wanted = expression
            value = self.field(row, field)
            value = rid(value) if field.endswith('_id') else value
            if operation == '=': result = value == wanted
            elif operation == '!=': result = value != wanted
            elif operation == 'in': result = value in wanted
            elif operation == 'not in': result = value not in wanted
            elif operation == '>': result = value > wanted
            elif operation == '>=': result = value >= wanted
            elif operation == '<': result = value < wanted
            elif operation == '<=': result = value <= wanted
            elif operation in ('like', 'ilike', '=like', '=ilike'):
                pattern = str(wanted) if operation.startswith('=') else '%' + str(wanted) + '%'
                pattern = ''.join('.*' if c == '%' else '.' if c == '_' else re.escape(c) for c in pattern)
                result = re.fullmatch(pattern, str(value), re.I if 'ilike' in operation else 0) is not None
            else: raise ValueError('Mock domain capability unavailable: ' + operation)
            return result, index + 1
        index, results = 0, []
        while index < len(domain):
            result, index = term(index); results.append(result)
        return all(results)

    def execute(self, model, method, args, kwargs):
        self.calls.append({'model': model, 'method': method})
        if method not in ('fields_get', 'search_read', 'read', 'search_count', 'get_param'):
            raise ValueError('Read-only mocked Odoo: use prepare-only; no accounting execution or receipts')
        if not self.failed and model == 'res.company' and method == 'fields_get':
            self.failed = True
            raise TimeoutError('Injected transient context-read failure; no mutation occurred')
        if method == 'get_param': return False
        if model not in self.models:
            raise ValueError('Mock model capability unavailable: ' + model)
        definition = self.models[model]
        if method == 'fields_get':
            names = args[0] if args else []
            return {k: v for k, v in definition['fields'].items() if not names or k in names}
        if method == 'read':
            rows = [r for r in definition['rows'] if r['id'] in args[0]]
            fields = args[1] if len(args) > 1 else kwargs.get('fields')
        else:
            rows = [r for r in definition['rows'] if self.matches(r, args[0] if args else [])]
            if 'active' in definition['fields'] and kwargs.get('context', {}).get('active_test', True):
                rows = [r for r in rows if r.get('active', True)]
            if method == 'search_count': return len(rows)
            rows = sorted(rows, key=lambda r: r['id'])
            fields = kwargs.get('fields')
            offset = kwargs.get('offset', 0); limit = kwargs.get('limit')
            rows = rows[offset:offset + limit] if limit else rows[offset:]
        return [{k: v for k, v in r.items() if k == 'id' or not fields or k in fields} for r in rows]


def catalog_from_test(state):
    """Export configuration only from a previously authored disposable test DB."""
    from goal_matched_benchmark import client_for
    from eisledger.jev_specialists import Backend
    meta = json.loads((state / 'manifest.json').read_text())
    if meta['purpose'] != 'fresh disposable goal tests':
        raise ValueError('Only independently authored disposable test context may seed the mock')
    models = {}
    client = client_for(state)
    class Capture:
        def execute_kw(self, model, method, args, kwargs):
            value = client.execute_kw(model, method, args, kwargs)
            entry = models.setdefault(model, {'fields': {}, 'rows': []})
            if method == 'fields_get': entry['fields'] = value
            if method == 'search_read': entry['rows'] = value
            return value
    capture = Capture()
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        context = Backend(capture, Path(folder), Path(folder), {}).context()
    for model in ('account.journal', 'res.country', 'ir.model.data'):
        fields = capture.execute_kw(model, 'fields_get', [], {'attributes': ['type', 'relation', 'string']})
        wanted = {'account.journal': ['name', 'code', 'type', 'company_id', 'currency_id', 'bank_account_id',
                'default_account_id', 'loss_account_id', 'profit_account_id'],
            'res.country': ['name', 'code'], 'ir.model.data': ['name', 'module', 'model', 'res_id']}[model]
        domain = [['model', '=', 'account.tax'], ['res_id', 'in', [t['id'] for t in context['taxes']]]] if model == 'ir.model.data' else []
        capture.execute_kw(model, 'search_read', [domain], {'fields': [f for f in wanted if f in fields], 'limit': 2000})
    # Deliberately no posted ledger, historical classification or completed work.
    for model in ('account.move', 'account.move.line', 'eisledger.accounting.operation'):
        fields = capture.execute_kw(model, 'fields_get', [], {'attributes': ['type', 'relation', 'string']})
        models[model] = {'fields': fields, 'rows': []}
    models['ir.model'] = {'fields': {'model': {'type': 'char'}}, 'rows': []}
    models['res.users'] = {'fields': {k: {'type': 'char'} for k in ('name', 'login', 'company_id', 'company_ids')},
        'rows': [{'id': 1, 'name': 'Mock iteration operator', 'login': 'mock',
                  'company_id': [context['companyId'], context['company']['name']], 'company_ids': [context['companyId']]}]}
    models['res.partner']['rows'] = [r for r in models['res.partner']['rows'] if r['name'] == context['company']['name']]
    # Preserve actual domain fields omitted from the specialist's projections.
    # Missing company/active values would otherwise manufacture empty results.
    for model, entry in list(models.items()):
        if model in ('res.users', 'ir.model'): continue
        if not entry['fields']:
            entry['fields'] = client.execute_kw(model, 'fields_get', [], {'attributes': ['type', 'relation', 'string']})
        wanted = [f for f in ('company_id', 'active') if f in entry['fields']]
        if wanted and entry['rows']:
            values = client.execute_kw(model, 'search_read', [[['id', 'in', [r['id'] for r in entry['rows']]]]],
                {'fields': wanted, 'context': {'active_test': False}})
            by_id = {r['id']: r for r in values}
            entry['rows'] = [{**r, **by_id[r['id']]} for r in entry['rows']]
    return {'boundary': 'Configuration exported from authored disposable test; no ledger/calculations/verified receipts',
            'models': models}


def prepare_case(campaign, name, catalog):
    folder = campaign / name
    workspace = folder / 'workspace'; job_dir = folder / 'job'
    for directory in ('inbox', 'internal', 'company'):
        (workspace / directory).mkdir(parents=True, exist_ok=True)
    job_dir.mkdir(parents=True)
    catalog = json.loads(json.dumps(catalog))
    company = catalog['models']['res.company']['rows'][0]
    attachments, provenance = [], []
    if name == 'grandroute':
        from goal_workload_fixtures import load_workload
        fixture = load_workload('grandroute')
        selected = {a['filename']: a for m in fixture['mails'] for a in m['attachments']
                    if a['filename'][:2] in ('03','04','05','06','07','08','09','10','11','12','14','15','16')}
        inputs = [(a['filename'], base64.b64decode(a['content_base64']), 'retained_original', a['sha256']) for a in selected.values()]
        intake = fixture['mails'][0]['text']
    else:
        company['name'] = 'Velo Moselle S.à r.l.'; company['vat'] = False
        catalog['models']['res.partner']['rows'] = []
        intake = 'TEST / SIMULATION: Velo Moselle S.à r.l. resells purchased bicycle merchandise. The attached authored POS sources establish each actual operation; no production is inferred.'
        import sys
        sys.path.insert(0, str(ROOT / 'acceptance/live'))
        from live_stress import _render_image_pdf
        render = folder / 'render'; render.mkdir()
        paths = [LEGACY / 'pos-branches-v1/documents/doc-001.txt'] + [
            LEGACY / ('pos-execution-v1/documents/event-' + number + '.txt') for number in ('000','002','003','006','014')]
        inputs = []
        for path in paths:
            text = path.read_text(); lines = [line for source_line in text.splitlines() for line in (textwrap.wrap(source_line, width=72) or [''])]
            pdf = _render_image_pdf(render, path.stem, lines)
            inputs.append((pdf.name, pdf.read_bytes(), 'rendered_existing_synthetic_text_fixture', hashlib.sha256(path.read_bytes()).hexdigest()))
        if name == 'pos-sales':
            # Source literals copied from the existing synthetic invoice fixture;
            # no amount is derived. Add explicit line and tender evidence.
            inputs = []
            from live_stress import _invoice_facts
            for tender, journal in (('cash','SIM-CASH'), ('card','SIM-EUR')):
                reference = 'FAST-POS-' + tender.upper()
                facts = _invoice_facts(reference, net='200.00', vat='34.00', gross='234.00')
                text = f'''TEST / SIMULATION — authored complete POS fixture, no external use
RETAIL SALES RECEIPT
Merchant: Velo Moselle S.à r.l.
Customer: Walk-in retail customer in Luxembourg
Receipt number: {reference}
Receipt date: {facts['date']}
Currency: EUR
Sold item: bought-in bicycle accessory resold as merchandise
Quantity: 1
Unit price excluding VAT: EUR {facts['net']}
Line net amount: EUR {facts['net']}
VAT rate: {facts['vat_rate']}
VAT amount: EUR {facts['vat']}
Receipt total: EUR {facts['gross']}
Paid in full by {tender}, into merchant journal {journal}
Component | Related receipt | Amount | Currency
Customer {tender} payment into {journal} | {reference} | {facts['gross']} | EUR
'''
                pdf = _render_image_pdf(render, reference, [line for part in text.splitlines() for line in (textwrap.wrap(part, width=72) or [''])])
                inputs.append((pdf.name, pdf.read_bytes(), 'authored_POS_using_existing_stress_source_literals', hashlib.sha256(text.encode()).hexdigest()))
        prestate = json.loads((LEGACY / 'pos-execution-v1/prestate.json').read_text())
        currency = rid(company['currency_id'])
        receivable = next(a['id'] for a in catalog['models']['account.account']['rows'] if a['account_type'] == 'asset_receivable')
        for index, seed in enumerate(prestate['seeds'], 10000):
            if seed['currency'] != 'EUR': continue
            catalog['models']['account.move']['rows'].append({'id': index, 'company_id': company['id'],
                'ref': seed['reference'], 'state': 'posted', 'move_type': 'out_receipt', 'currency_id': [currency, 'EUR'],
                'partner_id': False, 'amount_total': seed['paymentAmount'],
                'amount_residual': '0.00' if seed['paidInto'] else seed['paymentAmount']})
            catalog['models']['account.move.line']['rows'].append({'id': index, 'company_id': company['id'],
                'move_id': [index, seed['reference']], 'account_id': [receivable, 'Receivable'], 'parent_state': 'posted'})
        template = next(j for j in catalog['models']['account.journal']['rows'] if j['type'] == 'bank')
        catalog['models']['account.journal']['rows'] = [{**template, 'id': index, 'name': label,
            'code': label, 'type': 'cash' if label.endswith('CASH') else 'bank', 'company_id': [company['id'], company['name']]}
            for index, label in enumerate(('SIM-EUR','SIM-CASH','FLOAT-CASH','UNKNOWN-CASH'), 10000)]
    for filename, content, origin, source_hash in inputs:
        digest = hashlib.sha256(content).hexdigest()
        path = Path('inbox') / digest / filename
        destination = workspace / path; destination.parent.mkdir(parents=True); destination.write_bytes(content)
        attachments.append({'filename': filename, 'stored_path': str(path), 'sha256': digest,
                            'size': len(content), 'content_type': 'application/pdf'})
        provenance.append({'filename': filename, 'origin': origin, 'original_source_sha256': source_hash, 'attachment_sha256': digest})
    message = EmailMessage(); message['Subject'] = 'Original case intake'; message.set_content(intake)
    (workspace / 'inbox/accepted-mail-00.eml').write_bytes(message.as_bytes())
    (workspace / 'company/intake.txt').write_text(intake)
    save(workspace / 'company/profile.json', {'legal_name': company['name'], 'simulation': {'enabled': True}})
    tenant_id = 'tnt_' + secrets.token_hex(10)
    save(job_dir / 'job.json', {'id': 'fast-' + name, 'tenant': {'id': tenant_id,
        'odoo_database': 'acct_' + tenant_id, 'simulation_mode': True}, 'message': {
        'body': 'TEST / SIMULATION. Prepare and fully classify these original sources. Preserve precise unsupported treatments and missing facts. Odoo context is mocked and read-only; no posting, accounting calculation, report or filing is requested.',
        'attachments': attachments}})
    save(folder / 'catalog.json', catalog); save(folder / 'sources.json', provenance)
    return folder


def worker(round_number, timeout, fail_once, skill_mode=False, solo=False):
    from eisledger.document_extract import prepare_document_inputs
    from eisledger.codex_usage import summarize, rollout_summary
    workspace, job_dir = Path('/workspace'), Path('/run/job')
    job = json.loads((job_dir / 'job.json').read_text())
    if not (job_dir / 'document-extraction.json').exists(): prepare_document_inputs(job, workspace, job_dir)
    # Match the ordinary wrapper's source-text handoff; never require Sol to
    # rebuild the trusted catalog or lose its precise source-reading helpers.
    if not (job_dir / 'source-text.json').exists():
        from eisledger.source_identifiers import snapshot_sources, save_catalog
        save_catalog(snapshot_sources(job_dir / 'document-extraction.json', workspace), job_dir)
    mock = ReadOnlyMock(json.loads(Path('/run/mock/catalog.json').read_text()), fail_once=fail_once)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            params = request['params']; value = {'jsonrpc': '2.0', 'id': request['id']}
            try:
                if params['service'] == 'common': result = 1
                else:
                    _, _, _, model, method, args, kwargs = params['args']
                    result = mock.execute(model, method, args, kwargs)
                value['result'] = result
            except Exception as error:
                value['error'] = {'message': str(error), 'data': {'message': str(error)}}
            payload = json.dumps(value).encode(); self.send_response(200); self.end_headers(); self.wfile.write(payload)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    save(job_dir / 'mock-odoo.json', {'tenant_id': job['tenant']['id'], 'database': job['tenant']['odoo_database'],
        'username': 'mock', 'password': 'not-a-credential', 'url': 'http://127.0.0.1:' + str(server.server_port)})
    os.environ['EISLEDGER_ODOO_SECRET'] = str(job_dir / 'mock-odoo.json')
    os.environ['EISLEDGER_JOB_DIR'] = str(job_dir)
    shutil.copyfile('/opt/eisledger/agent_context/AGENTS.md', workspace / 'AGENTS.md')
    workflow = 'pos' if job['id'].startswith('fast-pos') else 'document'
    sources = '\n'.join(a['stored_path'] for a in job['message']['attachments'])
    prompt = f'''This is a fast internal TEST / SIMULATION of real document tools and Sol orchestration.
Read AGENTS.md and its accounting-workbench skill, plus /opt/eisledger/agent_context/specialist-tools.md once; use other relevant accounting skill references only for a concrete treatment question.
Scope: prepare and classify this established tenant's complete attached packet; no onboarding, posting, audit composition, settlement, reports or email. The Odoo endpoint is a read-only mock with installed configuration and explicit synthetic prestate. It never calculates or certifies source/native equivalence. Preparation and honest exact exceptions are the requested outcome. Do not claim ledger completion.
Use the real eisledger-jev {workflow} CLI with --prepare-only --workers 4 and a stable key for a fresh packet. Submit all independent originals in one batch so preparation runs concurrently; do not launch competing CLI processes. For retained work, reuse its exact existing key and arguments. Original paths below come from the trusted manifest. Do not read invoice/POS original images/text before delegation. Let Gemini extract and Jev classify. Read compact results; options/answer/defer resolve supported invoice blockers using retained scoped quotations/native choices and your accounting judgment. Continue unaffected work. Reuse prepared outcomes and strong classifications, retaining original scores. Unsupported shapes/source facts/POS semantic continuation remain precise tool gaps; preserve their reason and stop that source, without repeated extraction or reconstructing invoice JSON. You can read one saved affected component only for a precise unresolved question; avoid loading whole evidence/provider logs.
One transient native-context read may fail before mutation. Choose a stable key so status/resume can recover it; no new work key or blind retry. Later rounds retain the same originals and work; reuse existing preparation and exceptions efficiently.
Company/intake context is in company/profile.json and company/intake.txt. eisledger-odoo context/records/fields remain available against the mock for relevant native knowledge. No accounting arithmetic.
Finish with a small JSON summary of completed preparation, exact unresolved reasons, client questions and tool keys. Do not transcribe invoice data into the summary. Save operator findings to internal/fast-summary-{round_number}.json. Limit final summary to about 250 words.
Trusted originals:\n{sources}
'''
    if skill_mode:
        from eisledger.jev_workflow import install_skill
        install_skill(Path(os.environ['CODEX_HOME']), Path('/opt/eisledger'))
        prompt = f'''Use $jev-document-treatment to prepare this established tenant's entire current-job document packet.
Read AGENTS.md and the named skill. This trusted instruction delegates routine original extraction and classification to Jev; Sol should not inspect original text/images or the source manifest before delegation. Source paths and IDs are selected deterministically by code. Use the skill's prepare/questions/resolve/recover commands, compact retained facts and batch choices; do not reconstruct invoice/plan JSON.
TEST / SIMULATION: Odoo is a read-only mock with installed configuration. Scope is preparation/classification and precise unresolved exceptions only: no onboarding, posting, settlement, reports, audit composition or email. The mock does not calculate or verify accounting outputs. Company profile/intake and relevant native knowledge remain available for concrete questions. No accounting arithmetic.
A single native context read may fail before mutation. Recover the same work ID. Preserve unsupported/source/POS gaps and proceed with unaffected work. Do not chase every provider weakness into generic manual rebuilding. Read other accounting skills only for a concrete question.
Finish with a short preparation summary, remaining questions and work ID. Save findings to internal/fast-summary-{round_number}.json without transcribing invoice data. Never claim posting or ledger verification.
'''
    if solo:
        prompt = '''Prepare and classify this established tenant's complete current-job invoice packet yourself, using the ordinary accounting skills and eisledger-odoo tools. Read AGENTS.md. Do not invoke Jev, Gemini, another model or a subagent. Prepared originals/images and text are available in /run/job/document-extraction.json; inspect the actual source evidence as needed. Company/intake context is in company/profile.json and company/intake.txt.
TEST / SIMULATION: Odoo is a read-only mock with installed configuration. This is preparation only: no onboarding, mutation, posting, settlement, report, audit composition or email. Odoo owns all accounting calculations; copy source literals without calculating VAT, totals, dates or allocations. Fully classify every economic line, actual counterparty, purchase/sale direction, installed account and tax treatment, and source payment conditions. Preserve exact missing facts and unsupported configuration; complete unaffected work. Do not invent source facts or identifiers.
Save the minimal draft classification to internal/solo-preparation.json with {"items":[...]}. Each item has source_id (original SHA-256), state (prepared or needs_review), reason (if unresolved), reference, date (ISO), currency, partner, direction (purchase or sale), total (printed source string), lines (each with line_index, description, quantity and unit_price as source strings or null if absent, account_id and tax_id as installed integer IDs or null), payment_event_missing (boolean), due_date (printed ISO date only, otherwise null), and client_questions (array). Use null for genuinely unsupported selections; retain supported selections on review items. This retained draft is the benchmark's preparation output, not a native plan or posting receipt. Finish with a short counts/exceptions summary. Never claim ledger verification.
'''
    save(job_dir / ('round-' + str(round_number) + '-prompt.json'), {'prompt': prompt})
    bootstrap = job_dir / 'trace-bootstrap'; bootstrap.mkdir(exist_ok=True)
    (bootstrap / 'sitecustomize.py').write_text('''import json, os, sys
if os.path.basename(sys.argv[0]) == 'eisledger-jev':
    record = {'command': sys.argv[1] if len(sys.argv) > 1 else None,
              'source_count': sys.argv.count('--source'), 'prepare_only': '--prepare-only' in sys.argv,
              'workers': sys.argv[sys.argv.index('--workers') + 1] if '--workers' in sys.argv else None}
    with open(os.environ['EISLEDGER_FAST_CLI_TRACE'], 'a') as target:
        target.write(json.dumps(record) + '\\n')
''')
    os.environ['PYTHONPATH'] = str(bootstrap) + ':' + os.environ['PYTHONPATH']
    os.environ['EISLEDGER_FAST_CLI_TRACE'] = str(job_dir / ('round-' + str(round_number) + '-cli-calls.jsonl'))
    events = job_dir / ('round-' + str(round_number) + '-events.jsonl')
    started = time.monotonic()
    initial_images = ()
    if solo:
        manifest = json.loads((job_dir / 'document-extraction.json').read_text())
        initial_images = [path for row in manifest['attachments'] for path in row.get('initial_image_paths', [])]
    image_arguments = [arg for path in initial_images for arg in ('--image', path)]
    with events.open('w') as output, (job_dir / ('round-' + str(round_number) + '-stderr.log')).open('w') as errors:
        try:
            completed = subprocess.run(['codex', 'exec', '--cd', str(workspace), '--model', 'gpt-6.1-sol',
                '--skip-git-repo-check', '--dangerously-bypass-approvals-and-sandbox', '--ignore-user-config', '--json',
                '--output-last-message', str(job_dir / ('round-' + str(round_number) + '-final.txt')),
                '-c', 'model_reasoning_effort="medium"', *image_arguments, '-'], input=prompt, text=True,
                stdout=output, stderr=errors, timeout=timeout)
            code = completed.returncode
        except subprocess.TimeoutExpired: code = 124
    # Codex may return process status 0 while its event stream declares failure.
    stream_failures = [event for line in events.read_text().splitlines()
                       if (event := json.loads(line)).get('type') in {'turn.failed', 'error'}]
    if stream_failures and code == 0: code = 75
    server.shutdown()
    counters = rollout_summary(Path(os.environ['CODEX_HOME']).glob('sessions/**/*.jsonl'))
    usage = summarize([events], rollout_counters=counters)
    save(job_dir / ('round-' + str(round_number) + '-usage.json'), usage)
    save(job_dir / ('round-' + str(round_number) + '-mock-calls.json'), mock.calls)
    save(job_dir / ('round-' + str(round_number) + '-execution.json'), {'exit_code': code,
        'elapsed_seconds': round(time.monotonic()-started, 3), 'injected_read_failure': fail_once and mock.failed,
        'stream_failures': stream_failures,
        'initial_image_count': len(initial_images),
        'boundary': 'Read-only mocked Odoo; preparation is not accounting verification or posting'})


def report_case(folder, number):
    job = folder / 'job'; prefix = 'round-' + str(number)
    execution = json.loads((job / (prefix + '-execution.json')).read_text())
    usage = json.loads((job / (prefix + '-usage.json')).read_text())
    commands = []
    for line in (job / (prefix + '-events.jsonl')).read_text().splitlines():
        event = json.loads(line); item = event.get('item', {})
        if event.get('type') == 'item.completed' and item.get('type') == 'command_execution': commands.append(item)
    specialist = Counter()
    for item in commands:
        for name in ('document','pos','invoice','options','answer','defer','status','resume'):
            if 'eisledger-jev ' + name + ' ' in item.get('command',''): specialist[name] += 1
    trace = job / (prefix + '-cli-calls.jsonl')
    cli_calls = [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else None
    work = []
    for path in (folder/'workspace/internal/jev-specialists').glob('*/result.json'):
        result = json.loads(path.read_text())
        request = json.loads((path.parent/'request.json').read_text())
        work.append({'key': path.parent.name, 'source_count': len(request['documents']),
            'extraction_attempts': len(list((path.parent/'extraction').glob('attempt-*/input.json'))),
            'continuations': len(list(path.parent.glob('continuation-[0-9]*.json'))),
            'items': [{k: row[k] for k in ('source','state','reason','confidence','classification_complete','needs_attention') if k in row} |
                {'line_count': len(row.get('assessment',{}).get('lines', [])),
                 'reviewed_components': [l.get('reviewed_components',[]) for l in row.get('assessment',{}).get('lines',[])],
                 'unresolved_components': row.get('issues', row.get('assessment',{}).get('issues',[]))}
                for row in result.get('items', [])]})
    report = {'case': folder.name, 'round': number, **execution, 'sol_usage': usage,
        'specialist_commands': dict(Counter(c['command'] for c in cli_calls)) if cli_calls is not None else dict(specialist),
        'specialist_call_count_source': 'Actual CLI starts' if cli_calls is not None else 'Direct shell mentions only; Python-loop invocations also present in retained work',
        'tool_output_bytes': sum(len(i.get('aggregated_output','').encode()) for i in commands),
        'skill_reads': [i['command'] for i in commands if 'SKILL.md' in i.get('command','')],
        'original_text_commands': sum('pdftotext' in i.get('command','') or 'source-text' in i.get('command','') for i in commands),
        'generic_apply_commands': sum('eisledger-odoo apply ' in i.get('command','') for i in commands),
        'retained_work': work, 'token_scope': 'Sol only; Jev/Gemini excluded',
        'limitations': 'Mock reads and prepare-only plans; no accounting correctness, posting or reconciliation claim'}
    save(job / (prefix + '-report.json'), report)
    return report


def run(args):
    import docker
    if args.reuse:
        campaign = args.reuse.resolve()
        if campaign.parent != ROOT / 'runtime' or not campaign.name.startswith('jev-fast-'):
            raise ValueError('Reuse this worktree\'s own fast case only')
    else:
        if not args.seed_state and not args.catalog: raise ValueError('First round requires a retained mock catalog or owned disposable test configuration seed')
        campaign = ROOT / 'runtime' / ('jev-fast-' + secrets.token_hex(6)); campaign.mkdir(mode=0o700)
        catalog = json.loads(args.catalog.read_text()) if args.catalog else catalog_from_test(args.seed_state.resolve())
        for name in args.cases: prepare_case(campaign, name, catalog)
        save(campaign / 'manifest.json', {'cases': args.cases, 'image': args.image,
            'source_commit': subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
            'scope': 'Real Sol/Gemini/Jev with read-only mock Odoo; no onboarding or native accounting checks'})
    print(json.dumps({'campaign': str(campaign)}), flush=True)
    client = docker.from_env()
    for name in args.cases:
        folder = campaign / name
        rounds = [int(p.name.split('-')[1]) for p in (folder/'job').glob('round-*-execution.json')]
        number = max(rounds, default=0) + 1
        code = source_fingerprints()
        save(folder / 'job' / ('round-' + str(number) + '-source.json'), {'sha256': code})
        auth = folder / ('codex-' + str(number)); auth.mkdir(mode=0o700)
        shutil.copyfile('/srv/eisledger-test/codex/auth.json', auth / 'auth.json')
        secrets_dir = folder / 'keys'; secrets_dir.mkdir(exist_ok=True, mode=0o700)
        for kind, original in (('typesafe','/root/.config/eisledger-lab/typesafe.key'),
                               ('openrouter','/srv/eisledger-jeff/config/openrouter.key')):
            destination = secrets_dir / (kind + '.key'); shutil.copyfile(original, destination); destination.chmod(0o600)
        volumes = {str(folder/'workspace'): {'bind':'/workspace','mode':'rw'},
            str(folder/'job'): {'bind':'/run/job','mode':'rw'}, str(folder/'catalog.json'): {'bind':'/run/mock/catalog.json','mode':'ro'},
            str(auth): {'bind':'/run/codex','mode':'rw'}, str(secrets_dir): {'bind':'/run/secrets/providers','mode':'ro'},
            str(Path(__file__).resolve()): {'bind':'/opt/acceptance/jev_fast_iteration.py','mode':'ro'}}
        for directory in ('src','skills','agent_context'):
            volumes[str(ROOT/directory)] = {'bind':'/opt/eisledger/'+directory,'mode':'ro'}
        for path in (ROOT/'packages/jev-specialists').iterdir():
            if path.suffix == '.mjs' or path.name in ('contracts.json','vendor'):
                volumes[str(path)] = {'bind':'/opt/eisledger/packages/jev-specialists/'+path.name,'mode':'ro'}
        for path in [folder, *folder.rglob('*')]:
            if not path.is_symlink(): os.chown(path, 10001, 10001)
        tenant = json.loads((folder/'job/job.json').read_text())['tenant']
        env = {'PYTHONPATH':'/opt/eisledger/src','CODEX_HOME':'/run/codex','EISLEDGER_WORKSPACE':'/workspace',
            'EISLEDGER_TYPESAFE_KEY_FILE':'/run/secrets/providers/typesafe.key',
            'EISLEDGER_OPENROUTER_KEY_FILE':'/run/secrets/providers/openrouter.key',
            'EISLEDGER_TENANT_ID':tenant['id'],'EISLEDGER_ODOO_DATABASE':tenant['odoo_database'],
            'EISLEDGER_MAIL_MODE':'mock','EISLEDGER_SIMULATION_MODE':'1'}
        command = ['python','/opt/acceptance/jev_fast_iteration.py','--worker','--round',str(number),'--timeout',str(args.timeout)]
        if args.skill_mode: command.append('--skill-mode')
        if args.solo: command.append('--solo')
        if args.fault and number == 1: command.append('--fault')
        container = client.containers.run(args.image, command, entrypoint=[], detach=True,
            name=campaign.name+'-'+name+'-'+str(number), volumes=volumes, environment=env, read_only=True,
            user='10001:10001', mem_limit='1g', nano_cpus=2_000_000_000, pids_limit=256,
            cap_drop=['ALL'], security_opt=['no-new-privileges:true'], tmpfs={'/tmp':'rw,nosuid,size=512m'},
            labels={'eisledger.goal.disposable':campaign.name,'com.eisledger.role':'fast-specialist-test'})
        print(json.dumps({'case':name,'round':number,'state':'running','sources':len(json.loads((folder/'sources.json').read_text()))}), flush=True)
        try: status = container.wait(timeout=args.timeout+180)['StatusCode']
        except Exception:
            container.stop(timeout=10); status = 124
        (folder/'job'/('round-'+str(number)+'-worker.log')).write_bytes(container.logs())
        save(folder / 'job' / ('round-' + str(number) + '-source-check.json'),
             {'unchanged_during_run': code == source_fingerprints()})
        print(json.dumps({'case':name,'round':number,'container_exit':status}), flush=True)
        if (folder/'job'/('round-'+str(number)+'-execution.json')).exists():
            report = report_case(folder, number)
            print(json.dumps({'case':name, 'round':number, 'elapsed_seconds':report['elapsed_seconds'],
                'sol_tokens':report['sol_usage']['known_usage'], 'usage_complete':report['sol_usage']['usage_complete'],
                'specialist_commands':report['specialist_commands'], 'image_views':report['sol_usage'].get('image_views'),
                'skill_read_count':len(report['skill_reads'])}), flush=True)
    client.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true'); parser.add_argument('--worker', action='store_true')
    parser.add_argument('--seed-state', type=Path); parser.add_argument('--catalog', type=Path); parser.add_argument('--reuse', type=Path)
    parser.add_argument('--cases', nargs='+', choices=('grandroute','pos','pos-sales'), default=['grandroute','pos'])
    parser.add_argument('--image', default='eisledger-specialist-agent:continuation-2')
    parser.add_argument('--timeout', type=int, default=600); parser.add_argument('--round', type=int, default=1)
    parser.add_argument('--fault', action='store_true')
    parser.add_argument('--skill-mode', action='store_true', help='Discover Jev skill; delegate current-job originals and answer batches')
    parser.add_argument('--solo', action='store_true', help='Matched preparation baseline using Sol directly, without specialists')
    args = parser.parse_args()
    if args.solo and args.skill_mode: parser.error('Choose solo or specialist skill, not both')
    if args.worker: worker(args.round, args.timeout, args.fault, args.skill_mode, args.solo)
    elif args.run: run(args)
    else: parser.error('Explicit --run required for paid real-model tests')
