import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fixture} from './email_fixture.mjs';
import {runTenantJob} from './engine.mjs';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,listEvents,getEvent} from '../workflow-runtime/index.mjs';
import {documentPeriod} from './document_events.mjs';
import {dateFacets,PERIOD_DEPENDENCIES,downstreamDocumentDates} from './document_period.mjs';
import {digest} from './document_intake.mjs';

test('actual email invoice and bank handlers resolve archive periods before vault without another model call',async t=>{
 const f=fixture(t);await runTenantJob({...f});
 const first=listEvents(f.registry,{kind:'document.period_resolved'});assert.equal(first.length,1);
 assert.equal(first[0].content.fiscalYear,'2025');assert.equal(first[0].content.period,'2025-01');assert.equal(first[0].content.evidence.kind,'invoice.extracted');
 const parent=getEvent(f.registry,first[0].parentId);assert.deepEqual(parent.dependencies,[...PERIOD_DEPENDENCIES].sort());
 assert.equal(parent.bucket,'finalized');assert.ok(f.registry.get("SELECT rowid FROM domain_events WHERE id=?",first[0].id).rowid<f.registry.get("SELECT rowid FROM domain_events WHERE kind='accounting.settled' ORDER BY rowid LIMIT 1").rowid);
 f.reopen();f.bankEmail();await runTenantJob({...f});
 const bank=listEvents(f.registry,{kind:'document.period_resolved'}).find(e=>e.content.evidence.kind==='bank_statement.mapped');
 assert.ok(bank);assert.equal(bank.content.fiscalYear,'2025');assert.equal(bank.content.period,'2025-01');
 assert.ok(f.questions.every(node=>!node?.startsWith('document.period')));
});

test('legacy period subscription wakes broadly but resolves only from matching retained source evidence',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'period-replay-')),options={path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1};let registry=new Registry(options);
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const text='Invoice date: 2025-03-04',sha=digest(text),span={text:'2025-03-04',startByte:14,endByte:24,sourceSha256:sha,textSha256:sha};
 registry.createCase({caseId:'doc',workflow:'document',version:'1',data:{company:{fiscalYearEnd:{month:12,day:31}}}});
 const source=registry.addExtraction({documentId:'doc',sourceHash:sha,text,provenance:{sourcePath:'inbox/doc.pdf'}});registry.attachEvidence('doc',{...source,role:'document',expectedRevision:registry.case('doc').revision});
 const catalog=defineEventCatalog({'document.classified':{terminal:true},'document.archived':{terminal:true},'invoice.extracted':{terminal:true},'document.period_required':{handler:documentPeriod},'document.period_resolved':{terminal:true}});
 upsertEvent(registry,{id:'classification',caseId:'doc',kind:'document.classified',content:{documentId:'doc',classification:{kind:'invoice',sourceId:source.extractionId,sourceHash:sha,category:'sales_invoices'}}},{catalog});
 upsertEvent(registry,{id:'legacy',caseId:'doc',kind:'document.period_required',content:{documentId:'doc'},dependencies:['document.classified','document.archived'],tags:{run_id:'old'}},{catalog});
 await runEventLoop(registry,catalog,{actor:'test',services:{runId:'old'}});const before=getEvent(registry,'legacy');assert.equal(before.bucket,'replayable');registry.close();registry=new Registry(options);
 upsertEvent(registry,{id:'unrelated',kind:'invoice.extracted',content:{documentId:'other',sourceHash:sha,facts:{date:{value:'2025-03-04',source:span}}}},{catalog});
 upsertEvent(registry,{id:'broad-one',kind:'document.archived',content:{}},{catalog});await runEventLoop(registry,catalog,{actor:'test',services:{runId:'new'}});assert.equal(getEvent(registry,'legacy').bucket,'replayable');
 upsertEvent(registry,{id:'invalid-span',kind:'invoice.extracted',content:{documentId:'doc',sourceHash:sha,facts:{date:{value:'2025-03-04',source:{...span,startByte:13}}}}},{catalog});
 upsertEvent(registry,{id:'invalid-wake',kind:'document.archived',content:{}},{catalog});await runEventLoop(registry,catalog,{actor:'test',services:{runId:'new'}});assert.equal(getEvent(registry,'legacy').bucket,'replayable');
 upsertEvent(registry,{id:'actual',kind:'invoice.extracted',content:{documentId:'doc',sourceHash:sha,facts:{date:{value:'2025-03-04',source:span}}}},{catalog});
 await runEventLoop(registry,catalog,{actor:'test',services:{runId:'new'}});assert.equal(getEvent(registry,'legacy').bucket,'replayable','Old dependency list is not extended');
 upsertEvent(registry,{id:'broad-two',kind:'document.archived',content:{}},{catalog});await runEventLoop(registry,catalog,{actor:'test',services:{runId:'new'}});
 const after=getEvent(registry,'legacy');assert.equal(after.bucket,'finalized');for(const field of ['content','tags','dependencies'])assert.deepEqual(after[field],before[field]);
 const resolved=listEvents(registry,{kind:'document.period_resolved'})[0];assert.equal(resolved.tags.run_id,'new');assert.equal(resolved.tags.resolved_event_id,'legacy');assert.equal(resolved.content.evidence.eventId,'actual');assert.equal(resolved.content.fiscalYear,'2025');
});

