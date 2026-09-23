import {createAccountingInterpreter} from '../../../packages/tenant-workflows/account_interpreter.mjs';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
// Explicit disposable integration probe of the CURRENT event engine. No old flow driver.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync,appendFileSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {Registry} from '../../../packages/workflow-runtime/index.mjs';
import {runTenantJob} from '../../../packages/tenant-workflows/engine.mjs';
import {createJobJev} from '../../../packages/tenant-workflows/run.mjs';
import {tenantRpc} from '../../../packages/tenant-workflows/accounting_rpc.mjs';
const config=JSON.parse(readFileSync(process.argv[2]));
assert.equal(config.probe,'disposable-event-scenario/v1');
const out=config.out;mkdirSync(join(out,'jev'),{recursive:true});
const registry=new Registry({path:join(config.workspace,'internal/workflows/registry.sqlite'),...config.identity});
// A multi-month batch must not share the tiny smoke-test envelope. This is
// trusted lab policy, not a source-controlled request to increase its budget.
const attachmentCount=JSON.parse(readFileSync(config.jobPath)).message.attachments.length;
const limits={maxCalls:Math.min(3000,Math.max(300,attachmentCount*60)),maxSpend:Math.min(10,Math.max(1,attachmentCount*.15)),retryPolicy:{maxRetries:3}};
const evaluator=createJobJev({out:join(out,'jev'),limits});
let active=0,peak=0,drafts=0;const audit={append:event=>appendFileSync(join(out,'rpc.jsonl'),JSON.stringify(event)+'\n',{mode:0o600})};
const rpc=config.mockOdoo?async(model,method,args=[],kwargs={})=>{
 audit.append({event:'mock_rpc',model,method,args,kwargs});
 if(model==='ir.config_parameter'&&method==='get_param')return config.identity.ledgerId;
 if(model==='res.company'&&method==='read')return [{...config.company,id:1,currency_id:[1,'EUR'],partner_id:[1,config.company.name]}];
 if(model==='res.currency'&&method==='search_read')return [{id:1,name:'EUR'}];
 if(method==='search_read'||method==='search')return [];
 if(method==='fields_get')return {};
 throw Error('Offline Odoo transport has no fixture for '+model+'.'+method);
}:tenantRpc({identity:config.identity,audit});
assert.equal(await rpc('ir.config_parameter','get_param',['database.uuid']),config.identity.ledgerId);
const ask=async(...args)=>{active++;peak=Math.max(peak,active);try{return await evaluator.ask(...args);}finally{active--;}};
const interpretations=config.liveCorrespondence&&!config.mockOdoo?createAccountingInterpreter({out:join(out,'account-interpretation'),executable:config.codexExecutable??'codex'}):null;
try{
 const result=await runTenantJob({...config,registry,rpc,ask,interpretAccount:interpretations?.account,interpretTax:interpretations?.tax,draftReply:async({snapshot})=>{
  drafts++;assert.equal(active,0);assert.equal(interpretations?.budget.inFlight??0,0);
  if(interpretations){const b=interpretations.budget;assert.equal(b.calls,b.selected+b.unresolved+b.failed);}
  assert.equal(registry.get("SELECT count(*) n FROM domain_events WHERE bucket='ready' AND kind NOT LIKE 'correspondence.%'").n,0);
  assert.equal(registry.get("SELECT count(*) n FROM domain_events WHERE claim IS NOT NULL AND kind NOT LIKE 'correspondence.%'").n,0);
  assert.ok(registry.get("SELECT id FROM domain_events WHERE kind='vault.settled' AND json_extract(tags,'$.run_id')=?",snapshot.jobId));
  if(config.liveCorrespondence){
   const inputPath=join(out,'correspondence-provider.json'),outputPath=join(out,'correspondence-provider-reply.json');
   const job=JSON.parse(readFileSync(config.jobPath,'utf8'));
   writeFileSync(inputPath,JSON.stringify({snapshot,job,workspace:config.workspace,jobPath:config.jobPath,outputPath}),{mode:0o600});
   const env={...process.env};
   // Volta strips its shim directories when starting Node. Restore the host-
   // resolved Codex directory only for the correspondence subprocess.
   if(config.codexExecutable)env.PATH=dirname(config.codexExecutable)+':'+env.PATH;
   for(const key of ['TYPESAFE_API_KEY','EISLEDGER_TYPESAFE_KEY_FILE','EISLEDGER_ODOO_SECRET'])delete env[key];
   await promisify(execFile)(process.env.EISLEDGER_PYTHON??'python3',['-m','eisledger.correspondence_provider',inputPath],{env,timeout:660000,maxBuffer:1024*1024});
   return JSON.parse(readFileSync(outputPath,'utf8'));
  }
  return {outcome:'drafted',subject:'Offline probe draft',body:'Synthetic draft adapter; not sent. See persisted findings.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};
 }});
 const evidence={...result,probe:{jev:'live TypeSafe',odoo:config.mockOdoo?'empty native-context mock; mutations unsupported':'fresh disposable native database',correspondence:config.liveCorrespondence?'live Codex gpt-6-sol; production provider and final handler; no delivery':'deterministic mock, persisted by production final handler; no delivery',handlerConcurrency:config.concurrency??8,peakParallelJev:peak,drafts,budget:evaluator.budget,accountInterpretations:interpretations?.budget??null},
  attempts:registry.all('SELECT event_id,actor,outcome,reason,started_at,finished_at FROM event_attempts'),
  kinds:registry.all('SELECT kind,bucket,count(*) count FROM domain_events GROUP BY kind,bucket')};
 writeFileSync(join(out,'result.json'),JSON.stringify(evidence,null,2),{mode:0o600});
 console.log(JSON.stringify({complete:result.execution.complete,reply:Boolean(result.replyPath),peakParallelJev:peak,budget:evaluator.budget,kinds:evidence.kinds,blockers:result.snapshot.internalBlockers}));
 assert.equal(result.execution.complete,true);assert.ok(result.replyPath);
}finally{registry.close();}
