import test from 'node:test';import assert from 'node:assert/strict';import {nativePos,PosGap} from './pos_native.mjs';
test('native statement rejects another-company journal before writing',async()=>{
 const calls=[];const n=nativePos({companyId:1,save:()=>{},rpc:async(model,method)=>{calls.push(method);return [{id:7,company_id:[2,'Other'],type:'bank',default_account_id:[4,'Bank']}];}});
 await assert.rejects(n.statement({key:'x',journalId:7,date:'2025-01-01',reference:'x',amount:12,lines:[]}),e=>e instanceof PosGap&&e.message==='journal_relationship');assert.deepEqual(calls,['read']);
});
test('native reconciliation prevents mixing tenants or accounts before mutation',async()=>{
 const methods=[];const n=nativePos({companyId:1,save:()=>{},rpc:async(model,method)=>{methods.push(method);return [{id:1,company_id:[1,'Company'],account_id:[1,'A'],partner_id:false,currency_id:[1,'EUR'],parent_state:'posted'},{id:2,company_id:[1,'Company'],account_id:[2,'B'],partner_id:false,currency_id:[1,'EUR'],parent_state:'posted'}];}});
 await assert.rejects(n.reconcile([1,2]),/reconciliation_relationship/);assert.deepEqual(methods,['read']);
});
test('full native reconciliation replay makes no mutation',async()=>{
 const methods=[];const n=nativePos({companyId:1,save:()=>{},rpc:async(model,method)=>{methods.push(method);return model==='account.account'?[{id:1,company_id:[1,'Company'],reconcile:true,deprecated:false}]:[1,2].map(id=>({id,company_id:[1,'Company'],account_id:[1,'A'],partner_id:false,currency_id:[1,'EUR'],parent_state:'posted',reconciled:true,amount_residual:0,amount_residual_currency:0,full_reconcile_id:[8,'R']}));}});
 assert.equal((await n.reconcile([1,2])).status,'existing_full');assert.ok(methods.every(m=>m==='read'));
});
