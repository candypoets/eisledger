"""Explicit integration-only matched multi-email tests in goal-owned disposable state.

Run three workloads concurrently; serialize emails and routes within each workload.
Never deploy, clone a client database, replay an uncertain mutation or send email.
Accounting and report calculations belong exclusively to native Odoo.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import time

import docker
from eisledger.codex_usage import summarize, rollout_summary
from eisledger.filing_preparation import preparation_context
from eisledger.odoo import OdooCredentials
from eisledger.odoo_receipts import summaries
from goal_matched_benchmark import ROOT, client_for, freeze, snapshot
from goal_disposable_odoo import start
from goal_workload_fixtures import load_workload, SCENARIOS as RETAINED_SCENARIOS
from goal_full_year_fixtures import load_full_year_workload, SCENARIOS as FULL_YEAR_SCENARIOS, SOURCE_FORMAT

REFERENCE = 'ef15a9c'
PROVISION_LOCK = threading.Lock()
SCENARIOS = (*RETAINED_SCENARIOS, *FULL_YEAR_SCENARIOS)


def load_source_workload(name):
    if name in RETAINED_SCENARIOS:
        return load_workload(name)
    return load_full_year_workload(name)


def native_test_configuration(client):
    """Configure only the fresh disposable route's internal test identifier allocator.

    No source/company/accounting facts are inferred or provisioned here. Actual
    configuration is read back before matched initial snapshots and model work.
    """
    key = 'l10n_lu_ecdf.allocator_mode'
    current = client.execute_kw('ir.config_parameter', 'get_param', [key, ''], {})
    if current != 'local_test':
        client.execute_kw('ir.config_parameter', 'set_param', [key, 'local_test'], {})
    actual = client.execute_kw('ir.config_parameter', 'get_param', [key, ''], {})
    if actual != 'local_test':
        raise ValueError('Disposable native test allocator configuration readback failed; no model admission')
    return {'allocator_parameter': key, 'allocator_mode': actual,
            'authority': 'dedicated disposable native integration configuration'}


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp-' + secrets.token_hex(4))
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.chmod(0o600)
    os.replace(tmp, path)


def checked_sources(mail):
    """Validate all source bytes before any tenant mutation or model execution."""
    if hashlib.sha256(mail['text'].encode()).hexdigest() != mail['body_sha256']:
        raise ValueError('Source email body changed')
    result = []
    for item in mail['attachments']:
        name = item['filename']
        if not isinstance(name, str) or Path(name).name != name or name in {'', '.', '..'}:
            raise ValueError('Attachment filename must be a basename')
        content = base64.b64decode(item['content_base64'], validate=True)
        if len(content) != item['size'] or hashlib.sha256(content).hexdigest() != item['sha256']:
            raise ValueError('Source attachment changed')
        result.append((item, content))
    return result


def metadata_snapshot(client):
    native = snapshot(client)
    fields = client.execute_kw('account.move', 'fields_get', [], {'attributes':['type']})
    extra = [f for f in ['invoice_line_ids','reversed_entry_id','reversal_move_id','currency_id'] if f in fields]
    if extra:
        rows = client.execute_kw('account.move','search_read',[[]],{'fields':extra,'order':'id'})
        by_id = {r['id']:r for r in rows}
        native['moves'] = [r | by_id[r['id']] for r in native['moves']]
    fields = client.execute_kw('account.move.line','fields_get',[],{'attributes':['type']})
    extra = [f for f in ['partner_id','currency_id','amount_currency','tax_line_id',
                         'tax_repartition_line_id','tax_tag_ids','full_reconcile_id','amount_residual'] if f in fields]
    if extra:
        rows = client.execute_kw('account.move.line','search_read',[[]],{'fields':extra,'order':'id'})
        by_id = {r['id']:r for r in rows}
        native['lines'] = [r | by_id[r['id']] for r in native['lines']]
    native['partials'] = client.execute_kw('account.partial.reconcile','search_read',[[]],{
        'fields':['debit_move_id','credit_move_id','full_reconcile_id'],'order':'id'})
    for key,model,wanted in [
        ('annual','lu.annual.accounts',['pcn_pdf_sha256','balance_pdf_sha256','pnl_pdf_sha256','ledger_fingerprint']),
        ('vat','lu.vat.declaration',['ledger_fingerprint']),
        ('versions','ecdf.filing.version',['annual_statement_pdfs']),
    ]:
        installed=client.execute_kw(model,'fields_get',[],{'attributes':['type']})
        selected=[f for f in wanted if f in installed]
        if selected:
            rows=client.execute_kw(model,'search_read',[[]],{'fields':selected,'order':'id'})
            by_id={r['id']:r for r in rows}
            native[key]=[r|by_id[r['id']] for r in native[key]]
    for key, model, wanted in [
        ('partners','res.partner',['name','vat','company_registry','country_id']),
        ('staff','hr.employee',['name','company_id']),
        ('contracts','hr.contract',['employee_id','date_start','date_end','state','wage']),
        ('payroll','eisledger.lu.payroll.case',['name','employee_id','date_from','date_to','state']),
        ('annual_vat','lu.annual.vat.declaration',['name','year','filing_regime','form_type','source_mode',
            'preparation_state','version_id','ledger_snapshot_json','exceptions_json',
            'source_evidence_json','periodic_version_ids','reconciliation_notes_json']),
    ]:
        exists = client.execute_kw('ir.model','search_count',[[['model','=',model]]],{})
        if not exists:
            native[key] = {'capability':'model_not_installed','model':model}
            continue
        installed = client.execute_kw(model,'fields_get',[],{'attributes':['type']})
        native[key] = client.execute_kw(model,'search_read',[[]],{
            'fields':[f for f in wanted if f in installed],'order':'id'})
    return native


def initialize_route(campaign, fixture, route, source_root, addon_root, image, effort='medium', engine='codex'):
    if engine not in {'codex', 'claude'}:
        raise ValueError('Unsupported benchmark engine')
    if effort not in {'medium', 'low'}:
        raise ValueError('Explicit supported Sol benchmark effort required')
    folder = campaign/fixture['scenario']/route
    folder.mkdir(parents=True, mode=0o700)
    # Docker subnet selection/init is serialized to prevent allocator races.
    with PROVISION_LOCK:
        state = start(addon_root)
    client = client_for(state)
    deadline = time.monotonic()+60
    while True:
        try:
            company = client.execute_kw('res.company','search_read',[[]],{'fields':['id']})[0]['id']
            break
        except (ConnectionError, RuntimeError):
            if time.monotonic()>deadline:
                raise
            time.sleep(1)
    name = fixture['legal_name'] or 'Company name pending verification'
    client.execute_kw('res.company','write',[[company],{'name':name}],{})
    technical_configuration = None
    if fixture.get('source_format') == SOURCE_FORMAT:
        if fixture.get('simulation_mode') is not True:
            raise ValueError('Full-year source pack requires explicit trusted simulation configuration')
        technical_configuration = native_test_configuration(client)
    before = metadata_snapshot(client)
    if before['moves'] or before['bank'] or before['vat'] or before['annual']:
        raise ValueError('Fresh independently provisioned empty ledger required')
    if technical_configuration is not None:
        before['technical_test_configuration'] = technical_configuration
    save(folder/'before.json',before)
    meta = json.loads((state/'manifest.json').read_text())
    seed = json.loads((state/'seed.json').read_text())
    workspace = folder/'workspace'
    for directory in ['company','inbox','archive','reports','internal','outbox','odoo']:
        (workspace/directory).mkdir(parents=True,mode=0o700)
    save(workspace/'company/profile.json',{'tenant_id':seed['tenant_id'],
        'primary_email':'workload-'+seed['tenant_id']+'@example.invalid',
        'legal_name':fixture['legal_name'],'simulation':{'enabled':fixture['simulation_mode'],
        'source':'retained test campaign trusted execution configuration'}})
    auth = folder/engine;auth.mkdir(mode=0o700)
    if engine == 'codex':
        shutil.copyfile('/srv/eisledger-test/codex/auth.json',auth/'auth.json')
    else:
        shutil.copyfile(os.environ['EISLEDGER_CLAUDE_AUTH_FILE'], auth/'.credentials.json')
    credential = OdooCredentials(seed['tenant_id'],'http://'+meta['odoo']+':8069',
                                 seed['database'],seed['username'],seed['password'])
    from dataclasses import asdict
    save(folder/'odoo.json',asdict(credential))
    manifest = {'scenario':fixture['scenario'],'route':route,'state':str(state),
        'tenant_id':seed['tenant_id'],'database':seed['database'],'company_name':name,
        'engine':engine,'model':'claude-haiku-5-5' if engine == 'claude' else 'gpt-6.1-sol',
        'reasoning_effort':effort,'agent_image':image,
        'source_root':str(source_root),'addon_root':str(addon_root),
        'fixture_sha256':fixture['fixture_sha256'],'status':'prepared','stages':[]}
    save(folder/'manifest.json',manifest)
    return folder, meta, manifest


def stage_job(folder, fixture, mail, index, manifest, clock):
    workspace = folder/'workspace'
    job = folder/('job-%02d'%(index+1));job.mkdir(mode=0o700)
    attachments=[]
    for item, content in checked_sources(mail):
        relative = Path('inbox')/'sources'/item['sha256']/item['filename']
        path=workspace/relative;path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        if path.exists() and path.read_bytes()!=content:
            raise ValueError('Retained immutable source changed; no accounting replay')
        path.write_bytes(content)
        attachments.append({k:item[k] for k in ['filename','content_type','sha256','size']}|
                           {'stored_path':str(relative)})
    source_body=workspace/'inbox'/('message-%02d.txt'%(index+1))
    source_body.write_bytes(mail['text'].encode('utf-8'))
    # Raw historical test transport is retained separately; never label it source raw.
    historical_path, historical_hash = mail.get('retained_replay_raw_path'), mail.get('retained_replay_raw_sha256')
    if bool(historical_path) != bool(historical_hash):
        raise ValueError('Historical transport needs both retained path and hash or explicit absence')
    if historical_path:
        raw = workspace/'inbox'/('historical-test-mail-%02d.eml'%(index+1))
        shutil.copyfile(historical_path,raw)
        if hashlib.sha256(raw.read_bytes()).hexdigest()!=historical_hash:
            raise ValueError('Retained historical transport changed')
    received_at = mail.get('received_at')
    if received_at is None:
        if (fixture.get('source_format') != SOURCE_FORMAT
                or mail.get('transport_provenance', {}).get('accepted_timestamp_authority') != 'trusted_benchmark_admission_clock'
                or not isinstance(clock.get('as_of'), str) or not clock['as_of']):
            raise ValueError('Absent historical date needs labelled full-year source and trusted admission timestamp')
        received_at = clock['as_of']
    message_id='<goal-'+manifest['tenant_id']+'-'+str(index)+'@example.invalid>'
    from email.message import EmailMessage
    from email.policy import SMTP
    accepted=EmailMessage(policy=SMTP)
    accepted['Message-ID']=message_id
    accepted['From']='workload-'+manifest['tenant_id']+'@example.invalid'
    accepted['To']='disposable-accounting@example.invalid'
    accepted['Subject']=mail['subject']
    accepted.set_content(mail['text'])
    for item,content in checked_sources(mail):
        main_type,sub_type=item['content_type'].split('/',1)
        accepted.add_attachment(content,maintype=main_type,subtype=sub_type,filename=item['filename'])
    accepted_path=workspace/'inbox'/('accepted-mail-%02d.eml'%(index+1))
    accepted_path.write_bytes(accepted.as_bytes())
    previous=[]
    for prior in manifest['stages']:
        p=folder/prior['job_directory']/'result.json'
        if p.exists():
            # Keep latest assessment per scope; prior artifacts remain in workspace.
            for case in json.loads(p.read_text()).get('filing_preparations',[]):
                key=tuple(case.get(k) for k in ['kind','scope','date_from','date_to','purpose','correction_reference'])
                previous=[c for c in previous if tuple(c.get(k) for k in ['kind','scope','date_from','date_to','purpose','correction_reference'])!=key]
                previous.append(case)
    job_id='job_'+secrets.token_hex(10)
    save(job/'job.json',{'id':job_id,'workspace':'/workspace','preparation_context':clock,
        'previous_preparations':previous,'tenant':{'id':manifest['tenant_id'],
        'legal_name':fixture['legal_name'],'email':'workload-'+manifest['tenant_id']+'@example.invalid',
        'odoo_database':manifest['database'],'odoo_provisioner':'live',
        'simulation_mode':fixture['simulation_mode']},'message':{
        'id':'message_'+str(index),'message_id':message_id,'external_message_id':message_id,
        'subject':mail['subject'],'body':mail['text'],'sender':'workload-'+manifest['tenant_id']+'@example.invalid',
        'body_path':str(source_body.relative_to(workspace)), 'body_sha256':mail['body_sha256'],
        'raw_path':str(accepted_path.relative_to(workspace)),
        'raw_sha256':hashlib.sha256(accepted_path.read_bytes()).hexdigest(),
        'created_at':received_at,'attachments':attachments,
        'in_reply_to':manifest['stages'][-1]['message_id'] if manifest['stages'] else None}})
    save(job/'source-manifest.json',{'source_job':mail['source_job'],
        'source_message_id':mail['source_message_id'],'body_sha256':mail['body_sha256'],
        'transport_message_id':message_id,'historical_test_raw_sha256':historical_hash,
        'original_received_at':mail.get('original_received_at', mail.get('received_at')),
        'original_raw_sha256':mail.get('original_raw_sha256'),
        'source_json_pointer':mail.get('retained_source_json_pointer'),
        'transport_provenance':mail.get('transport_provenance', {'kind':'retained_http_test_transport'}),
        'attachments':attachments})
    # Opaque worker identity has only tenant-bound Odoo auth. No Docker/PG access.
    for path in [folder,*folder.rglob('*')]:
        if path.is_symlink():
            continue
        os.chown(path,10001,10001)
        path.chmod(0o700 if path.is_dir() else 0o600)
    return job, job_id, message_id


def execute_stage(folder, meta, manifest, job, job_id, message_id, timeout):
    source_root=Path(manifest['source_root']); workspace=folder/'workspace'
    volumes={str(workspace):{'bind':'/workspace','mode':'rw'},str(job):{'bind':'/run/job','mode':'rw'},
        str(folder/'codex'):{'bind':'/run/codex','mode':'rw'},
        str(folder/'odoo.json'):{'bind':'/run/secrets/odoo.json','mode':'ro'}}
    for directory in ['src','skills','agent_context','odoo_addons']:
        volumes[str(source_root/directory)]={'bind':'/opt/eisledger/'+directory,'mode':'ro'}
    env={'PYTHONPATH':'/opt/eisledger/src','CODEX_HOME':'/run/codex','EISLEDGER_WORKSPACE':'/workspace',
        'EISLEDGER_AGENT_ENGINE':'codex','EISLEDGER_ACCOUNTING_STRATEGY':'solo',
        'EISLEDGER_ACCEPTANCE_CODEX_MODEL':manifest['model'],
        'EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT':manifest['reasoning_effort'],
        'EISLEDGER_AGENT_TIMEOUT_SECONDS':str(timeout),'EISLEDGER_BENCHMARK_RETAIN_TRACE':'1',
        'EISLEDGER_BENCHMARK_DISPOSABLE':'1',
        'EISLEDGER_COMPANY_RESEARCH_STATUS':'unavailable',
        'EISLEDGER_ODOO_SECRET':'/run/secrets/odoo.json','EISLEDGER_TENANT_ID':manifest['tenant_id'],
        'EISLEDGER_ODOO_DATABASE':manifest['database'],'EISLEDGER_SIMULATION_MODE':'1','EISLEDGER_MAIL_MODE':'mock'}
    if manifest.get('engine') == 'claude':
        volumes.pop(str(folder/'codex'))
        volumes[str(folder/'claude/.credentials.json')] = {'bind':'/run/claude/.credentials.json','mode':'ro'}
        for key in ['CODEX_HOME','EISLEDGER_ACCEPTANCE_CODEX_MODEL','EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT']:
            env.pop(key)
        env.update(EISLEDGER_AGENT_ENGINE='claude', EISLEDGER_CLAUDE_MODEL=manifest['model'],
                   EISLEDGER_CLAUDE_EFFORT=manifest['reasoning_effort'])
    docker_client=docker.from_env()
    container=docker_client.containers.create(manifest['agent_image'],['/run/job/job.json'],
        name=meta['prefix']+'-'+job.name+'-agent',network=meta['network'],volumes=volumes,environment=env,
        read_only=True,user='10001:10001',mem_limit='1g',nano_cpus=2_000_000_000,pids_limit=256,
        cap_drop=['ALL'],security_opt=['no-new-privileges:true'],tmpfs={'/tmp':'rw,noexec,nosuid,size=512m'},
        labels={'eisledger.goal.disposable':meta['prefix'],'com.eisledger.role':'agent-job','com.eisledger.job':job_id})
    stage={'index':len(manifest['stages']),'job_id':job_id,'job_directory':job.name,
        'message_id':message_id,'container':container.name,'status':'running','started_at':time.time()}
    manifest['stages'].append(stage);manifest['status']='running';save(folder/'manifest.json',manifest)
    print(json.dumps({'scenario':manifest['scenario'],'route':manifest['route'],'stage':stage['index'],
                      'state':'running','job_id':job_id}),flush=True)
    started=time.monotonic();container.start()
    try:
        code=container.wait(timeout=timeout+120)['StatusCode']
    except Exception:
        container.reload()
        if container.status=='running':container.stop(timeout=20)
        container.reload();code=container.attrs.get('State',{}).get('ExitCode',-1)
        stage['timeout_or_transport_error']=True
    (job/'worker.log').write_bytes(container.logs())
    stage.update(status='execution_completed' if code==0 else 'failed_incomplete',
                 elapsed_seconds=round(time.monotonic()-started,3),exit_code=code,finished_at=time.time())
    manifest['status']=stage['status'];save(folder/'manifest.json',manifest)
    if manifest.get('engine') == 'claude' and (job/'claude-usage.json').exists():
        save(job/'usage.json', json.loads((job/'claude-usage.json').read_text()))
    events=job/'codex-events.jsonl'
    if events.exists():
        counters=job/'codex-rollout-usage.json'
        save(job/'usage.json',summarize([events],rollout_counters=json.loads(counters.read_text()) if counters.exists() else None))
        from goal_trace_profile import profile
        save(job/'trace-profile.json',profile(events))
    native=metadata_snapshot(client_for(Path(manifest['state'])));save(job/'after.json',native)
    call_summary=summaries(job,workspace);save(job/'call-summary.json',call_summary)
    hashes={}; json_files={}
    for directory in ['reports','archive','inbox','internal']:
        for p in (workspace/directory).rglob('*'):
            if not p.is_file() or p.is_symlink():continue
            relative=str(p.relative_to(workspace));raw=p.read_bytes()
            hashes[relative]=hashlib.sha256(raw).hexdigest()
            if p.suffix=='.json':
                try:json_files[relative]=json.loads(raw)
                except (ValueError,UnicodeDecodeError):pass
    save(job/'evidence-hashes.json',hashes)
    saved_job=json.loads((job/'job.json').read_text())
    audit_candidates=[(p,v) for p,v in json_files.items() if isinstance(v,dict) and
        v.get('source_message_id')==message_id and 'documents' in v and
        all(isinstance(d,dict) and 'source_path' in d for d in v.get('documents',[]))]
    audit_candidates.sort(key=lambda item:(workspace/item[0]).stat().st_mtime_ns)
    result_path=job/(manifest.get('engine','codex')+'-final.json')
    result=json.loads(result_path.read_text()) if result_path.exists() else None
    from goal_workload_verify import audit_stage
    audit=audit_stage(native,result=result,sources=[a|{'source_path':a['stored_path']}
        for a in saved_job['message']['attachments']],
        source_audit=audit_candidates[-1][1] if audit_candidates else None,
        partials=native['partials'],receipts=call_summary,file_hashes=hashes,json_files=json_files,
        usage=json.loads((job/'usage.json').read_text()) if (job/'usage.json').exists() else None,
        stage={'scenario':manifest['scenario'],'route':manifest['route'],'index':stage['index']},
        message_evidence={'body':{'path':saved_job['message']['body_path'],'sha256':saved_job['message']['body_sha256']},
                          'raw':{'path':saved_job['message']['raw_path'],'sha256':saved_job['message']['raw_sha256']}},
        admitted_sources=[a|{'source_path':a['stored_path'],'admitted_stage':prior['index']} for prior in manifest['stages']
            if prior['index']<stage['index'] for a in json.loads((folder/prior['job_directory']/'job.json').read_text())['message']['attachments']],
        stage_index=stage['index'])
    save(job/'evidence-audit.json',audit)
    print(json.dumps({'scenario':manifest['scenario'],'route':manifest['route'],'stage':stage['index'],
        'state':stage['status'],'elapsed_seconds':stage['elapsed_seconds'],
        'posted_invoices':len([m for m in native['moves'] if m['move_type'] in ['out_invoice','in_invoice'] and m['state']=='posted']),
        'draft_invoices':len([m for m in native['moves'] if m['move_type'] in ['out_invoice','in_invoice'] and m['state']=='draft']),
        'bank_rows':len(native['bank'])}),flush=True)
    return stage


def route_usage(folder, stages):
    """Merge CLI completion with all retained native thread maxima, including compaction.

    Workers may keep native sessions in their container and export only the
    per-job benchmark traces. Never assume the host Codex sessions directory
    contains those counters. Repeated copies are deduplicated by thread/item.
    """
    folder = Path(folder)
    if (folder/'manifest.json').exists() and json.loads((folder/'manifest.json').read_text()).get('engine') == 'claude':
        from eisledger.claude_workflow import usage_summary
        results=[]
        for stage in stages:
            path=folder/stage['job_directory']/'claude-events.jsonl'
            if path.exists():
                results += [row for line in path.read_text().splitlines() if (row:=json.loads(line)).get('type')=='result']
        return usage_summary(results)
    events = [folder / s['job_directory'] / 'codex-events.jsonl' for s in stages]
    events = [p for p in events if p.exists()]
    if not events:
        return None
    traces = list((folder / 'codex/sessions').rglob('*.jsonl'))
    for stage in stages:
        traces.extend((folder / stage['job_directory'] / 'benchmark-native-traces').glob('*.jsonl'))
    return summarize(events, rollout_counters=rollout_summary(traces) if traces else None)


def route_run(campaign,fixture,route,source_root,addon_root,image,clock,timeout,starting_states,effort='medium',engine='codex'):
    kwargs = {'engine': engine} if engine != 'codex' else {}
    folder,meta,manifest=initialize_route(campaign,fixture,route,source_root,addon_root,image,effort,**kwargs)
    before=json.loads((folder/'before.json').read_text())
    other=starting_states.setdefault(fixture['scenario'],before)
    if before!=other:
        save(folder/'starting-state-mismatch.json',{'first':other,'current':before})
        raise ValueError('Matched starting state differs')
    save(folder/'starting-state-match.json',{'identical':True,'same_native_addons':True})
    for index,mail in enumerate(fixture['mails']):
        job,job_id,message_id=stage_job(folder,fixture,mail,index,manifest,clock)
        stage=execute_stage(folder,meta,manifest,job,job_id,message_id,timeout)
        # Freeze the observed bytes synchronously before any subsequent email
        # can overwrite a shared workspace path. The helper reads no Odoo state
        # and copies only hashes already observed at completion. A local import
        # avoids an import-time cycle with the separate telemetry observer.
        from goal_workload_observer import freeze_stage_evidence
        freeze_stage_evidence(folder,stage)
        if stage['status']!='execution_completed':
            break  # Preserve uncertain writes; no automatic replay or next email.
    usage = route_usage(folder, manifest['stages'])
    if usage is not None:
        save(folder/'usage.json', usage)
    manifest.update(status='execution_completed' if len(manifest['stages'])==len(fixture['mails']) and
                    all(s['status']=='execution_completed' for s in manifest['stages']) else 'failed_incomplete',
        processing_elapsed_seconds=round(sum(s['elapsed_seconds'] for s in manifest['stages']),3),
        equivalent_work_verified=False)
    save(folder/'manifest.json',manifest)
    return manifest


def workload_run(campaign,fixture,image,clock,timeout,starting_states,efforts=None,routes=('reference','candidate')):
    result=[]
    for route in routes:
        result.append(route_run(campaign,fixture,route,campaign/(route+'-source'),
                      campaign/'candidate-source',image,clock,timeout,starting_states,
                      (efforts or {}).get(route,'medium')))
    save(campaign/fixture['scenario']/'execution-summary.json',{
        'routes':result,'equivalent_work_verified':False,'manual_semantic_audit_required':True})
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true',required=True)
    parser.add_argument('--agent-image',required=True)
    parser.add_argument('--scenarios',nargs='+',choices=SCENARIOS,default=list(RETAINED_SCENARIOS))
    parser.add_argument('--workers',type=int,choices=[1,2,3],default=3)
    parser.add_argument('--routes',nargs='+',choices=['reference','candidate'],default=['reference','candidate'])
    parser.add_argument('--stage-limit',action='append',default=[],metavar='SCENARIO=COUNT',
                        help='Admit only this original email prefix; preserve the full fixture hash and scope separately')
    parser.add_argument('--timeout-seconds',type=int,default=3600)
    parser.add_argument('--reference',default=REFERENCE,help='Explicit local reference commit; default historical solo baseline')
    parser.add_argument('--reference-effort',choices=['medium','low'],default='medium')
    parser.add_argument('--candidate-effort',choices=['medium','low'],default='medium')
    args=parser.parse_args()
    if len(set(args.scenarios))!=len(args.scenarios) or len(set(args.routes))!=len(args.routes) or not 60<=args.timeout_seconds<=7200:
        parser.error('Unique scenarios and bounded timeout required')
    limits={}
    for item in args.stage_limit:
        try:
            name,count=item.split('=',1);count=int(count)
        except ValueError:
            parser.error('Stage limit must be SCENARIO=positive COUNT')
        if name not in args.scenarios or name in limits or count<1:
            parser.error('Stage limits require unique selected scenarios and positive counts')
        limits[name]=count
    campaign=ROOT/'runtime'/('goal-workloads-'+secrets.token_hex(8));campaign.mkdir(mode=0o700)
    current=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    reference=subprocess.check_output(['git','rev-parse',args.reference+'^{commit}'],cwd=ROOT,text=True).strip()
    if 'reference' in args.routes:freeze(reference,campaign/'reference-source')
    freeze(current,campaign/'candidate-source')
    fixtures=[]
    for name in args.scenarios:
        value=load_source_workload(name)
        for mail in value['mails']:checked_sources(mail)
        value['fixture_sha256']=hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        save(campaign/'sources'/(name+'.json'),value)
        count=limits.get(name,len(value['mails']))
        if count>len(value['mails']):parser.error('Stage limit exceeds original journey')
        value=dict(value,original_stage_count=len(value['mails']),mails=value['mails'][:count])
        fixtures.append(value)
    image=docker.from_env().images.get(args.agent_image).id
    clock=preparation_context()
    efforts={'reference':args.reference_effort,'candidate':args.candidate_effort}
    report={'reference':reference,'candidate':current,'agent_image':image,'clock':clock,
        'profiles':{route:{'model':'gpt-6.1-sol','reasoning_effort':effort} for route,effort in efforts.items()},
        'workers':args.workers,'routes':args.routes,'timeout_seconds':args.timeout_seconds,'started_at':time.time(),
        'admitted_scopes':{f['scenario']:{'original_stages':f['original_stage_count'],'admitted_stages':len(f['mails'])} for f in fixtures},
        'source_fixture_hashes':{f['scenario']:f['fixture_sha256'] for f in fixtures},
        'status':'running','equivalent_work_verified':False,'completed_scenarios':{},'failures':{}}
    save(campaign/'campaign.json',report);print('Campaign '+str(campaign),flush=True)
    starting_states={}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks={pool.submit(workload_run,campaign,f,image,clock,args.timeout_seconds,starting_states,efforts,args.routes):f['scenario'] for f in fixtures}
        for task in as_completed(tasks):
            name=tasks[task]
            try:report['completed_scenarios'][name]=task.result()
            except Exception as exc:
                # Avoid retaining credential-bearing transport exception bodies in public output.
                report['failures'][name]={'type':type(exc).__name__,'next_action':'Inspect retained private route/stage/native receipts; never replay an uncertain mutation.'}
                import traceback
                from eisledger.odoo import sanitized_bootstrap_diagnostic
                _,diagnostic=sanitized_bootstrap_diagnostic(traceback.format_exc().encode())
                save(campaign/name/'controller-error.json',{'type':type(exc).__name__,'diagnostic':diagnostic})
                print(json.dumps({'scenario':name,'state':'controller_failed','error_type':type(exc).__name__}),flush=True)
            save(campaign/'campaign.json',report)
    report.update(status='execution_finished_audit_required',finished_at=time.time())
    save(campaign/'campaign.json',report)


if __name__=='__main__':
    main()
