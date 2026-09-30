import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,mkdirSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent} from '../workflow-runtime/index.mjs';
import {recoveryCandidates,applyAccountingRecovery} from './accounting_recovery.mjs';
function setup(t){
 const folder=mkdtempSync(join(tmpdir(),'recovery-test-'));
 const registry=new Registry({path:join(folder,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 registry.createCase({caseId:'case',workflow:'invoice',version:'1'});
 t.after(()=>{registry.close();rmSync(folder,{recursive:true,force:true});});return registry;
}
test('recovery selects only unresolved Jev work attempted in this run, excluding successes and genuine client blockers',async t=>{
 const r=setup(t);const catalog=defineEventCatalog({'invoice.extracted':{handler:ctx=>ctx.park(ctx.event.content.reason,{owner:'internal_review'})},'invoice.posted':{terminal:true}});
 for(const [id,reason] of [['ambiguous','invoice_jev_assessment_unresolved'],['currency','invoice_currency_required']])upsertEvent(r,{id,kind:'invoice.extracted',caseId:'case',tags:{run_id:'old'},content:{reason}},{catalog});
 upsertEvent(r,{id:'success',kind:'invoice.posted',caseId:'case',tags:{run_id:'job'}},{catalog});
 await runEventLoop(r,catalog,{actor:'job:job'});
 assert.deepEqual(recoveryCandidates(r,'job').map(e=>e.id),['ambiguous']);
 assert.deepEqual(recoveryCandidates(r,'unrelated'),[]);
});
test('recovery replay is durable and does not replay completed work or alter envelopes',async t=>{
 const r=setup(t);let calls=0;
 const catalog=defineEventCatalog({'invoice.extracted':{handler:ctx=>{calls++;if(calls===1)ctx.park('invoice_jev_assessment_unresolved');ctx.finalize();}},'accounting.recovery_decided':{handler:applyAccountingRecovery}});
 upsertEvent(r,{id:'invoice',kind:'invoice.extracted',caseId:'case',tags:{run_id:'original'},dependencies:['hint.company'],content:{source:'unchanged'}},{catalog});
 await runEventLoop(r,catalog,{actor:'job:current'});
 const before=getEvent(r,'invoice');
 upsertEvent(r,{id:'recovery',kind:'accounting.recovery_decided',caseId:'case',tags:{run_id:'current'},content:{eventId:'invoice',assessment:{lines:[]}}},{catalog});
 await runEventLoop(r,catalog,{actor:'job:current',services:{runId:'current'}});
 const after=getEvent(r,'invoice');
 assert.equal(after.bucket,'finalized');assert.equal(calls,2);
 for(const key of ['id','kind','content','dependencies','tags'])assert.deepEqual(after[key],before[key]);
 upsertEvent(r,{id:'another',kind:'accounting.recovery_decided',caseId:'case',tags:{run_id:'current'},content:{eventId:'invoice',assessment:{lines:[]}}},{catalog});
 await runEventLoop(r,catalog,{actor:'job:current',services:{runId:'current'}});assert.equal(calls,2);
});
test('invalid recovery retains original unresolved case without replay',async t=>{
 const r=setup(t);const catalog=defineEventCatalog({'invoice.extracted':{handler:ctx=>ctx.park('invoice_jev_assessment_unresolved')},'accounting.recovery_decided':{handler:applyAccountingRecovery}});
 upsertEvent(r,{id:'invoice',kind:'invoice.extracted',caseId:'case',tags:{run_id:'current'}},{catalog});await runEventLoop(r,catalog,{actor:'job:current'});
 upsertEvent(r,{id:'recovery',kind:'accounting.recovery_decided',caseId:'case',tags:{run_id:'current'},content:{eventId:'invoice',assessment:null,validationError:'unknown native ID'}},{catalog});
 await runEventLoop(r,catalog,{actor:'job:current',services:{runId:'current'}});assert.equal(getEvent(r,'invoice').bucket,'replayable');
});
