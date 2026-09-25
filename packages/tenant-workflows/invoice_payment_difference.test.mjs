import {correspondenceSnapshot} from './correspondence.mjs';
import {handlers} from './accounting_events.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,eventAttempts} from '../workflow-runtime/index.mjs';
import {mailHintCatalog} from './mail_hint_events.mjs';
import {invoicePaymentDifference,paymentDifferenceDependencies} from './invoice_payment_difference.mjs';
import {validateInvoiceSettlement,createInvoiceSettlementInterpreter} from './invoice_settlement_interpreter.mjs';

function fixture(t,fromParent=false){
 const workspace=mkdtempSync(join(tmpdir(),'invoice-difference-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'isolated',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 for(const id of ['invoice','mail'])registry.createCase({caseId:id,workflow:id,version:'1'});
 const catalog=defineEventCatalog({'invoice.reconciliation':{handler:handlers.invoiceReconciliation},'invoice.payment_difference':{handler:invoicePaymentDifference},'invoice.reconciled':{terminal:true},'hint.bank':mailHintCatalog['hint.bank'],'hint.recorded':{terminal:true},'email.received':{terminal:true}});
 const add=(e,run)=>upsertEvent(registry,{...e,tags:{run_id:run}},{catalog,actor:run});
 add(fromParent?{id:'parent',kind:'invoice.reconciliation',caseId:'invoice',content:{moveId:10,documentId:'source'}}:{id:'pending',kind:'invoice.payment_difference',caseId:'invoice',dependencies:paymentDifferenceDependencies,content:{moveId:10,bankLineId:20,itemIds:[30],relationship:{decision:'payment'}}},'original');
 let paid=false;const allocations=[],seen=[];
 const invoice=()=>({id:10,ref:'INV-A',state:'posted',move_type:'in_invoice',company_id:1,currency_id:1,amount_residual:paid?0:100,payment_state:paid?'paid':'not_paid'});
 const rpc=async(model,method,args,kwargs={})=>{
  if(model==='account.move.line')return [{id:30,amount_residual:-100}];
  if(model==='account.move')return [invoice()];
  if(model==='account.account')return [{id:40,name:'Bank fees',account_type:'expense'},{id:41,name:'FX loss',account_type:'expense'}];
  if(model==='account.partial.reconcile')return [{id:50}];
  if(model==='account.bank.statement.line'&&['read','search_read'].includes(method))return [{id:20,company_id:1,move_id:60,currency_id:2,amount:-110,date:'2023-12-19',payment_ref:'Payment INV-A',is_reconciled:paid}];
  assert.equal(method,'eisledger_reconcile_selected');assert.ok(JSON.stringify(args)===JSON.stringify([[20],[30]])||JSON.stringify(args)===JSON.stringify([[20],30]));
  if(kwargs.settlement_allocation){
   if(kwargs.settlement_allocation.fx.amount===.90)return {status:'unresolved',reason:'settlement_breakdown_inconsistent'};
   allocations.push(kwargs.settlement_allocation);paid=true;return {status:'reconciled_native',settlement_allocation:kwargs.settlement_allocation};
  }
  if(kwargs.settlement_fee){allocations.push(kwargs.settlement_fee);paid=true;return {status:'reconciled_native',settlement_fee:kwargs.settlement_fee};}
  return {status:'unresolved',reason:'native_plan_incomplete',difference:{amount:1.25,currency:'EUR',currency_id:1}};
 };
 const run=(runId,decision='fees')=>runEventLoop(registry,catalog,{actor:runId,services:{workspace,runId,rpc,ask:async()=>({answers:{relationship:{choice:'payment',confidence:1,probabilities:{payment:1}}}}),interpretInvoiceSettlement:async input=>{
  seen.push(input);if(typeof decision==='object')return {...decision,hint_ids:input.hints.map(h=>h.eventId)};return {decision,account_id:decision==='fees'?40:null,full_settlement:decision==='fees',entire_difference_is_fee:decision==='fees',hint_ids:input.hints.map(h=>h.eventId),rationale:'Scoped client clarification'};
 }}});
 const hint=(run,body,quote=body)=>{
  add({id:'mail-'+run,kind:'email.received',caseId:'mail',content:{message:{subject:'Payment clarification',body}}},run);
  add({id:'hint-'+run,kind:'hint.bank',caseId:'mail',content:{hint:{kind:'bank',text:body,quote},source:{mailEventId:'mail-'+run},index:0}},run);
 };
 return {registry,run,hint,allocations,seen,workspace};
}

test('current-run bank hint wakes saved invoice payment pair; native fee amount and provenance survive',async t=>{
 const f=fixture(t);await f.run('original');const before=getEvent(f.registry,'pending');
 assert.equal(before.bucket,'replayable');assert.equal(before.detail.owner,'client');assert.match(before.detail.request,/INV-A.*1.25 EUR/);assert.equal(f.allocations.length,0);
 f.hint('reply','INV-A was settled in full. Its entire EUR 1.25 difference was a Wise fee.');await f.run('reply');
 const after=getEvent(f.registry,'pending');assert.equal(after.bucket,'finalized');assert.deepEqual(after.content,before.content);assert.deepEqual(after.tags,before.tags);
 assert.equal(f.allocations.length,1);assert.equal(f.allocations[0].amount,1.25);assert.equal(f.allocations[0].evidence[0].eventId,'hint-reply');
 const outcome=listEvents(f.registry,{kind:'invoice.reconciled'})[0];assert.equal(outcome.tags.run_id,'reply');assert.equal(outcome.tags.unblocked_by[0].eventId,'hint-reply');
 const snapshot=correspondenceSnapshot(f.registry,{job:{id:'reply',message:{}},mailCaseId:'mail-reply',currentCaseIds:['mail','invoice']});
 assert.equal(snapshot.accounting.reconciliations[0].invoiceRef,'INV-A');
 assert.equal(snapshot.accounting.reconciliations[0].paymentState,'paid');
 assert.equal(snapshot.accounting.reconciliations[0].residual,0);
 assert.equal(snapshot.accounting.reconciliations[0].feeAllocation.amount,1.25);
 await f.run('reply');assert.equal(f.allocations.length,1);assert.equal(eventAttempts(f.registry,'pending').length,2);
});
for(const scenario of ['old','unrelated','generic','partial','mixed','invalid_quote'])test('unresolved clarification never allocates: '+scenario,async t=>{
 const f=fixture(t);await f.run('original');
 f.hint(scenario==='old'?'old':'reply',scenario==='generic'?'Wise charges fees.':'Different or incomplete settlement explanation.',scenario==='invalid_quote'?'invented quote':undefined);
 await f.run('reply','unresolved');assert.equal(f.allocations.length,0);assert.equal(getEvent(f.registry,'pending').bucket,'replayable');
 if(['old','invalid_quote'].includes(scenario))assert.equal(f.seen.length,0);
});
test('settlement validation requires full scoped evidence and a supplied native account',()=>{
 const input={hints:[{eventId:'h'}],accounts:[{id:4}]};const yes={decision:'fees',account_id:4,full_settlement:true,entire_difference_is_fee:true,hint_ids:['h'],rationale:'Explicit'};
 assert.equal(validateInvoiceSettlement(yes,input),yes);
 for(const patch of [{hint_ids:[]},{hint_ids:['invented']},{account_id:5},{full_settlement:false},{entire_difference_is_fee:false}])assert.throws(()=>validateInvoiceSettlement({...yes,...patch},input),/source-bound/);
});
test('settlement prompt bounds classification to full confirmed fees and original source hints',async t=>{
 const f=fixture(t);const input={invoice:{id:1},hints:[{eventId:'h',quote:'Invoice A was fully settled; the entire difference was fees.'}],accounts:[{id:4}]};
 const interpret=createInvoiceSettlementInterpreter({out:join(f.workspace,'model'),execute:async({prompt})=>{
  assert.match(prompt,/ENTIRE/);assert.match(prompt,/Do not infer a fee\/FX split/);assert.match(prompt,/generic bank-fee/);
  return {decision:'fees',account_id:4,full_settlement:true,entire_difference_is_fee:true,hint_ids:['h'],rationale:'Explicit'};
 }});assert.equal((await interpret(input)).decision,'fees');
});

test('scalar selected payable creates a durable clarification successor from reconciliation',async t=>{
 const f=fixture(t,true);await f.run('original');
 assert.equal(getEvent(f.registry,'parent').bucket,'finalized',JSON.stringify(getEvent(f.registry,'parent').detail));
 const pending=listEvents(f.registry,{kind:'invoice.payment_difference'});assert.equal(pending.length,1);
 assert.deepEqual(pending[0].content.itemIds,[30]);assert.equal(pending[0].content.bankLineId,20);
 assert.equal(pending[0].bucket,'replayable');assert.equal(pending[0].detail.owner,'client');
});

test('explained FX or mixed difference becomes internal work without repeating client request',async t=>{
 const f=fixture(t);await f.run('original');
 f.hint('reply','INV-A is fully settled; its difference contains fees and exchange costs.');
 await f.run('reply','other_explained');
 const pending=getEvent(f.registry,'pending');assert.equal(pending.bucket,'replayable');
 assert.equal(pending.detail.owner,'internal_workflow');assert.equal(pending.detail.request,undefined);
 assert.equal(pending.detail.evidence[0].eventId,'hint-reply');assert.equal(f.allocations.length,0);
});

test('mixed settlement accepts only copied monetary facts and distinct supported accounts',()=>{
 const quote='INV-A fully settled; fee 0.50 EUR and FX loss 0.75 EUR are the entire difference.';
 const input={hints:[{eventId:'h',quote}],accounts:[{id:40,account_type:'expense'},{id:41,account_type:'expense'}]};
 const result={decision:'mixed',account_id:40,fx_account_id:41,full_settlement:true,entire_difference_is_fee:false,
  hint_ids:['h'],rationale:'Explicit complete breakdown',fx_direction:'loss',
  fee:{amount_literal:'0.50',currency:'EUR',quote,hint_id:'h'},fx:{amount_literal:'0.75',currency:'EUR',quote,hint_id:'h'}};
 assert.equal(validateInvoiceSettlement(result,input),result);
 for(const patch of [{fx_account_id:40},{full_settlement:false},{fx_direction:'gain'},
  {fee:{...result.fee,amount_literal:'0.60'}},{fx:{...result.fx,currency:'USD'}},{fx:{...result.fx,hint_id:'old'}}])
  assert.throws(()=>validateInvoiceSettlement({...result,...patch},input));
});

for(const inconsistent of [false,true])test('mixed hint wake preserves pair and '+(inconsistent?'parks inconsistent evidence':'records verified native outcome'),async t=>{
 const f=fixture(t);await f.run('original');
 const amount=inconsistent?'0.90':'0.75';
 const quote=`INV-A fully paid; fee 0.50 EUR and FX loss ${amount} EUR explain the entire difference.`;
 f.hint('reply',quote);
 await f.run('reply',{decision:'mixed',account_id:40,fx_account_id:41,fx_direction:'loss',full_settlement:true,entire_difference_is_fee:false,rationale:'Exact source split',
  fee:{amount_literal:'0.50',currency:'EUR',quote,hint_id:'hint-reply'},fx:{amount_literal:amount,currency:'EUR',quote,hint_id:'hint-reply'}});
 const event=getEvent(f.registry,'pending');
 assert.equal(event.bucket,inconsistent?'replayable':'finalized');
 assert.equal(event.content.moveId,10);assert.equal(event.tags.run_id,'original');
 if(inconsistent){assert.equal(event.reason,'settlement_breakdown_inconsistent');assert.equal(event.detail.owner,'client');assert.equal(f.allocations.length,0);}
 else {assert.equal(f.allocations.length,1);assert.equal(f.allocations[0].fee.amount,.50);
  const snapshot=correspondenceSnapshot(f.registry,{job:{id:'reply',message:{}},mailCaseId:'mail-reply',currentCaseIds:['mail','invoice']});
  assert.equal(snapshot.accounting.reconciliations[0].settlementAllocation.fx.amount,.75);
  await f.run('reply');assert.equal(f.allocations.length,1);
 }
});

test('malformed mixed account output gets one bounded correction with validation feedback',async t=>{
 const f=fixture(t),quote='INV-A fully settled; fee 0.50 EUR and FX loss 0.75 EUR.';
 const input={invoice:{id:10},hints:[{eventId:'h',quote}],accounts:[{id:40,account_type:'expense'},{id:41,account_type:'expense'}]};
 let calls=0;
 const interpret=createInvoiceSettlementInterpreter({out:join(f.workspace,'retry'),execute:async({attempt,prompt})=>{
  calls++;if(attempt)assert.match(prompt,/prior structured response failed validation/);
  return {decision:'mixed',account_id:attempt?40:null,fx_account_id:41,full_settlement:true,entire_difference_is_fee:false,fx_direction:'loss',hint_ids:['h'],rationale:'Exact split',
   fee:{amount_literal:'0.50',currency:'EUR',quote,hint_id:'h'},fx:{amount_literal:'0.75',currency:'EUR',quote,hint_id:'h'}};
 }});
 assert.equal((await interpret(input)).account_id,40);assert.equal(calls,2);
 const invalid=createInvoiceSettlementInterpreter({out:join(f.workspace,'invalid'),execute:async()=>{calls++;return {};}});
 await assert.rejects(()=>invalid(input),/source-bound/);assert.equal(calls,4);
});
