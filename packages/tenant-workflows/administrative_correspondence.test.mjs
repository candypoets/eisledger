import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,upsertEvent,runEventLoop,listEvents,getEvent,replayEvent} from '../workflow-runtime/index.mjs';
import {eventCatalog} from './event_catalog.mjs';
import {registerDocument,digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
function fixture(t,{authority='AED',relationship='tenant',accounting=false}={}){
 const workspace=mkdtempSync(join(tmpdir(),'letter-handler-'));mkdirSync(join(workspace,'inbox'));
 const text=`${authority}\nTo: Example SARL\nReference: ABC-123\nPlease provide the missing supporting invoice.\nDeadline: 15 October 2026\n${accounting?'Please prepare a corrected VAT return.':'Your dossier is under review.'}`;
 writeFileSync(join(workspace,'inbox/letter.txt'),text);
 const options={path:join(workspace,'registry.sqlite'),tenantId:'test-tenant',ledgerId:'test-ledger',companyId:1};
 let registry=new Registry(options);t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const caseId=registerDocument(registry,{messageId:'letter-test',sourcePath:'inbox/letter.txt',sourceHash:digest(text),text,company:{name:'Example SARL'}});
 const source=registry.evidence(caseId)[0];upsertEvent(registry,{id:'document-root',kind:'document.received',caseId,content:{documentId:source.document_id,extractionId:source.id},tags:{run_id:'letter-run'}});
 let breakInterpretation=false;
 const services={workspace,runId:'letter-run',archive:documentArchive(workspace),ask:async(packet,options)=>{
  const interpret=options?.node==='administrative_correspondence.interpret.v2';
  if(interpret)for(const p of packet.state.passages)assert.ok(packet.questions[p.id].instructions.includes(JSON.stringify(p.quote)));
  if(interpret&&breakInterpretation)throw Error('Injected provider outage');
  const values=interpret?{sender:authority,purpose:'information_request',relationship}:{kind:'correspondence',category:'correspondence',companyRole:'other',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
  if(interpret)for(const p of packet.state.passages)values[p.id]=p.quote.startsWith('Please provide')?'client_action':p.quote.startsWith('Please prepare')?'accounting_action':p.quote.startsWith('Deadline')?'deadline':p.quote.startsWith('Reference')?'reference':'fact';
  return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:values[k],confidence:1,probabilities:{[values[k]]:1}}]))};
 }};
 return {get registry(){return registry;},caseId,source,text,services,set outage(v){breakInterpretation=v;},
  run:()=>runEventLoop(registry,eventCatalog,{actor:'job:letter-run',services}),
  reopen(){registry.close();registry=new Registry(options);}};
}
for(const authority of ['AED','ACD','CCSS'])test(`${authority} letter passes actual intake, interpretation, persistent client action and final drafting without Odoo`,async t=>{
 const f=fixture(t,{authority});await f.run();
 const interpreted=listEvents(f.registry,{kind:'administrative_correspondence.interpreted'});assert.equal(interpreted.length,1);
 const event=interpreted[0];assert.equal(event.bucket,'finalized');assert.equal(event.content.sender,authority);
 assert.equal(event.content.deadlines[0].quote,'Deadline: 15 October 2026');assert.equal(event.content.clientActions.length,1);
 for(const p of event.content.passages)assert.equal(Buffer.from(f.text).subarray(p.startByte,p.endByte).toString(),p.quote);
 assert.equal(listEvents(f.registry,{kind:'document.period_required'}).length,0);
 const action=listEvents(f.registry,{kind:'administrative_correspondence.action_required'})[0];assert.equal(action.bucket,'replayable');assert.equal(action.detail.owner,'client');
 const original=JSON.stringify(event);f.reopen();assert.equal(JSON.stringify(getEvent(f.registry,event.id)),original);
 const job={id:'letter-run',message:{external_message_id:'letter-test',body:'Please explain this letter.',subject:'Authority letter'}};
 let drafts=0;f.services.draftReply=async({snapshot})=>{
  drafts++;assert.equal(snapshot.administrativeCorrespondence[0].sender,authority);
  assert.equal(snapshot.clientRequests.length,1);assert.match(snapshot.clientRequests[0].request,/missing supporting invoice/);
  return {outcome:'drafted',subject:'Your letter',body:'The authority requests a supporting invoice. Interpretation does not complete that request.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};
 };
 upsertEvent(f.registry,{id:'final-reply',kind:'correspondence.requested',content:{job,mailCaseId:f.caseId,currentCaseIds:[f.caseId]},tags:{run_id:job.id}});
 await f.run();assert.equal(drafts,1);assert.equal(getEvent(f.registry,'final-reply').bucket,'finalized');
 await f.run();assert.equal(drafts,1);assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.interpreted'}).length,1);
});
test('unsupported accounting request is not misrepresented as completed or missing client evidence',async t=>{
 const f=fixture(t,{accounting:true});await f.run();
 const action=listEvents(f.registry,{kind:'administrative_correspondence.action_required'}).find(e=>e.content.actionOwner==='accounting_action');
 assert.equal(action.bucket,'failed');assert.equal(action.reason,'letter_accounting_action_requires_mapping');assert.equal(action.detail.owner,'internal_workflow');
 assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.interpreted'})[0].content.followUps.length,2);
});
test('provider failure publishes no interpretation or actions; retry completes once',async t=>{
 const f=fixture(t);f.outage=true;await f.run();const received=listEvents(f.registry,{kind:'administrative_correspondence.received'})[0];assert.equal(received.bucket,'failed');
 assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.interpreted'}).length,0);
 assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.action_required'}).length,0);
 f.outage=false;replayEvent(f.registry,received.id,{actor:'job:letter-run',reason:'Retry provider'});await f.run();assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.interpreted'}).length,1);
});
test('unrelated letter cannot issue client requests',async t=>{
 const f=fixture(t,{relationship:'unrelated'});await f.run();assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.received'})[0].reason,'letter_unrelated');
 assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.action_required'}).length,0);
});

test('uncertainty between informational roles does not create a spurious action',async t=>{
 const f=fixture(t,{authority:'CCSS'});const original=f.services.ask;
 f.services.ask=async(packet,options)=>{
  if(options?.node==='administrative_correspondence.action_presence.v2')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'no_action',confidence:1,probabilities:{no_action:1}}]))};
  const response=await original(packet,options);
  if(options?.node==='administrative_correspondence.interpret.v2')for(const answer of Object.values(response.answers))if(answer.choice==='fact')Object.assign(answer,{confidence:.4,probabilities:{fact:.5,sender:.5}});
  return response;
 };
 await f.run();const events=listEvents(f.registry,{kind:'administrative_correspondence.action_required'});
 assert.equal(events.length,1);assert.equal(events[0].content.actionOwner,'client_action');
});

