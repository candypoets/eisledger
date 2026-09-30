import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,eventAttempts} from '../workflow-runtime/index.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
import {dispatchStructuredInvoices,invoiceStructureCatalog} from './invoice_structure_events.mjs';
import {mailHintCatalog} from './mail_hint_events.mjs';
import {EVIDENCE_DEPENDENCIES} from './accounting_services.mjs';
import {correspondenceSnapshot} from './correspondence.mjs';

function fixture(t){
 const workspace=mkdtempSync(join(tmpdir(),'invoice-currency-recovery-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'isolated',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const sourceHash='a'.repeat(64),documentId='contractor-bundle';
 const source=registry.addExtraction({documentId,sourceHash,text:'invoice 027\finvoice 028\finvoice 029',provenance:{sourcePath:'inbox/contractors.pdf',extractionContext:{pageCount:3,embedded:{text:'invoice 027\finvoice 028\finvoice 029'}}}});
 const catalog=defineEventCatalog({...invoiceStructureCatalog,'hint.invoice':mailHintCatalog['hint.invoice'],'hint.recorded':{terminal:true},'test.source':{terminal:true},'email.received':{terminal:true},'invoice.extracted':{terminal:true}});
 const add=(event,run)=>upsertEvent(registry,{...event,tags:{run_id:run}},{catalog,actor:run});
 registry.createCase({caseId:'mail',workflow:'email',version:'1'});
 add({id:'source',kind:'test.source',content:{}},'original');
 const documents=['027','028','029'].map((reference,index)=>{
  const source={page:index+1,quote:`invoice ${reference}`,doc:documentId};
  return {pages:[index+1],kind:'invoice',relationship:'buyer',relationship_evidence:'Client bookkeeping',complete:true,issues:[],
   facts:{reference:{value:reference,source},partner:{value:'Contractor',source},date:{value:'2026-01-01',source},total:{value:'100.00',source}},
   lines:[{description:{value:'Development',source},printed_amount:{value:'100.00',source},basis:'gross',amountOnly:true,quantityInput:1,unitPriceInput:100}],discounts:[]};
 });
 add({id:'assessed',kind:'invoice.structure_assessed',parentId:'source',content:{documentId,sourceId:source.extractionId,sourceHash,documents}},'original');
 const blocked=documents.map((d,index)=>{
  const caseId=`accounting:invoice:${hash([sourceHash,index])}`,id=`blocked-${index}`;
  registry.createCase({caseId,workflow:'accounting-invoice',version:'1',data:{sourceIds:[documentId]}});
  add({id,kind:'invoice.structure_blocked',parentId:'source',caseId,dependencies:['hint.invoice'],content:{documentId,index,reference:d.facts.reference.value,partner:'Contractor',missing:['currency'],issues:[],relationship:'buyer'}},'original');
  return {id,caseId};
 });
 const run=runId=>runEventLoop(registry,catalog,{actor:runId,services:{workspace,runId,rpc:async(model,method,args)=>{
  assert.equal(model,'res.currency');assert.equal(method,'search_read');
  return args[0][0][2]==='PHP'?[{id:7,name:'PHP'}]:[];
 }}});
 const hint=(runId,body)=>{
  add({id:`mail-${runId}`,kind:'email.received',caseId:'mail',content:{message:{subject:'Currency clarification',body}}},runId);
  add({id:`hint-${runId}`,kind:'hint.invoice',caseId:'mail',content:{source:{mailEventId:`mail-${runId}`,messageId:`<${runId}>`},hint:{kind:'invoice',text:body,quote:body},index:0}},runId);
 };
 return {registry,run,hint,blocked,documents,workspace,sourceHash,documentId};
}

test('structure dispatch uses the existing blocked event with a hint dependency',async t=>{
 const f=fixture(t),emitted=[];
 const ctx={registry:f.registry,event:{caseId:'mail'},case:f.registry.case('mail'),services:{workspace:f.workspace,rpc:async()=>{throw Error('Currency should not be looked up when it is absent');}},enqueue:(kind,content,options)=>emitted.push({kind,content,options})};
 await dispatchStructuredInvoices(ctx,f.documents,{id:f.documentId,sourceSha256:f.sourceHash,extraction:{pageCount:3}});
 assert.equal(emitted.length,3);
 for(const [index,event] of emitted.entries()){
  assert.equal(event.kind,'invoice.structure_blocked');
  assert.deepEqual(event.content.missing,['currency']);
  assert.equal(event.content.reference,f.documents[index].facts.reference.value);
  assert.deepEqual(event.options.dependencies,[...EVIDENCE_DEPENDENCIES,'hint.invoice']);
 }
});

test('structure dispatch preserves cited tax roles and Gemini context on the extracted invoice event',async t=>{
 const f=fixture(t),emitted=[];
 const invoice={...f.documents[0],context:[{value:'Business conference admission',source:{page:1,quote:'Business conference admission',doc:f.documentId,imageSha256:'image-hash'}}],facts:{...f.documents[0].facts,currency:{value:'EUR',source:{page:1,quote:'EUR',doc:f.documentId}}},
  taxContext:{supplyKind:'event_admission',legalSupplierRole:'unresolved',issuer:{value:'Weezevent',source:{page:1,quote:'Weezevent'}},event_venue:null}};
 const ctx={registry:f.registry,event:{caseId:'mail'},case:f.registry.case('mail'),read:(_request,call)=>call(),services:{workspace:f.workspace,rpc:async()=>[{id:1,name:'EUR'}]},enqueue:(kind,content)=>emitted.push({kind,content})};
 await dispatchStructuredInvoices(ctx,[invoice],{id:f.documentId,sourceSha256:f.sourceHash,extraction:{pageCount:1,embedded:{text:'Early Bird Ticket'}}});
 assert.equal(emitted[0].kind,'invoice.extracted');
 assert.deepEqual(emitted[0].content.taxContext,invoice.taxContext);
 assert.deepEqual(emitted[0].content.invoiceContext,invoice.context);
 assert.match(emitted[0].content.sourcePart.text,/Weezevent/);
});

test('an invoice addressed to the requester reaches whole-invoice relationship review',async t=>{
 const f=fixture(t),emitted=[];
 const invoice={...f.documents[0],relationship:'unresolved',relationship_evidence:'Named buyer is the requester',
  facts:{...f.documents[0].facts,currency:{value:'EUR',source:{page:1,quote:'EUR',doc:f.documentId}}},
  taxContext:{issuer:{value:'Contractor',source:{page:1,quote:'Contractor'}}}};
 const ctx={registry:f.registry,event:{caseId:'mail'},case:f.registry.case('mail'),read:(_request,call)=>call(),
  services:{workspace:f.workspace,rpc:async()=>[{id:1,name:'EUR'}]},enqueue:(kind,content)=>emitted.push({kind,content})};
 await dispatchStructuredInvoices(ctx,[invoice],{id:f.documentId,sourceSha256:f.sourceHash,extraction:{pageCount:1,embedded:{text:'invoice 027'}}});
 assert.equal(emitted[0].kind,'invoice.extracted');
 assert.equal(emitted[0].content.relationshipUnresolved,true);
});

test('currency blockers become explicit client requests and a referenced hint resumes all three invoices',async t=>{
 const f=fixture(t);
 await f.run('original');
 for(const {id} of f.blocked){
  const event=getEvent(f.registry,id);
  assert.equal(event.bucket,'replayable');assert.equal(event.detail.owner,'client');
  assert.match(event.detail.request,/three-letter currency code/);
 }
 const snapshot=correspondenceSnapshot(f.registry,{job:{id:'original',message:{external_message_id:'original'}},mailCaseId:'mail'});
 assert.equal(snapshot.clientRequests.length,3);
 f.hint('reply','Invoices 027–029 are in PHP.');
 await f.run('reply');
 for(const [index,{id,caseId}] of f.blocked.entries()){
  assert.equal(getEvent(f.registry,id).bucket,'finalized');
  assert.equal(eventAttempts(f.registry,id).length,2);
  const extracted=getEvent(f.registry,caseId);
  assert.equal(extracted.kind,'invoice.extracted');assert.equal(extracted.content.currencyId,7);
  assert.equal(extracted.content.facts.currency.value,'PHP');
  assert.equal(extracted.content.facts.currency.source.quote,'Invoices 027–029 are in PHP.');
  assert.equal(extracted.content.facts.reference.value,f.documents[index].facts.reference.value);
  assert.match(extracted.content.sourcePart.text,new RegExp(`invoice ${f.documents[index].facts.reference.value}`));
  assert.doesNotMatch(extracted.content.sourcePart.text,new RegExp(`invoice ${f.documents[(index+1)%3].facts.reference.value}`));
  assert.equal(extracted.tags.run_id,'reply');
  assert.equal(extracted.tags.resolved_event_id,id);
 }
 await f.run('reply');
 assert.equal(listEvents(f.registry,{kind:'invoice.extracted'}).length,3);
 for(const {id} of f.blocked)assert.equal(eventAttempts(f.registry,id).length,2);
});

test('an unrelated currency hint leaves invoices parked without recording them',async t=>{
 const f=fixture(t);await f.run('original');
 f.hint('reply','Invoice 099 is in EUR.');await f.run('reply');
 for(const {id,caseId} of f.blocked){assert.equal(getEvent(f.registry,id).bucket,'replayable');assert.equal(getEvent(f.registry,caseId),null);}
 assert.equal(listEvents(f.registry,{kind:'invoice.extracted'}).length,0);
});

test('a prior-run hint cannot resolve a newly parked invoice',async t=>{
 const f=fixture(t);
 f.hint('old','Invoices 027–029 are in PHP.');
 await f.run('new');
 for(const {id,caseId} of f.blocked){assert.equal(getEvent(f.registry,id).bucket,'replayable');assert.equal(getEvent(f.registry,caseId),null);}
});

for(const status of ['proforma','quotation','outside_requested_scope'])test(`${status} is retained without invoking accounting or currency lookup`,async t=>{
 const f=fixture(t),emitted=[];
 const invoice={...f.documents[0],posting_status:status,posting_reason:'Source is not eligible for this request'};
 const ctx={registry:f.registry,event:{caseId:'mail'},case:f.registry.case('mail'),services:{workspace:f.workspace,rpc:async()=>{throw Error('Ineligible source must never invoke Odoo');}},enqueue:(kind,content,options)=>emitted.push({kind,content,options})};
 await dispatchStructuredInvoices(ctx,[invoice],{id:f.documentId,sourceSha256:f.sourceHash,extraction:{pageCount:1}});
 assert.equal(emitted.length,1);assert.equal(emitted[0].kind,'invoice.structure_blocked');assert.equal(emitted[0].content.postingStatus,status);
 assert.ok(f.registry.case(emitted[0].options.caseId));
});
