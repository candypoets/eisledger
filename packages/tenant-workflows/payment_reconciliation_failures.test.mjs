import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,upsertEvent,runEventLoop,getEvent,defineEventCatalog} from '../workflow-runtime/index.mjs';
import {handlers} from './accounting_events.mjs';

async function run(t,{ref='11',payments,jev='payment',confidence=.99,luna,multiple='instalments',currency=1,extracted=[]}={}){
 const workspace=mkdtempSync(join(tmpdir(),'payment-regression-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'invoice',workflow:'invoice',version:'1'});
 const move={id:9,state:'posted',ref,partner_id:[3,'Example Customer'],move_type:'out_invoice',amount_residual:100,payment_state:'not_paid',currency_id:[currency,currency===1?'EUR':'USD'],company_id:[1,'Tenant']};
 const lines=payments.map((line,i)=>({id:i+1,date:'2023-07-11',amount:100,currency_id:[1,'EUR'],is_reconciled:false,...line}));
 const writes=[],decisions=[],fallbacks=[];
 const catalog=defineEventCatalog({'invoice.reconciliation':{handler:handlers.invoiceReconciliation,version:'6'},'invoice.reconciled':{terminal:true},'invoice.extracted':{terminal:true}});
 for(const r of extracted)upsertEvent(registry,{id:'extracted-'+r,kind:'invoice.extracted',content:{facts:{reference:{value:r}}}},{catalog});
 upsertEvent(registry,{id:'match',kind:'invoice.reconciliation',caseId:'invoice',content:{moveId:9}},{catalog});
 const rpc=async(model,method,args,kwargs)=>{
  if(model==='account.move'&&method==='read')return [{...move}];
  if(model==='account.move.line'&&method==='search_read')return [{id:90,amount_residual:100,partner_id:move.partner_id,account_id:[1,'Receivable']}];
  if(model==='account.bank.statement.line'&&method==='search_read')return lines.filter(l=>!l.is_reconciled).map(l=>({...l}));
  if(model==='account.bank.statement.line'&&method==='read')return [{...lines.find(l=>l.id===args[0][0]),state:'posted'}];
  if(model==='account.bank.statement.line'&&method==='eisledger_reconcile_selected'){
   writes.push({args,kwargs});lines.find(l=>l.id===args[0][0]).is_reconciled=true;
   // Native-result fixture: no workflow-side financial calculations.
   if(writes.length===lines.length){move.payment_state='paid';move.amount_residual=0;}
   return {status:'reconciled_native'};
  }
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 await runEventLoop(registry,catalog,{actor:'regression',services:{workspace,runId:'test',rpc,
  ask:async(packet,options)=>{decisions.push(options.node);const choice=options.node==='invoice.payment_multiple.v2'?multiple:jev;
   return {answers:{relationship:{choice,confidence,probabilities:{[choice]:confidence}}}};},
  ...(luna?{interpretPayment:async input=>{fallbacks.push(input);return {decision:luna,quotes:[],rationale:'Fixture evidence assessment'};}}:{})}});
 return {event:getEvent(registry,'match'),writes,decisions,fallbacks,lines};
}

test('invoice 11 never reconciles cashback dated 11 July',async t=>{
 const f=await run(t,{payments:[{payment_ref:'Balance cashback | 11 July 2023 Transaction: BALANCE_CASHBACK-abc',amount:26.76}]});
 assert.equal(f.event.reason,'no_matching_payment');assert.equal(f.writes.length,0);assert.equal(f.decisions.length,0);
});
test('18 October does not create a batch with extracted invoice 18; the real single match is model-verified',async t=>{
 const f=await run(t,{ref:'INV-231098',extracted:['18'],payments:[{payment_ref:'Payment | 18 October 2023 Transaction: TRANSFER-123 Reference: INV-231098'}]});
 assert.equal(f.event.bucket,'finalized');assert.equal(f.writes.length,1);assert.deepEqual(f.decisions,['invoice.payment_single.v2']);
});
for(const kind of ['Balance cashback','Bank fee','Refund','Advance'])test(`${kind} with a matching reference still requires relationship verification`,async t=>{
 const f=await run(t,{payments:[{payment_ref:`${kind} Reference: 11`}],jev:'unrelated'});
 assert.equal(f.writes.length,0);assert.equal(f.event.reason,'no_supported_payment_relationship');assert.equal(f.decisions.length,1);
});
test('Luna rejects a weak single-candidate Jev match before any native write',async t=>{
 const f=await run(t,{payments:[{payment_ref:'Cashback Reference: 11'}],confidence:.5,luna:'unrelated'});
 assert.equal(f.fallbacks.length,1);assert.equal(f.writes.length,0);
});
test('Luna can confirm a source-supported candidate after uncertain Jev',async t=>{
 const f=await run(t,{payments:[{payment_ref:'Customer paid invoice 11'}],confidence:.5,luna:'payment'});
 assert.equal(f.writes.length,1);assert.equal(f.event.bucket,'finalized');
});
test('repeated monthly amounts and party alone cannot force allocation',async t=>{
 const f=await run(t,{payments:[{payment_ref:'Payment from Example Customer'},{payment_ref:'Payment from Example Customer'}],jev:'unresolved',luna:'unresolved'});
 assert.equal(f.writes.length,0);assert.equal(f.event.reason,'payment_relationship_requires_review');
});
test('distinct source-supported instalments are jointly assessed before native writes',async t=>{
 const f=await run(t,{ref:'S-04',payments:[{payment_ref:'S-04 first instalment'},{payment_ref:'S-04 remaining instalment'}]});
 assert.equal(f.event.bucket,'finalized');assert.equal(f.writes.length,2);assert.ok(f.decisions.includes('invoice.payment_multiple.v2'));
});
test('possible duplicate representations do not authorize multiple allocations',async t=>{
 const f=await run(t,{ref:'S-04',payments:[{payment_ref:'S-04 payment'},{payment_ref:'S-04 payment'}],multiple:'unresolved'});
 assert.equal(f.event.reason,'ambiguous_payment_candidates');assert.equal(f.writes.length,0);
});
test('verified cross-currency relationship delegates conversion to the native adapter',async t=>{
 const f=await run(t,{ref:'S-04',currency:2,payments:[{payment_ref:'Settlement S-04'}]});
 assert.equal(f.event.bucket,'finalized');assert.equal(f.writes.length,1);assert.deepEqual(f.writes[0].kwargs,{allow_cross_currency:true});
});
