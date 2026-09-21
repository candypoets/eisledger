import test from 'node:test';
import assert from 'node:assert/strict';
import {bankImport} from './accounting/workflows/bank_rows.mjs';

// Real row import and allocation stages, with only the Odoo/model transports replaced.
for(const [choice,status] of [['NONE','imported_source_verified'],['AMBIGUOUS','imported_source_verified'],['MULTIPLE','imported_source_verified']]) {
 test(`bank import never asks for invoice allocation (${choice})`,async()=>{
  let row;const calls=[];
  const rpc=async(model,method,args=[])=>{
   calls.push([model,method]);
   if(model==='account.bank.statement.line'){
    if(method==='search_read')return row?[row]:[];
    if(method==='create'){row={...args[0],id:8,company_id:1,is_reconciled:false};return 8;}
    if(method==='read')return [row];
    if(method==='eisledger_apply_reconcile_rules')return [];
   }
   if(model==='account.move'&&method==='search_read')return [{id:9,ref:'INV-101',currency_id:[2,'EUR'],amount_residual:117}];
   throw Error(`Unexpected ${model}.${method}`);
  };
  const jev={ask:async(packet,{node})=>({answers:node==='bank_statement_source_balances'?{opening:{choice:'NONE'},closing:{choice:'NONE'}}:{invoice:{choice}}})};
  const result=await bankImport({document:{id:'source',text:'Bank statement INV-101',sourceSha256:'source-hash'},journal:{id:3},company:{id:1,currency_id:[2,'EUR']},companyId:1,
   rows:[{index:0,source:{date:{value:'2025-01-02'},reference:{value:'INV-101'},amount:{value:'117.00'},currency:{value:'EUR'}}}],rpc,jev,save:()=>{}});
  assert.equal(result.rows[0].status,status);
  assert.equal(result.rows[0].id,8);
  assert.equal(calls.filter(([,method])=>method==='create').length,1);
  assert.equal(calls.filter(([,method])=>method==='eisledger_reconcile_selected').length,0);
  assert.equal(calls.filter(([,method])=>method==='eisledger_apply_reconcile_rules').length,0);
  assert.equal(calls.filter(([model])=>model==='account.move').length,0);
 });
}
