import test from 'node:test';import assert from 'node:assert/strict';import {executePosException} from './pos_exception_executor.mjs';import {PosGap} from './pos_native.mjs';
const company={id:1,currency_id:[2,'EUR']};
test('a partial refund without returned line inputs cannot reverse the whole sale',async()=>{
 const methods=[];await assert.rejects(executePosException({input:{route:'refund',sourceHash:'raw',reference:'RETURN',date:'2025-05-01',rows:[{role:'refund',saleId:9,value:58.5,currencyId:2}]},company,save:()=>{},ask:()=>{throw Error('Unexpected model call');},rpc:async(model,method)=>{methods.push(method);assert.equal(model,'account.move');return [{id:9,company_id:[1,'C'],state:'posted',move_type:'out_receipt',amount_total:117,amount_residual:117,currency_id:[2,'EUR']}];}}),e=>e instanceof PosGap&&e.message==='partial_refund_requires_line_quantities');assert.deepEqual(methods,['read']);
});
test('an unexplained cash shortage stops before any posting',async()=>{
 const methods=[];const rows=[['expected_cash',117],['counted_cash',112],['shortage',5]].map(([role,value])=>({role,value,currencyId:2,journalId:7}));
 await assert.rejects(executePosException({input:{route:'cash_discrepancy',sourceHash:'count',reference:'COUNT',date:'2025-05-01',rows},company,save:()=>{},ask:async()=>({treatment:{choice:'review'}}),rpc:async(model,method)=>{methods.push(method);return model==='account.journal'?[{id:7,company_id:[1,'C'],name:'Cash',type:'cash',default_account_id:[8,'Cash'],loss_account_id:[10,'Loss']}]:[{balance:117}];}}),/cash_discrepancy_requires_review/);assert.ok(methods.every(m=>['read','read_group'].includes(m)));
});
test('a new payment cannot silently overpay a settled sale',async()=>{
 const methods=[];const sale={id:9,company_id:[1,'C'],ref:'SALE',state:'posted',move_type:'out_receipt',currency_id:[2,'EUR'],partner_id:[3,'Customer'],amount_total:117,amount_residual:0};
 const rpc=async(model,method)=>{methods.push(method);if(model==='account.move')return [sale];if(model==='account.journal')return [{id:7,company_id:[1,'C'],type:'bank',default_account_id:[8,'Bank']}];if(model==='account.move.line')return [{id:10,partner_id:[3,'Customer'],account_id:[11,'Receivable']}];if(model==='account.bank.statement.line')return [];throw Error('Unexpected model '+model);};
 await assert.rejects(executePosException({input:{route:'partial_payment',sourceHash:'payment',reference:'PAY',date:'2025-05-01',rows:[{index:0,role:'bank_payment',saleId:9,journalId:7,currencyId:2,value:50}]},company,rpc,ask:()=>{},save:()=>{}}),/payment_exceeds_native_open_amount/);assert.ok(methods.every(m=>['read','search_read'].includes(m)));
});
