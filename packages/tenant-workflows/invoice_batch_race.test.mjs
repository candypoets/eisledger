import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,upsertEvent,runEventLoop,defineEventCatalog,getEvent} from '../workflow-runtime/index.mjs';
import {eventCatalog} from './event_catalog.mjs';

for(const raceAt of ['bank_candidates','initial_items','batch_items'])test(`a combined payment recovers a peer racing native commit at ${raceAt}`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'invoice-batch-race-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const moves=[1,2].map(id=>({id,ref:id===1?'S-04':'M-04',state:'posted',partner_id:[1,'Customer'],move_type:'out_invoice',amount_residual:id===1?100:200,payment_state:'not_paid',currency_id:[1,'EUR'],company_id:[1,'Test']}));
 const line={id:7,amount:300,payment_ref:'Customer batch: S-04 and M-04',date:'2025-04-25',journal_id:[4,'Bank'],currency_id:[1,'EUR'],state:'posted',is_reconciled:false};
 const items=moves.map(m=>({id:m.id+10,move_id:[m.id,m.ref],account_id:[3,'Receivable'],partner_id:[1,'Customer'],amount_residual:m.amount_residual}));
 const seedCatalog=defineEventCatalog({'invoice.extracted':{terminal:true}});
 for(const move of moves){
  registry.createCase({caseId:`case-${move.id}`,workflow:'accounting-invoice',version:'1',data:{}});
  await upsertEvent(registry,{id:`source-${move.id}`,kind:'invoice.extracted',content:{documentId:`doc-${move.id}`,facts:{reference:{value:move.ref}}}},{catalog:seedCatalog});
  await upsertEvent(registry,{id:`match-${move.id}`,caseId:`case-${move.id}`,kind:'invoice.reconciliation',content:{moveId:move.id},dependencies:['payments.updated','invoice.posted','credit_note.posted','document.archived','document.classified']});
 }
 let release,bankReads=0,initialReads=0,batchReads=0,writes=0;
 const committed=new Promise(r=>release=r);
 const rpc=async(model,method,args)=>{
  if(model==='account.move'&&method==='read')return args[0].map(id=>({...moves.find(m=>m.id===id)}));
  if(model==='account.move'&&method==='search_read')return moves.map(m=>({...m}));
  if(model==='account.move.line'&&method==='search_read'){
   const selected=args[0].find(v=>v[0]==='move_id');
   const wait=raceAt==='initial_items'&&selected[1]==='='&&++initialReads===2||raceAt==='batch_items'&&selected[1]==='in'&&++batchReads===2;
   if(wait){await committed;return [];}
   return items.filter(i=>selected[1]==='in'?selected[2].includes(i.move_id[0]):selected[2]===i.move_id[0]);
  }
  if(model==='account.bank.statement.line'&&method==='search_read'){
   if(raceAt==='bank_candidates'&&++bankReads===2)await committed;
   return line.is_reconciled?[]:[{...line}];
  }
  if(model==='account.bank.statement.line'&&method==='eisledger_reconcile_selected'){
   assert.deepEqual(args,[[7],[11,12]]);writes++;
   for(const move of moves){move.amount_residual=0;move.payment_state='paid';}
   line.is_reconciled=true;release();return {status:'reconciled_native',is_reconciled:true,item_ids:[11,12]};
  }
  if(model==='account.bank.statement.line'&&method==='read')return [{...line}];
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 const result=await runEventLoop(registry,eventCatalog,{actor:'test',concurrency:2,services:{workspace,rpc,runId:'test',ask:async()=>({answers:{relationship:{choice:'batch',confidence:1,probabilities:{batch:1}}}})}});
 assert.equal(result.complete,true);
 assert.equal(writes,1);
 assert.equal(getEvent(registry,'match-1').bucket,'finalized');
 assert.equal(getEvent(registry,'match-2').bucket,'finalized');
});
