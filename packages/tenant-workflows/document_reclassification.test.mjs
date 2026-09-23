import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,mkdirSync,writeFileSync,readFileSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {documentRelationship} from './document_relationship.mjs';
import {documentClassified,documentPeriod} from './document_events.mjs';
import {documentArchive} from './document_archive.mjs';
import {digest} from './document_intake.mjs';

test('production relationship replay preserves one archive copy while classification changes',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'reclassify-')),registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});mkdirSync(join(workspace,'inbox'),{recursive:true});
 const text='date,reference,account,debit,credit\n2025-01-04,INV-01,400,117,0\n';writeFileSync(join(workspace,'inbox/ledger.csv'),text);
 registry.createCase({caseId:'export',workflow:'document',version:'1',data:{company:{name:'Example SARL'}}});
 const source=registry.addExtraction({documentId:'export',sourceHash:digest(text),text,provenance:{sourcePath:'inbox/ledger.csv'}});
 registry.attachEvidence('export',{...source,role:'document',expectedRevision:registry.case('export').revision});
 const classification={sourceId:source.extractionId,sourceHash:digest(text),kind:'supporting',scope:'unclear',completeness:'single',category:'needs_review',suggestedCategory:'company_records',reason:'uncertain_classification'};
 const catalog=defineEventCatalog({'document.relationship_required':{handler:documentRelationship},'document.classified':{handler:documentClassified},'document.period_required':{handler:documentPeriod},'document.period_resolved':{terminal:true},'document.archived':{terminal:true},'invoice.extracted':{terminal:true}});
 upsertEvent(registry,{id:'first-classification',kind:'document.classified',caseId:'export',content:{classification},tags:{run_id:'old'}},{catalog});
 const services={workspace,archive:documentArchive(workspace),admitAccounting:false,ask:async()=>({answers:{evidence_0:{choice:'linked',confidence:1,probabilities:{linked:1}}}})};
 await runEventLoop(registry,catalog,{actor:'test',services:{...services,runId:'old'}});
 const waiting=listEvents(registry,{kind:'document.relationship_required'})[0];assert.equal(waiting.bucket,'replayable');
 const first=listEvents(registry,{kind:'document.archived'})[0];const original=getEvent(registry,'first-classification');
 const invoiceText='Invoice INV-01\nIssuer: Example SARL\nCustomer: Other SARL';writeFileSync(join(workspace,'inbox/invoice.pdf'),invoiceText);
 registry.createCase({caseId:'invoice',workflow:'document',version:'1'});
 const invoice=registry.addExtraction({documentId:'invoice',sourceHash:digest(invoiceText),text:invoiceText,provenance:{sourcePath:'inbox/invoice.pdf'}});
 registry.attachEvidence('invoice',{...invoice,role:'document',expectedRevision:registry.case('invoice').revision});
 upsertEvent(registry,{id:'invoice-classified',kind:'document.classified',caseId:'invoice',content:{classification:{sourceId:invoice.extractionId,sourceHash:digest(invoiceText),kind:'invoice',scope:'tenant',category:'sales_invoices',fiscalYear:'2025'}}},{catalog});
 upsertEvent(registry,{id:'extracted',kind:'invoice.extracted',content:{documentId:'invoice',sourceHash:digest(invoiceText),facts:{reference:{value:'INV-01'}}}},{catalog});
 await runEventLoop(registry,catalog,{actor:'test',services:{...services,runId:'new'}});
 const rows=listEvents(registry,{kind:'document.archived'}).filter(e=>e.content.documentId==='export');
 assert.equal(rows.length,2,'New classification must finish archive publication');
 assert.equal(rows[1].content.category,'company_records');assert.equal(rows[1].content.path,first.content.path);
 assert.equal(readFileSync(join(workspace,first.content.path),'utf8'),text);
 assert.equal(readdirSync(join(workspace,'archive'),{recursive:true}).filter(p=>p.endsWith('export.csv')).length,1);
 for(const key of ['content','dependencies','tags'])assert.deepEqual(getEvent(registry,'first-classification')[key],original[key]);
 assert.equal(getEvent(registry,waiting.id).bucket,'finalized');
 assert.equal(listEvents(registry,{bucket:'failed'}).length,0);
});

