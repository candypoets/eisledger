import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {documentRelationship,relationshipDependencies} from './document_relationship.mjs';

test('an unlabelled export waits across runs for an actual source-identified companion',async t=>{
 const root=mkdtempSync(join(tmpdir(),'document-relationship-')),registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 registry.createCase({caseId:'export',workflow:'document',version:'1',data:{company:{name:'Example SARL'}}});
 const source=registry.addExtraction({documentId:'export',sourceHash:'a'.repeat(64),text:'date,reference,account,debit,credit\n2025-01-04,INV-01,400,117,0\n',provenance:{sourcePath:'inbox/ledger.csv'}});
 registry.attachEvidence('export',{...source,role:'document',expectedRevision:registry.case('export').revision});
 const classification={sourceId:source.extractionId,sourceHash:'a'.repeat(64),kind:'supporting',scope:'unclear',category:'needs_review',suggestedCategory:'company_records',reason:'uncertain_classification'};
 const catalog=defineEventCatalog({'document.relationship_required':{handler:documentRelationship},'document.classified':{terminal:true},'document.archived':{terminal:true},'invoice.extracted':{terminal:true}});
 upsertEvent(registry,{id:'waiting',kind:'document.relationship_required',caseId:'export',content:{classification},dependencies:relationshipDependencies,tags:{run_id:'old'}},{catalog});
 let asks=0;const run=runId=>runEventLoop(registry,catalog,{actor:'test',services:{runId,ask:async()=>{asks++;return {answers:{evidence_0:{choice:'linked',confidence:1,probabilities:{linked:1}}}}}}});
 await run('old');const before=getEvent(registry,'waiting');assert.equal(before.bucket,'replayable');assert.equal(asks,0);
 await run('again');assert.equal(asks,0);
 registry.createCase({caseId:'invoice',workflow:'document',version:'1'});
 const invoice=registry.addExtraction({documentId:'invoice',sourceHash:'b'.repeat(64),text:'Invoice INV-01\nIssuer: Example SARL\nCustomer: Other SARL',provenance:{sourcePath:'inbox/invoice.pdf'}});
 registry.attachEvidence('invoice',{...invoice,role:'document',expectedRevision:registry.case('invoice').revision});
 upsertEvent(registry,{id:'classified',kind:'document.classified',caseId:'invoice',content:{classification:{sourceId:invoice.extractionId,sourceHash:'b'.repeat(64),kind:'invoice',scope:'tenant',category:'sales_invoices'}}},{catalog});
 upsertEvent(registry,{id:'archived',kind:'document.archived',parentId:'classified',caseId:'invoice',content:{documentId:'invoice',category:'sales_invoices'}},{catalog});
 upsertEvent(registry,{id:'extracted',kind:'invoice.extracted',content:{documentId:'invoice',sourceHash:'b'.repeat(64),facts:{reference:{value:'INV-01'}}}},{catalog});
 await run('new');const after=getEvent(registry,'waiting');assert.equal(after.bucket,'finalized',JSON.stringify(after));assert.deepEqual(after.dependencies,before.dependencies);assert.deepEqual(after.tags,before.tags);assert.deepEqual(after.content,before.content);
 const result=listEvents(registry,{kind:'document.classified'}).find(e=>e.id!=='classified');assert.equal(result.tags.run_id,'new');assert.equal(result.tags.resolved_event_id,'waiting');assert.equal(result.tags.unblocked_by[0].eventId,'extracted');assert.equal(result.content.classification.scope,'tenant');assert.equal(asks,1);
});

test('customer status evidence can link by an exact invoiced party without quoting an invoice number',async t=>{
 const root=mkdtempSync(join(tmpdir(),'customer-status-')),registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 registry.createCase({caseId:'status',workflow:'document',version:'1',data:{company:{name:'Tenant SARL'}}});
 const source=registry.addExtraction({documentId:'status',sourceHash:'a'.repeat(64),text:'Customer status evidence — Eiche Gestaltung GmbH\nTenant SARL\nEiche Gestaltung GmbH is a German taxable business.',provenance:{sourcePath:'inbox/status.pdf'}});
 registry.attachEvidence('status',{...source,role:'document',expectedRevision:registry.case('status').revision});
 registry.createCase({caseId:'invoice',workflow:'document',version:'1'});
 const invoice=registry.addExtraction({documentId:'invoice',sourceHash:'b'.repeat(64),text:'Invoice EU-04\nIssuer: Tenant SARL\nCustomer: Eiche Gestaltung GmbH',provenance:{sourcePath:'inbox/invoice.pdf'}});
 registry.attachEvidence('invoice',{...invoice,role:'document',expectedRevision:registry.case('invoice').revision});
 const classification={sourceId:source.extractionId,sourceHash:'a'.repeat(64),kind:'supporting',scope:'unclear',category:'needs_review',suggestedCategory:'company_records',reason:'uncertain_classification'};
 const catalog=defineEventCatalog({'document.relationship_required':{handler:documentRelationship},'document.classified':{terminal:true},'document.archived':{terminal:true},'invoice.extracted':{terminal:true}});
 upsertEvent(registry,{id:'invoice-classified',kind:'document.classified',caseId:'invoice',content:{classification:{sourceId:invoice.extractionId,sourceHash:'b'.repeat(64),kind:'invoice',scope:'tenant',category:'sales_invoices'}}},{catalog});
 upsertEvent(registry,{id:'invoice-archived',kind:'document.archived',parentId:'invoice-classified',caseId:'invoice',content:{documentId:'invoice',category:'sales_invoices'}},{catalog});
 upsertEvent(registry,{id:'invoice-extracted',kind:'invoice.extracted',content:{documentId:'invoice',sourceHash:'b'.repeat(64),facts:{reference:{value:'EU-04'},partner:{value:'Eiche Gestaltung GmbH (DE)'}}}},{catalog});
 upsertEvent(registry,{id:'relationship',kind:'document.relationship_required',caseId:'status',content:{classification},dependencies:relationshipDependencies,tags:{run_id:'current'}},{catalog});
 let prompt;await runEventLoop(registry,catalog,{actor:'test',services:{runId:'current',ask:async packet=>{prompt=packet;return {answers:{evidence_0:{choice:'linked',confidence:1,probabilities:{linked:1}}}}}}});
 assert.equal(getEvent(registry,'relationship').bucket,'finalized',JSON.stringify(getEvent(registry,'relationship')));assert.equal(prompt.state.companions[0].matchBasis,'exact_named_party');
 const resolved=listEvents(registry,{kind:'document.classified'}).at(-1);assert.equal(resolved.content.classification.scope,'tenant');assert.equal(resolved.tags.resolved_event_id,'relationship');
});
