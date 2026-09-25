import test from 'node:test';
import assert from 'node:assert/strict';
import {selectedBatchItems} from './invoice_batch_matching.mjs';
function fixture({draft=false,duplicate=false,confidence=.99}={}){
 const calls=[];
 const ctx={registry:{identity:{companyId:1},all:()=>['S-04','M-04'].map(ref=>({content:JSON.stringify({facts:{reference:{value:ref}}})}))},park:reason=>{throw Error('park:'+reason)},fail:reason=>{throw Error('fail:'+reason)},ask:async()=>({answers:{relationship:{choice:'batch',confidence,probabilities:{batch:confidence}}}})};
 const services={rpc:async(model,method,args,kwargs)=>{calls.push({model,method,args,kwargs});
  if(model==='account.move')return [{id:1,ref:'S-04',state:'posted',currency_id:[2,'EUR']},{id:2,ref:'M-04',state:draft?'draft':'posted',currency_id:[2,'EUR']},...(duplicate?[{id:3,ref:'M-04',state:'posted',currency_id:[2,'EUR']}]:[])];
  return [{id:11,move_id:[1,'S-04'],amount_residual:100},{id:12,move_id:[2,'M-04'],amount_residual:200}];
 }};
 return {ctx,services,calls,line:{payment_ref:'Customer batch: S-04 and M-04',amount:300},move:{ref:'S-04',currency_id:[2,'EUR']},item:{id:11}};
}
const run=f=>selectedBatchItems(f.ctx,f.services,f.line,f.move,f.item);
test('explicit batch selects native open items without computing allocation',async()=>{const f=fixture();assert.deepEqual(await run(f),[11,12]);assert.ok(f.calls.every(c=>c.method==='search_read'));});
test('batch waits for all referenced invoices to post',async()=>{await assert.rejects(run(fixture({draft:true})),/park:awaiting_batch_invoice_posting/);});
test('duplicate business identity cannot select a batch',async()=>{await assert.rejects(run(fixture({duplicate:true})),/fail:ambiguous_batch_invoice_identity/);});
test('uncertain batch interpretation does not authorize native allocation',async()=>{await assert.rejects(run(fixture({confidence:.6})),/park:ambiguous_batch_payment/);});
test('single reference keeps existing matching path and makes no model call',async()=>{const f=fixture();f.line.payment_ref='Payment S-04';f.ctx.ask=()=>assert.fail('unnecessary model call');assert.equal(await run(f),11);assert.equal(f.calls.length,0);});

for(const latest of [
 {state:'posted',company_id:[1,'Tenant'],amount_residual:100,payment_state:'not_paid'},
 {state:'draft',company_id:[1,'Tenant'],amount_residual:0,payment_state:'paid'},
 {state:'posted',company_id:[2,'Other tenant'],amount_residual:0,payment_state:'paid'},
])test(`missing batch items require posted tenant settlement: ${JSON.stringify(latest)}`,async()=>{
 const f=fixture(),original=f.services.rpc;f.move.id=1;
 f.services.rpc=async(model,method,...args)=>method==='read'?[latest]:model==='account.move.line'?[]:original(model,method,...args);
 await assert.rejects(run(f),/fail:(batch_invoice_open_items_unresolved|invoice_move_missing)/);
});
