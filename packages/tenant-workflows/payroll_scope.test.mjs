import test from 'node:test';
import assert from 'node:assert/strict';
import {payrollMonths,payrollRegisterScope} from './payroll_scope.mjs';

test('payroll month normalization preserves source bytes and leap-year boundaries',()=>{
 const document={id:'register',text:'Période 2024-02; future 2025-02; contract starts 2025-01-01.',sourceSha256:'raw',textSha256:'text'};
 const months=payrollMonths(document);
 assert.deepEqual(months.map(m=>m.period_end),['2024-02-29','2025-02-28']);
 for(const m of months)assert.equal(Buffer.from(document.text).subarray(m.startByte,m.endByte).toString(),m.text);
});

test('register scoping keeps supported employees available when another identity is missing',async()=>{
 const document={id:'register',text:'Payroll 2025-01 for EMP-A and EMP-B.'};
 const candidates=[{key:'employee_7',employeeId:7,employeeName:'Alice',source:{id:'contract-a',text:'EMP-A: Alice'}}];
 const result=await payrollRegisterScope({document,candidates,jev:{ask:async()=>({answers:{kind:{choice:'period'},month:{choice:'month_0'},coverage:{choice:'missing'},employee_7:{choice:'included'}}})}});
 assert.equal(result.complete,false);assert.deepEqual(result.selected,candidates);assert.equal(result.period.period_start,'2025-01-01');
});

import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,replayEvent} from '../workflow-runtime/index.mjs';
import {payrollCatalog,payrollDependencies} from './payroll_events.mjs';

test('actual register routing retains partial work, deduplicates replay and resolves old employee provenance',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'payroll-register-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'isolated',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const catalog=defineEventCatalog({...payrollCatalog,'document.classified':{terminal:true},'document.archived':{terminal:true},
  // This test verifies routing/dispositions; native employee-period execution has separate tests.
  'payroll.employee_period_requested':{handler:ctx=>ctx.park('period_execution_test_boundary')},
 });
 function source(id,text){
  registry.createCase({caseId:id,workflow:'test-evidence',version:'1'});
  const extraction=registry.addExtraction({documentId:id,sourceHash:createHash('sha256').update(id).digest('hex'),text,provenance:{sourcePath:`inbox/${id}.txt`}});
  registry.attachEvidence(id,{...extraction,role:'document',expectedRevision:registry.case(id).revision});
  upsertEvent(registry,{id:id+'-classified',kind:'document.classified',caseId:id,content:{classification:{scope:'tenant',kind:'payroll_inputs',sourceId:extraction.extractionId,sourceHash:createHash('sha256').update(id).digest('hex'),category:'payroll_social'}}},{catalog});
  upsertEvent(registry,{id:id+'-archive',kind:'document.archived',caseId:id,parentId:id+'-classified',content:{documentId:id,category:'payroll_social'}},{catalog});
 }
 function employee(id,nativeId){
  source(id,`Employment EMP-${nativeId}`);
  // Retained checkpoint from an earlier completed identity stage.
  upsertEvent(registry,{id:id+'-employee',kind:'payroll.employee_recorded',caseId:id,content:{documentId:id,checkpoint:{state:{facts:{},records:{employee:{id:nativeId,record:{name:id}}}}}},tags:{run_id:'old'},dependencies:payrollDependencies},{catalog:defineEventCatalog({'payroll.employee_recorded':{terminal:true}})});
 }
 source('register','Payroll input register 2025-01 for EMP-7 and EMP-8.');employee('alice',7);
 upsertEvent(registry,{id:'register-root',kind:'payroll_inputs.received',caseId:'register',content:{documentId:'register'},tags:{run_id:'first'},dependencies:payrollDependencies},{catalog});
 const run=()=>registry.withJob(()=>runEventLoop(registry,catalog,{actor:'new',services:{workspace,runId:'new',rpc:()=>{throw Error('Routing must not mutate Odoo');},ask:async packet=>({answers:Object.fromEntries(Object.keys(packet.questions).map(key=>[key,{choice:({kind:'period',month:'month_0',coverage:packet.state.candidates.length===2?'complete':'missing'})[key]??'included'}]))})}}));
 const immutable=getEvent(registry,'register-root');await run();
 assert.equal(getEvent(registry,'register-root').reason,'payroll_register_employee_identity_required');
 assert.equal(listEvents(registry,{kind:'payroll.employee_period_requested'}).length,1);
 employee('marc',8);await run();
 assert.equal(getEvent(registry,'register-root').bucket,'finalized');
 const children=listEvents(registry,{kind:'payroll.employee_period_requested'});assert.equal(children.length,2);assert.equal(new Set(children.map(e=>e.caseId)).size,2);assert.ok(children.every(e=>e.caseId!=='register'));
 assert.deepEqual(children.map(e=>e.id).sort(),['register-root_employee_7','register-root_employee_8']);
 for(const key of ['content','tags','dependencies'])assert.deepEqual(getEvent(registry,'register-root')[key],immutable[key]);
 replayEvent(registry,'alice-employee',{actor:'new',reason:'Resolve retained identity after register routing'});await run();
 const resolved=listEvents(registry,{kind:'payroll.employee_evidence_recorded'})[0];
 assert.equal(resolved.tags.run_id,'new');assert.equal(resolved.tags.resolved_event_id,'alice-employee');assert.equal(resolved.tags.unblocked_by[0].documentId,'register');
 assert.equal(getEvent(registry,'alice-employee').tags.run_id,'old');
});

test('tax-card questions bind each source explicitly to one employee',async()=>{
 const {payrollPeriodSources}=await import('./payroll_scope.mjs');
 const documents=[{id:'contract',text:'Alice EMP-A'},{id:'register',text:'2025-01'},
  {id:'card-a',kind:'tax_card',text:'Tax card Alice\nEMP-A'},{id:'card-b',kind:'tax_card',text:'Tax card Marc\nEMP-B'}];
 const result=await payrollPeriodSources({documents,scope:{contractDocumentId:'contract',documentId:'register',text:'2025-01'},employee:{id:7,record:{name:'Alice'}},jev:{ask:async packet=>{
  for(const id of ['card-a','card-b']){assert.match(packet.questions[id].instructions,new RegExp(id));assert.match(packet.questions[id].instructions,/employee Alice/);}
  return {answers:{'card-a':{choice:'include'},'card-b':{choice:'exclude'}}};
 }}});
 assert.deepEqual(result.documents.map(d=>d.id),['contract','register','card-a']);
});
