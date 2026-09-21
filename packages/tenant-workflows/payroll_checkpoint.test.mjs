import test from 'node:test';
import assert from 'node:assert/strict';
import {rmSync} from 'node:fs';
import * as execution from './payroll_execution.mjs';
const {payrollIdentity,payrollEmployee,payrollConfiguration}=execution;
async function executeStages(args){
 const identity=await payrollIdentity(args);
 const employee=await payrollEmployee({...args,checkpoint:json(identity.checkpoint)});
 const configuration=await payrollConfiguration({...args,checkpoint:json(employee.checkpoint)});
 let facts=configuration.facts;
 for(let index=0;index<configuration.checkpoint.compiled.rpcPlan.steps.length;index++)({facts}=await execution.payrollInputOperation({...args,checkpoint:json(configuration.checkpoint),index,facts:json(facts)}));
 await execution.payrollPostingConfiguration(args);
 const period=await execution.payrollPeriod({...args,checkpoint:json(configuration.checkpoint)});
 const payslip=await execution.payrollPayslip({...args,...json(period)});
 const continuation=await execution.payrollPrepare({...args,...json(period),...payslip});
 return execution.payrollReviewPackage({...args,...json(period),continuation});
}
import {tenant,companyId,documents,makeJev,makeRpc,makeWorkspace} from './payroll_fixture.mjs';
const json=value=>JSON.parse(JSON.stringify(value));
function fixture(t){
 const workspace=makeWorkspace();t.after(()=>rmSync(workspace,{recursive:true,force:true}));
 const {rpc,calls}=makeRpc();
 return {documents,rpc,calls,jev:makeJev(),tenant,companyId,workspace,audit:{append(){}},save(){}};
}
test('real payroll stages persist JSON at every native recovery boundary',async t=>{
 const f=fixture(t),result=await executeStages(f);
 assert.equal(result.status,'prepared');
 assert.equal(f.calls.filter(([m,op])=>m==='hr.employee'&&op==='create').length,1);
 assert.equal(f.calls.filter(([m,op])=>m==='hr.payslip'&&op==='create').length,1);
 assert.equal(result.continuation.finalInspection.cases[0].latest_review_package.reference,'PKG-0009');
});
test('configuration refreshes facts when tax-card support arrives after identity finalized',async t=>{
 const f=fixture(t);
 const identity=await payrollIdentity({...f,documents:documents.filter(d=>d.kind!=='tax_card')});
 const original=json(identity.checkpoint);
 assert.equal(identity.status,'identity_resolved');
 assert.equal(identity.checkpoint.state.facts.card_ccss,undefined);
 const employee=await payrollEmployee({...f,checkpoint:json(identity.checkpoint)});
 const configuration=await payrollConfiguration({...f,checkpoint:json(employee.checkpoint)});
 assert.equal(configuration.status,'configuration_resolved');
 assert.equal(configuration.checkpoint.state.facts.card_ccss.value,'1111111111111');
 assert.deepEqual(identity.checkpoint,original);
 assert.equal(f.calls.filter(([m,op])=>m==='hr.employee'&&op==='create').length,1);
 await assert.rejects(payrollConfiguration({...f,tenant:'another-tenant',checkpoint:json(identity.checkpoint)}),/tenant mismatch/);
});