test('document fiscal facets use supplied native boundaries and retain multiple periods',()=>{
 const evidence={dates:[{kind:'date',value:'2025-01-02'},{kind:'date',value:'2025-02-03'}]};
 assert.equal(dateFacets(evidence,{}),null);
 assert.deepEqual(dateFacets(evidence,{fiscalYearEnd:{month:12,day:31}}),{fiscalYear:'2025',period:null,fiscalYears:['2025'],periods:['2025-01','2025-02']});
 assert.equal(dateFacets(evidence,{fiscalYearEnd:{month:6,day:30}}),null);
 assert.equal(dateFacets(evidence,{fiscalPeriods:[{label:'2024',dateFrom:'2024-07-01',dateTo:'2025-06-30'}]}).fiscalYear,'2024');
});


test('reuse accepted image-backed invoice dates without requiring OCR spans',t=>{
 const workspace=mkdtempSync(join(tmpdir(),'visual-period-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const source=registry.addExtraction({documentId:'doc',sourceHash:'a'.repeat(64),text:'OCR missed the date',provenance:{sourcePath:'inbox/doc.pdf'}});
 registry.createCase({caseId:'doc',workflow:'document',version:'1',data:{}});
 const catalog=defineEventCatalog({'invoice.extracted':{terminal:true}});
 const date={value:'2026-04-10',source:{doc:'doc',sourceSha256:'a'.repeat(64),imageSha256:'b'.repeat(64),
  page:1,quote:'10 avril 2026',printedValue:'10 avril 2026',normalizationReason:'Canonical ISO date',evidenceKind:'model_structured_extraction'}};
 upsertEvent(registry,{id:'visual',caseId:'doc',kind:'invoice.extracted',content:{documentId:'doc',sourceHash:'a'.repeat(64),facts:{date}}},{catalog});
 const result=downstreamDocumentDates(registry,registry.extraction(source.extractionId));
 assert.equal(result.dates[0].value,'2026-04-10');
 assert.deepEqual(result.dates[0].source,date.source);
 assert.equal(dateFacets(result,{fiscalYearEnd:{month:12,day:31}}).fiscalYear,'2026');
});

test('image-backed dating does not cross document identity or accept an invalid calendar date',t=>{
 const workspace=mkdtempSync(join(tmpdir(),'visual-period-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const source=registry.addExtraction({documentId:'doc',sourceHash:'a'.repeat(64),text:'OCR',provenance:{sourcePath:'inbox/doc.pdf'}});
 registry.createCase({caseId:'doc',workflow:'document',version:'1',data:{}});
 const catalog=defineEventCatalog({'invoice.extracted':{terminal:true}});
 for(const [id,value,doc] of [['wrong','2026-04-10','another'],['invalid','2026-02-30','doc']]){
  upsertEvent(registry,{id,caseId:'doc',kind:'invoice.extracted',content:{documentId:'doc',sourceHash:'a'.repeat(64),
   facts:{date:{value,source:{doc,sourceSha256:'a'.repeat(64),imageSha256:'b'.repeat(64),page:1,quote:value,evidenceKind:'model_structured_extraction'}}}}},{catalog});
 }
 assert.equal(downstreamDocumentDates(registry,registry.extraction(source.extractionId)),null);
});


test('bank dates reuse native-verified imported row provenance without statement balances',t=>{
 const workspace=mkdtempSync(join(tmpdir(),'bank-period-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'doc',workflow:'document',version:'1',data:{}});
 const quote='03/04/2026 Supplier payment 10,00';
 const added=registry.addExtraction({documentId:'doc',sourceHash:'a'.repeat(64),text:quote,provenance:{sourcePath:'inbox/doc.pdf'}});
 const source=registry.extraction(added.extractionId);
 const catalog=defineEventCatalog({'bank_statement.imported':{terminal:true}});
 const date={raw:'03/04/2026',value:'2026-04-03',quote,startByte:0,endByte:Buffer.byteLength(quote),sourceSha256:source.source_hash,textSha256:source.text_hash,dateConvention:'DMY'};
 upsertEvent(registry,{id:'bank',caseId:'doc',kind:'bank_statement.imported',content:{documentId:'doc',sourceHash:source.source_hash,
  statement:{status:'needs_client_input'},rows:[{readback:{date:'2026-04-03'},source:{date}}]}},{catalog});
 const result=downstreamDocumentDates(registry,source);
 assert.equal(result.dates[0].value,'2026-04-03');
 assert.equal(result.basis,'movement_dates');
 assert.deepEqual(result.dates[0].source,date);
});
