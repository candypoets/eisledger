import test from 'node:test';import assert from 'node:assert/strict';import {settlementFlow} from './settlement.mjs';
import {hash} from '../mapping/packet.mjs';
const adviceText='Advice REMIT-X\nReceipt: SALE-X\nGross: 110.00\nNet: 107.00\nCurrency: EUR\n',bankText='Bank statement\n';
const docs=[{id:'advice',text:adviceText,sourceSha256:'a',textSha256:hash(adviceText)},{id:'bank',text:bankText,sourceSha256:'b',textSha256:hash(bankText)}];
test('missing source fee stays unresolved; no fee is derived from gross and net',async()=>{
 const calls=[];
 const rpc=async(m,method)=>{calls.push(method);assert.equal(m,'res.company');return [{id:1,name:'Company',currency_id:[1,'EUR']}];};
 const jev={ask:async(p,{node})=>{
  if(node==='settlement_source_roles')return {answers:{advice:{choice:'advice'},bank:{choice:'bank'}}};
  const literals={receiptReference:'SALE-X',settlementReference:'REMIT-X',gross:'110.00',net:'107.00',currency:'EUR'};
  return {answers:Object.fromEntries(Object.keys(p.questions).map(k=>[k,{choice:k==='fee'?'NONE':p.state.context.candidates.find(s=>s.text===literals[k]).id}]))};
 }};
 const result=await settlementFlow({documents:docs,rpc,jev,companyId:1,save:()=>{}});assert.equal(result.reason,'settlement_missing_fee');assert.deepEqual(calls,['read']);
});
