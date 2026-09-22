import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,upsertEvent,runEventLoop,listEvents,replayEvent} from '../workflow-runtime/index.mjs';
import {eventCatalog} from './event_catalog.mjs';
import {registerDocument,digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
function fixture(t,{metric='annual_average',crash=false,scope='tenant',roleConfidence=1,periodConfidence=1,number='2.5'}={}){
 const workspace=mkdtempSync(join(tmpdir(),'workforce-'));mkdirSync(join(workspace,'inbox'));
 const rawText=metric==='annual_average'?'Example SARL\nFinancial year: 2025-01-01 to 2025-12-31\nAverage staff for annual accounts: 2.5':'Example SARL\nEffective date: 2025-12-31\nEmployees at that date: 4';
 const text=rawText.replace('2.5',number);
 writeFileSync(join(workspace,'inbox/workforce.txt'),text);
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const caseId=registerDocument(registry,{messageId:'workforce-test',sourcePath:'inbox/workforce.txt',sourceHash:digest(text),text,company:{name:'Example SARL'}});
 const source=registry.evidence(caseId)[0];upsertEvent(registry,{id:'source',kind:'document.received',caseId,content:{documentId:source.document_id,extractionId:source.id},tags:{run_id:'original'}});
 let rows=[],creates=0;
 const services={workspace,runId:'original',archive:documentArchive(workspace),rpc:async(model,method,args)=>{
  if(model==='res.company')return [{id:1,name:'Example SARL'}];
  assert.equal(model,'eisledger.workforce.evidence');
  if(method==='search_read')return rows;
  if(method==='read')return rows.filter(r=>args[0].includes(r.id));
  if(method==='create'){creates++;rows.push({...args[0],company_id:[1,'Example SARL'],id:1});if(crash){crash=false;throw Error('Lost response after native commit');}return 1;}
  assert.fail(method);
 },ask:async(packet,{node}={})=>{
  if(node==='workforce.evidence.v1'){if(number==='2,5')assert.ok(Object.values(packet.questions.value.criteria).every(v=>!/^([25]):/.test(v)));assert.equal(packet.state.document.classification,undefined);assert.match(packet.state.document.text,/Example SARL/);}
  const mapping=node==='workforce.evidence.v1'?{
   metric,value:Object.entries(packet.questions.value.criteria).find(([,v])=>v.startsWith(metric==='annual_average'?'2.5:':'4:'))?.[0]??'NONE',period:metric==='annual_average'?'period_0':'NONE',date:metric==='point_headcount'?'date_0':'NONE'
  }:{kind:'workforce_information',category:'payroll_social',companyRole:'employer',scope,completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
  return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:mapping[k],confidence:k==='companyRole'?roleConfidence:k==='period'?periodConfidence:1,probabilities:{[mapping[k]]:k==='companyRole'?roleConfidence:1}}]))};
 }};
 return {registry,services,rows,get creates(){return creates;},run:()=>runEventLoop(registry,eventCatalog,{actor:'test',services})};
}
for(const metric of ['annual_average','point_headcount'])test(`actual document handlers persist ${metric} with immutable source provenance`,async t=>{
 const f=fixture(t,{metric});await f.run();
 const event=listEvents(f.registry,{kind:'workforce.evidence_recorded'})[0];assert.ok(event,JSON.stringify(listEvents(f.registry).filter(e=>e.bucket==='failed')));assert.equal(event.content.metric,metric);assert.equal(f.rows[0].value,metric==='annual_average'?2.5:4);
 assert.equal(f.rows[0].period_start,metric==='annual_average'?'2025-01-01':'2025-12-31');assert.equal(f.rows[0].period_end,'2025-12-31');assert.equal(f.rows[0].source_sha256.length,64);
 const original=JSON.stringify(listEvents(f.registry,{kind:'workforce.evidence_received'})[0]);await f.run();assert.equal(f.creates,1);assert.equal(JSON.stringify(listEvents(f.registry,{kind:'workforce.evidence_received'})[0]),original);
 assert.equal(listEvents(f.registry,{kind:'payroll_inputs.received'}).length,0);
});
test('uncertain workforce creation recovers the exact native record without duplicate creation',async t=>{
 const f=fixture(t,{crash:true});await f.run();const event=listEvents(f.registry,{kind:'workforce.evidence_received'})[0];assert.equal(event.bucket,'failed');
 replayEvent(f.registry,event.id,{actor:'retry',reason:'Retry after response loss'});await f.run();assert.equal(f.creates,1);assert.equal(listEvents(f.registry,{kind:'workforce.evidence_recorded'}).length,1);
});

test('clear tenant headcount evidence does not require a transaction role',async t=>{const f=fixture(t,{metric:'point_headcount',roleConfidence:.2});await f.run();assert.equal(f.creates,1);});
test('unrelated workforce document cannot create native facts',async t=>{const f=fixture(t,{scope:'unrelated'});await f.run();assert.equal(f.creates,0);});

test('uncertain annual period never creates a workforce fact',async t=>{const f=fixture(t,{periodConfidence:.88});await f.run();assert.equal(f.creates,0);assert.equal(listEvents(f.registry,{kind:'workforce.evidence_received'})[0].reason,'workforce_evidence_ambiguous');});

test('comma decimal never becomes a partial integer workforce fact',async t=>{const f=fixture(t,{number:'2,5'});await f.run();assert.equal(f.creates,0);assert.equal(listEvents(f.registry,{kind:'workforce.evidence_received'})[0].reason,'workforce_source_span_or_period_missing');});
