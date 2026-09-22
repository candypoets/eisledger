import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry} from '../workflow-runtime/index.mjs';
import {executionServices} from './accounting_services.mjs';
for(const complete of [false,true])test(`uncertain batch mutation requires native links to every selected item: ${complete}`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'batch-recovery-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'invoice',workflow:'accounting-invoice',version:'1',data:{}});
 registry.event('invoice','accounting_rpc_intent',{node:'reconciliation',operation:'lost',model:'account.bank.statement.line',method:'eisledger_reconcile_selected',args:[[7],[11,12]]});
 registry.event('invoice','accounting_rpc_uncertain',{operation:'lost'});
 const selected=[];
 const rpc=async(model,method,args)=>{
  assert.ok(['read','search_read'].includes(method),'recovery must never retry a write');
  if(model==='account.bank.statement.line')return [{id:7,is_reconciled:true,company_id:[1,'Test'],move_id:[8,'Bank']}];
  if(model==='account.partial.reconcile'){
   const id=args[0].find(term=>Array.isArray(term)&&term[0]==='debit_move_id')[2];selected.push(id);
   return id===11||complete?[{id, debit_move_id:[id,'Invoice'],credit_move_id:[9,'Bank']}]:[];
  }
  return [{id:1}];
 };
 const ctx={registry,case:{id:'invoice',revision:1},services:{workspace},read:(_,fn)=>fn(),review:reason=>{throw Error(reason)}};
 const services=executionServices(ctx,rpc,null,'reconciliation');
 if(complete)await services.rpc('account.move','read',[[1],['state']]);
 else await assert.rejects(services.rpc('account.move','read',[[1],['state']]),/prior_accounting_mutations_require_reconciliation/);
 assert.deepEqual(selected,[11,12]);
 assert.equal(registry.history('invoice').some(e=>e.type==='accounting_rpc_result'&&e.payload.recovered),complete);
});
