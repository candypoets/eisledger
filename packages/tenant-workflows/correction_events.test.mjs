import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {correctionCatalog,correctionDependencies} from './correction_events.mjs';

function fixture(t,text){
 const root=mkdtempSync(join(tmpdir(),'correction-events-'));
 const registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'tenant',ledgerId:'ledger',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const catalog=defineEventCatalog({...correctionCatalog,'email.received':{terminal:true},'document.classified':{terminal:true},'document.archived':{terminal:true},'credit_note.posted':{terminal:true}});
 registry.createCase({caseId:'mail',workflow:'mail',version:'1'});
 upsertEvent(registry,{id:'mail',kind:'email.received',caseId:'mail',content:{}},{catalog});
 for(const [id,kind,sourceText] of [['note','supporting',text],['credit','credit_note','Credit note CN-1']]){
  const caseId=`document:${id}`;registry.createCase({caseId,workflow:'document',version:'1'});
  const sourceHash=createHash('sha256').update(sourceText).digest('hex');
  const extraction=registry.addExtraction({documentId:id,sourceHash,text:sourceText,provenance:{sourcePath:`inbox/${id}.pdf`}});
  registry.attachEvidence(caseId,{...extraction,role:'document',expectedRevision:registry.case(caseId).revision});
  const classified=`${id}:classified`;
  upsertEvent(registry,{id:classified,kind:'document.classified',caseId,parentId:'mail',content:{classification:{sourceId:extraction.extractionId,sourceHash,scope:'tenant',kind,category:kind==='credit_note'?'sales_invoices':'company_records'}}},{catalog});
  upsertEvent(registry,{id:`${id}:archived`,kind:'document.archived',caseId,parentId:classified,content:{documentId:id,category:kind==='credit_note'?'sales_invoices':'company_records'}},{catalog});
 }
 upsertEvent(registry,{id:'correction',kind:'accounting.correction_requested',caseId:'mail',parentId:'mail',content:{documentIds:['note','credit']},dependencies:correctionDependencies,tags:{run_id:'old'}},{catalog});
 return {registry,catalog,run:()=>runEventLoop(registry,catalog,{actor:'test',services:{runId:'new'}})};
}

test('correction handler waits for posted credit and records source-anchored outcome on broad wake',async t=>{
 const f=fixture(t,'Credit CN-1 relates to the prior sale.');
 await f.run();const before=getEvent(f.registry,'correction');
 assert.equal(before.bucket,'replayable');assert.equal(before.reason,'correction_transaction_awaiting_posting');
 upsertEvent(f.registry,{id:'posted',kind:'credit_note.posted',caseId:'mail',parentId:'mail',content:{documentId:'credit',records:[{model:'account.move',id:7,state:'posted'}],result:{posted:{ref:'CN-1'}}}},{catalog:f.catalog});
 await f.run();const after=getEvent(f.registry,'correction');
 assert.equal(after.bucket,'finalized');
 for(const key of ['id','timestamp','kind','content','dependencies','tags'])assert.deepEqual(after[key],before[key]);
 const outcome=listEvents(f.registry,{kind:'accounting.correction_context_recorded'})[0];
 assert.equal(outcome.bucket,'finalized');assert.equal(outcome.tags.run_id,'new');assert.equal(outcome.tags.resolved_event_id,'correction');
});

test('independent correction source remains pending when no ledger route exists',async t=>{
 const f=fixture(t,'The loan maturity changed; update the debt classification.');
 upsertEvent(f.registry,{id:'posted',kind:'credit_note.posted',caseId:'mail',parentId:'mail',content:{documentId:'credit',records:[{model:'account.move',id:7}],result:{posted:{ref:'CN-1'}}}},{catalog:f.catalog});
 await f.run();const pending=getEvent(f.registry,'correction');
 assert.equal(pending.bucket,'replayable');assert.equal(pending.reason,'correction_accounting_route_unavailable');
 assert.equal(listEvents(f.registry,{kind:'accounting.correction_context_recorded'}).length,0);
});

test('actual mail gate dispatches a correction event without claiming an invoice alone fixed old work',async t=>{
 const {fixture:mailFixture}=await import('./email_fixture.mjs');
 const {runTenantJob}=await import('./engine.mjs');
 const f=mailFixture(t),base=f.ask;
 f.ask=async(packet,options)=>{
  const answer=await base(packet,options);
  if(options.node==='mail.routing.v1')answer.answers.correctExistingRecords={probability:.99};
  return answer;
 };
 await runTenantJob(f);
 assert.equal(listEvents(f.registry,{kind:'email.accounting_requested'})[0].bucket,'finalized');
 const correction=listEvents(f.registry,{kind:'accounting.correction_requested'})[0];
 assert.equal(correction.bucket,'replayable');
 assert.equal(correction.reason,'correction_credit_or_ledger_route_unavailable');
 assert.deepEqual(correction.dependencies,[...correctionDependencies].sort());
});
