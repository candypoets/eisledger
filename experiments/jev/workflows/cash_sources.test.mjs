import test from 'node:test';import assert from 'node:assert/strict';
import {selectCashSources} from './cash_sources.mjs';
const receipt={result:{facts:{reference:{value:'SALE-9'}}}};
const cash={id:'cash',kind:'bank_statement',text:'Cashbook\nSettlement SALE-9\nCash deposit DEP-9\n',sourceSha256:'cash',textSha256:'cash'};
const bank={id:'bank',kind:'bank_statement',text:'Bank statement\nCash deposit DEP-9\n',sourceSha256:'bank',textSha256:'bank'};
const jev={ask:async(p,{node})=>({answers:Object.fromEntries(Object.entries(p.questions).map(([k,q])=>[k,{choice:node==='cash_cashbook_dependency'?'cash':node==='cash_bank_dependency'?'bank':Object.keys(q.criteria).find(id=>q.criteria[id]==='DEP-9')}]))})};
test('cash dependencies wait for bank evidence then retrieve the linked pair',async()=>{
 const pending=await selectCashSources({receipt,known:[cash],company:{},jev});assert.equal(pending.reason,'awaiting_cash_deposit_bank_statement');
 const resolved=await selectCashSources({receipt,known:[bank,cash,{...bank,id:'other',text:'Bank statement unrelated DEP-OTHER'}],company:{},jev});assert.deepEqual(resolved.documents,[cash,bank]);
});
test('cash source retrieval does not guess a missing sale reference',async()=>{
 const result=await selectCashSources({receipt:{result:{}},known:[cash,bank],company:{},jev:{ask:()=>{throw Error('Must not dispatch');}}});assert.equal(result.reason,'cash_sale_reference_unavailable');
});
