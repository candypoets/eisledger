import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,listEvents,getEvent} from '../workflow-runtime/index.mjs';
import {registerDocument,digest} from './document_intake.mjs';
import {documentReceived,documentClassified} from './document_events.mjs';
import {tenantDocuments} from './accounting_events.mjs';

test('re-extraction projects only the current archived classification while preserving history',async t=>{
 const root=mkdtempSync(join(tmpdir(),'document-projection-'));
 const registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'tenant',ledgerId:'ledger',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const catalog=defineEventCatalog({
  'document.received':{handler:documentReceived},
  'document.classified':{handler:documentClassified},
  'document.archived':{terminal:true},
 });
 const services={admitAccounting:false,
  archive:{verifySource:async()=>true,copy:async plan=>({path:plan.archivePath})},
  ask:async packet=>{
   const corrected=packet.state.source.text.includes('corrected');
   const values={kind:corrected?'supporting':'invoice',companyRole:'seller',category:corrected?'correspondence':'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
   return {answers:Object.fromEntries(Object.keys(packet.questions).map(name=>[name,{choice:values[name],confidence:1,probabilities:{[values[name]]:1}}]))};
  },
 };
 const source={messageId:'<same@invalid>',sourcePath:'inbox/source.pdf',sourceHash:digest('unchanged original bytes'),company:{name:'Example',fiscalYearEnd:{month:12,day:31}}};
 const register=text=>registerDocument(registry,{...source,text});
 const dispatch=async caseId=>{
  const extraction=registry.evidence(caseId)[0];
  const id=`${caseId}:${extraction.id}`;
  upsertEvent(registry,{id,kind:'document.received',caseId,content:{documentId:extraction.document_id,extractionId:extraction.id}});
  await runEventLoop(registry,catalog,{actor:'projection-test',services});
  return id;
 };
 const caseId=register('Initial extraction');
 const originalId=await dispatch(caseId);
 const original=tenantDocuments(registry)[0];
 assert.equal(original.kind,'invoice');
 assert.equal(original.text,'Initial extraction');
 const originalClassification=getEvent(registry,`${originalId}:classified`).content.classification;
 assert.equal(getEvent(registry,originalId).result,null);
 assert.equal(register('corrected extraction'),caseId);
 // New text cannot inherit the previous extraction's accounting treatment
 // while its own classification/archive are still pending.
 assert.deepEqual(tenantDocuments(registry),[]);
 await dispatch(caseId);
 const current=tenantDocuments(registry);
 assert.equal(current.length,1);
 assert.equal(current[0].id,original.id);
 assert.equal(current[0].text,'corrected extraction');
 assert.equal(current[0].kind,'supporting');
 assert.equal(current[0].classification.category,'correspondence');
 assert.notEqual(current[0].classification.sourceId,original.classification.sourceId);
 assert.deepEqual(getEvent(registry,`${originalId}:classified`).content.classification,originalClassification);
 assert.equal(getEvent(registry,originalId).result,null);
 assert.equal(registry.extraction(original.classification.sourceId).text,'Initial extraction');
 const archives=listEvents(registry,{kind:'document.archived'});
 assert.equal(archives.length,2);
 // Re-publication remains auditable without duplicating current support.
 const latest=archives.find(e=>e.content.category==='correspondence');
 upsertEvent(registry,{id:'archive-republication',kind:'document.archived',caseId,parentId:latest.parentId,content:latest.content});
 await runEventLoop(registry,catalog,{actor:'projection-test',services});
 assert.equal(listEvents(registry,{kind:'document.archived'}).length,3);
 assert.deepEqual(tenantDocuments(registry),current);
});
