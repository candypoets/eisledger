import test from 'node:test';import assert from 'node:assert/strict';
import {cashSettlementFlow} from './cash_settlement.mjs';
const doc=(id,text)=>({id,text,sourceSha256:id,textSha256:id});
const cash=doc('cash','CASHBOOK Account CSH-9 EUR\nDate | Reference | Amount\n2025-02-03 | Settlement SALE-9 | 90.00\n2025-02-05 | Cash deposit DEP-9 | -90.00\n');
const bank=amount=>doc('bank',`BANK Account BNK-9 EUR\nDate | Reference | Amount\n2025-02-05 | Cash deposit DEP-9 | ${amount}\n`);
async function run({amount='90.00',saleRef='SALE-9',role='cashbook'}={}){
 const calls=[];
 const rpc=async(model,method)=>{calls.push([model,method]);assert.equal(method,'read');if(model==='res.company')return [{id:1,name:'Company',currency_id:[2,'EUR'],transfer_account_id:false}];if(model==='account.move')return [{id:3,company_id:[1,'Company'],currency_id:[2,'EUR'],state:'posted',move_type:'out_receipt',ref:saleRef,amount_total:90}];throw Error('No other RPC allowed on invalid source inputs');};
 const jev={ask:async(p,{node})=>{
  let values;
  if(node==='cash_source_roles')values={cash:role,bank:'bank'};
  if(node==='cash_statement_columns')values={date:'col_0',reference:'col_1',amount:'col_2'};
  if(node==='cash_receipt_and_deposit_rows')values={receipt:'row_0',withdrawal:'row_1',deposit:'row_0',currency:'same',scope:'supported'};
  if(node==='cash_selected_movement_scope')values={scope:'supported'};
  if(node==='cash_transfer_reference')values={reference:p.state.context.candidates.find(s=>s.text==='DEP-9').id};
  return {answers:Object.fromEntries(Object.entries(values).map(([k,choice])=>[k,{choice}]))};
 }};
 const result=await cashSettlementFlow({documents:[cash,bank(amount)],saleId:3,rpc,jev,companyId:1,save:()=>{}});return {result,calls};
}
test('cash deposit mismatch never invents a fee or balancing amount',async()=>{const {result,calls}=await run({amount:'89.00'});assert.equal(result.reason,'cash_amount_shape_or_source_mismatch');assert.equal(calls.length,2);});
test('cash receipt cannot settle a different same-amount sale',async()=>{const {result}=await run({saleRef:'SALE-OTHER'});assert.equal(result.reason,'cash_receipt_reference_mismatch');});
test('missing cashbook role remains unresolved without writes',async()=>{const {result,calls}=await run({role:'other'});assert.equal(result.reason,'cash_source_roles_require_decomposition');assert.equal(calls.length,1);});
