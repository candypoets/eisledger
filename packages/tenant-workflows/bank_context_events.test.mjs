import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,eventAttempts} from '../workflow-runtime/index.mjs';
import {bankContextCatalog,bankContextDependencies} from './bank_context_events.mjs';
const rows=[{source:{date:{value:'2025-01-04'},reference:{value:'Invoice A'},amount:{value:'12.50'},currency:{value:'EUR'}}}];
function fixture(t,mapped=true){
 const workspace=mkdtempSync(join(tmpdir(),'bank-context-')),registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'isolated',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 for(const caseId of ['csv','pdf'])registry.createCase({caseId,workflow:'evidence',version:'1'});
 const catalog=defineEventCatalog({...bankContextCatalog,'bank_statement.completed':{terminal:true}}),calls=[];
 const rpc=async(model,method)=>{calls.push({model,method});if(method==='fields_get'&&model==='account.bank.statement.line')return {};assert.equal(method,'read');
  if(model==='account.journal')return [{id:7,company_id:1,type:'bank',currency_id:[2,'EUR']}];
  if(model==='res.company')return [{id:1,currency_id:[2,'EUR']}];
  return [{id:9,company_id:1,journal_id:7,date:'2025-01-04',payment_ref:'Invoice A',amount:12.5}];
 };
 const add=(id='pdf-import',journalId=7)=>upsertEvent(registry,{id,kind:'bank_statement.completed',caseId:'pdf',content:{journalId,sourceHash:id,sourceRows:rows,records:[{model:'account.bank.statement.line',id:9}]},tags:{run_id:'later'}},{catalog});
 if(mapped)upsertEvent(registry,{id:'csv-scope',kind:'bank_statement.context_mapped',caseId:'csv',dependencies:bankContextDependencies,content:{documentId:'csv',sourceHash:'csv-hash',rows},tags:{run_id:'original'}},{catalog});
 const run=(runId='original',read=rpc)=>registry.withJob(()=>runEventLoop(registry,catalog,{actor:runId,services:{workspace,rpc:read,runId,ask:async()=>({answers:Object.fromEntries(Object.entries({date:'col_0',reference:'col_1',amount:'col_2',currency:'col_3',shape:'supported'}).map(([k,choice])=>[k,{choice}]))})}}));
 return {registry,catalog,calls,add,run,rpc};
}

test('headerless export parks and wakes from a later verified statement without importing or reconciling',async t=>{
 const f=fixture(t),before=getEvent(f.registry,'csv-scope');
 await f.run();assert.equal(getEvent(f.registry,'csv-scope').bucket,'replayable');
 assert.equal(getEvent(f.registry,'csv-scope').reason,'bank_export_account_identity_required');
 const count=eventAttempts(f.registry,'csv-scope').length;await f.run();assert.equal(eventAttempts(f.registry,'csv-scope').length,count);
 f.add();await f.run('later');const after=getEvent(f.registry,'csv-scope');assert.equal(after.bucket,'finalized');
 for(const key of ['content','dependencies','tags'])assert.deepEqual(after[key],before[key]);
 const result=listEvents(f.registry,{kind:'bank_statement.corroborated'})[0];assert.equal(result.tags.run_id,'later');assert.equal(result.tags.resolved_event_id,'csv-scope');assert.ok(result.tags.unblocked_by.some(v=>v.eventId==='pdf-import'));
 assert.deepEqual(result.content.records,[{model:'account.bank.statement.line',id:9}]);assert.equal(f.calls.length,3);
});

test('identical rows on two accounts cannot establish export ownership',async t=>{
 const f=fixture(t);f.add();f.add('other-account',8);await f.run();assert.equal(getEvent(f.registry,'csv-scope').reason,'bank_export_account_identity_ambiguous');assert.equal(f.calls.length,0);
});

test('a changed native amount invalidates corroboration despite a matching historical import event',async t=>{
 const f=fixture(t);f.add();await f.run('later',async(...args)=>{const result=await f.rpc(...args);return args[0]==='account.bank.statement.line'?result.map(r=>({...r,amount:13})):result;});
 assert.equal(getEvent(f.registry,'csv-scope').bucket,'failed');assert.equal(getEvent(f.registry,'csv-scope').reason,'bank_export_native_rows_changed');assert.equal(listEvents(f.registry,{kind:'bank_statement.corroborated'}).length,0);
});


test('actual unbound export mapping creates no account and persists rows before waiting',async t=>{
 const f=fixture(t,false),text='Date,Reference,Amount,Currency\n2025-01-04,Invoice A,12.50,EUR\n';
 const extraction=f.registry.addExtraction({documentId:'csv',sourceHash:'c'.repeat(64),text,provenance:{sourcePath:'inbox/export.csv'}});
 f.registry.attachEvidence('csv',{...extraction,role:'document',expectedRevision:f.registry.case('csv').revision});
 upsertEvent(f.registry,{id:'unbound',kind:'bank_statement.context_requested',caseId:'csv',content:{documentId:'csv',sourceHash:'c'.repeat(64)},dependencies:bankContextDependencies},{catalog:f.catalog});
 await f.run();assert.equal(getEvent(f.registry,'unbound').bucket,'finalized');
 const mapped=listEvents(f.registry,{kind:'bank_statement.context_mapped'})[0];assert.equal(mapped.bucket,'replayable');assert.equal(mapped.content.rows[0].source.reference.value,'Invoice A');
 assert.ok(f.calls.every(c=>['read','fields_get'].includes(c.method)));
 f.add();await f.run('later');assert.equal(getEvent(f.registry,mapped.id).bucket,'finalized');
});