test('real payroll event handlers cross persisted stage boundaries without live machine objects',async t=>{
 const {Registry,listEvents}=await import('../workflow-runtime/index.mjs');
 const {runTenantJob}=await import('./engine.mjs');
 const {mkdirSync,writeFileSync}=await import('node:fs');
 const {join,dirname}=await import('node:path');
 const f=fixture(t),jobPath=join(f.workspace,'job.json');
 const registry=new Registry({path:join(f.workspace,'registry.sqlite'),tenantId:tenant,ledgerId:'mock-payroll',companyId});
 t.after(()=>registry.close());
 const attachments=[],manifest=[];
 mkdirSync(join(f.workspace,'document-extraction'));
 for(const [i,d] of documents.entries()){
  mkdirSync(dirname(join(f.workspace,d.sourcePath)),{recursive:true});
  writeFileSync(join(f.workspace,d.sourcePath),d.text);
  const textPath=join(f.workspace,'document-extraction',`source-${i}.txt`);writeFileSync(textPath,d.text);
  const imagePath=join(f.workspace,'document-extraction',`source-${i}.png`);writeFileSync(imagePath,'synthetic page');
  attachments.push({filename:d.sourcePath.split('/').at(-1),stored_path:d.sourcePath,sha256:d.sourceSha256,size:Buffer.byteLength(d.text),content_type:'application/pdf'});
  manifest.push({source_path:d.sourcePath,sha256:d.sourceSha256,status:'processed',detected_content_type:'application/pdf',warnings:[],page_count:1,embedded_text_path:textPath,ocr_text_paths:[],page_images:[imagePath],visual_review_status:'not_reviewed'});
 }
 const cardPath=documents.find(d=>d.kind==='tax_card').sourcePath;
 const job={id:'payroll-event-job',tenant:{id:tenant},message:{external_message_id:'<m1@x>',subject:'Payroll',body:'Prepare payroll',attachments:attachments.filter(a=>a.stored_path!==cardPath)}};
 writeFileSync(jobPath,JSON.stringify(job));
 writeFileSync(join(f.workspace,'document-extraction.json'),JSON.stringify({version:2,attachments:manifest.filter(a=>a.source_path!==cardPath)}));
 const ask=async(packet,{node}={})=>{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
  if(node?.startsWith('document.')){
   const serialized=JSON.stringify(packet.state);
   const d=documents.find(d=>packet.state.source.text===d.text);
   assert.ok(d,serialized);
   const fixed={kind:d.kind,companyRole:'employer',category:'payroll_social',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
   return {answers:Object.fromEntries(Object.entries(packet.questions).map(([key,q])=>{const choice=fixed[key]??'NONE';assert.ok(Object.hasOwn(q.criteria,choice),`${key}: ${choice}`);return [key,{choice,confidence:1,probabilities:{[choice]:1}}];}))};
  }
  return f.jev.ask(packet,{node});
 };
 await runTenantJob({...f,registry,jobPath,company:{name:'TestCo'},ask});
 const identity=listEvents(registry,{kind:'payroll_inputs.received'})[0];
 assert.equal(identity.bucket,'finalized');
 assert.equal(listEvents(registry,{kind:'payroll.employee_recorded'})[0].bucket,'replayable');
 const identityAttempts=registry.all('SELECT * FROM event_attempts WHERE event_id=?',identity.id).length;
 const nextJob={id:'tax-card-followup',tenant:{id:tenant},message:{external_message_id:'<m2@x>',subject:'Tax card',body:'Here is the missing tax card.',attachments:attachments.filter(a=>a.stored_path===cardPath)}};
 writeFileSync(jobPath,JSON.stringify(nextJob));
 writeFileSync(join(f.workspace,'document-extraction.json'),JSON.stringify({version:2,attachments:manifest.filter(a=>a.source_path===cardPath)}));
 const followup=await runTenantJob({...f,registry,jobPath,company:{name:'TestCo'},ask});
 assert.equal(followup.snapshot.accounting.payrollCases.length,1);
 assert.equal(registry.all('SELECT * FROM event_attempts WHERE event_id=?',identity.id).length,identityAttempts);
 assert.equal(f.calls.filter(([m,op])=>m==='hr.employee'&&op==='create').length,1);
 // Revisit the original run: later completed work remains durable but is not relabeled as work from the old run.
 writeFileSync(jobPath,JSON.stringify(job));
 writeFileSync(join(f.workspace,'document-extraction.json'),JSON.stringify({version:2,attachments:manifest.filter(a=>a.source_path!==cardPath)}));
 const result=await runTenantJob({...f,registry,jobPath,company:{name:'TestCo'},ask});
 for(const kind of ['payroll_inputs.received','payroll.identity_resolved','payroll.configuration_resolved']){
  const event=listEvents(registry,{kind})[0];
  assert.ok(event,JSON.stringify(listEvents(registry).map(e=>({kind:e.kind,reason:e.reason,detail:e.detail}))));
  assert.equal(event.bucket,'finalized',JSON.stringify({kind,reason:event.reason,message:event.detail?.message}));
 }
 assert.equal(result.snapshot.accounting.payrollCases.length,0);
 assert.equal(listEvents(registry,{kind:'payroll.prepared'}).length,1);
 const calls=f.calls.length;
 await runTenantJob({...f,registry,jobPath,company:{name:'TestCo'},ask:()=>{throw Error('finalized stage reran');}});
 assert.equal(f.calls.length,calls);
});
