import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,listEvents,getEvent,eventAttempts} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {fixture as invoiceFixture} from './email_fixture.mjs';
import {documents,makeRpc,makeJev} from './payroll_fixture.mjs';
import {digest} from './document_intake.mjs';
const mailFixtures=readFileSync(new URL('../../experiments/jev/fixtures/cases.jsonl',import.meta.url),'utf8').trim().split('\n').map(JSON.parse).filter(x=>x.task==='email');
const events=(r,k)=>listEvents(r,{kind:k,limit:1000});
function finalAdapter(registry,log){return async({snapshot})=>{
 assert.equal(registry.get("SELECT count(*) n FROM domain_events WHERE claim IS NOT NULL AND kind!='correspondence.requested'").n,0);
 assert.equal(registry.get("SELECT count(*) n FROM domain_events WHERE bucket='ready' AND kind NOT LIKE 'correspondence.%'").n,0);
 assert.ok(events(registry,'vault.settled').some(e=>e.tags.run_id===snapshot.jobId));log.push(snapshot);
 return {outcome:'drafted',subject:'Fixture reply',body:'Recorded scenario draft, no delivery.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};
};}
test('existing French bookkeeping email: persistent invoice, later bank email, vault, final retry and no duplicate writes',async t=>{
 const f=invoiceFixture(t),drafts=[];let fail=false;
 f.job.message.body=mailFixtures.find(x=>x.id==='email-books-fr').input.text;writeFileSync(f.jobPath,JSON.stringify(f.job));
 const draftReply=async args=>{if(fail)throw Error('Injected draft outage');return finalAdapter(f.registry,drafts)(args);};
 let result=await runTenantJob({...f,draftReply});assert.ok(result.replyPath);
 const old=events(f.registry,'invoice.reconciliation')[0];assert.equal(old.bucket,'replayable');const immutable=JSON.stringify([old.content,old.tags,old.dependencies]);
 f.reopen();f.bankEmail();fail=true;result=await runTenantJob({...f,draftReply});
 assert.equal(getEvent(f.registry,old.id).bucket,'finalized');assert.equal(JSON.stringify([getEvent(f.registry,old.id).content,getEvent(f.registry,old.id).tags,getEvent(f.registry,old.id).dependencies]),immutable);
 assert.equal(events(f.registry,'payments.updated').length,1);assert.equal(result.replyPath,null);assert.ok(result.snapshot.resolvedEarlier.length);
 const writes=f.calls.filter(c=>['create','action_post','eisledger_reconcile_selected'].includes(c.method)).length;
 f.reopen();fail=false;result=await runTenantJob({...f,draftReply});assert.ok(result.replyPath);
 assert.equal(f.calls.filter(c=>['create','action_post','eisledger_reconcile_selected'].includes(c.method)).length,writes);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 assert.equal(events(f.registry,'bank.unmatched_finding').at(-1).content.findings.length,0);
});

test('existing payroll email and prepared source scenario: attachment fan-out, missing-card replay after reopen, vault and final',async t=>{
 const root=mkdtempSync(join(tmpdir(),'payroll-email-')),workspace=join(root,'workspace');mkdirSync(workspace);
 const options={path:join(workspace,'registry.sqlite'),tenantId:'t1',ledgerId:'mock',companyId:1};let registry=new Registry(options);
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const native=makeRpc(),jev=makeJev(),drafts=[];let active=0,peak=0;
 const rpc=async(model,method,...args)=>{
  if(['account.move','account.bank.statement.line'].includes(model)&&method==='search_read')return [];
  return native.rpc(model,method,...args);
 };
 const ask=async(packet,options)=>{
  active++;peak=Math.max(peak,active);await new Promise(resolve=>setTimeout(resolve,2));
  try{
   if(options.node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
   if(options.node.startsWith('document.')){
    const d=documents.find(d=>d.text===packet.state.source.text);assert.ok(d);
    const fixed={kind:d.kind,companyRole:'employer',category:'payroll_social',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
    return {answers:Object.fromEntries(Object.entries(packet.questions).map(([k,q])=>{assert.ok(k in fixed&&fixed[k] in q.criteria,k);return [k,{choice:fixed[k],confidence:1,probabilities:{[fixed[k]]:1}}];}))};
   }
   return await jev.ask(packet,options);
  }finally{active--;}
 };
 async function run(id,sources){
  const dir=join(root,id);mkdirSync(join(dir,'document-extraction'),{recursive:true});const rows=[],attachments=[];
  for(const d of sources){
   const rel=`inbox/${id}/${d.kind}.txt`;mkdirSync(join(workspace,'inbox',id),{recursive:true});writeFileSync(join(workspace,rel),d.text);
   const path=join(dir,'document-extraction',`${d.kind}.txt`);writeFileSync(path,d.text);
   attachments.push({filename:`${d.kind}.txt`,stored_path:rel,sha256:digest(d.text),size:Buffer.byteLength(d.text),content_type:'text/plain'});
   rows.push({source_path:rel,sha256:digest(d.text),status:'processed',warnings:[],page_count:0,page_images:[],ocr_text_paths:[],embedded_text_path:path,detected_content_type:'text/plain',visual_review_status:'not_applicable'});
  }
  const job={id,tenant:{id:'t1'},message:{external_message_id:`<${id}@scenario.invalid>`,subject:'Payroll',body:mailFixtures.find(x=>x.id==='email-payroll-en').input.text,attachments}};
  const jobPath=join(dir,'job.json');writeFileSync(jobPath,JSON.stringify(job));writeFileSync(join(dir,'document-extraction.json'),JSON.stringify({version:2,attachments:rows}));
  return runTenantJob({registry,workspace,jobPath,company:{name:'TestCo SARL'},rpc,ask,draftReply:finalAdapter(registry,drafts)});
 }
 let result=await run('before-card',documents.filter(d=>d.kind!=='tax_card'));assert.ok(result.replyPath);
 const pending=events(registry,'payroll.employee_recorded')[0];assert.ok(pending,JSON.stringify(result.snapshot.internalBlockers));assert.equal(pending.bucket,'replayable',JSON.stringify(pending));
 const tags=JSON.stringify(pending.tags),attempts=eventAttempts(registry,pending.id).length;
 registry.close();registry=new Registry(options);result=await run('with-card',documents.filter(d=>d.kind==='tax_card'));
 assert.ok(result.replyPath);assert.ok(!result.snapshot.internalBlockers.some(b=>b.reason==='request_requires_supported_accounting_path'),JSON.stringify(result.snapshot.internalBlockers));assert.equal(getEvent(registry,pending.id).bucket,'finalized',JSON.stringify(result.snapshot.internalBlockers));assert.equal(JSON.stringify(getEvent(registry,pending.id).tags),tags);
 assert.ok(eventAttempts(registry,pending.id).length>attempts);assert.equal(events(registry,'payroll.prepared').length,1,JSON.stringify(registry.all("SELECT kind,reason,detail FROM domain_events WHERE bucket='failed'")));
 assert.equal(events(registry,'vault.payroll_export').length,1);assert.equal(events(registry,'document.archived').length,5);
 assert.ok(peak>=2);assert.equal(drafts.length,2);assert.equal(native.calls.filter(([m,method])=>m==='hr.payslip'&&method==='create').length,1);
});

test('prepared POS email runs sale handlers, parks missing settlement, then vault and final without repeating native writes',async t=>{
 const {fixture}=await import('./pos_email_fixture.mjs');const f=fixture(t),drafts=[],calls=[];
 const rpc=async(model,method,...args)=>{calls.push([model,method]);if(model==='account.bank.statement.line'&&method==='search_read')return [];return f.rpc(model,method,...args);};
 const run=()=>runTenantJob({...f,rpc,draftReply:finalAdapter(f.registry,drafts)});
 let result=await run();assert.ok(result.replyPath);assert.equal(events(f.registry,'pos_receipt.posted').length,1);
 const settlement=events(f.registry,'pos_receipt.settlement')[0];assert.equal(settlement.bucket,'replayable');
 assert.equal(events(f.registry,'vault.settled').length,1);assert.equal(events(f.registry,'correspondence.drafted').length,1);
 const count=calls.length;result=await run();assert.ok(result.replyPath);assert.equal(calls.length,count);assert.equal(drafts.length,1);
 assert.equal(calls.filter(([m,x])=>m==='account.move'&&x==='create').length,1);
});

test('Monday unmatched bank line, Tuesday invoice resolves it but vault refresh fails: no stale client request',async t=>{
 const f=invoiceFixture(t),drafts=[];
 const originalJob=readFileSync(f.jobPath,'utf8'),manifestPath=join(f.jobPath,'..','document-extraction.json'),originalManifest=readFileSync(manifestPath,'utf8');
 f.bankEmail();let result=await runTenantJob({...f,draftReply:finalAdapter(f.registry,drafts)});
 assert.equal(result.snapshot.unmatchedFinding.findings.length,1);assert.equal(result.snapshot.clientRequests.length,1);
 const old=events(f.registry,'bank.unmatched_finding')[0];f.reopen();
 const job=JSON.parse(originalJob);job.id='tuesday-invoice';job.message.external_message_id='<tuesday@scenario.invalid>';writeFileSync(f.jobPath,JSON.stringify(job));writeFileSync(manifestPath,originalManifest);
 const rpc=async(model,method,args,kwargs)=>{
  if(model==='account.bank.statement.line'&&method==='search_read'&&kwargs?.fields?.includes('eisledger_import_key')&&kwargs?.order==='id'&&kwargs?.limit===200)throw Error('Injected vault refresh outage');
  return f.rpc(model,method,args,kwargs);
 };
 result=await runTenantJob({...f,rpc,draftReply:finalAdapter(f.registry,drafts)});
 assert.ok(result.replyPath);assert.equal(events(f.registry,'invoice.reconciled').length,1,JSON.stringify(f.registry.all("SELECT kind,reason,detail FROM domain_events WHERE bucket IN ('failed','replayable')")));
 assert.equal(events(f.registry,'vault.unmatched_review').at(-1).bucket,'failed');
 assert.equal(result.snapshot.unmatchedFinding,null);assert.equal(result.snapshot.clientRequests.length,0);
 assert.equal(getEvent(f.registry,old.id).content.findings.length,1,'immutable history remains');
});

test('spam email with an attachment finalizes without classification, accounting or drafting',async t=>{
 const f=invoiceFixture(t);let drafts=0;
 const ask=async(packet,{node})=>{assert.equal(node,'mail.routing.v1');return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='spam'?1:0}]))};};
 const result=await runTenantJob({...f,ask,draftReply:async()=>{drafts++;throw Error('Must not draft spam');}});
 assert.equal(result.snapshot.delivery,'suppress_spam');assert.ok(result.replyPath);assert.equal(result.reply.outcome,'suppressed');assert.equal(drafts,0);
 assert.equal(events(f.registry,'document.received').length,0);assert.equal(events(f.registry,'invoice.received').length,0);
 assert.equal(events(f.registry,'email.spam').length,1);
});
