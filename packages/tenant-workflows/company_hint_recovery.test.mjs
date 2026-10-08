import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,eventAttempts} from '../workflow-runtime/index.mjs';
import {documentReceived,documentClassificationDependencies} from './document_events.mjs';
import {mailHintCatalog} from './mail_hint_events.mjs';

for(const during of [false,true])test(`company hint wakes classification ${during?'when identity commits during classification':'from an earlier run'} using fresh Odoo context`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'company-wake-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test-ledger',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const placeholder={name:'Company name pending verification'};
 registry.createCase({caseId:'doc',workflow:'document-intake',version:'6',data:{company:placeholder}});
 registry.createCase({caseId:'mail',workflow:'mail-intake',version:'1'});
 const source=registry.addExtraction({documentId:'doc',sourceHash:'a'.repeat(64),text:'Invoice to ACME SARL for supplied services.',provenance:{status:'processed',warnings:[],sourcePath:'inbox/invoice.pdf',textKind:'embedded'}});
 registry.attachEvidence('doc',{...source,role:'document',expectedRevision:registry.case('doc').revision});
 const catalog=defineEventCatalog({...mailHintCatalog,'email.received':{terminal:true},'document.received':{handler:documentReceived},'document.classified':{terminal:true}});
 const add=(event,run='original')=>upsertEvent(registry,{...event,tags:{run_id:run}},{catalog,actor:run});
 add({id:'document',caseId:'doc',kind:'document.received',dependencies:documentClassificationDependencies,content:{documentId:'doc',extractionId:source.extractionId}});
 const original=getEvent(registry,'document');
 let native={id:1,...placeholder,company_registry:false,vat:false},writes=0,release;
 const updated=new Promise(resolve=>{release=resolve;});
 const contexts=[];
 const services={workspace,runId:'original',archive:{verifySource:async()=>true},
  rpc:async(model,method,args)=>{assert.equal(model,'res.company');if(method==='read')return [{...native}];Object.assign(native,args[1]);writes++;return true;},
  resolveCompanyHint:async()=>({name:'ACME SARL',rcs:'B123'}),
  companyResearch:{searchRcs:async()=>({results:[{rcs_number:'B123',legal_name:'ACME SARL'}]}),profile:async()=>({rcs_number:'B123',legal_name:'ACME SARL',identity_filing_id:'f'}),filing:async()=>({filing_id:'f',rcs_number:'B123',legal_name:'ACME SARL',sources:[{archive_sha256:'b'.repeat(64)}]})},
  ask:async packet=>{
   contexts.push(packet.state.company.name);
   if(during&&packet.state.company.name===placeholder.name)await updated;
   const values={kind:'invoice',category:'purchase_invoices',companyRole:'buyer',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
   return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:values[k],confidence:1,probabilities:{[values[k]]:1}}]))};
  }};
 const addHint=()=>{
  add({id:'mail-source',caseId:'mail',kind:'email.received',content:{message:{body:'ACME SARL B123',subject:''}}},'reply');
  add({id:'hint',caseId:'mail',kind:'hint.company',content:{hint:{kind:'company',text:'ACME SARL B123',quote:'ACME SARL B123'},source:{mailEventId:'mail-source'},index:0}},'reply');
 };
 if(!during){
  await runEventLoop(registry,catalog,{services,actor:'original'});
  assert.equal(getEvent(registry,'document').bucket,'replayable');
  assert.equal(listEvents(registry,{kind:'document.classified'}).length,0);
  addHint();
 }else addHint();
 await runEventLoop(registry,catalog,{services:{...services,runId:'reply'},actor:'reply',concurrency:2,
  onOutcome:event=>{if(event.id==='hint'){assert.equal(native.name,'ACME SARL');release();}}});
 assert.equal(writes,1);
 const final=getEvent(registry,'document');assert.equal(final.bucket,'finalized',JSON.stringify({events:listEvents(registry).map(e=>({kind:e.kind,bucket:e.bucket,reason:e.reason,detail:e.detail})),contexts,native}));
 assert.deepEqual(final.content,original.content);assert.deepEqual(final.dependencies,original.dependencies);assert.deepEqual(final.tags,original.tags);
 assert.equal(eventAttempts(registry,'document').length,2);
 assert.ok(contexts.includes(placeholder.name));assert.ok(contexts.includes('ACME SARL'));
 assert.equal(registry.case('doc').data.company.name,placeholder.name);
 const classification=listEvents(registry,{kind:'document.classified'});assert.equal(classification.length,1);assert.equal(classification[0].content.classification.reason,null);assert.equal(classification[0].tags.run_id,'reply');assert.equal(classification[0].content.companyContext.name,'ACME SARL');
 assert.equal(listEvents(registry,{kind:'hint.company_updated'}).length,0);assert.equal(listEvents(registry,{kind:'hint.company_researched'}).length,0);
 await runEventLoop(registry,catalog,{services,actor:'repeat'});assert.equal(eventAttempts(registry,'document').length,2);
});

test('mail interpretation publishes hints before document dispatch without waiting for company lookup',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'mail-hint-order-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'mail',workflow:'mail',version:'1'});registry.createCase({caseId:'doc',workflow:'document',version:'1'});
 let release;const classified=new Promise(resolve=>{release=resolve;});let seen=false;
 const catalog=defineEventCatalog({...mailHintCatalog,'email.received':{terminal:true},
  'hint.company':{handler:async ctx=>{await classified;ctx.finalize();}},
  'document.received':{handler:async ctx=>{assert.equal(listEvents(registry,{kind:'hint.company'}).length,1);assert.deepEqual(ctx.event.dependencies,documentClassificationDependencies);seen=true;release();ctx.finalize();}}});
 upsertEvent(registry,{id:'mail',caseId:'mail',kind:'email.received',content:{message:{body:'ACME SARL'},documents:[{caseId:'doc',documentId:'doc',extractionId:'source'}]}},{catalog,actor:'test'});
 upsertEvent(registry,{id:'interpret',caseId:'mail',parentId:'mail',kind:'email.interpret_requested',content:{}},{catalog,actor:'test'});
 await runEventLoop(registry,catalog,{actor:'test',concurrency:2,services:{interpretMail:async()=>({goal:null,hints:[{kind:'company',quote:'ACME SARL',text:'ACME SARL'}]})}});
 assert.equal(seen,true);assert.equal(getEvent(registry,'doc:source').parentId,'mail');
});

