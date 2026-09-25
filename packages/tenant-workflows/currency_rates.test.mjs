import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,eventAttempts} from '../workflow-runtime/index.mjs';
import {currencyRatesCatalog,requireCurrencyRates} from './currency_rates.mjs';
import {bankImport} from './accounting/workflows/bank_rows.mjs';
const requested=[{currency:'USD',date_from:'2025-01-05'}];
function fixture(t,{network=false,lostReply=false,unsupported=false}={}){
 const workspace=mkdtempSync(join(tmpdir(),'fx-events-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'fx-tenant',ledgerId:'fx-ledger',companyId:1});
 registry.createCase({caseId:'fx-case',workflow:'fx-test',version:'1',data:{}});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 let covered=false,receipt=false,writes=0,mutations=0;
 const company={currency_id:[1,'EUR']};
 const proof=()=>({status:covered?'covered':'missing',company_id:1,evidence:covered?[{rate_id:10,publication_date:'2025-01-03',sha256:'source-sha'}]:[]});
 const services={workspace,runId:'one',rpc:async(model,method,args)=>{
  assert.equal(model,'eisledger.currency.rates');
  if(method==='inspect_coverage')return proof();
  if(method==='acquisition_status')return receipt?{...proof(),acquisition_id:11,snapshot_id:12,sha256:'source-sha'}:{status:'not_found'};
  assert.equal(method,'acquire');
  if(network)return {status:'retryable',reason:'currency_download_unavailable'};
  if(unsupported)return {status:'unavailable',reason:'currency_source_coverage_missing'};
  writes++;covered=true;receipt=true;
  if(lostReply){lostReply=false;throw Error('lost response after commit');}
  return {...proof(),acquisition_id:11,snapshot_id:12,sha256:'source-sha'};
 }};
 const catalog=defineEventCatalog({...currencyRatesCatalog,'email.received':{terminal:true},'fx.consumer':{handler:async ctx=>{
  await requireCurrencyRates(ctx,requested,company);mutations++;ctx.enqueue('fx.done',{});ctx.finalize();
 }},'fx.done':{terminal:true}});
 const enqueue=(id,kind='fx.consumer')=>upsertEvent(registry,{id,kind,caseId:'fx-case',content:{},dependencies:kind==='fx.consumer'?['currency_rates.updated']:[],tags:{run_id:'one'}},{catalog,actor:'test'});
 const run=()=>runEventLoop(registry,catalog,{services,actor:'test',maxDispatches:30,concurrency:2});
 return {registry,services,enqueue,run,get writes(){return writes;},get mutations(){return mutations;},online(){network=false;},drift(){covered=false;}};
}
test('concurrent consumers deduplicate acquisition and wake only after verified native coverage',async t=>{
 const f=fixture(t);f.enqueue('a');f.enqueue('b');await f.run();
 assert.equal(f.writes,1);assert.equal(f.mutations,2);
 assert.equal(listEvents(f.registry,{kind:'currency_rates.requested'}).length,1);
 assert.equal(listEvents(f.registry,{kind:'currency_rates.updated'}).length,1);
 assert.equal(getEvent(f.registry,'a').bucket,'finalized');
 assert.deepEqual(getEvent(f.registry,'a').dependencies,['currency_rates.updated']);
 const attempts=eventAttempts(f.registry,'a').length;await f.run();assert.equal(eventAttempts(f.registry,'a').length,attempts);
});
test('network failure parks without spin; later broad retry wakes acquisition then consumer',async t=>{
 const f=fixture(t,{network:true});f.enqueue('a');await f.run();
 assert.equal(f.mutations,0);assert.equal(f.writes,0);
 const request=listEvents(f.registry,{kind:'currency_rates.requested'})[0];
 assert.equal(request.bucket,'replayable');await f.run();assert.equal(eventAttempts(f.registry,request.id).length,1);
 f.online();f.services.runId='two';f.enqueue('retry','currency_rates.retry_requested');await f.run();
 assert.equal(f.mutations,1);assert.equal(getEvent(f.registry,request.id).tags.run_id,'one');
 const outcome=listEvents(f.registry,{kind:'currency_rates.updated'})[0];assert.equal(outcome.tags.run_id,'two');assert.equal(outcome.tags.resolved_event_id,request.id);
});
test('a new verified source notification wakes a parked acquisition without mutating subscriptions',async t=>{
 const f=fixture(t,{network:true});f.enqueue('a');await f.run();
 const request=listEvents(f.registry,{kind:'currency_rates.requested'})[0];
 assert.deepEqual(request.dependencies,['currency_rates.retry_requested','currency_rates.updated','email.received']);
 f.online();f.services.runId='two';f.enqueue('new-history','currency_rates.updated');await f.run();
 assert.equal(f.mutations,1);assert.equal(f.writes,1);
 const resolved=getEvent(f.registry,request.id);
 assert.equal(resolved.bucket,'finalized');assert.deepEqual(resolved.dependencies,request.dependencies);
 assert.deepEqual(resolved.tags,request.tags);
});
test('externally committed rate write recovers from receipt without a second acquisition',async t=>{
 const f=fixture(t,{lostReply:true});f.enqueue('a');await f.run();assert.equal(f.writes,1);assert.equal(f.mutations,0);
 f.enqueue('later','email.received');await f.run();assert.equal(f.writes,1);assert.equal(f.mutations,1);
});
test('unsupported source never emits false coverage or executes consumer',async t=>{
 const f=fixture(t,{unsupported:true});f.enqueue('a');await f.run();assert.equal(f.mutations,0);
 assert.equal(listEvents(f.registry,{kind:'currency_rates.updated'}).length,0);
 assert.equal(listEvents(f.registry,{kind:'currency_rates.requested'})[0].bucket,'failed');
});
test('repeated external retries are bounded and remain an internal gap',async t=>{
 const f=fixture(t,{network:true});f.enqueue('a');await f.run();
 for(let i=0;i<3;i++){f.enqueue(`retry-${i}`,'currency_rates.retry_requested');await f.run();}
 const request=listEvents(f.registry,{kind:'currency_rates.requested'})[0];assert.equal(request.bucket,'failed');assert.equal(request.reason,'currency_acquisition_retry_exhausted');
 assert.equal(eventAttempts(f.registry,request.id).length,3);assert.equal(f.mutations,0);
});
test('a new consumer detects native rate drift instead of trusting a finalized acquisition',async t=>{
 const f=fixture(t);f.enqueue('a');await f.run();f.drift();f.enqueue('b');await f.run();
 assert.equal(getEvent(f.registry,'b').reason,'currency_rate_coverage_drift');assert.equal(f.writes,1);
});
test('foreign bank import preserves account currency amount and never invokes reconciliation',async()=>{
 let row;const calls=[];
 const rpc=async(model,method,args)=>{
  calls.push([model,method]);
  if(model==='account.journal')return [{id:3,company_id:[1,'Company'],currency_id:[2,'USD']}];
  if(model==='eisledger.currency.rates')return {status:'covered',company_id:1};
  if(model==='account.bank.statement.line'){
   if(method==='search_read')return row?[row]:[];
   if(method==='create'){row={...args[0],id:8,company_id:1,currency_id:[2,'USD'],is_reconciled:false};return 8;}
   if(method==='read')return [row];
  }
  throw Error(`Unexpected ${model}.${method}`);
 };
 const options={document:{id:'source',text:'USD account statement',sourceSha256:'source'},journal:{id:3},company:{currency_id:[1,'EUR']},companyId:1,
  rows:[{index:0,source:{date:{value:'2025-01-05'},reference:{value:'INV-USD'},amount:{value:'100.00'},currency:{value:'USD'}}}],rpc,jev:{ask:async()=>({answers:{opening:{choice:'NONE'},closing:{choice:'NONE'}}})},save:()=>{}};
 const result=await bankImport(options);assert.equal(result.rows[0].status,'imported_source_verified');assert.equal(row.amount,100);assert.equal(row.amount_currency,undefined);
 await bankImport(options);assert.equal(calls.filter(([,m])=>m==='create').length,1);
 assert.equal(calls.some(([,m])=>m.includes('reconcil')),false);
});
test('a wrong-currency foreign journal or missing rate blocks bank writes',async()=>{
 for(const reason of ['journal','coverage']){
  let writes=0;
  const rpc=async(model,method)=>{
   if(method==='create')writes++;
   if(model==='account.journal')return [{id:3,company_id:[1,'Company'],currency_id:[2,reason==='journal'?'GBP':'USD']}];
   if(model==='eisledger.currency.rates')return {status:'missing',company_id:1};
   throw Error('Unexpected native operation before coverage');
  };
  await assert.rejects(bankImport({document:{id:'s',text:'source'},journal:{id:3},company:{currency_id:[1,'EUR']},companyId:1,
   rows:[{index:0,source:{date:{value:'2025-01-05'},reference:{value:'INV'},amount:{value:'100'},currency:{value:'USD'}}}],rpc,jev:{},save:()=>{}}),new RegExp(reason==='journal'?'foreign_bank_journal_currency_mismatch':'foreign_bank_currency_coverage_missing'));
  assert.equal(writes,0);
 }
});

test('large statement checks every distinct source date within native request bounds',async()=>{
 const requested=Array.from({length:65},(_,i)=>({currency:'USD',date_from:new Date(Date.UTC(2023,0,i+1)).toISOString().slice(0,10)}));
 const seen=[];
 const ctx={registry:{identity:{companyId:1}},event:{dependencies:['currency_rates.updated']},
  read:async(_key,fn)=>fn(),services:{rpc:async(model,method,args)=>{
   assert.equal(model,'eisledger.currency.rates');assert.equal(method,'inspect_coverage');
   assert.ok(args[1].length<=32);seen.push(...args[1]);return {status:'covered',company_id:1,evidence:[]};
  }}};
 const result=await requireCurrencyRates(ctx,[...requested,...requested],{currency_id:[126,'EUR']});
 assert.equal(result.status,'covered');assert.deepEqual(seen,requested);
});