test('reattached identical invoice archives the new occurrence without changing its economic event',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'repeated-source-')),registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 mkdirSync(join(workspace,'inbox'),{recursive:true});
 const text='Invoice INV-01\nIssuer: Example SARL\nCustomer: Other SARL';
 const catalog=defineEventCatalog({'document.classified':{handler:documentClassified},'document.archived':{terminal:true},'invoice.received':{terminal:true}});
 const services={workspace,archive:documentArchive(workspace),runId:'first'};
 for(const [documentId,runId] of [['first','first'],['second','second']]){
  const path=`inbox/${documentId}.pdf`;writeFileSync(join(workspace,path),text);
  registry.createCase({caseId:documentId,workflow:'document',version:'1',data:{company:{name:'Example SARL'}}});
  const source=registry.addExtraction({documentId,sourceHash:digest(text),text,provenance:{sourcePath:path}});
  registry.attachEvidence(documentId,{...source,role:'document',expectedRevision:registry.case(documentId).revision});
  upsertEvent(registry,{id:`${documentId}-classified`,kind:'document.classified',caseId:documentId,content:{classification:{sourceId:source.extractionId,sourceHash:digest(text),kind:'invoice',scope:'tenant',completeness:'single',category:'sales_invoices',fiscalYear:'2025'}},tags:{run_id:runId}},{catalog});
  await runEventLoop(registry,catalog,{actor:'test',services:{...services,runId}});
 }
 const received=listEvents(registry,{kind:'invoice.received'}),archives=listEvents(registry,{kind:'document.archived'});
 assert.equal(received.length,1);assert.equal(received[0].content.documentId,'first');assert.equal(received[0].tags.run_id,'first');
 assert.deepEqual(archives.map(e=>e.content.documentId).sort(),['first','second']);
 assert.equal(listEvents(registry,{bucket:'failed'}).length,0);
});

test('older classification can replay from its immutable extraction after case evidence advances',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'older-extraction-')),registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});mkdirSync(join(workspace,'inbox'),{recursive:true});
 registry.createCase({caseId:'document',workflow:'document',version:'1',data:{company:{name:'Example SARL'}}});
 const oldText='Invoice OLD-01',newText='Invoice OLD-01 corrected';
 for(const [text,path] of [[oldText,'inbox/old.pdf'],[newText,'inbox/new.pdf']])writeFileSync(join(workspace,path),text);
 const old=registry.addExtraction({documentId:'document',sourceHash:digest(oldText),text:oldText,provenance:{sourcePath:'inbox/old.pdf'}});
 registry.attachEvidence('document',{...old,role:'document',expectedRevision:registry.case('document').revision});
 const catalog=defineEventCatalog({'document.classified':{handler:documentClassified},'document.archived':{terminal:true}});
 upsertEvent(registry,{id:'old-classified',kind:'document.classified',caseId:'document',content:{documentId:'document',classification:{sourceId:old.extractionId,sourceHash:digest(oldText),kind:'supporting',scope:'tenant',completeness:'single',category:'company_records',fiscalYear:'2025'}},tags:{run_id:'old'}},{catalog});
 const newer=registry.addExtraction({documentId:'document',sourceHash:digest(newText),text:newText,provenance:{sourcePath:'inbox/new.pdf'}});
 registry.attachEvidence('document',{...newer,role:'document',expectedRevision:registry.case('document').revision});
 await runEventLoop(registry,catalog,{actor:'test',services:{workspace,archive:documentArchive(workspace),runId:'new'}});
 assert.equal(getEvent(registry,'old-classified').bucket,'finalized');
 assert.equal(getEvent(registry,'old-classified').tags.run_id,'old');
 assert.equal(readFileSync(join(workspace,listEvents(registry,{kind:'document.archived'})[0].content.path),'utf8'),oldText);
});
