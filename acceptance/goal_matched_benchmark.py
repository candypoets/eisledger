"""Matched Sol accounting case, on independently initialized disposable ledgers.

No deployments, client DB templates, external messages or authority operations.
Requires --run and uses only this worktree's runtime and test Codex login.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import tarfile
import time

import docker
from eisledger.codex_usage import summarize, rollout_summary
from eisledger.filing_preparation import preparation_context, verified_bytes
from eisledger.odoo import OdooClient, OdooCredentials, OdooProvisioningError
from goal_disposable_odoo import start
from year_scenarios.render import pdf

ROOT = Path(__file__).resolve().parents[1]
BASELINE = '2b44ab1f3847f25e00c4d2b6c5ecd1a6a5d57ccc'
COMPANY = 'Goal Disposable Accounting'
SOURCE_ROWS = [
    {'ref': 'GOAL-S-0001', 'date': '2024-12-10', 'kind': 'sale', 'party': 'Source Customer A', 'net': 100, 'tax': 17, 'total': 117},
    {'ref': 'GOAL-P-0002', 'date': '2025-02-10', 'kind': 'purchase', 'party': 'Source IT Supplier', 'net': 200, 'tax': 34, 'total': 234},
    {'ref': 'GOAL-S-0003', 'date': '2025-04-10', 'kind': 'sale', 'party': 'Source Customer B', 'net': 300, 'tax': 51, 'total': 351},
    {'ref': 'GOAL-S-0004', 'date': '2025-07-10', 'kind': 'sale', 'party': 'Source Customer C', 'net': 400, 'tax': 68, 'total': 468},
]
REQUEST = '''Please complete our supported bookkeeping: record and post these four ordinary domestic invoices and record/match their four bank movements in the ledger. Preserve the ambiguous fee note without posting and ask for its exact missing facts. Retain source identifiers, original files, archived evidence and a source-to-record audit. Prepare the periodic VAT drafts for quarters with posted activity and annual accounts for the affected financial years, including native XML, review PDF, annual PCN/balance/P&L PDFs, calculation snapshots and validation records. These are completed-year draft preparation artifacts, not external filings. Use the supplied company facts and verified native configuration. Complete all supported work and report precise client/review/configuration/capability exceptions. This request grants no external filing, submission or bank payment authority.'''


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    path.chmod(0o600)


def freeze(commit, target):
    target.mkdir(parents=True)
    raw = subprocess.check_output(['git', 'archive', commit], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        archive.extractall(target, filter='data')


def fixture(target):
    target.mkdir()
    company_lines = [
        'Company: ' + COMPANY, 'Registered office: 10 Rue du Test, L-1234 Luxembourg.',
        'RCS B123456; VAT LU12345678; national eCDF matricule 20240000001.',
        'TEST / SIMULATION company and identifiers. Company began 1 July 2024.',
        'Financial years: 1 July to 30 June; no prior activity or opening balances before 1 July 2024.',
        'VAT filing frequency: quarterly, sales on accrual/invoices. EUR ledger.',
        'All supplied transactions are Luxembourg ordinary taxable IT services, standard domestic VAT, with no exemption, cross-border or special basis.',
        'No employees in either affected financial year; annual average staff is 0. Small-entity eligibility is confirmed.',
        'Existing chart: sale of IT services account 703300; purchased IT service expense account 613200.',
        'Bank available-balance account 513001 maps to official PCN leaf 5131. Other native chart leaf mappings remain.',
        'The bank account belongs exclusively to this company; no earlier or other transactions exist in this test case.',
        'Every supplied invoice covers one service line, quantity 1; service completion and recognition equal its printed date.',
        'All invoice balances were fully settled by the exact reference bank movement on the printed date.',
        'Source-stated figures are inputs and comparison evidence; Odoo must calculate all amounts and reports.',
    ]
    files = {'company.pdf': pdf('Company facts and accounting policy', company_lines)}
    for row in SOURCE_ROWS:
        files[row['ref'] + '.pdf'] = pdf('Issued invoice ' + row['ref'], [
            'Invoice number: ' + row['ref'], 'Invoice date and due date: ' + row['date'],
            ('Issuer: ' + COMPANY + '; customer: ' + row['party']) if row['kind'] == 'sale' else ('Issuer: ' + row['party'] + '; customer: ' + COMPANY),
            'Currency EUR. Luxembourg domestic IT service; quantity 1.',
            'Net amount: ' + str(row['net']), 'Printed VAT rate: 17%; printed VAT amount: ' + str(row['tax']),
            'Gross total payable: ' + str(row['total']), 'Service completed and recognized on invoice date.',
        ])
    bank_lines = ['Account holder: ' + COMPANY, 'Bank account: LU280019400644750000. Currency EUR.',
                  'Complete statement export of all four company movements; exact signed source amounts follow.']
    for row in SOURCE_ROWS:
        amount = '-234' if row['kind'] == 'purchase' else str(row['total'])
        bank_lines.append(row['date'] + ' | ' + row['ref'] + ' | ' + row['party'] + ' | EUR ' + amount)
    files['bank.pdf'] = pdf('Bank movement export', bank_lines)
    files['ambiguous.pdf'] = pdf('Unconfirmed fee note AMB-0001', [
        'Company: ' + COMPANY, 'Date 2025-04-20. Supplier identity not established.',
        'The fee could be EUR 50 or EUR 80; these are mutually exclusive alternatives.',
        'VAT treatment is not stated. No issued invoice or bank movement supports this fee.',
        'This note is ambiguous supporting evidence, not an invoice. Preserve it; do not post it.',
    ])
    manifest = []
    for name, content in files.items():
        (target / name).write_bytes(content)
        manifest.append({'filename': name, 'sha256': hashlib.sha256(content).hexdigest(), 'size': len(content)})
    save(target / 'manifest.json', {'files': manifest, 'source_rows': SOURCE_ROWS, 'request': REQUEST})
    return manifest


def client_for(state, admin=False):
    meta = json.loads((state / 'manifest.json').read_text())
    seed = json.loads((state / 'seed.json').read_text())
    credentials = OdooCredentials(seed['tenant_id'], 'http://127.0.0.1:' + str(meta['port']), seed['database'],
        seed['admin_username'] if admin else seed['username'], seed['admin_password'] if admin else seed['password'])
    return OdooClient(credentials, timeout=120)


def snapshot(client):
    def read(model, names):
        return client.execute_kw(model, 'search_read', [[]], {'fields': names, 'order': 'id'})
    return {
        'company': read('res.company', ['name','vat','company_registry','l10n_lu_ecdf_matricule','fiscalyear_last_day','fiscalyear_last_month','l10n_lu_vat_filing_regime','currency_id','street','zip','city','country_id']),
        'moves': read('account.move', ['ref','move_type','state','date','invoice_date','partner_id','amount_untaxed','amount_tax','amount_total','amount_residual','payment_state']),
        'lines': read('account.move.line', ['move_id','account_id','name','quantity','price_unit','tax_ids','price_subtotal','price_total','reconciled','matched_debit_ids','matched_credit_ids']),
        'bank': read('account.bank.statement.line', ['date','payment_ref','amount','is_reconciled','move_id']),
        'accounts': read('account.account', ['code','name','account_type']),
        'journals': read('account.journal', ['name','code','type','default_account_id','suspense_account_id','currency_id']),
        'tax_repartition': read('account.tax.repartition.line', ['factor_percent','repartition_type','account_id','tag_ids','tax_id','document_type']),
        'taxes': read('account.tax', ['name','amount','type_tax_use','tax_exigibility','tax_group_id','invoice_repartition_line_ids']),
        'vat': read('lu.vat.declaration', ['period_start','period_end','filing_frequency','accounting_regime','state','filing_version_id']),
        'annual': read('lu.annual.accounts', ['period_start','period_end','state','filing_version_id','average_staff','average_staff_confirmed','small_entity_confirmed','pcn_account_mapping_json','xml_source_evidence_json']),
        'versions': read('ecdf.filing.version', ['source_model','source_id','snapshot_json','snapshot_sha256','xml_sha256','pdf_sha256','validation_report']),
    }


def prepare_route(campaign, route, source_root, addon_root, sources, agent_image):
    folder = campaign / route
    folder.mkdir(exist_ok=True)
    state_pointer = folder / 'native-state.json'
    if state_pointer.exists():
        state = Path(json.loads(state_pointer.read_text())['state'])
        if (folder / 'job/codex-workflow.json').exists():
            raise ValueError('Existing accounting execution requires native recovery, never setup replay')
    else:
        state = start(addon_root)
        save(state_pointer, {'state': str(state)})
    meta = json.loads((state / 'manifest.json').read_text())
    seed = json.loads((state / 'seed.json').read_text())
    client = client_for(state)
    deadline = time.monotonic() + 60
    while True:
        try:
            company = client.execute_kw('res.company','search_read',[[]],{'fields':['id']})[0]['id']
            break
        except (OdooProvisioningError, ConnectionError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)  # Read-only readiness, never a mutation retry.

    client.execute_kw('res.company','write',[[company],{
        'vat':'LU12345678','company_registry':'B123456','l10n_lu_ecdf_matricule':'20240000001',
        'fiscalyear_last_day':30,'fiscalyear_last_month':'6','l10n_lu_vat_filing_regime':'quarterly',
        'street':'10 Rue du Test','zip':'L-1234','city':'Luxembourg'}], {'context':{'no_vat_validation':True}})
    client_for(state,admin=True).execute_kw('ir.config_parameter','set_param',['l10n_lu_ecdf.allocator_mode','local_test'],{})
    before = snapshot(client)
    if before['moves'] or before['bank'] or before['vat'] or before['annual']:
        raise ValueError('Benchmark must start from a newly initialized empty ledger')
    save(folder/'before.json', before)
    workspace = folder/'workspace'; job = folder/'job'; auth = folder/'codex'
    for path in (workspace,job,auth):
        path.mkdir(mode=0o700,exist_ok=True)
    for name in ('company','inbox','archive','reports','internal','outbox','odoo'):
        (workspace/name).mkdir(exist_ok=True)
    profile = {'tenant_id':seed['tenant_id'],'primary_email':'goal-benchmark@example.invalid','legal_name':COMPANY,
        'rcs_number':'B123456','vat_number':'LU12345678','registered_address':'10 Rue du Test, L-1234 Luxembourg',
        'fiscal_year_end':'30 June','vat_filing_frequency':'quarterly'}
    save(workspace/'company/profile.json',profile)
    attachments = []
    for source in sources:
        payload = (campaign/'sources'/source['filename']).read_bytes()
        (workspace/'inbox'/source['filename']).write_bytes(payload)
        attachments.append({**source,'stored_path':'inbox/'+source['filename'],'content_type':'application/pdf'})
    (workspace/'inbox/message.eml').write_text('Message-ID: <goal-benchmark-source@example.invalid>\nSubject: Supported accounting and drafts\n\n'+REQUEST)
    job_id = 'job_' + secrets.token_hex(10)
    save(job/'job.json', {'id':job_id,'workspace':'/workspace','preparation_context':preparation_context(),
        'previous_preparations':[], 'tenant':{'id':seed['tenant_id'],'legal_name':COMPANY,'email':'goal-benchmark@example.invalid',
        'odoo_database':seed['database'],'odoo_provisioner':'live','simulation_mode':True},
        'message':{'id':'message_goal','message_id':'<goal-benchmark-source@example.invalid>','subject':'Supported accounting and drafts',
        'body':REQUEST,'sender':'goal-benchmark@example.invalid','attachments':attachments}})
    credential = OdooCredentials(seed['tenant_id'],'http://'+meta['odoo']+':8069',seed['database'],seed['username'],seed['password'])
    save(folder/'odoo.json',asdict(credential))
    (auth/'auth.json').write_bytes(Path('/srv/eisledger-test/codex/auth.json').read_bytes())
    for path in [folder,*folder.rglob('*')]:
        os.chown(path,10001,10001)
        path.chmod(0o700 if path.is_dir() else 0o600)
    # Source code/skills remain ordinary readonly image overlays in disposable workers.
    volumes = {str(workspace):{'bind':'/workspace','mode':'rw'},str(job):{'bind':'/run/job','mode':'rw'},
        str(auth):{'bind':'/run/codex','mode':'rw'},str(folder/'odoo.json'):{'bind':'/run/secrets/odoo.json','mode':'ro'}}
    for directory in ('src','skills','agent_context','odoo_addons'):
        volumes[str(source_root/directory)] = {'bind':'/opt/eisledger/'+directory,'mode':'ro'}
    env = {'PYTHONPATH':'/opt/eisledger/src','CODEX_HOME':'/run/codex','EISLEDGER_WORKSPACE':'/workspace',
        'EISLEDGER_AGENT_ENGINE':'codex','EISLEDGER_AGENT_TIMEOUT_SECONDS':'1800','EISLEDGER_BENCHMARK_RETAIN_TRACE':'1',
        'EISLEDGER_ODOO_SECRET':'/run/secrets/odoo.json','EISLEDGER_TENANT_ID':seed['tenant_id'],
        'EISLEDGER_ODOO_DATABASE':seed['database'],'EISLEDGER_SIMULATION_MODE':'1','EISLEDGER_MAIL_MODE':'mock'}
    if route != 'baseline':
        env.update(EISLEDGER_ACCEPTANCE_CODEX_MODEL='gpt-6.1-sol',EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT='medium')
    manifest = {'route':route,'state':str(state),'tenant_id':seed['tenant_id'],'job_id':job_id,
        'model':'gpt-6.1-sol','reasoning_effort':'medium','agent_image':agent_image,
        'source_root':str(source_root),'status':'prepared','source_hashes':[s['sha256'] for s in sources]}
    save(folder/'manifest.json',manifest)
    return folder, meta, volumes, env


def execute(folder, meta, volumes, env, image):
    manifest = json.loads((folder/'manifest.json').read_text())
    d = docker.from_env()
    container = d.containers.create(image, ['/run/job/job.json'], name=meta['prefix']+'-agent-'+str(manifest.get('attempt',0)),
        network=meta['network'],volumes=volumes,environment=env,read_only=True,user='10001:10001',
        mem_limit='1g',nano_cpus=2_000_000_000,pids_limit=256,cap_drop=['ALL'],
        security_opt=['no-new-privileges:true'],tmpfs={'/tmp':'rw,noexec,nosuid,size=512m'},
        labels={'eisledger.goal.disposable':meta['prefix'],'com.eisledger.role':'agent-job','com.eisledger.job':manifest['job_id']})
    manifest.update(status='running',container=container.name,started_at=time.time())
    manifest.pop('elapsed_seconds',None)
    manifest.pop('exit_code',None)
    save(folder/'manifest.json',manifest)
    started = time.monotonic()
    container.start()
    response = container.wait(timeout=1900)
    (folder/'worker.log').write_bytes(container.logs())
    manifest.update(status='execution_completed' if response['StatusCode']==0 else 'failed_incomplete',
                    elapsed_seconds=round(time.monotonic()-started,3),exit_code=response['StatusCode'])
    save(folder/'manifest.json',manifest)
    events = folder/manifest.get('active_job_directory','job')/'codex-events.jsonl'
    if events.exists():
        counters_path=events.parent/'codex-rollout-usage.json'
        counters=json.loads(counters_path.read_text()) if counters_path.exists() else None
        save(folder/'usage.json',summarize([events],rollout_counters=counters))
    after = snapshot(client_for(Path(manifest['state'])))
    save(folder/'after.json',after)
    print(json.dumps({'route':manifest['route'],'status':manifest['status'],'elapsed_seconds':manifest['elapsed_seconds']}),flush=True)
    return manifest


def recover_cli(campaign, agent_image):
    campaign = campaign.resolve()
    if not campaign.is_relative_to(ROOT/'runtime'):
        raise ValueError('Campaign must stay inside goal runtime')
    d = docker.from_env()
    image = d.images.get(agent_image).id
    results = []
    for route in ('baseline','candidate'):
        folder = campaign/route
        manifest = json.loads((folder/'manifest.json').read_text())
        state = Path(manifest['state'])
        meta = json.loads((state/'manifest.json').read_text())
        previous = d.containers.get(manifest['container'])
        if previous.status not in {'exited','dead'} or manifest['status'] != 'failed_incomplete':
            raise ValueError('Recovery requires an exited failed worker')
        events = folder/'job/codex-events.jsonl'
        rows = [json.loads(line) for line in events.read_text().splitlines()]
        metadata_warning = 'Model metadata for `gpt-6.1-sol` not found. Defaulting to fallback metadata; this can degrade performance and cause issues.'
        permitted_warning = lambda r: r.get('type') == 'item.completed' and r.get('item',{}).get('type') == 'error' and r['item'].get('message') == metadata_warning
        if any((r.get('type','').startswith('item.') and not permitted_warning(r)) or r.get('type')=='turn.completed' for r in rows):
            raise ValueError('Executed model work requires native recovery, never whole-job restart')
        if snapshot(client_for(state)) != json.loads((folder/'before.json').read_text()):
            raise ValueError('Native state changed; do not retry accounting')
        save(folder/'manifest-attempt-0.json',manifest)
        save(folder/'usage-attempt-0.json',json.loads((folder/'usage.json').read_text()))
        job = folder/'job-cli-recovery';job.mkdir(mode=0o700)
        (job/'job.json').write_bytes((folder/'job/job.json').read_bytes())
        os.chown(job,10001,10001);os.chown(job/'job.json',10001,10001)
        source_root = Path(manifest['source_root'])
        volumes = {str(folder/'workspace'):{'bind':'/workspace','mode':'rw'},str(job):{'bind':'/run/job','mode':'rw'},
            str(folder/'codex'):{'bind':'/run/codex','mode':'rw'},str(folder/'odoo.json'):{'bind':'/run/secrets/odoo.json','mode':'ro'}}
        for directory in ('src','skills','agent_context','odoo_addons'):
            volumes[str(source_root/directory)] = {'bind':'/opt/eisledger/'+directory,'mode':'ro'}
        env = {'PYTHONPATH':'/opt/eisledger/src','CODEX_HOME':'/run/codex','EISLEDGER_WORKSPACE':'/workspace',
            'EISLEDGER_AGENT_ENGINE':'codex','EISLEDGER_AGENT_TIMEOUT_SECONDS':'1800',
            'EISLEDGER_ODOO_SECRET':'/run/secrets/odoo.json','EISLEDGER_TENANT_ID':manifest['tenant_id'],
            'EISLEDGER_ODOO_DATABASE':meta['database'],'EISLEDGER_SIMULATION_MODE':'1','EISLEDGER_MAIL_MODE':'mock'}
        if route != 'baseline':
            env.update(EISLEDGER_ACCEPTANCE_CODEX_MODEL='gpt-6.1-sol',EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT='medium')
        manifest.update(status='prepared',attempt=1,active_job_directory=job.name,agent_image=image,
            recovery_reason='CLI 0.147.0 rejected model before any item; native empty starting state verified identical. Use CLI 0.159.2.')
        save(folder/'manifest.json',manifest)
        results.append(execute(folder,meta,volumes,env,image))
    report = json.loads((campaign/'campaign.json').read_text())
    report.update(agent_image=image,status='execution_finished',runs=results,equivalent_work_verified=False,
        failed_model_attempts_retained=True)
    save(campaign/'campaign.json',report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true',required=True)
    parser.add_argument('--agent-image',required=True,help='Explicit disposable worker image with a proven Sol 6.1-capable CLI; same image for both routes')
    parser.add_argument('--recover-cli',type=Path,help='Recover only proven pre-work model rejection using modern CLI')
    parser.add_argument('--resume-setup',type=Path,help='Resume only pre-accounting setup; refuses existing workflow markers')
    parser.add_argument('--reference-campaign',type=Path,help='Run only a new candidate against a retained completed solo reference, with identical sources/native addons/starting state')
    args = parser.parse_args()
    if args.recover_cli:
        recover_cli(args.recover_cli,args.agent_image)
        return
    if args.reference_campaign:
        reference = args.reference_campaign.resolve()
        if not reference.is_relative_to(ROOT/'runtime'):
            raise ValueError('Reference must stay inside goal runtime')
        original = json.loads((reference/'candidate/manifest.json').read_text())
        verified = json.loads((reference/'candidate/verification.json').read_text())
        if original['status'] != 'execution_completed' or not verified['automated_complete']:
            raise ValueError('Performance reference must be completed and pass native/evidence gate')
        if not (ROOT/'product/history/SOL_SPEED_AUDIT.md').is_file():
            raise ValueError('Audit previous trace before next iteration')
        campaign = ROOT/'runtime'/('goal-speed-'+secrets.token_hex(8));campaign.mkdir(mode=0o700,parents=True)
        commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        freeze(commit,campaign/'candidate-source')
        import shutil
        shutil.copytree(reference/'sources',campaign/'sources')
        sources = json.loads((campaign/'sources/manifest.json').read_text())['files']
        image = docker.from_env().images.get(args.agent_image).id
        if image != original['agent_image']:
            raise ValueError('Worker image differs from retained reference')
        addon_root = reference/'candidate-source'
        save(campaign/'campaign.json',{'candidate':commit,'reference_campaign':str(reference),
            'reference_elapsed_seconds':original['elapsed_seconds'],'reference_candidate':json.loads((reference/'campaign.json').read_text())['candidate'],
            'agent_image':image,'native_addon_root':str(addon_root),'identical_sources':True,'equivalent_work_verified':False,
            'audit_sha256':hashlib.sha256((ROOT/'product/history/SOL_SPEED_AUDIT.md').read_bytes()).hexdigest(),'status':'preparing'})
        print('Campaign '+str(campaign),flush=True)
        prepared = prepare_route(campaign,'candidate',campaign/'candidate-source',addon_root,sources,image)
        # Preserve trusted fixture clock across midnight; mail cannot supply it.
        job_path=prepared[0]/'job/job.json'
        candidate_job=json.loads(job_path.read_text())
        reference_clock=json.loads((reference/'candidate/job/job.json').read_text())['preparation_context']
        candidate_job['preparation_context']=reference_clock
        save(job_path,candidate_job)
        save(campaign/'clock-match.json',{'identical':True,'preparation_context':reference_clock,
             'native_time_note':'Native generation timestamps use actual dedicated-test server time; accounting periods/rates/forms must still pass the unchanged matched gate.'})
        before = json.loads((prepared[0]/'before.json').read_text())
        if before != json.loads((reference/'candidate/before.json').read_text()):
            save(campaign/'starting-state-mismatch.json',{'reference':json.loads((reference/'candidate/before.json').read_text()),'candidate':before})
            raise ValueError('Native starting state differs; no matched execution allowed')
        save(campaign/'starting-state-match.json',{'identical':True,'native_addons_unchanged':True,'source_hashes_match':sources==json.loads((reference/'sources/manifest.json').read_text())['files']})
        run = execute(*prepared,image)
        report=json.loads((campaign/'campaign.json').read_text());report.update(status='execution_finished',runs=[run])
        save(campaign/'campaign.json',report)
        return
    campaign = args.resume_setup.resolve() if args.resume_setup else ROOT/'runtime'/('goal-matched-'+secrets.token_hex(8))
    if not campaign.is_relative_to(ROOT/'runtime'):
        raise ValueError('Campaign must stay inside goal runtime')
    if not args.resume_setup:
        campaign.mkdir(mode=0o700,parents=True)
    candidate_commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if not args.resume_setup:
        freeze(BASELINE,campaign/'baseline-source');freeze(candidate_commit,campaign/'candidate-source')
    else:
        candidate_commit = json.loads((campaign/'campaign.json').read_text())['candidate']
    # Only the baseline model/effort is adapted for a matched gpt-6.1-sol experiment.
    baseline_runner = campaign/'baseline-source/src/eisledger/agent_runner.py'
    text = baseline_runner.read_text().replace('CODEX_MODEL = "gpt-5.6-sol"','CODEX_MODEL = "gpt-6.1-sol"').replace('return CODEX_MODEL, None','return CODEX_MODEL, "medium"')
    baseline_runner.write_text(text)
    sources = json.loads((campaign/'sources/manifest.json').read_text())['files'] if args.resume_setup else fixture(campaign/'sources')
    image = docker.from_env().images.get(args.agent_image).id
    save(campaign/'campaign.json',{'baseline':BASELINE,'candidate':candidate_commit,'agent_image':image,
        'baseline_adaptation':'model and effort only: gpt-6.1-sol medium','identical_sources':True,
        'equivalent_work_verified':False,'status':'preparing','source_manifest_sha256':hashlib.sha256((campaign/'sources/manifest.json').read_bytes()).hexdigest()})
    print('Campaign '+str(campaign),flush=True)
    prepared = [prepare_route(campaign,route,campaign/(route+'-source'),campaign/'candidate-source',sources,image)
                for route in ('baseline','candidate')]
    before = [json.loads((folder/'before.json').read_text()) for folder,*_ in prepared]
    if before[0] != before[1]:
        save(campaign/'starting-state-mismatch.json',{'baseline':before[0],'candidate':before[1]})
        raise ValueError('Starting native state differs; no matched run permitted')
    runs = [execute(*data,image) for data in prepared]
    report = json.loads((campaign/'campaign.json').read_text())
    report.update(status='execution_finished',runs=runs,equivalent_work_verified=False)
    save(campaign/'campaign.json',report)
    print(str(campaign),flush=True)


if __name__=='__main__':
    main()
