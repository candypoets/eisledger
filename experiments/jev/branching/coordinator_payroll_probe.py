"""Synthetic-only email-entry probe. Called by an isolated disposable controller."""
import hashlib,json,os,shutil,subprocess,sys,time,dataclasses
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'src'))
from eisledger.document_extract import prepare_document_inputs
from eisledger.odoo import OdooClient,OdooCredentials
from eisledger import tenant_workflow
from eisledger.agent_runner import _validate_codex_result,verify_payroll_result_against_odoo

manifest=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True)
m=json.loads(manifest.read_text())
assert m['phase']=='ready' and m['createdBy']=='jev-branching-lab'
workspace=Path(m['workspace'])
fixture=json.loads((ROOT/'experiments/jev/runs/mapping-frozen-v5/fixtures.json').read_text())[0]
metadata=json.loads((ROOT/'experiments/jev/runs/mapping-frozen-v5/metadata.json').read_text())
sources=[s for s in fixture['sources'] if s['view']=='ocr']
source_root=Path('/srv/eisledger-test/tenants/tnt_62ba41ea504158d0a20f/workspace')
attachments=[]
for s in sources:
    rel=Path(s['sourcePath']);assert rel.parts[0]=='inbox' and '..' not in rel.parts
    data=(source_root/rel).read_bytes();assert hashlib.sha256(data).hexdigest()==s['sourceSha256']
    dest=workspace/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    attachments.append({'filename':rel.name,'stored_path':str(rel),'sha256':s['sourceSha256'],'size':len(data),'content_type':'application/pdf'})
job={'id':'synthetic-coordinator-payroll','tenant':{'id':m['tenant'],'odoo_database':m['database'],'odoo_provisioner':'live'},
     'message':{'external_message_id':metadata['message']['id'],'received_at':metadata['message']['receivedAt'],'subject':'Prepare payroll from the attached sources',
                'body':'Please prepare the payroll for the employee and period specified in the attached documents, and record the supported accounting entries. Tell us what remains missing.','attachments':attachments}}
job_path=out/'job.json';job_path.write_text(json.dumps(job))
local_ocr=ROOT/'experiments/jev/local-ocr/root'
if (local_ocr/'usr/bin/tesseract').is_file():
    os.environ['PATH']=str(local_ocr/'usr/bin')+':'+os.environ['PATH']
    os.environ['LD_LIBRARY_PATH']=str(local_ocr/'usr/lib/x86_64-linux-gnu')
    os.environ['TESSDATA_PREFIX']=str(local_ocr/'usr/share/tesseract-ocr/5/tessdata')
    os.environ['OMP_THREAD_LIMIT']='1'
prepare_document_inputs(job,workspace,out)
client=OdooClient(OdooCredentials.from_file(Path(m['secret']),expected_tenant_id=m['tenant'],expected_database=m['database']))
company=client.execute_kw('res.company','read',[[m['companyId']],['name','vat','fiscalyear_last_day','fiscalyear_last_month']])[0]
config={'jobPath':str(job_path),'workspace':str(workspace),'liveOdoo':True,
        'company':{'name':company['name'],'vat':company['vat'],'environment':'Dedicated synthetic simulation; identities in synthetic sources refer to this sandbox, never live-client identities. No external mandate.', 'fiscalYearEnd':{'month':int(company['fiscalyear_last_month']),'day':company['fiscalyear_last_day']}},
        'identity':{'tenantId':m['tenant'],'ledgerId':client.execute_kw('ir.config_parameter','get_param',['database.uuid']),'companyId':m['companyId']},'outputPath':str(out/'result.json')}
config_path=out/'config.json';config_path.write_text(json.dumps(config))
env={**os.environ,'EISLEDGER_ODOO_SECRET':m['secret'],'EISLEDGER_TENANT_ID':m['tenant'],'EISLEDGER_ODOO_DATABASE':m['database'],'EISLEDGER_PYTHON':sys.executable}
code_files=sorted((ROOT/'packages/tenant-workflows').glob('*.mjs'))+sorted((ROOT/'packages/tenant-workflows/accounting').rglob('*.mjs'))
(out/'code-manifest.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in code_files},indent=2))
started=time.monotonic()
try:
    subprocess.run(['node','--experimental-sqlite',str(ROOT/'packages/tenant-workflows/run.mjs'),str(config_path)],env=env,check=True,cwd=ROOT)
    snapshot=json.loads((out/'result.json').read_text())['snapshot']
    # Exercise the real result builder and live payroll verifier. Only the prose
    # author is doubled; this probe must never run paid Codex or send an email.
    tenant_workflow.run_state_machine=lambda *args:snapshot
    tenant_workflow.run_correspondence=lambda *args:{'subject':'Synthetic integration test','body':'Synthetic integration validation only; no message sent.','addressed_requests':[]}
    tenant_workflow._retain_correspondence=lambda *args:None
    result=tenant_workflow.run_workflow_job(job,job_path,workspace,None)
    validated=_validate_codex_result(result)
    (out/'validated-agent-result.json').write_text(json.dumps(validated,indent=2))
    verification={'elapsedSeconds':time.monotonic()-started,'correspondent':'mock; no paid Codex or email','payrollVerified':False}
    if result['summary']['payroll_work']:
        class RecordingClient:
            def execute_kw(self,model,method,args,kwargs=None):
                response=client.execute_kw(model,method,args,kwargs)
                with (out/'verification-rpc.jsonl').open('a') as log:
                    log.write(json.dumps({'model':model,'method':method,'args':args,'kwargs':kwargs,'result':response})+'\n')
                return response
        delivery=verify_payroll_result_against_odoo(validated,RecordingClient())
        verification.update(payrollVerified=True,delivery=dataclasses.asdict(delivery))
        before=set((workspace/'internal/jev').iterdir())
        config['outputPath']=str(out/'replay-result.json');config_path.write_text(json.dumps(config))
        subprocess.run(['node','--experimental-sqlite',str(ROOT/'packages/tenant-workflows/run.mjs'),str(config_path)],env=env,check=True,cwd=ROOT)
        replay=json.loads((out/'replay-result.json').read_text())
        assert replay['budget'] is None, 'Completed replay unexpectedly dispatched Jev'
        for folder in set((workspace/'internal/jev').iterdir())-before:
            for line in (folder/'odoo.jsonl').read_text().splitlines():
                event=json.loads(line)
                if event['event']=='rpc_intent':assert event['request']['method'] in {'read','search_read','get_param','fields_get'}, 'Completed replay mutated Odoo'
        verification['completedReplay']={'jevCalls':0,'odooWrites':0,'freshProcess':True}
    (out/'verification.json').write_text(json.dumps(verification,indent=2))
finally:
    shutil.copytree(workspace/'internal',out/'retained-internal',dirs_exist_ok=True)
    if (workspace/'reports').exists():shutil.copytree(workspace/'reports',out/'reports',dirs_exist_ok=True)
    if (workspace/'archive').exists():shutil.copytree(workspace/'archive',out/'archive',dirs_exist_ok=True)
