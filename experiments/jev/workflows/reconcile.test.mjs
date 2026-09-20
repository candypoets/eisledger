import test from 'node:test';import assert from 'node:assert/strict';import {reconcileItems} from './reconcile.mjs';
function harness({partial=false,otherCompany=false,otherAccount=false,existing=false}={}){
 let done=existing;const calls=[];
 const rpc=async(model,method,args)=>{
  calls.push({model,method,args});
  if(model==='account.account')return [{id:5,company_id:[1,'Company'],reconcile:true}];
  if(method==='reconcile'){done=true;return {};}
  return args[0].map((id,i)=>({id,company_id:[otherCompany&&i?2:1,'Company'],move_id:[id+10,'Move'],account_id:[otherAccount&&i?6:5,'Receivable'],partner_id:[3,'Customer'],currency_id:[4,'EUR'],parent_state:'posted',reconciled:done&&!partial,amount_residual:done&&!partial?0:9,amount_residual_currency:done&&!partial?0:9,full_reconcile_id:done&&!partial?[7,'Match']:false}));
 };return {rpc,calls};
}
test('native full reconciliation verifies both open items, not a bank display flag',async()=>{
 const h=harness();const r=await reconcileItems({...h,companyId:1,itemIds:[1,2]});assert.equal(r.status,'fully_reconciled_native');assert.deepEqual(h.calls.find(c=>c.method==='reconcile').args,[[1,2]]);
});
test('remaining native balances are reported as partial, never completed',async()=>{
 const h=harness({partial:true});const r=await reconcileItems({...h,companyId:1,itemIds:[1,2]});assert.equal(r.status,'partially_reconciled_native');
});
test('company/account mismatches are rejected before reconciliation',async()=>{
 for(const input of [{otherCompany:true},{otherAccount:true}]){const h=harness(input);await assert.rejects(reconcileItems({...h,companyId:1,itemIds:[1,2]}),/relationships/);assert.ok(!h.calls.some(c=>c.method==='reconcile'));}
});
test('replaying an already shared native full reconciliation is read-only',async()=>{
 const h=harness({existing:true});const r=await reconcileItems({...h,companyId:1,itemIds:[1,2]});assert.equal(r.mutationPerformed,false);assert.ok(!h.calls.some(c=>c.method==='reconcile'));
});
