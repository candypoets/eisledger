import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,eventAttempts} from '../workflow-runtime/index.mjs';
import {bankContextCatalog,bankContextDependencies} from './bank_context_events.mjs';
import {mailHintCatalog} from './mail_hint_events.mjs';

function fixture(t){
 const workspace=mkdtempSync(join(tmpdir(),'bank-hint-recovery-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'isolated',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'statement',workflow:'document',version:'1'});
 registry.createCase({caseId:'mail',workflow:'email',version:'1'});
 const source=registry.addExtraction({documentId:'statement',sourceHash:'a'.repeat(64),text:'Example Bank. Account holder Alex. Account 123. EUR.',provenance:{sourcePath:'inbox/statement.pdf'}});
 registry.attachEvidence('statement',{...source,role:'document',expectedRevision:registry.case('statement').revision});
 const catalog=defineEventCatalog({...bankContextCatalog,'hint.bank':mailHintCatalog['hint.bank'],'hint.recorded':{terminal:true},'email.received':{terminal:true},'document.classified':{terminal:true},'bank_statement.completed':{terminal:true}});
 const add=(event,run)=>upsertEvent(registry,{...event,tags:{run_id:run}},{catalog,actor:run});
 add({id:'classification',kind:'document.classified',caseId:'statement',content:{documentId:'statement',classification:{sourceId:source.extractionId,sourceHash:'a'.repeat(64),scope:'unclear',kind:'bank_statement',companyRole:'NONE',reason:'tenant_relationship_requires_review'}}},'original');
 add({id:'waiting',kind:'bank_statement.context_mapped',caseId:'statement',dependencies:bankContextDependencies,content:{documentId:'statement',sourceHash:'a'.repeat(64),rows:[{source:{date:{value:'2023-10-18'},reference:{value:'INV-9'},amount:{value:'-82.00'},currency:{value:'EUR'}}}]}},'original');
 const seen=[];
 const run=(runId,choice='confirmed')=>runEventLoop(registry,catalog,{actor:runId,services:{workspace,runId,
  rpc:async(model,method)=>{assert.equal(model,'res.company');assert.equal(method,'read');return [{id:1,name:'Example SARL'}];},
  resolveBankRelationship:async packet=>{seen.push(packet);return {decision:choice,hint_ids:packet.hints.map(h=>h.eventId),rationale:'Explicit client statement'};}}});
 const hint=(run,body)=>{
  add({id:'mail-'+run,kind:'email.received',caseId:'mail',content:{message:{subject:'Bank clarification',body}}},run);
  add({id:'hint-'+run,kind:'hint.bank',caseId:'mail',content:{hint:{kind:'bank',text:body,quote:body},source:{mailEventId:'mail-'+run},index:0}},run);
 };
 return {registry,run,hint,seen};
}

test('new current-run bank hint automatically wakes old statement and publishes evidenced reclassification',async t=>{
 const f=fixture(t);await f.run('original');
 const before=getEvent(f.registry,'waiting');assert.equal(before.bucket,'replayable');assert.equal(before.detail.owner,'client');
 f.hint('followup','The account held under Alex is the company account of Example SARL.');
 await f.run('followup');
 const after=getEvent(f.registry,'waiting');assert.equal(after.bucket,'finalized');
 assert.deepEqual(after.content,before.content);assert.deepEqual(after.tags,before.tags);
 assert.equal(eventAttempts(f.registry,'waiting').length,2);
 const revised=listEvents(f.registry,{kind:'document.classified'}).find(e=>e.id!=='classification');
 assert.equal(revised.content.classification.scope,'tenant');
 assert.equal(revised.content.classification.bankRelationshipEvidence.hints[0].eventId,'hint-followup');
 assert.equal(revised.tags.run_id,'followup');
 await f.run('followup');assert.equal(eventAttempts(f.registry,'waiting').length,2);
});

test('old-run hints are not loaded as current clarification',async t=>{
 const f=fixture(t);f.hint('old','An earlier bank hint.');await f.run('new');
 assert.equal(f.seen.length,0);assert.equal(getEvent(f.registry,'waiting').bucket,'replayable');
});

test('unrelated or personal-account clarification keeps the statement pending',async t=>{
 const f=fixture(t);await f.run('original');f.hint('followup','That account is personal, not the company bank account.');
 await f.run('followup','personal');assert.equal(getEvent(f.registry,'waiting').bucket,'replayable');
 assert.equal(listEvents(f.registry,{kind:'document.classified'}).length,1);
});
