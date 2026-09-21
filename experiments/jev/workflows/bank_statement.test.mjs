import test from 'node:test';import assert from 'node:assert/strict';
import {createSourceStatement,verifySourceStatement} from './bank_statement.mjs';
const document={id:'d',sourceSha256:'source',textSha256:'text',text:'Opening balance: -20.00 EUR\nClosing balance: -8.50 EUR\n'};
test('signed source balances remain exact; verification uses the native result without calculating totals',async()=>{
 const calls=[];let values;
 const rpc=async(model,method,args)=>{
  calls.push({model,method,args});
  if(method==='search_read')return [];
  if(method==='create'){values=args[0];return 4;}
  if(args[1].includes('balance_end'))return [{...values,balance_end:-8.5,is_complete:true,is_valid:false}];
  return [values];
 };
 const ask=async(_node,_context,questions)=>Object.fromEntries(Object.entries(questions).map(([key,q])=>[key,{choice:Object.entries(q.criteria).find(([,label])=>label.startsWith(key==='opening'?'-20.00:':'-8.50:'))[0]}]));
 const statement=await createSourceStatement({document,rpc,ask,save:()=>{}});
 assert.equal(values.balance_start,-20);assert.equal(values.balance_end_real,-8.5);
 assert.equal(statement.facts.opening.text,'-20.00');
 const verified=await verifySourceStatement({statement,rpc,save:()=>{}});
 assert.equal(verified.status,'native_statement_balances_match');
 assert.equal(calls.filter(c=>c.method==='create').length,1);
 const mismatch=await verifySourceStatement({statement,rpc:async()=>[{balance_start:-20,balance_end:999,balance_end_real:-8.5}],save:()=>{}});
 assert.equal(mismatch.status,'needs_review');
});
test('absent source totals do not cause an invented statement opening',async()=>{
 let writes=0;
 const result=await createSourceStatement({document,rpc:async()=>writes++,ask:async()=>({opening:{choice:'NONE'},closing:{choice:'NONE'}}),save:()=>{}});
 assert.equal(result.status,'needs_client_input');assert.equal(writes,0);
});

test('concurrent delivery of one source reuses its statement identity',async()=>{
 const {mutexes}=await import('./concurrency.mjs');let stored,creates=0;
 const rpc=async(_model,method,args)=>{
  if(method==='search_read')return stored?[stored]:[];
  if(method==='create'){creates++;stored={id:7,...args[0]};return 7;}
  return [stored];
 };
 const ask=async(_n,_c,questions)=>Object.fromEntries(Object.entries(questions).map(([key,q])=>[key,{choice:Object.entries(q.criteria).find(([,label])=>label.startsWith(key==='opening'?'-20.00:':'-8.50:'))[0]}]));
 const withLock=mutexes();
 const results=await Promise.all(Array.from({length:2},()=>createSourceStatement({document,rpc,ask,save:()=>{},companyId:1,journalId:4,withLock})));
 assert.equal(creates,1);assert.deepEqual(results.map(s=>s.id),[7,7]);
});

test('ambiguous source totals require review without creating a statement',async()=>{
 let writes=0;
 const result=await createSourceStatement({document,rpc:async()=>writes++,ask:async()=>({opening:{choice:'NONE'},closing:{choice:'AMBIGUOUS'}}),save:()=>{}});
 assert.equal(result.status,'needs_review');assert.equal(writes,0);
});
