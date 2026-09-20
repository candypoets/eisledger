import test from 'node:test';
import assert from 'node:assert/strict';
import {transactionPool,mutexes,semaphore} from './concurrency.mjs';
const tick=()=>new Promise(resolve=>setImmediate(resolve));

test('32 transaction slots refill without waiting for a full batch',async()=>{
 let release;const gate=new Promise(resolve=>{release=resolve;});let peak=0;const started=[];
 const run=transactionPool(Array.from({length:40},(_,i)=>i),32,async i=>{
  started.push(i);if(i===0)await gate;else await tick();return i;
 },{onActivity:n=>{peak=Math.max(peak,n);}});
 await tick();await tick();assert.equal(peak,32);assert.ok(started.includes(32));release();
 assert.deepEqual(await run,Array.from({length:40},(_,i)=>i));
});

test('fatal failure stops admission and drains active transactions before returning',async()=>{
 let release;const gate=new Promise(resolve=>{release=resolve;});const started=[];let drained=false,failed=false,settled=false;
 const run=transactionPool([0,1,2,3],2,async i=>{
  started.push(i);if(i===0){await tick();throw Error('ambiguous write');}
  await gate;drained=true;
 },{onError:()=>{failed=true;}});
 const checked=assert.rejects(run,/ambiguous write/).then(()=>{settled=true;});
 await tick();await tick();assert.equal(failed,true);assert.equal(settled,false);assert.deepEqual(started,[0,1]);
 release();await checked;assert.equal(drained,true);
});

test('shared ledger section rechecks identity and creates a partner only once',async()=>{
 const lock=mutexes();const records=[];let creates=0;
 const results=await transactionPool([1,2,3],3,async()=>{
  // All workers selected NEW from the same earlier empty snapshot.
  await tick();return lock('invoice-ledger',async()=>{
   if(records.length)return records[0];await tick();records.push(++creates);return records[0];
  });
 });
 assert.deepEqual(results,[1,1,1]);assert.equal(creates,1);
});

test('mutex releases after failure; independent resource keys do not block',async()=>{
 const lock=mutexes();let release;const gate=new Promise(resolve=>{release=resolve;});
 const first=lock('a',async()=>{await gate;throw Error('failed');});const rejected=assert.rejects(first,/failed/);
 assert.equal(await lock('b',async()=>2),2);const next=lock('a',async()=>3);release();await rejected;assert.equal(await next,3);
});

test('RPC pool bounds actual transport calls and releases failed slots',async()=>{
 const limited=semaphore(3);let active=0,peak=0;
 const outcomes=await Promise.allSettled(Array.from({length:20},(_,i)=>limited(async()=>{
  active++;peak=Math.max(active,peak);await tick();active--;if(i===0)throw Error('failure');return i;
 })));
 assert.equal(peak,3);assert.equal(active,0);assert.equal(outcomes.filter(r=>r.status==='fulfilled').length,19);
});
