import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,rmSync} from 'node:fs';
import * as execution from './payroll_execution.mjs';
import {tenant,companyId,documents,makeJev,makeRpc,makeWorkspace} from './payroll_fixture.mjs';
function fixture(t){const workspace=makeWorkspace();t.after(()=>rmSync(workspace,{recursive:true,force:true}));return {...makeRpc(),workspace,tenant,companyId,documents,jev:makeJev(),audit:{append(){}},save(){}};}
async function nativePeriod(f){const identity=await execution.payrollIdentity(f),employee=await execution.payrollEmployee({...f,checkpoint:identity.checkpoint}),configuration=await execution.payrollConfiguration({...f,checkpoint:employee.checkpoint});let facts=configuration.facts;for(let index=0;index<configuration.checkpoint.compiled.rpcPlan.steps.length;index++)({facts}=await execution.payrollInputOperation({...f,checkpoint:configuration.checkpoint,index,facts}));await execution.payrollPostingConfiguration(f);return execution.payrollPeriod({...f,checkpoint:configuration.checkpoint});}
test('native payslip recovery accepts verified request identity without duplicate create',async t=>{
 const f=fixture(t),period=await nativePeriod(f);
 const first=await execution.payrollPayslip({...f,...period});
 const second=await execution.payrollPayslip({...f,...period});
 assert.equal(second.slipId,first.slipId);
 assert.equal(f.calls.filter(([m,method])=>m==='hr.payslip'&&method==='create').length,1);
 await f.rpc('hr.payslip','write',[[first.slipId],{lu_paid_hours:'999'}]);
 await assert.rejects(execution.payrollPayslip({...f,...period}),/input read-back mismatch/);
 assert.equal(f.calls.filter(([m,method])=>m==='hr.payslip'&&method==='create').length,1);
});
test('native preparation is isolated from payslip creation and verifies native attempt digest',async t=>{
 const f=fixture(t),period=await nativePeriod(f),slip=await execution.payrollPayslip({...f,...period});
 const continuation=await execution.payrollPrepare({...f,...period,...slip});assert.equal(continuation.status,'prepared');
 assert.equal(f.calls.filter(([m,method])=>m==='eisledger.lu.payroll.case'&&method==='build_review_package').length,0);
 const result=await execution.payrollReviewPackage({...f,...period,continuation});assert.equal(result.status,'prepared');
 const rpc=async(model,method,...rest)=>{const result=await f.rpc(model,method,...rest);if(model==='eisledger.lu.payroll.case'&&method==='inspect')result.cases[0].latest_attempt.payload_sha256='different';return result;};
 await assert.rejects(execution.payrollPrepare({...f,...period,...slip,rpc}),/attempt read-back mismatch/);
});
test('production payroll imports no nested execution engine',()=>{
 for(const path of ['payroll_execution.mjs','payroll_events.mjs','accounting/branching/payroll_evidence.mjs']){
  const source=readFileSync(new URL(path,import.meta.url),'utf8');
  assert.doesNotMatch(source,/PayrollMachine|\bschedule\s*\(|from\s*['"][^'"]*(?:scheduler|payroll_continuation|machine)\.mjs/);
 }
});

test('actual payroll handlers replay a durable missing-card backlog in a new run',async t=>{
 const {Registry,defineEventCatalog,upsertEvent,runEventLoop,listEvents,eventAttempts}=await import('../workflow-runtime/index.mjs');
 const {payrollCatalog,payrollDependencies}=await import('./payroll_events.mjs');
 const f=fixture(t),registry=new Registry({path:f.workspace+'/events.sqlite',tenantId:tenant,ledgerId:'mock',companyId});t.after(()=>registry.close());
 const catalog=defineEventCatalog({...payrollCatalog,'document.classified':{terminal:true},'document.archived':{terminal:true}});
 function archive(d,runId){
  const caseId='source:'+d.id;registry.createCase({caseId,workflow:'source',version:'1'});
  const extraction=registry.addExtraction({documentId:d.id,sourceHash:d.sourceSha256,text:d.text,provenance:{sourcePath:d.sourcePath,messageId:d.messageId,receivedAt:d.receivedAt}});
  registry.attachEvidence(caseId,{...extraction,role:'document',expectedRevision:registry.case(caseId).revision});
  const classification={scope:'tenant',kind:d.kind,sourceId:extraction.extractionId,sourceHash:d.sourceSha256,category:'payroll_social'};
  upsertEvent(registry,{id:d.id+'_classified',kind:'document.classified',content:{classification},caseId,tags:{run_id:runId}},{catalog,actor:runId});
  upsertEvent(registry,{id:d.id+'_archived',kind:'document.archived',content:{documentId:d.id,category:'payroll_social',path:`archive/jev-mapping/${d.sourceSha256}/${d.sourcePath.split('/').at(-1)}`},caseId,parentId:d.id+'_classified',tags:{run_id:runId}},{catalog,actor:runId});
 }
 for(const d of documents.filter(d=>d.kind!=='tax_card'))archive(d,'run-one');
 registry.createCase({caseId:'payroll-case',workflow:'payroll',version:'1'});
 upsertEvent(registry,{id:'payroll-root',kind:'payroll_inputs.received',content:{documentId:documents.find(d=>d.kind==='payroll_inputs').id},caseId:'payroll-case',dependencies:payrollDependencies,tags:{run_id:'run-one'}},{catalog,actor:'run-one'});
 const services={workspace:f.workspace,rpc:f.rpc,ask:f.jev.ask};
 await registry.withJob(()=>runEventLoop(registry,catalog,{actor:'run-one',services:{...services,runId:'run-one'}}));
 const pending=listEvents(registry,{kind:'payroll.employee_recorded'})[0];
 assert.ok(pending,JSON.stringify(listEvents(registry).map(e=>({kind:e.kind,bucket:e.bucket,reason:e.reason,detail:e.detail}))));
 assert.equal(pending.bucket,'replayable',JSON.stringify(pending));
 const original=JSON.stringify({content:pending.content,dependencies:pending.dependencies,tags:pending.tags}),attemptCount=eventAttempts(registry,pending.id).length;
 await registry.withJob(()=>runEventLoop(registry,catalog,{actor:'empty-run',services:{...services,runId:'empty-run'}}));
 assert.equal(eventAttempts(registry,pending.id).length,attemptCount,'no notification means no re-park spin');
 archive(documents.find(d=>d.kind==='tax_card'),'run-two');
 await registry.withJob(()=>runEventLoop(registry,catalog,{actor:'run-two',services:{...services,runId:'run-two'}}));
 const resolved=listEvents(registry,{kind:'payroll.employee_recorded'})[0];
 assert.equal(resolved.bucket,'finalized',JSON.stringify(listEvents(registry).filter(e=>e.bucket!=='finalized')));
 assert.equal(JSON.stringify({content:resolved.content,dependencies:resolved.dependencies,tags:resolved.tags}),original);
 const prepared=listEvents(registry,{kind:'payroll.prepared'})[0];assert.ok(prepared,JSON.stringify(listEvents(registry).filter(e=>e.bucket!=='finalized')));
 const resolution=listEvents(registry,{kind:'payroll.configuration_resolved'})[0];assert.equal(resolution.tags.resolved_event_id,pending.id);assert.ok(resolution.tags.unblocked_by.includes('occ_card'));
 assert.equal(prepared.content.result.status,'prepared');assert.equal(prepared.tags.run_id,'run-two');assert.equal(prepared.content.records[0].model,'hr.payslip');
 assert.equal(f.calls.filter(([model,method])=>model==='hr.employee'&&method==='create').length,1);
 assert.ok(listEvents(registry,{kind:'payroll.input_requested'}).length>5);
 for(const kind of ['payroll.input_requested','payroll.posting_configuration_requested','payroll.period_requested','payroll.preparation_requested','payroll.review_package_requested'])for(const event of listEvents(registry,{kind})){
  assert.equal(event.content.checkpoint,undefined,'Successors must not duplicate the immutable payroll checkpoint');
  const owner=listEvents(registry).find(e=>e.id===event.content.checkpointEventId);
  assert.ok(owner?.content.checkpoint);assert.equal(owner.bucket,'finalized');assert.equal(owner.caseId,event.caseId);
  assert.equal(owner.content.documentId,event.content.documentId);
 }

 for(const e of listEvents(registry))assert.equal(e.result,null,'No persisted handler-return result');
});

test('missing authority prerequisite parks before native input writes and recompiles on new evidence',async t=>{
 const f=fixture(t),partial={...f,documents:documents.filter(d=>d.kind!=='aaa_notice')};
 const identity=await execution.payrollIdentity(partial),employee=await execution.payrollEmployee({...partial,checkpoint:identity.checkpoint});
 const missing=await execution.payrollConfiguration({...partial,checkpoint:employee.checkpoint});
 assert.equal(missing.status,'unresolved');assert.equal(missing.reason,'payroll_inputs_require_resolution');assert.ok(missing.missing.includes('result.aaa_apply'));
 const resolved=await execution.payrollConfiguration({...f,checkpoint:employee.checkpoint});assert.equal(resolved.status,'configuration_resolved');
 assert.equal(f.calls.filter(([model,method])=>model==='eisledger.authority.document'&&method==='ingest_document').length,0);
 assert.equal(f.calls.filter(([model,method])=>model==='hr.employee'&&method==='create').length,1);
});

test('payroll identity consumes a separate company profile alongside employer registration',async t=>{
 const f=fixture(t);const {hash}=await import('./accounting/mapping/packet.mjs');
 const employer=f.documents.find(d=>d.kind==='employer'),split=employer.text.indexOf('Employer registration');
 const profile=employer.text.slice(0,split),notice=employer.text.slice(split);
 f.documents=f.documents.map(d=>d===employer?{...d,text:notice,textSha256:hash(notice),sourceSha256:hash(notice)}:d);
 f.documents.push({...employer,id:'company-profile',kind:'company_information',text:profile,textSha256:hash(profile),sourceSha256:hash(profile)});
 const result=await execution.payrollIdentity(f);
 assert.equal(result.status,'identity_resolved');assert.equal(result.checkpoint.state.facts.company_rcs.source.sourceSha256,hash(profile));
});

test('configuration refresh recovers source period facts after identity-only extraction',async t=>{
 const f=fixture(t),identity=await execution.payrollIdentity(f),employee=await execution.payrollEmployee({...f,checkpoint:identity.checkpoint});
 delete employee.checkpoint.state.facts.period_start;delete employee.checkpoint.state.facts.period_end;
 employee.checkpoint.state.handoffs.push({node:'tax_card_inputs',reason:'unresolved_source_inputs',issues:[{reason:'AMBIGUOUS'}]});
 const result=await execution.payrollConfiguration({...f,checkpoint:employee.checkpoint});
 assert.equal(result.status,'configuration_resolved');assert.ok(result.checkpoint.state.records.employee.id);
 assert.equal(result.checkpoint.state.facts.period_start.usable,true);
});


test('theoretical hours remain Odoo-owned when the installed field documents calendar derivation',()=>{
 const state={facts:Object.fromEntries(Object.entries({period_start:'2025-01-01',period_end:'2025-01-31',period_paid:'160.00'}).map(([k,value])=>[k,{usable:true,value}]))};
 const fields={lu_theoretical_hours:{type:'float',help:"Leave at zero to derive the period hours from the company's full-time calendar; used for CISSM proration."},lu_contract_scheduled_hours:{type:'float',help:'Leave at zero to derive the period hours from the contract calendar; used for base-salary absence proration.'}};
 const result=execution.periodInputs(state,fields);
 assert.equal(result.status,'supported');assert.equal(result.theoretical.owner,'odoo');assert.equal(result.scheduled.owner,'odoo');assert.deepEqual(result.values,{lu_paid_hours:'160.00'});
 assert.equal(execution.periodInputs(state,{...fields,lu_theoretical_hours:{type:'float'}}).reason,'installed_theoretical_hours_derivation_unavailable');
 const absentPaid=structuredClone(state);delete absentPaid.facts.period_paid;
 assert.equal(execution.periodInputs(absentPaid,fields).reason,'required_source_period_input_missing');
 const explicit=structuredClone(state);explicit.facts.period_theoretical={usable:true,value:'173.00',source:{id:'explicit'}};
 assert.equal(execution.periodInputs(explicit,fields).values.lu_theoretical_hours,'173.00');
 assert.equal(execution.periodInputs(explicit,fields).theoretical.owner,'source');
});

test('production payroll rejects missing, unfinished and cross-source checkpoint references before RPC',async t=>{
 const {Registry,defineEventCatalog,upsertEvent}=await import('../workflow-runtime/index.mjs');
 const {payrollInputRequested}=await import('./payroll_events.mjs');
 const f=fixture(t),registry=new Registry({path:f.workspace+'/references.sqlite',tenantId:tenant,ledgerId:'mock',companyId});t.after(()=>registry.close());
 for(const caseId of ['same','other'])registry.createCase({caseId,workflow:'payroll',version:'1'});
 const content={documentId:'source',sourceHash:'sha',checkpoint:{state:{tenant,companyId}}};
 for(const mode of ['missing','unfinished','case','document','hash','kind','both']){
  const id='anchor-'+mode,kind=mode==='kind'?'other.kind':'payroll.configuration_resolved';
  const catalog=defineEventCatalog({[kind]:mode==='unfinished'?{handler:async()=>{}}:{terminal:true}});
  if(mode!=='missing')upsertEvent(registry,{id,kind,caseId:mode==='case'?'other':'same',content:{...content,...(mode==='document'?{documentId:'different'}:{}),...(mode==='hash'?{sourceHash:'different'}:{})}},{catalog,actor:'test'});
  let calls=0;
  const ctx={registry,event:{caseId:'same',content:{documentId:'source',sourceHash:'sha',checkpointEventId:id,index:0,...(mode==='both'?{checkpoint:content.checkpoint}:{})}},services:{rpc:async()=>{calls++;}},fail:reason=>{throw Error(reason);}};
  await assert.rejects(payrollInputRequested(ctx),/payroll_checkpoint_reference_invalid/,mode);
  assert.equal(calls,0);
 }
});
