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
test('recovery exposes unresolved accounting backlog beyond Jev, including older and client-owned work',async t=>{
 const r=setup(t);const catalog=defineEventCatalog({'invoice.extracted':{handler:ctx=>ctx.park(ctx.event.content.reason,{owner:'internal_review'})},'invoice.posted':{terminal:true}});
 for(const [id,reason] of [['ambiguous','invoice_jev_assessment_unresolved'],['currency','invoice_currency_required']])upsertEvent(r,{id,kind:'invoice.extracted',caseId:'case',tags:{run_id:'old'},content:{reason}},{catalog});
 upsertEvent(r,{id:'success',kind:'invoice.posted',caseId:'case',tags:{run_id:'job'}},{catalog});
 await runEventLoop(r,catalog,{actor:'job:job'});
 assert.deepEqual(recoveryCandidates(r,'job').map(e=>e.id),['ambiguous','currency']);
 assert.deepEqual(recoveryCandidates(r,'unrelated').map(e=>e.id),['ambiguous','currency']);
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

test('generic bank and recording failures reach recovery without an invoice packet',async t=>{
 const {createAccountingRecovery}=await import('./accounting_recovery.mjs');
 const folder=mkdtempSync(join(tmpdir(),'generic-recovery-'));t.after(()=>rmSync(folder,{recursive:true,force:true}));
 const cases=['bank_statement.context_requested','invoice.treatment_selected'].map((kind,i)=>({event:{id:String(i),kind,reason:'unsupported_adapter',detail:{owner:'internal_workflow'},content:{documentId:'doc'}},sources:[{document_id:'doc',source_hash:'hash',text:'Source transaction'}]}));
 let inspected;
 const recover=createAccountingRecovery({out:folder,execute:async({index})=>{inspected=index;return {cases:index.map(row=>({event_id:row.eventId,action:'defer',assessment_json:null,reason:'Internal adapter gap; source is present'}))};}});
 const results=await recover({cases,job:{id:'job',message:{subject:'Books',body:'Please record these documents'}}});
 assert.deepEqual(inspected.map(row=>row.kind),cases.map(row=>row.event.kind));
 assert.ok(inspected.every(row=>row.actions.includes('retry')&&!row.actions.includes('assessment')));
 assert.equal(results.length,2);
});

test('final reviewer persists and resumes its exact thread with a separate Codex home',async t=>{
 const {createAccountingRecovery}=await import('./accounting_recovery.mjs');
 const folder=mkdtempSync(join(tmpdir(),'session-recovery-'));t.after(()=>rmSync(folder,{recursive:true,force:true}));
 const calls=[],sessionPath=join(folder,'session.json'),codexHome=join(folder,'home');
 const launch=async({args,env,directory})=>{
  calls.push({args,env});
  writeFileSync(join(directory,'events.jsonl'),JSON.stringify({type:'thread.started',thread_id:'same-thread'})+'\n');
  writeFileSync(args[args.indexOf('--output-last-message')+1],JSON.stringify({cases:[{event_id:'bank',action:'defer',assessment_json:null,reason:'Internal extraction adapter gap'}]}));
 };
 const recover=createAccountingRecovery({out:folder,sessionPath,codexHome,launch});
 const request={cases:[{event:{id:'bank',kind:'bank_statement.context_requested',content:{},detail:{}},sources:[]}],job:{id:'job',message:{subject:'Books',body:'Source supplied'}}};
 await recover(request);await recover(request);
 assert.equal(calls[0].args.includes('--ephemeral'),false);
 assert.deepEqual(calls[1].args.slice(-3),['resume','same-thread','-']);
 assert.equal(calls[0].env.CODEX_HOME,codexHome);
 assert.equal(calls[0].env.EISLEDGER_ODOO_SECRET,undefined);
});
