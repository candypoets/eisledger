"""Prepare frozen packs; explicitly execute later against HTTP simulation tenants."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import secrets
import selectors
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from .catalog import NAMES, build
from .render import render
from .quality import duplicate_invoices, preparation_observations, capability_failures, comparative_observation

ACCEPTANCE=Path(__file__).resolve().parents[1]


def write_json(path, data):
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,indent=2,ensure_ascii=False))
    temporary.chmod(0o600);temporary.replace(path)


def validate_spec(spec):
    ids=[i['id'] for i in spec['invoices']]
    if len(ids)!=len(set(ids)) or len(spec['stages'])!=8:
        raise ValueError('Duplicate invoice identity or wrong stage count')
    cash_ids=[e['id'] for e in spec['cash']]
    if len(cash_ids)!=len(set(cash_ids)):raise ValueError('Duplicate cash identity')
    invoices={i['id']:i for i in spec['invoices']}
    for event in spec['cash']:
        if event['side'] not in ('debit','credit'):raise ValueError('Unknown cash direction')
        if isinstance(event['amount'],dict):
            for key in event['amount']['invoices']:
                if key not in invoices:raise ValueError('Cash references absent invoice')
                if invoices[key]['currency']!=event['currency']:raise ValueError('Implicit FX conversion in source payment')
    for i in spec['invoices']:
        if i['original'] and i['original'] not in invoices:raise ValueError('Credit without original')
    all_files={i+'.pdf' for i in ids}|{d['id']+'.pdf' for d in spec['documents']}
    for stage in spec['stages']:
        if not set(stage['files'])<=all_files:raise ValueError('Unresolved stage document')


def verify_pack(directory):
    directory=Path(directory)
    manifest=json.loads((directory/'manifest.json').read_text())
    if manifest['status']!='ready' or len(manifest['stages'])!=8:
        raise ValueError('Pack is not ready')
    docs=(directory/'documents').resolve()
    for name,info in manifest['files'].items():
        path=docs/name
        if Path(name).name!=name or path.is_symlink() or path.resolve().parent!=docs:
            raise ValueError('Unsafe attachment path')
        data=path.read_bytes()
        if len(data)!=info['bytes'] or hashlib.sha256(data).hexdigest()!=info['sha256']:
            raise ValueError('Frozen document changed')
    for stage in manifest['stages']:
        if len(stage['files'])!=len(set(stage['files'])):raise ValueError('Duplicate attachment in one envelope')
        if not set(stage['files'])<=manifest['files'].keys():raise ValueError('Missing stage document')
        if any('private' in n or 'oracle' in n for n in stage['files']):raise ValueError('Private evidence in client mail')
    return manifest


def integrations():
    sys.path.insert(0,str(ACCEPTANCE))
    from proactive_preparation import preflight
    from replay_company_replacement import http
    return preflight,http


def authoring_preflight():
    """Authoring uses no agent capacity and only its new databases.

    Keep deployment/isolation checks, without requiring unrelated tenant jobs to
    stop. Paid execution retains the existing idle-worker preflight.
    """
    def docker(*args):
        p=subprocess.run(['docker',*args],capture_output=True,text=True,timeout=60)
        if p.returncode:raise RuntimeError('Authoring preflight failed')
        return p.stdout.strip()
    settings=json.loads(docker('exec','eisledger-orchestrator-test-1','python','-c',
        "import json;from eisledger.config import Settings;s=Settings.from_env();print(json.dumps({'simulation':s.simulation_mode,'mail':s.mail_mode,'root':str(s.host_data_root)}))"))
    if settings!={'simulation':True,'mail':'mock','root':'/srv/eisledger-test'}:
        raise RuntimeError('Not the dedicated simulation deployment')
    image=docker('inspect','--format','{{.Image}}','eisledger-orchestrator-test-1')
    if image!=docker('inspect','--format','{{.Image}}','eisledger-orchestrator-1'):
        raise RuntimeError('Application image parity failed')
    return {'application_image':image,'mode':'isolated source authoring; no agent job',
            'agent_image':docker('image','inspect','--format','{{.Id}}','eisledger-agent:local')}


def prepare(root, selected, author):
    root=Path(root)
    if root.exists():raise ValueError('Destination exists; use a new directory')
    root.mkdir(parents=True,mode=0o700)
    run=secrets.token_hex(12)
    index={'run_id':run,'status':'source_specs','scenarios':selected,'resources':[]}
    write_json(root/'suite.json',index)
    specs={name:build(name) for name in selected}
    for name,spec in specs.items():
        validate_spec(spec);write_json(root/(name+'-inputs.json'),spec)
    if not author:return index
    # Provisioning is explicit here; this command never schedules agent jobs.
    index['preflight']=authoring_preflight()
    worker=(Path(__file__).parent/'author_odoo.py').read_text()
    for name,spec in specs.items():
        index['status']='authoring_'+name;write_json(root/'suite.json',index)
        private_log=root/(name+'-authoring.private.log')
        private_log.touch(mode=0o600)
        with private_log.open('w') as log:
            proc=subprocess.Popen(['docker','exec','-i','eisledger-orchestrator-test-1','python','-c',worker],
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True)
            # Resource IDs are persisted immediately after provisioning, before
            # further RPCs; failed authoring databases remain discoverable.
            proc.stdin.write(json.dumps({'spec':spec,'run':run}));proc.stdin.close()
            result=None
            deadline=time.monotonic()+1800
            selector=selectors.DefaultSelector();selector.register(proc.stdout,selectors.EVENT_READ)
            while True:
                if time.monotonic()>deadline:
                    proc.kill();proc.wait()
                    index['status']='authoring_timeout_requires_inspection';write_json(root/'suite.json',index)
                    raise TimeoutError('Authoring deadline; inspect retained resource before any further operation')
                if not selector.select(timeout=2):continue
                line=proc.stdout.readline()
                if not line:break
                try:event=json.loads(line)
                except ValueError:log.write(line);continue
                if 'resource' in event:
                    index['resources'].append({'scenario':name,**event['resource']});write_json(root/'suite.json',index)
                if 'result' in event:result=event['result']
            selector.close()
            code=proc.wait()
        if code or result is None:
            index['status']='authoring_failed';write_json(root/'suite.json',index)
            raise RuntimeError('Odoo source authoring failed; inspect retained private log')
        write_json(root/(name+'-odoo-source.json'),result)
        manifest=render(spec,result,root/name)
        verify_pack(root/name)
        print(json.dumps({'scenario':name,'documents':len(manifest['files']),'stages':8}),flush=True)
    index['status']='ready';write_json(root/'suite.json',index)
    return index


def repack(source_root, root, selected):
    """Render document/layout revisions from frozen Odoo values, without RPC.

    Refuse changes to invoice or cash inputs. Any financial-input change requires
    a fresh authoring run rather than silently reusing old calculated values.
    """
    source_roots=[Path(p) for p in source_root] if isinstance(source_root,(list,tuple)) else [Path(source_root)]
    root=Path(root)
    if root.exists():raise ValueError('Destination exists')
    prepared={}
    for name in selected:
        candidates=[p for p in source_roots if (p/name/'manifest.json').exists()]
        if len(candidates)!=1:raise ValueError('Each scenario must have exactly one source pack')
        source_root=candidates[0]
        verify_pack(source_root/name)
        before=json.loads((source_root/(name+'-inputs.json')).read_text());spec=build(name)
        validate_spec(spec)
        if before['invoices']!=spec['invoices'] or before['cash']!=spec['cash']:
            raise ValueError('Financial inputs changed; fresh Odoo authoring required')
        blob=(source_root/(name+'-odoo-source.json')).read_bytes()
        prepared[name]=(spec,json.loads(blob),hashlib.sha256(blob).hexdigest())
    root.mkdir(parents=True,mode=0o700)
    for name,(spec,authored,digest) in prepared.items():
        manifest=render(spec,authored,root/name)
        manifest['frozen_odoo_source_sha256']=digest
        write_json(root/name/'manifest.json',manifest)
        write_json(root/(name+'-inputs.json'),spec)
        write_json(root/(name+'-odoo-source.json'),authored)
        verify_pack(root/name)
    write_json(root/'suite.json',{'run_id':secrets.token_hex(12),'status':'ready','scenarios':selected,
        'source_roots':[str(p) for p in source_roots],
        'resources':[{'scenario':name,**authored['resource']} for name,(_,authored,_) in prepared.items()],
        'catalog_sha256':hashlib.sha256((Path(__file__).parent/'catalog.py').read_bytes()).hexdigest()})


def envelope(manifest, directory, run, number, previous=None):
    stage=manifest['stages'][number]
    payload={'message_id':f'<year-{manifest["scenario"]}-{run}-{number}@example.invalid>',
             'from':f'year-{manifest["scenario"]}-{run}@example.invalid',
             'subject':manifest['company']+' — 2025 books — '+stage['key'],
             'text':'TEST / SIMULATION. All identities and transactions are fictional.\n'+stage['text'],
             'attachments':[{'filename':name,'content_type':mimetypes.guess_type(name)[0] or 'application/octet-stream',
                  'content_base64':base64.b64encode((Path(directory)/'documents'/name).read_bytes()).decode()} for name in stage['files']]}
    if previous:payload.update(in_reply_to=previous,references=[previous])
    return payload


def source_observations(expected, ledger):
    """Direct equality against frozen Odoo outputs, not a second calculator.

    Journal-based POS/imports and reversal chains require semantic review; absence
    of an exact reference is never interpreted as permission to create a record.
    """
    invoices={}
    for key,source in expected['invoices'].items():
        matches=[m for m in ledger['moves'] if key in (m.get('ref'),m.get('name')) and m.get('move_type')!='entry']
        if len(matches)!=1:
            invoices[key]={'status':'needs_semantic_review','matching_records':len(matches)}
            continue
        move=matches[0]
        checks={field:move.get(field)==source[field] for field in ('amount_untaxed','amount_tax','amount_total')}
        checks['invoice_date']=move.get('invoice_date')==source['source']['date']
        checks['currency']=bool(move.get('currency_id')) and move['currency_id'][1]==source['source']['currency']
        invoices[key]={'status':'source_fields_match' if all(checks.values()) else 'source_field_mismatch','checks':checks,'record_id':move['id']}
    bank=[]
    for source in expected['bank']:
        if source['date']<'2025-01-01':continue
        matches=[r for r in ledger['bank'] if r.get('date')==source['date'] and r.get('payment_ref')==source['reference']] if isinstance(ledger['bank'],list) else []
        bank.append({'source_id':source['id'],'matching_records':len(matches),
                     'amount_matches':matches[0]['amount']==source['amount'] if len(matches)==1 else None,
                     'reconciled':matches[0]['is_reconciled'] if len(matches)==1 else None})
    return {'invoices':invoices,'bank':bank,'interpretation':'Exact source-field observations only; semantic acceptance remains required'}


def capability_snapshot(tenant):
    from parallel_stress import scoped_python
    return scoped_python('''import json,sys
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
t=sys.argv[1]
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json',expected_tenant_id=t,expected_database='acct_'+t))
checks={}
for model in ['account.move','account.bank.statement','account.bank.statement.line','lu.vat.declaration','lu.annual.accounts']:
 for operation in ['read','create','write']:
  try: checks[model+':'+operation]=c.execute_kw(model,'check_access_rights',[operation],{'raise_exception':False}) is True
  except Exception: checks[model+':'+operation]=False
try: checks['company:ecdf_matricule_field']='l10n_lu_ecdf_matricule' in c.execute_kw('res.company','fields_get',[],{'attributes':['type']})
except Exception: checks['company:ecdf_matricule_field']=False
print(json.dumps(checks))
''', tenant)


def ledger_snapshot(tenant):
    # Use the established exact-tenant helper, never pass credentials to the job.
    from parallel_stress import scoped_python
    return scoped_python('''import json,re,sys
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
t=sys.argv[1]
assert re.fullmatch(r'tnt_[a-f0-9]{20}',t)
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json',expected_tenant_id=t,expected_database='acct_'+t))
def read(model,fields):return c.execute_kw(model,'search_read',[[]],{'fields':fields,'order':'id'})
def bank():
 try:return read('account.bank.statement.line',['date','payment_ref','amount','journal_id','is_reconciled'])
 except Exception as exc:return {'unavailable':type(exc).__name__,'semantic_bank_check':'not_evaluated'}
def payroll():
 try:return read('hr.payslip',['employee_id','date_from','date_to','state','line_ids'])
 except Exception as exc:return {'unavailable':type(exc).__name__}
def annual_versions():
 try:return c.execute_kw('ecdf.filing.version','search_read',[[['source_model','=','lu.annual.accounts']]],{'fields':['snapshot_json'],'order':'id'})
 except Exception as exc:return {'unavailable':type(exc).__name__}
print(json.dumps({'company':read('res.company',['name','company_registry','currency_id']),
'moves':read('account.move',['ref','name','state','move_type','invoice_date','date','amount_untaxed','amount_tax','amount_total','amount_residual','partner_id','currency_id','reversed_entry_id']),
'bank':bank(),
'payslips':payroll(),
'annual_versions':annual_versions(),
'lines':read('account.move.line',['move_id','account_id','debit','credit','balance','amount_currency','currency_id','date','partner_id'])}))
''',tenant)


def execute(root, selected, budget, concurrency=1):
    if os.getenv('EISLEDGER_RUN_HTTP_ACCEPTANCE')!='1':
        raise ValueError('Execution requires EISLEDGER_RUN_HTTP_ACCEPTANCE=1')
    if budget!=len(selected)*8:raise ValueError('Job budget must exactly equal eight per selected scenario')
    if not selected or len(set(selected))!=len(selected) or set(selected)-set(NAMES):
        raise ValueError('Select unique known scenarios')
    if not 1<=concurrency<=min(7,len(selected)):raise ValueError('Invalid scenario concurrency')
    manifests={name:verify_pack(Path(root)/name) for name in selected}
    preflight,http=integrations();provenance=preflight()
    run=secrets.token_hex(12);destination=Path(root)/('execution-'+run);destination.mkdir(mode=0o700)
    from parallel_stress import provision, Observer, rows
    report={'run_id':run,'status':'provisioning','provenance':provenance,'job_budget':budget,
            'concurrency':concurrency,'started_at':datetime.now(timezone.utc).isoformat(),
            'scenarios':{},'resources':'retained; no cleanup or external mail/payment/filing'}
    lock=threading.Lock()
    write_json(destination/'report.json',report)
    print(json.dumps({'campaign':str(destination),'run_id':run,'budget':budget,'concurrency':concurrency}),flush=True)
    tenants={}
    # Provision on the existing instance sequentially, before consuming agent
    # capacity. These are fresh empty execution ledgers, never authoring clones.
    for name,manifest in manifests.items():
        try:
            tenant=provision(f'year-{name}-{run}@example.invalid',manifest['company'])
            assert tenant['database']=='acct_'+tenant['id']
            assert tenant['id'] not in {t['id'] for t in tenants.values()}
            tenants[name]=tenant
            report['scenarios'][name]={'status':'ready','tenant_id':tenant['id'],
                                       'database':tenant['database'],'steps':[]}
            capabilities=capability_snapshot(tenant['id'])
            report['scenarios'][name]['capabilities']=capabilities
            failures=capability_failures(capabilities)
            if failures:
                report['scenarios'][name].update(status='capability_preflight_failed',capability_failures=failures)
                del tenants[name]
            print(json.dumps({'scenario':name,**tenant}),flush=True)
        except Exception as exc:
            tenants.pop(name,None)
            existing=report['scenarios'].get(name,{})
            report['scenarios'][name]={**existing,'status':'provisioning_failed','error_type':type(exc).__name__,'steps':[]}
        write_json(destination/'report.json',report)
    observer=Observer([t['id'] for t in tenants.values()],provenance['agent_image'])
    observer.thread.start()
    report['status']='running';write_json(destination/'report.json',report)
    def run_scenario(name):
        manifest=manifests[name]
        scenario=dict(report['scenarios'][name],status='running',steps=[])
        def save():
            with lock:
                # Snapshots prevent another worker's serialization from racing
                # this worker's next mutation; only this lock writes the aggregate.
                report['scenarios'][name]=json.loads(json.dumps(scenario))
                write_json(destination/'report.json',report)
        previous=None;tenant=tenants[name]['id']
        try:
            for number,stage in enumerate(manifest['stages']):
                # Detect local changes between stages before attaching anything.
                verify_pack(Path(root)/name)
                payload=envelope(manifest,Path(root)/name,run,number,previous)
                step={'stage':stage['key'],'message_id':payload['message_id'],'status':'sending',
                      'attachments':{n:manifest['files'][n]['sha256'] for n in stage['files']}}
                scenario['steps'].append(step);save()
                # Persist exact bytes before HTTP. If submission has an ambiguous
                # outcome, stop; never automatically resend or assume rollback.
                write_json(destination/(name+f'-{number}-envelope.private.json'),payload)
                received=http('/v1/mock-mail/inbound',payload);job=received['job']
                if not received['created'] or not job:raise RuntimeError('Unexpected intake response')
                tenant=tenant or job['tenant_id']
                if tenant!=job['tenant_id']:raise RuntimeError('Tenant changed during journey')
                scenario['tenant_id']=tenant;step['job_id']=job['id'];save()
                deadline=time.monotonic()+1800
                while job['status'] in ('queued','running'):
                    if time.monotonic()>deadline:raise TimeoutError('Active/unknown job retained; campaign stopped')
                    threading.Event().wait(2);job=http('/v1/jobs/'+job['id'])
                step['status']=job['status']
                write_json(destination/(name+f'-{number}-job.private.json'),job)
                ledger=ledger_snapshot(tenant)
                write_json(destination/(name+f'-{number}-ledger.private.json'),ledger)
                step['suspected_duplicate_invoices']=duplicate_invoices(ledger)
                write_json(destination/(name+f'-{number}-preparations.private.json'),
                           preparation_observations(job.get('result') or {}))
                if step['suspected_duplicate_invoices']:
                    save()
                    raise RuntimeError('Suspected duplicate posted invoices; stop this tenant for inspection')
                replies=http('/v1/clients/'+tenant+'/outbox')
                matching=[r for r in replies if r['job_id']==job['id']]
                if len(matching)!=1:raise RuntimeError('Missing or duplicate job reply')
                reply=matching[0]
                previous=reply['external_message_id']
                replay=http('/v1/mock-mail/inbound',payload)
                step['message_idempotency']=not replay['created'] and replay['job']['id']==job['id']
                if not step['message_idempotency']:raise RuntimeError('Message replay scheduled another job')
                save()
                if job['status']!='succeeded':raise RuntimeError('Job failed; do not retry ledger work')
                if number in (6,7):
                    from proactive_vault import inspect_vault
                    vault=inspect_vault(tenant)
                    write_json(destination/(name+f'-{number}-vault.private.json'),vault)
                    step['artifact_observations']={'downloads':vault['downloads'],'cases':vault['cases']}
            from proactive_vault import inspect_vault
            vault=step['artifact_observations']
            scenario['status']='completed_requires_semantic_review'
            scenario['semantic_review']={check:'not_evaluated' for check in build(name)['checks']}
            expected=json.loads((Path(root)/name/'private-expectations.json').read_text())
            scenario['comparative_observation']=comparative_observation(expected.get('comparatives'),ledger)
            write_json(destination/(name+'-source-observations.private.json'),source_observations(expected,ledger))
            scenario['vault_download_count']=len(vault['downloads'])
            scenario['generation_gates']={
                'year_end_review_pdf':any(a['kind']=='year_end' and a['role']=='review_pdf' for a in vault['downloads']),
                'vat_review_pdf':any(a['kind'] in ('tva_periodic','tva_annual') and a['role']=='review_pdf' for a in vault['downloads']),
                'filing_export':any(a['role']=='filing_export' for a in vault['downloads'])}
            if expected.get('comparatives'):
                scenario['generation_gates']['comparatives_match_source']=scenario['comparative_observation']['status']=='passed'
            if name=='payroll':
                observed=payroll_observations(expected,ledger)
                write_json(destination/(name+'-payroll-generation.private.json'),observed)
                scenario['generation_gates']['all_employee_periods_have_computed_payslips']=bool(observed) and all(p['computed_payslip'] for p in observed)
            if not all(scenario['generation_gates'].values()):
                scenario['status']='generation_gate_failed'
        except Exception as exc:
            scenario['status']='failed';scenario['error_type']=type(exc).__name__
            scenario['failure_stage']=scenario['steps'][-1]['stage'] if scenario['steps'] else 'before_intake'
            # Stop only this tenant after an ambiguous side effect. Never retry
            # submission; independent tenant journeys retain their own sequence.
        save()
        print(json.dumps({'scenario':name,'status':scenario['status'],'stages':len(scenario['steps'])}),flush=True)
    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures=[pool.submit(run_scenario,name) for name in tenants]
            for future in as_completed(futures):future.result()
    finally:
        observer.stop.set();observer.thread.join(timeout=10)
        ids={s['job_id'] for c in report['scenarios'].values() for s in c['steps'] if 'job_id' in s}
        report['boundaries']={'errors':sorted(observer.errors),'all_jobs_observed':ids<=observer.seen,
                              'max_running_jobs':observer.max_running}
        report['active_jobs']=[j['id'] for j in rows("SELECT id,tenant_id FROM jobs WHERE status IN ('queued','running')")
                               if j['tenant_id'] in {t['id'] for t in tenants.values()}]
        report['finished_at']=datetime.now(timezone.utc).isoformat()
        report['status']='completed_requires_semantic_review'
        if any(s['status']=='generation_gate_failed' for s in report['scenarios'].values()):
            report['status']='generation_gate_failed'
        if (any(s['status'] in ('failed','provisioning_failed','capability_preflight_failed','running','ready') for s in report['scenarios'].values())
                or observer.errors or not ids<=observer.seen or observer.thread.is_alive() or report['active_jobs']):
            report['status']='failed_requires_inspection'
        write_json(destination/'report.json',report)
    write_json(destination/'report.json',report)
    print(str(destination/'report.json'))
    return report


def payroll_observations(expected, ledger):
    rows=ledger.get('payslips',[])
    if not isinstance(rows,list):rows=[]
    return [{**period,'computed_payslip':any(
        row.get('employee_id') and row['employee_id'][1]==period['employee'] and
        row['date_from']==period['date_from'] and row['date_to']==period['date_to'] and
        row['state']!='cancel' and bool(row.get('line_ids')) for row in rows)}
        for period in expected.get('payroll_periods',[])]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','repack','verify','execute'])
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--scenarios',nargs='+',choices=list(NAMES),default=list(NAMES))
    parser.add_argument('--author-odoo',action='store_true',help='Create fresh simulation databases to calculate source values; no paid jobs')
    parser.add_argument('--job-budget',type=int)
    parser.add_argument('--concurrency',type=int,default=1)
    parser.add_argument('--source-root',type=Path,nargs='+',help='Frozen authoring runs for document-only repacking/assembly')
    args=parser.parse_args()
    if len(args.scenarios)!=len(set(args.scenarios)):parser.error('Duplicate scenario selection')
    if args.action=='prepare':prepare(args.root,args.scenarios,args.author_odoo)
    elif args.action=='repack':
        if not args.source_root:parser.error('Repacking requires --source-root')
        repack(args.source_root,args.root,args.scenarios)
    elif args.action=='verify':
        for name in args.scenarios:
            m=verify_pack(args.root/name);print(name,len(m['files']),'documents verified')
    else:
        report=execute(args.root,args.scenarios,args.job_budget,args.concurrency)
        if report['status']!='completed_requires_semantic_review':raise SystemExit(1)


if __name__=='__main__':main()
