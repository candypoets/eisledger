import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import {Registry,listEvents,upsertEvent} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {eventCatalog} from './event_catalog.mjs';
const digest=x=>createHash('sha256').update(x).digest('hex');
function fixture(t){
 const root=mkdtempSync(join(tmpdir(),'event-phases-')),workspace=join(root,'workspace');mkdirSync(workspace);
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'tenant',ledgerId:'mock',companyId:1});
 const jobPath=join(root,'job.json'),job={id:'run-one',tenant:{id:'tenant'},message:{external_message_id:'<one@test>',subject:'Status',body:'Please provide an update.',attachments:[]}};
 const setJob=()=>{writeFileSync(jobPath,JSON.stringify(job));writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:[]}));};setJob();
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 let bankLines=[],ledger=[],drafts=0,failDraft=false;const calls=[];
 const xml='<Draft/>',pdf=Buffer.from('%PDF-native-test');
 const rpc=async(model,method,args=[],kwargs={})=>{
  calls.push([model,method,args]);
  if(model==='res.company'&&method==='read')return [{}];
  if(model==='account.bank.statement.line'&&method==='search_read')return bankLines;
  if(model==='account.move'&&method==='search_read')return ledger;
  if(model==='lu.vat.declaration'){
   if(method==='read')return [{id:17,company_id:[1,'Example'],period_start:'2025-01-01',period_end:'2025-03-31',state:'draft',filing_version_id:[20,'Draft'],generation_exceptions:false}];
   if(method==='search_read')return [{id:17,name:'Draft Q1',period_start:'2025-01-01',period_end:'2025-03-31'}];
   if(['action_prepare_review','action_generate_review_pdf','action_compute','action_generate_xml','action_generate_pdf'].includes(method))return true;
  }
  if(model==='ecdf.filing.version'&&method==='read')return [{id:20,company_id:[1,'Example'],source_model:'lu.vat.declaration',source_id:17,xml_content:false,xml_sha256:digest(''),pdf_file:pdf.toString('base64'),pdf_sha256:digest(pdf)}];
  throw Error(`Unexpected mock RPC ${model}.${method}`);
 };
 const ask=async(packet,{node}={})=>{
  if(node==='bank.unmatched_source_context.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'NONE',confidence:1}]))};
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='spam'&&job.spam?1:k==='accountingQuestion'&&!job.spam?1:0}]))};
  if(node==='vault.filing_inputs.v2')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'NONE'}]))};
  if(node==='vault.scope.v1')return {answers:{scope:{choice:'id_17'}}};
  throw Error(`Unexpected model task ${node}`);
 };
 const draftReply=async({snapshot})=>{
  drafts++;assert.equal(listEvents(registry,{kind:'vault.settled'}).at(-1).bucket,'finalized');
  assert.ok(listEvents(registry,{kind:'accounting.settled'}).every(e=>e.bucket==='finalized'));
  if(failDraft)throw Error('Synthetic provider unavailable');
  return {outcome:'drafted',subject:'Update',body:'Your current work is ready for review.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};
 };
 const run=extra=>runTenantJob({registry,workspace,jobPath,company:{name:'Example'},rpc,ask,draftReply,...extra});
 return {registry,workspace,job,jobPath,setJob,run,calls,get drafts(){return drafts;},set failDraft(x){failDraft=x;},set bankLines(x){bankLines=x;},set ledger(x){ledger=x;}};
}
test('runner settles accounting then vault once, final handler persists reply and retries independently',async t=>{
 const f=fixture(t);f.failDraft=true;
 let result=await f.run();
 assert.equal(result.execution.complete,true);assert.equal(result.replyPath,null);
 const firstAccounting=f.registry.all("SELECT id FROM event_attempts WHERE event_id IN (SELECT id FROM domain_events WHERE kind='email.received')").length;
 const reads=f.calls.length;f.failDraft=false;result=await f.run();
 assert.equal(f.drafts,2);assert.equal(f.calls.length,reads);
 assert.equal(f.registry.all("SELECT id FROM event_attempts WHERE event_id IN (SELECT id FROM domain_events WHERE kind='email.received')").length,firstAccounting);
 assert.equal(listEvents(f.registry,{kind:'accounting.settled'}).length,1);assert.equal(listEvents(f.registry,{kind:'vault.settled'}).length,1);
 assert.deepEqual(JSON.parse(readFileSync(result.replyPath)),result.reply);
 assert.ok(listEvents(f.registry,{kind:'correspondence.requested'}).every(e=>e.result===null));
 await f.run();assert.equal(f.drafts,2);
});
test('dispatch exhaustion is incomplete and never emits accounting.settled or drafts',async t=>{
 const f=fixture(t),result=await f.run({maxDispatches:1});
 assert.equal(result.execution.complete,false);assert.equal(result.execution.stopped,'max_dispatches');
 assert.equal(listEvents(f.registry,{kind:'accounting.settled'}).length,0);assert.equal(f.drafts,0);assert.equal(result.replyPath,null);
 const resumed=await f.run();assert.equal(resumed.execution.complete,true);assert.ok(resumed.replyPath);
});
test('spam keeps no-reply policy without invoking Codex',async t=>{
 const f=fixture(t);f.job.spam=true;f.setJob();const result=await f.run();
 assert.equal(result.snapshot.delivery,'suppress_spam');assert.equal(f.drafts,0);assert.equal(result.reply.outcome,'suppressed');
});
test('vault finding refreshes across emails without retaining resolved client requests',async t=>{
 const f=fixture(t);f.bankLines=[{id:9,date:'2025-01-02',amount:17,payment_ref:'FEE OR PAYMENT',journal_id:[3,'Bank'],statement_id:[4,'Jan'],eisledger_import_key:'source-row'}];
 let result=await f.run();assert.equal(result.snapshot.clientRequests.length,1);assert.equal(result.snapshot.unmatchedFinding.findings[0].amount,17);
 const original=listEvents(f.registry,{kind:'bank.unmatched_finding'})[0];
 f.bankLines=[];f.job.id='run-two';f.job.message.external_message_id='<two@test>';f.setJob();result=await f.run();
 assert.equal(result.snapshot.clientRequests.length,0);assert.deepEqual(result.snapshot.unmatchedFinding.findings,[]);
 assert.equal(listEvents(f.registry,{kind:'bank.unmatched_finding'}).length,2);assert.equal(original.content.findings.length,1);
});
test('relevant native VAT artifacts refresh only when the ledger fingerprint changes',async t=>{
 const f=fixture(t);f.job.vault_requests=[{kind:'vat',id:17}];f.setJob();
 let result=await f.run();assert.equal(result.snapshot.accounting.artifacts.length,1,JSON.stringify(result.snapshot.internalBlockers));
 assert.equal(f.calls.filter(([,m])=>m==='action_prepare_review').length,1);
 const original=listEvents(f.registry,{kind:'vault.report_requested'})[0];
 f.job.id='run-two';f.job.message.external_message_id='<two@test>';f.setJob();result=await f.run();
 assert.equal(f.calls.filter(([,m])=>m==='action_prepare_review').length,1);assert.equal(listEvents(f.registry,{kind:'vault.report_requested'}).length,1);
 assert.equal(listEvents(f.registry,{kind:'vault.report_requested'})[0].tags.run_id,original.tags.run_id);
 f.ledger=[{id:7,write_date:'2025-02-01 10:00:00',state:'posted'}];f.job.id='run-three';f.job.message.external_message_id='<three@test>';f.setJob();result=await f.run();
 assert.equal(f.calls.filter(([,m])=>m==='action_prepare_review').length,2);assert.equal(listEvents(f.registry,{kind:'vault.report_requested'}).length,2);
 assert.equal(result.snapshot.accounting.artifacts.length,1);
});
test('vault ledger-work handoff drains accounting before final correspondence without second accounting.settled',async t=>{
 const f=fixture(t);
 f.registry.createCase({caseId:'missing-source',workflow:'accounting-invoice',version:'1',data:{}});
 upsertEvent(f.registry,{id:'ledger-handoff',kind:'vault.ledger_work_required',caseId:'missing-source',content:{kind:'invoice.received',content:{documentId:'unavailable'},evidence:[{source:'test-source'}]},dependencies:[],tags:{run_id:'run-one'}},{catalog:eventCatalog});
 const result=await f.run();
 assert.equal(result.execution.complete,true);assert.ok(result.execution.vault.some(pass=>pass.stopped==='phase_handoff'));
 assert.equal(listEvents(f.registry,{kind:'accounting.settled'}).length,1);
 const attempted=listEvents(f.registry,{kind:'invoice.received'})[0];assert.equal(attempted.bucket,'replayable');
 assert.equal(attempted.reason,'accounting_source_unavailable');
 assert.ok(result.replyPath);
});

 test('fresh account requests missing dates only after inspecting source evidence',async t=>{
 const f=fixture(t);f.job.vault_requests=[{kind:'year_end'}];f.setJob();
 const result=await f.run({ask:async(packet,{node})=>({answers:node==='vault.scope.create.v1'?{period:{choice:'NONE'},comparative:{choice:'NONE'}}:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingQuestion'?1:0}]))}),rpc:async(model,method)=>{
  if(method==='search_read')return [];
  throw Error(`Unexpected ${model}.${method}`);
 }});
 assert.equal(result.execution.complete,true);
 assert.equal(result.snapshot.clientRequests.length,1);
 assert.ok(listEvents(f.registry,{kind:'vault.scope_requested'}).some(e=>e.reason==='report_period_required'&&e.bucket==='replayable'));
 assert.equal(f.drafts,1);
});

test('evidenced new annual scope reaches native create and compute through production handlers',async t=>{
 const f=fixture(t);f.job.message.body='Prepare accounts for 1 January to 31 December 2025.';f.job.vault_requests=[{kind:'year_end'}];f.setJob();
 let created,computed=0;
 const result=await f.run({ask:async(packet,{node})=>({answers:node==='vault.scope.create.v1'?{period:{choice:'period_0'},comparative:{choice:'NONE'}}:node==='vault.annual_inputs.v2'?{average_staff:{choice:'NONE'},eligibility:{choice:'NONE'}}:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingQuestion'?1:0}]))}),rpc:async(model,method,args)=>{
  if(method==='search_read')return [];
  if(model==='lu.annual.accounts'){
   if(method==='create'){created=args[0];return 71;}
   if(method==='read')return [{id:71,company_id:[1,'Example'],period_start:'2025-01-01',period_end:'2025-12-31',state:'draft',average_staff_confirmed:true,small_entity_confirmed:true,xml_source_evidence_json:'retained evidence'}];
   if(method==='action_prepare_review'){computed++;return true;}
   if(method==='action_generate_review_pdfs')throw Error('Synthetic renderer unavailable');
  }
  throw Error(`Unexpected ${model}.${method}`);
 }});
 assert.equal(created.period_start,'2025-01-01');assert.equal(created.period_end,'2025-12-31');assert.equal(computed,1);
 assert.equal(result.snapshot.clientRequests.length,0);
 assert.ok(listEvents(f.registry,{kind:'vault.report_requested'}).some(e=>e.bucket==='finalized'));
 assert.ok(listEvents(f.registry,{kind:'vault.report_computed'}).some(e=>e.bucket==='failed'));
 assert.equal(f.drafts,1);
});

test('annual average from native workforce evidence is saved even while eligibility remains pending',async t=>{
 const f=fixture(t);f.job.vault_requests=[{kind:'year_end',values:{period_start:'2025-01-01',period_end:'2025-12-31'}}];f.setJob();
 let native={id:71,company_id:[1,'Example'],period_start:'2025-01-01',period_end:'2025-12-31',state:'draft',average_staff_confirmed:false,small_entity_confirmed:false};
 const result=await f.run({ask:async(packet,{node})=>({answers:node==='vault.annual_inputs.v2'?{average_staff:{choice:'NONE'},eligibility:{choice:'NONE'}}:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingQuestion'?1:0}]))}),rpc:async(model,method,args)=>{
  if(model==='eisledger.workforce.evidence'){
   assert.ok(args[0].some(([key,op,value])=>key==='metric'&&value==='annual_average'));
   assert.ok(args[0].some(([key,op,value])=>key==='period_start'&&value==='2025-01-01'));
   return [{id:9,value:2.5,source_reference:'archive/annual-workforce.pdf',source_sha256:'a'.repeat(64)}];
  }
  if(method==='search_read')return [];
  if(model==='lu.annual.accounts'){
   if(method==='create')return 71;
   if(method==='read')return [native];
   if(method==='write'){native={...native,...args[1]};return true;}
  }
  throw Error(`Unexpected ${model}.${method}`);
 }});
 assert.equal(native.average_staff,2.5);assert.equal(native.average_staff_confirmed,true);
 assert.ok(JSON.parse(native.xml_source_evidence_json).some(e=>e.sha256==='a'.repeat(64)));
 assert.ok(result.snapshot.clientRequests.some(r=>r.request.includes('eligibility')));
 assert.ok(!result.snapshot.clientRequests.some(r=>r.request.includes('average staff')));
});

test('actual vault review keeps an explicit bank fee out of missing-invoice requests',async t=>{
 const f=fixture(t);f.bankLines=[{id:9,date:'2025-03-01',amount:-12.5,payment_ref:'Monthly bank account maintenance fee',currency_id:[1,'EUR']}];
 const result=await f.run({ask:async(packet,{node})=>{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingQuestion'?1:0}]))};
  assert.equal(node,'bank.unmatched_source_context.v1');
  return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:k.endsWith('_nature')?'bank_fee':'NONE',confidence:1}]))};
 }});
 assert.equal(result.snapshot.clientRequests.length,0);
 assert.equal(result.snapshot.unmatchedFinding.findings[0].evidenceStatus,'statement_identifies_fee');
 assert.ok(result.snapshot.internalBlockers.some(b=>b.reason==='unmatched_bank_accounting_followup'));
 assert.ok(!f.calls.some(([,method])=>method.includes('reconcile')||method==='create'||method==='write'));
 assert.ok(result.replyPath);
});

test('retrying one immutable email accepts fresh verified company enrichment without changing its envelope',async t=>{
 const f=fixture(t);await f.run();
 const before=listEvents(f.registry,{kind:'email.received'})[0];
 await f.run({company:{name:'Example',vat:'LU12345678'}});
 const after=listEvents(f.registry,{kind:'email.received'})[0];
 assert.deepEqual(after.content,before.content);assert.deepEqual(after.tags,before.tags);
 assert.equal(listEvents(f.registry,{kind:'tenant.context_verified'}).length,2);
 f.job.message.body='A changed message with the same identity';f.setJob();
 await assert.rejects(f.run(),/Message identity reused with changed content/);
});