test('uncertain letter relationship receives a focused interpretation without changing its source',async t=>{
 const f=fixture(t),ask=f.services.ask;let focused=0;
 f.services.ask=async(packet,options)=>{
  if(options.node==='administrative_correspondence.relationship.v1'){
   focused++;assert.equal(packet.state.company.name,'Example SARL');
   return {answers:{relationship:{choice:'tenant',confidence:.95,probabilities:{tenant:.95}}}};
  }
  const result=await ask(packet,options);
  if(options.node==='administrative_correspondence.interpret.v2')result.answers.relationship={choice:'unclear',confidence:.4,probabilities:{unclear:.4}};
  return result;
 };
 await f.run();assert.equal(focused,1);assert.equal(listEvents(f.registry,{kind:'administrative_correspondence.interpreted'}).length,1);
});

 test('letter soft wraps preserve exact source bytes without swallowing separate actions',async()=>{
  const {letterPassages}=await import('./administrative_correspondence.mjs');
  const text='Previous accountant handover — 30 June 2025\nOriginal prior-year invoice and open-item breakdown will follow. Do not invent the customer\ndetails.\nDo not post this invoice.\nPlease provide the missing attachment.';
  const passages=letterPassages(text);
  assert.equal(passages.length,4);
  assert.equal(passages[1].quote,'Original prior-year invoice and open-item breakdown will follow. Do not invent the customer\ndetails.');
  for(const p of passages)assert.equal(Buffer.from(text).subarray(p.startByte,p.endByte).toString(),p.quote);
  assert.equal(passages[2].quote,'Do not post this invoice.');
 });

 test('currency continuation stays attached to the handover fact, preserving subsequent instructions',async()=>{
  const {letterPassages}=await import('./administrative_correspondence.mjs');
  const text='An omitted receivable: debit customer\nEUR 1,170.00; credit retained earnings EUR 1,170.00.\nPlease provide the original invoice.';
  const passages=letterPassages(text);
  assert.equal(passages.length,2);assert.equal(passages[0].quote,text.split('\nPlease')[0]);
  assert.equal(passages[1].quote,'Please provide the original invoice.');
  for(const p of passages)assert.equal(Buffer.from(text).subarray(p.startByte,p.endByte).toString(),p.quote);
 });

