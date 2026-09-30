import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {handlers} from './accounting_events.mjs';
import {assessInvoiceStructure} from './invoice_structure_events.mjs';

function fixture(t){
 const workspace=mkdtempSync(join(tmpdir(),'company-evidence-order-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'mail',workflow:'mail',version:'1'});
 registry.createCase({caseId:'doc',workflow:'document',version:'1'});
 registry.createCase({caseId:'invoice',workflow:'accounting-invoice',version:'1'});
 const source=registry.addExtraction({documentId:'doc',sourceHash:'a'.repeat(64),text:'Actino SARL TVA LU26298781',provenance:{sourcePath:'invoice.pdf'}});
 registry.attachEvidence('doc',{...source,role:'document',expectedRevision:registry.case('doc').revision});
 return {registry,workspace,source};
}

test('invoice VAT is persisted and signaled before a later assessment failure',async t=>{
 const f=fixture(t);let company={id:1,name:'Actino SARL',vat:false};const writes=[];let assessmentReached=false;
 const catalog=defineEventCatalog({
  'email.received':{terminal:true},'document.classified':{terminal:true},'document.archived':{terminal:true},
  'invoice.extracted':{handler:handlers.invoiceCounterpartyStage},'invoice.company_updated':{terminal:true},
 });
 const add=e=>upsertEvent(f.registry,{...e,tags:{run_id:'test'}},{catalog,actor:'test'});
 add({id:'mail',caseId:'mail',kind:'email.received',content:{message:{body:'Register these invoices'}}});
 add({id:'classified',caseId:'doc',kind:'document.classified',content:{classification:{scope:'tenant',kind:'invoice',category:'purchase_invoices',sourceId:f.source.extractionId,sourceHash:'a'.repeat(64)}}});
 add({id:'archived',caseId:'doc',parentId:'classified',kind:'document.archived',content:{documentId:'doc',category:'purchase_invoices'}});
 const fact=(value,quote)=>({value,source:{page:1,quote}});
 add({id:'invoice',caseId:'invoice',parentId:'mail',kind:'invoice.extracted',dependencies:['invoice.company_updated'],content:{documentId:'doc',direction:'purchase',taxContext:{buyer:fact('Actino SARL','Actino SARL'),buyer_vat:fact('LU26298781','TVA LU26298781')}}});
 await runEventLoop(f.registry,catalog,{actor:'test',services:{workspace:f.workspace,runId:'test',interpretInvoiceStructure:async()=>{},rpc:async(model,method,args)=>{
  if(model==='res.company'&&method==='fields_get')return {};
  if(model==='res.company'&&method==='read')return [{...company}];
  if(model==='res.company'&&method==='write'){writes.push(args[1]);Object.assign(company,args[1]);return true;}
  assessmentReached=true;throw Error('Deliberate later assessment failure');
 }}});
 assert.deepEqual(writes,[{vat:'LU26298781'}]);
 assert.equal(getEvent(f.registry,'invoice').bucket,'failed');
 assert.equal(listEvents(f.registry,{kind:'invoice.company_updated'}).length,1);
});

test('rejected invoice VAT is durable and later assessment still runs',async t=>{
 const f=fixture(t);let company={id:1,name:'Actino SARL',vat:false};const writes=[];let assessmentReached=false;
 const catalog=defineEventCatalog({
  'email.received':{terminal:true},'document.classified':{terminal:true},'document.archived':{terminal:true},
  'invoice.extracted':{handler:handlers.invoiceCounterpartyStage},'invoice.company_updated':{terminal:true},'invoice.company_identity_rejected':{terminal:true},
 });
 const add=e=>upsertEvent(f.registry,{...e,tags:{run_id:'test'}},{catalog,actor:'test'});
 add({id:'mail',caseId:'mail',kind:'email.received',content:{message:{body:'Register these invoices'}}});
 add({id:'classified',caseId:'doc',kind:'document.classified',content:{classification:{scope:'tenant',kind:'invoice',category:'purchase_invoices',sourceId:f.source.extractionId,sourceHash:'a'.repeat(64)}}});
 add({id:'archived',caseId:'doc',parentId:'classified',kind:'document.archived',content:{documentId:'doc',category:'purchase_invoices'}});
 const fact=(value,quote)=>({value,source:{page:1,quote}});
 add({id:'invoice',caseId:'invoice',parentId:'mail',kind:'invoice.extracted',dependencies:['invoice.company_updated'],content:{documentId:'doc',direction:'purchase',taxContext:{buyer:fact('Actino SARL','Actino SARL'),buyer_vat:fact('LU26298781','TVA LU26298781')}}});
 await runEventLoop(f.registry,catalog,{actor:'test',services:{workspace:f.workspace,runId:'test',interpretInvoiceStructure:async()=>{},rpc:async(model,method,args)=>{
  if(model==='res.company'&&method==='fields_get')return {};
  if(model==='res.company'&&method==='read')return [{...company}];
  if(model==='res.company'&&method==='write'){writes.push(args[1]);throw Object.assign(Error('Rejected VAT'),{code:'ODOO_VALIDATION_REJECTED',odooReason:'VAT number is invalid'});}
  assessmentReached=true;throw Error('Deliberate later assessment failure');
 }}});
 assert.deepEqual(writes,[{vat:'LU26298781'}]);
 assert.equal(getEvent(f.registry,'invoice').bucket,'failed');
 assert.equal(company.vat,false);
 assert.equal(listEvents(f.registry,{kind:'invoice.company_updated'}).length,0);
 const [rejection]=listEvents(f.registry,{kind:'invoice.company_identity_rejected'});
 assert.equal(rejection.content.rejectedVat,'LU26298781');assert.equal(rejection.content.reason,'VAT number is invalid');
 const history=f.registry.history('invoice');
 assert.equal(history.filter(e=>e.type==='accounting_rpc_rejected').length,1);
 assert.equal(history.filter(e=>e.type==='accounting_rpc_uncertain').length,0);
 assert.equal(assessmentReached,true);
});

test('visual extraction waits for an active company hint even when Odoo is already named',async t=>{
 const f=fixture(t);let release;const entered=new Promise(resolve=>{release=resolve;});let enriched=false,parsed=false;
 const catalog=defineEventCatalog({'email.received':{terminal:true},'invoice.structure_requested':{handler:assessInvoiceStructure},
  'hint.company':{handler:async ctx=>{await entered;enriched=true;ctx.finalize();}}});
 const add=e=>upsertEvent(f.registry,{...e,tags:{run_id:'test'}},{catalog,actor:'test'});
 add({id:'mail',caseId:'mail',kind:'email.received',content:{message:{body:'Actino SARL'}}});
 add({id:'structure',caseId:'doc',parentId:'mail',kind:'invoice.structure_requested',dependencies:['hint.company'],content:{sourceId:f.source.extractionId,sourceHash:'a'.repeat(64)}});
 add({id:'hint',caseId:'mail',parentId:'mail',kind:'hint.company',content:{}});
 await runEventLoop(f.registry,catalog,{actor:'test',concurrency:2,onOutcome:e=>{if(e.id==='structure'&&e.bucket==='replayable')release();},services:{
  rpc:async()=>{assert.equal(enriched,true);return [{id:1,name:'Actino SARL',company_registry:'B179563'}];},
  interpretInvoiceStructure:async({company})=>{assert.equal(company.company_registry,'B179563');parsed=true;throw Error('Stop after observing context');},
 }});
 assert.equal(parsed,true);
});