test('company update committed during an invoice decision is not lost when that decision parks',async t=>{
 const {stopStage}=await import('./accounting_events.mjs');
 const {EVIDENCE_DEPENDENCIES}=await import('./accounting_services.mjs');
 const workspace=mkdtempSync(join(tmpdir(),'invoice-company-race-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 let company={id:1,vat:null},release,started;
 const entered=new Promise(resolve=>{started=resolve;});
 const committed=new Promise(resolve=>{release=resolve;});
 const observed=[];
 const catalog=defineEventCatalog({
  'invoice.extracted':{handler:async ctx=>{
   const [current]=await ctx.services.rpc('res.company','read',[[1],['vat']]);observed.push(current.vat);
   if(!current.vat){started();await committed;stopStage(ctx,{status:'needs_review',reason:'company_vat_required'});}
   ctx.enqueue('invoice.counterparty_resolved',{companyVat:current.vat},{tags:{run_id:ctx.services.runId,resolved_event_id:ctx.event.id}});ctx.finalize();
  }},
  'invoice.company_updated':{handler:async ctx=>{await entered;company={id:1,vat:'LU12345678'};ctx.finalize();}},
  'invoice.counterparty_resolved':{terminal:true},
 });
 upsertEvent(registry,{id:'invoice',kind:'invoice.extracted',content:{documentId:'source'},dependencies:EVIDENCE_DEPENDENCIES,tags:{run_id:'original'}},{catalog,actor:'original'});
 const original=getEvent(registry,'invoice');
 upsertEvent(registry,{id:'company',kind:'invoice.company_updated',content:{companyId:1}},{catalog,actor:'reply'});
 await runEventLoop(registry,catalog,{actor:'reply',concurrency:2,services:{runId:'reply',rpc:async()=>[{...company}]},onOutcome:event=>{if(event.id==='company')release();}});
 const after=getEvent(registry,'invoice');assert.equal(after.bucket,'finalized');
 assert.deepEqual(observed,[null,'LU12345678']);assert.equal(eventAttempts(registry,'invoice').length,2);
 assert.deepEqual(after.dependencies,original.dependencies);assert.deepEqual(after.content,original.content);assert.deepEqual(after.tags,original.tags);
 const outcome=listEvents(registry,{kind:'invoice.counterparty_resolved'})[0];assert.equal(outcome.tags.run_id,'reply');assert.equal(outcome.content.companyVat,'LU12345678');
});

test('final recovery repairs a failed company interpretation and wakes waiting work',async t=>{
 const {applyAccountingRecovery}=await import('./accounting_recovery.mjs');
 const workspace=mkdtempSync(join(tmpdir(),'company-final-recovery-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'mail',workflow:'mail',version:'1'});
 registry.createCase({caseId:'invoice',workflow:'invoice',version:'1'});
 const catalog=defineEventCatalog({...mailHintCatalog,'email.received':{terminal:true},
  'accounting.recovery_decided':{handler:applyAccountingRecovery},
  'invoice.structure_requested':{handler:ctx=>{if(getEvent(registry,'hint').bucket!=='finalized')ctx.park('awaiting_company_hint');ctx.finalize();}}});
 upsertEvent(registry,{id:'source',caseId:'mail',kind:'email.received',content:{message:{body:'for ACME',subject:''}}},{catalog});
 upsertEvent(registry,{id:'hint',caseId:'mail',kind:'hint.company',tags:{run_id:'original'},content:{source:{mailEventId:'source'},hint:{kind:'company',quote:'for ACME',text:'ACME SARL'},index:0}},{catalog});
 upsertEvent(registry,{id:'invoice',caseId:'invoice',kind:'invoice.structure_requested',dependencies:['hint.company']},{catalog});
 let interpretations=0,writes=0;
 const services={workspace,runId:'original',resolveCompanyHint:async()=>{interpretations++;throw Error('Company interpreter response unavailable');},
  companyResearch:{searchName:async()=>({results:[]})},rpc:async(model,method)=>{if(method==='write'){writes++;return true;}return [{id:1,name:'ACME SARL',company_registry:false}];}};
 await runEventLoop(registry,catalog,{actor:'job:original',services});
 assert.equal(getEvent(registry,'hint').bucket,'failed');assert.equal(getEvent(registry,'invoice').bucket,'replayable');
 const original=getEvent(registry,'hint');
 upsertEvent(registry,{id:'recovery',caseId:'mail',kind:'accounting.recovery_decided',tags:{run_id:'current'},content:{eventId:'hint',action:'company_identity',companyIdentity:{name:'ACME',rcs:null,rationale:'Exact source-stated name'}}},{catalog});
 await runEventLoop(registry,catalog,{actor:'job:current',services:{...services,runId:'current'}});
 assert.equal(getEvent(registry,'hint').bucket,'finalized');assert.equal(getEvent(registry,'invoice').bucket,'finalized');
 assert.equal(interpretations,1);assert.equal(writes,0);
 for(const key of ['id','content','tags','dependencies'])assert.deepEqual(getEvent(registry,'hint')[key],original[key]);
});