for(const decision of ['no_action','possible_action'])test(`uncertain action reassessment: ${decision} preserves immutable source and event`,async t=>{
 const f=fixture(t);await f.run();
 const source={documentId:f.source.document_id,extractionId:f.source.id,sourceHash:f.source.source_hash,textHash:f.source.text_hash,sourcePath:'inbox/letter.txt'};
 const content={source,actionOwner:'unclear_action',passage:{id:'passage_0',quote:'AED',startByte:0,endByte:3,role:'unclear_action'}};
 upsertEvent(f.registry,{id:'uncertain',kind:'administrative_correspondence.action_required',caseId:f.caseId,content,tags:{run_id:'old-run'}});
 const original=getEvent(f.registry,'uncertain');const ask=f.services.ask;
 // Replace the case's current extraction while retaining the original by ID.
 const revised=f.registry.addExtraction({documentId:f.source.document_id,sourceHash:f.source.source_hash,text:f.text,provenance:{sourcePath:'inbox/letter.txt',revision:'new extraction'}});
 f.registry.attachEvidence(f.caseId,{extractionId:revised.extractionId,role:'document',expectedRevision:f.registry.case(f.caseId).revision});
 assert.ok(!f.registry.evidence(f.caseId).some(e=>e.id===f.source.id));
 f.services.ask=async(packet,options)=>options.node==='administrative_correspondence.action_reassessment.v1'?{answers:{action:{choice:decision,confidence:1,probabilities:{[decision]:1}}}}:ask(packet,options);
 await f.run();const after=getEvent(f.registry,'uncertain');
 for(const key of ['id','timestamp','kind','content','dependencies','tags'])assert.deepEqual(after[key],original[key]);
 assert.equal(after.bucket,decision==='no_action'?'finalized':'failed');
 const resolutions=listEvents(f.registry,{kind:'administrative_correspondence.interpreted'}).filter(e=>e.tags.resolved_event_id==='uncertain');
 assert.equal(resolutions.length,decision==='no_action'?1:0);
 if(resolutions.length){assert.equal(resolutions[0].tags.run_id,'letter-run');assert.deepEqual(resolutions[0].tags.unblocked_by,[{document_id:f.source.document_id,extraction_id:f.source.id}]);}
});

test('a later source-bound non-letter classification resolves an older failed letter action',async t=>{
 const f=fixture(t,{accounting:true});await f.run();
 const action=listEvents(f.registry,{kind:'administrative_correspondence.action_required'}).find(e=>e.content.actionOwner==='accounting_action');
 assert.equal(action.bucket,'failed');const original=getEvent(f.registry,action.id);
 upsertEvent(f.registry,{id:'corrected-form',kind:'document.classified',caseId:f.caseId,content:{documentId:f.source.document_id,classification:{sourceId:f.source.id,sourceHash:f.source.source_hash,kind:'supporting',scope:'tenant',completeness:'single',category:'company_records',fiscalYear:'2026'}},tags:{run_id:'new-run'}},{catalog:eventCatalog});
 f.services.runId='new-run';await f.run();replayEvent(f.registry,action.id,{actor:'job:new-run',reason:'Corrected source form'});await f.run();
 const after=getEvent(f.registry,action.id);for(const key of ['id','timestamp','kind','content','dependencies','tags'])assert.deepEqual(after[key],original[key]);
 assert.equal(after.bucket,'finalized');const outcome=listEvents(f.registry,{kind:'administrative_correspondence.superseded'})[0];
 assert.equal(outcome.content.actionEventId,action.id);assert.equal(outcome.tags.run_id,'new-run');assert.equal(outcome.tags.resolved_event_id,action.id);
 assert.deepEqual(outcome.tags.unblocked_by,[{eventId:'corrected-form',documentId:f.source.document_id,sha256:f.source.source_hash}]);
});
