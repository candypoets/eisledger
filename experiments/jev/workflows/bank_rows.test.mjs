import test from 'node:test';import assert from 'node:assert/strict';
import {bankRowsFlow} from './bank_rows.mjs';
import {hash} from '../mapping/packet.mjs';
const document={id:'source',text:'ccy,reference,booked,value,account,holder\nEUR,Settlement ITEM-4,2024-2-29,18.50,SAV-X,Synthetic\n',sourceSha256:'source-hash',textSha256:'text-hash'};
function harness({existing=[],badReadback=false,nativeMatch=false,ruleError=false,blocked=false}={}){
 const calls=[];const questions=[];let reconciled=false;
 const rpc=async(model,method,args,kwargs)=>{
  calls.push({model,method,args,kwargs});
  if(model==='res.company')return [{id:1,name:'Synthetic',currency_id:[2,'EUR'],partner_id:[5,'Synthetic']}];
  if(method==='fields_get')return {acc_number:{},company_id:{},partner_id:{},currency_id:{}};
  if(model==='res.partner.bank')return [{id:6,acc_number:'SAV-X',partner_id:[5,'Synthetic'],currency_id:[2,'EUR']}];
  if(model==='account.journal')return [{id:3,company_id:[1,'Synthetic'],bank_account_id:[6,'SAV-X'],type:'bank',currency_id:false,name:'Bank',default_account_id:[4,'Bank']}];
  if(model==='account.move')return [{id:8,ref:'ITEM-4',partner_id:[9,'Partner'],currency_id:[2,'EUR'],amount_residual:25,move_type:'out_invoice'}];
  if(model==='account.bank.statement.line'){
   if(method==='search_read')return existing;
   if(method==='create')return 10;
   if(method==='eisledger_apply_reconcile_rules'){
    if(ruleError)throw Error('uncertain native dispatch');
    reconciled=nativeMatch;return [{id:10,status:blocked?'needs_review':nativeMatch?'reconciled_native':'unresolved'}];
   }
   if(method==='eisledger_reconcile_selected'){reconciled=true;return {status:'reconciled_native',partial:true};}
   if(args[1].includes('company_id'))return [{id:10,company_id:[1,'Synthetic'],date:'2024-02-29',payment_ref:'Settlement ITEM-4',amount:badReadback?19:18.5,journal_id:[3,'Bank'],move_id:[11,'Movement'],eisledger_import_key:existing[0]?.eisledger_import_key??calls.find(c=>c.method==='create').args[0].eisledger_import_key,is_reconciled:existing[0]?.is_reconciled??false}];
   return [{id:10,amount:18.5,payment_ref:'Settlement ITEM-4',is_reconciled:reconciled,state:'posted'}];
  }
  if(model==='account.account')return [{id:13,company_id:[1,'Synthetic'],reconcile:true}];
  if(model==='account.move.line'){
   if(method==='read')return args[0].map(id=>({id,company_id:[1,'Synthetic'],move_id:[id===12?8:11,'Move'],account_id:[13,'Receivable'],partner_id:[9,'Partner'],currency_id:[2,'EUR'],parent_state:'posted',reconciled:reconciled&&id===14,amount_residual:reconciled?(id===12?6.5:0):25,amount_residual_currency:reconciled?(id===12?6.5:0):25,full_reconcile_id:false}));
   if(method==='reconcile'){reconciled=true;return {};}
   const move=args[0].find(x=>x[0]==='move_id')[2];
   return move===8?[{id:12,account_id:[13,'Receivable'],partner_id:[9,'Partner'],amount_residual:25}]:[{id:14,parent_state:'posted',partner_id:[9,'Partner']}];
  }
  throw Error('Unexpected RPC');
 };
 const jev={ask:async(packet,{node})=>{questions.push(node);return {answers:node==='bank_source_columns'?Object.fromEntries(Object.entries({date:'col_2',reference:'col_1',amount:'col_3',currency:'col_0',shape:'supported'}).map(([k,choice])=>[k,{choice}])):node==='bank_account_source_identity'?{account:{choice:packet.state.context.candidates.find(s=>s.text==='SAV-X').id},owner:{choice:'yes'},kind:{choice:'bank'}}:node==='bank_statement_source_balances'?{opening:{choice:'NONE'},closing:{choice:'NONE'}}:{invoice:{choice:'id_8'}}};}};
 return {rpc,jev,calls,questions};
}
test('source bank inputs are read back before native reconciliation; partial amounts are not computed',async()=>{
 const h=harness();const r=await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(r.rows[0].status,'partially_reconciled_native');
 const values=h.calls.find(c=>c.method==='create').args[0];assert.equal(values.amount,18.5);assert.equal(values.date,'2024-02-29');assert.equal(values.counterpart_account_id,undefined);
 assert.deepEqual(h.calls.find(c=>c.method==='eisledger_reconcile_selected').args,[[10],12]);assert.equal(r.rows[0].source.amount.value,'18.50');
});
test('mismatched native bank readback prevents reconciliation',async()=>{
 const h=harness({badReadback:true});await assert.rejects(bankRowsFlow({document,...h,companyId:1,save:()=>{}}),/read-back/);assert.ok(!h.calls.some(c=>c.method==='eisledger_reconcile_selected'||c.method==='eisledger_apply_reconcile_rules'));
});
test('possible repeated business transaction does not create another bank movement',async()=>{
 const h=harness({existing:[{id:27,eisledger_import_key:'other-source',amount:18.5}]});const r=await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(r.rows[0].status,'needs_review');assert.ok(!h.calls.some(c=>c.method==='create'));
});
test('PDF text table can use an exact shared-header currency occurrence',async()=>{
 const h=harness(),originalAsk=h.jev.ask;
 const source={...document,text:'Holder: Synthetic\nAccount: SAV-X\nAccount currency: EUR\nBooked | Reference | Signed amount\n2024-2-29 | Settlement ITEM-4 | 18.50\n'};
 h.jev.ask=async(packet,{node})=>{
  if(node==='bank_source_columns')return {answers:Object.fromEntries(Object.entries({date:'col_0',reference:'col_1',amount:'col_2',currency:'DOCUMENT',shape:'supported'}).map(([k,choice])=>[k,{choice}]))};
  if(node==='bank_statement_currency')return {answers:{currency:{choice:packet.state.context.candidates.find(c=>c.text==='EUR').id}}};
  return originalAsk(packet,{node});
 };
 const result=await bankRowsFlow({document:source,...h,companyId:1,save:()=>{}});
 assert.equal(result.rows[0].status,'partially_reconciled_native');
 const span=result.rows[0].source.currency;
 assert.equal(Buffer.from(source.text).subarray(span.startByte,span.endByte).toString(),'EUR');
 assert.equal(result.rows[0].source.amount.value,'18.50');
});
test('ownership evidence and uncertain no-movement claims are not invented bank movements',async()=>{
 for(const [kind,status] of [['ownership','evidence_retained'],['no_movements','needs_review']]){
  const h=harness();h.jev.ask=async()=>({answers:{kind:{choice:kind}}});
  const result=await bankRowsFlow({document:{...document,text:'Bank evidence without a transaction table'},...h,companyId:1,save:()=>{}});
  assert.equal(result.status,status);assert.ok(!h.calls.some(c=>c.method==='create'));
 }
});

test('native rule success skips invoice fetching and Jev matching',async()=>{
 const h=harness({nativeMatch:true});const r=await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(r.rows[0].method,'odoo_rules');
 assert.ok(!h.questions.includes('bank_invoice_match'));
 assert.ok(!h.calls.some(c=>c.model==='account.move'));
});
test('unresolved native rule precedes Jev fallback on the same imported row',async()=>{
 const h=harness();await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(h.calls.filter(c=>c.method==='create').length,1);
 assert.ok(h.calls.findIndex(c=>c.method==='eisledger_apply_reconcile_rules')<h.calls.findIndex(c=>c.model==='account.move'));
 assert.ok(h.questions.includes('bank_invoice_match'));
});
test('uncertain native dispatch stops without Jev or a second import',async()=>{
 const h=harness({ruleError:true});await assert.rejects(bankRowsFlow({document,...h,companyId:1,save:()=>{}}),/uncertain native/);
 assert.ok(!h.questions.includes('bank_invoice_match'));
 assert.equal(h.calls.filter(c=>c.method==='create').length,1);
});
test('existing partial allocation stays reviewable instead of being overwritten',async()=>{
 const h=harness({blocked:true});const r=await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(r.rows[0].status,'needs_review');assert.ok(!h.questions.includes('bank_invoice_match'));
});

test('replay retries native rules on an unresolved original row without importing again',async()=>{
 const ref='jev:bank:'+hash([document.sourceSha256,0]).slice(0,32);
 const h=harness({existing:[{id:10,eisledger_import_key:ref,amount:18.5,is_reconciled:false}],nativeMatch:true});
 const r=await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(r.rows[0].method,'odoo_rules');assert.ok(!h.calls.some(c=>c.method==='create'));assert.ok(!h.questions.includes('bank_invoice_match'));
});
test('replay of a verified completed row makes no mutation or matching request',async()=>{
 const ref='jev:bank:'+hash([document.sourceSha256,0]).slice(0,32);
 const h=harness({existing:[{id:10,eisledger_import_key:ref,amount:18.5,is_reconciled:true}]});
 const r=await bankRowsFlow({document,...h,companyId:1,save:()=>{}});
 assert.equal(r.rows[0].status,'existing_source_verified');
 assert.ok(!h.calls.some(c=>['create','write','eisledger_apply_reconcile_rules','eisledger_reconcile_selected'].includes(c.method)));
 assert.ok(!h.questions.includes('bank_invoice_match'));
});

test('32 distinct statement transactions reach fallback concurrently with shared locks',async()=>{
 const {mutexes,transactionPool}=await import('./concurrency.mjs');
 const withLock=mutexes();let arrived=0,release;
 const gate=new Promise(r=>{release=r;});
 let timedOut=false;
 const timeout=setTimeout(()=>{timedOut=true;release();},1000);
 try{
  await transactionPool(Array.from({length:32},(_,i)=>i),32,async i=>{
   const h=harness(),originalRpc=h.rpc,originalAsk=h.jev.ask;
   const date=`2024-03-${String(i%28+1).padStart(2,'0')}`;
   const reference=`Settlement ITEM-${i+1000}`;
   h.rpc=async(model,method,args,kwargs)=>{
    const r=await originalRpc(model,method,args,kwargs);
    if(model==='account.move')return r.map(v=>({...v,ref:`ITEM-${i+1000}`}));
    if(model==='account.bank.statement.line'&&method==='read')return r.map(v=>({...v,date,payment_ref:reference}));
    return r;
   };
   h.jev.ask=async(packet,options)=>{
    if(options.node==='bank_invoice_match'){arrived++;if(arrived===32)release();await gate;}
    return originalAsk(packet,options);
   };
   const source={...document,sourceSha256:`parallel-${i}`,text:document.text.replace('Settlement ITEM-4',reference).replace('2024-2-29',date)};
   await bankRowsFlow({document:source,...h,companyId:1,save:()=>{},withLock});
  });
  assert.equal(arrived,32);
  // A global lock would only admit one request before the timer released it.
  assert.ok(!timedOut,'32 decisions did not overlap before the deadline');
 }finally{clearTimeout(timeout);}
});

test('concurrent duplicate delivery imports and reconciles once',async()=>{
 const {mutexes}=await import('./concurrency.mjs');const existing=[];
 const h=harness({existing,nativeMatch:true}),originalRpc=h.rpc;
 h.rpc=async(model,method,args,kwargs)=>{
  const r=await originalRpc(model,method,args,kwargs);
  if(model==='account.bank.statement.line'&&method==='create')existing.push({id:r,eisledger_import_key:args[0].eisledger_import_key,amount:args[0].amount,is_reconciled:false});
  if(method==='eisledger_apply_reconcile_rules')existing[0].is_reconciled=true;
  return r;
 };
 const withLock=mutexes();
 const results=await Promise.all(Array.from({length:2},()=>bankRowsFlow({document,...h,companyId:1,save:()=>{},withLock})));
 assert.equal(h.calls.filter(c=>c.model==='account.bank.statement.line'&&c.method==='create').length,1);
 assert.equal(h.calls.filter(c=>c.method==='eisledger_apply_reconcile_rules').length,1);
 assert.deepEqual(results.map(r=>r.rows[0].status).sort(),['existing_source_verified','reconciled_native']);
});

function manyRowsHarness(count,{failRules=false}={}){
 const h=harness(),originalRpc=h.rpc,originalAsk=h.jev.ask;
 const records=new Map();let nextId=100;
 const source={...document,text:'Holder: Synthetic\nAccount: SAV-X\nccy | reference | booked | value\n'+Array.from({length:count},(_,i)=>`EUR | ROW-${i+1000} | 2024-02-29 | 18.50`).join('\n')+'\n'};
 h.rpc=async(model,method,args,kwargs)=>{
  if(model==='account.bank.statement.line'){
   h.calls.push({model,method,args,kwargs});
   if(method==='search_read')return [...records.values()].filter(r=>r.payment_ref===args[0].find(c=>c[0]==='payment_ref')[2]);
   if(method==='create'){const id=nextId++;records.set(id,{id,...args[0],company_id:[1,'Synthetic'],journal_id:[3,'Bank'],move_id:[id+100,'Move'],is_reconciled:false});return id;}
   if(method==='read')return args[0].map(id=>records.get(id));
   if(method==='eisledger_apply_reconcile_rules'){
    if(failRules)throw Error('uncertain native row dispatch');
    return [{id:args[0][0],status:'unresolved'}];
   }
  }
  if(model==='account.move')return Array.from({length:count},(_,i)=>({id:i+1,ref:`ROW-${i+1000}`,currency_id:[2,'EUR']}));
  return originalRpc(model,method,args,kwargs);
 };
 h.jev.ask=async(packet,options)=>options.node==='bank_invoice_match'?{answers:{invoice:{choice:'NONE'}}}:originalAsk(packet,options);
 return {...h,source,records};
}

test('one 64-row statement fills 32 row slots, drains, and retains source order',async()=>{
 const h=manyRowsHarness(64),originalAsk=h.jev.ask;
 let active=0,peak=0,arrived=0,release,timedOut=false;
 const gate=new Promise(r=>release=r),timer=setTimeout(()=>{timedOut=true;release();},3000);
 h.jev.ask=async(packet,options)=>{
  if(options.node!=='bank_invoice_match')return originalAsk(packet,options);
  active++;peak=Math.max(peak,active);arrived++;
  if(arrived===32)release();
  await gate;
  if(packet.state.context.source.reference.value==='ROW-1000')await new Promise(r=>setTimeout(r,10));
  active--;return originalAsk(packet,options);
 };
 try{
  const r=await bankRowsFlow({document:h.source,...h,companyId:1,save:()=>{}});
  assert.equal(timedOut,false);assert.equal(peak,32);assert.equal(arrived,64);assert.equal(active,0);
  assert.deepEqual(r.rows.map(row=>row.index),Array.from({length:64},(_,i)=>i));
  assert.equal(h.records.size,64);
 }finally{clearTimeout(timer);}
});

test('row failure stops later admissions, drains tasks and retains partial evidence',async()=>{
 const h=manyRowsHarness(64,{failRules:true}),saved=[];
 await assert.rejects(bankRowsFlow({document:h.source,...h,companyId:1,rowConcurrency:4,save:(name,value)=>saved.push({name,value})}),/uncertain native row dispatch/);
 assert.ok(h.records.size<=4);
 assert.ok(saved.some(s=>s.name==='bank-rows-interrupted.json'));
 assert.ok(!saved.some(s=>s.name==='bank-rows-result.json'));
 const count=h.calls.length;await new Promise(r=>setTimeout(r,10));assert.equal(h.calls.length,count);
});

test('two statements share one 32-row budget rather than multiplying it',async()=>{
 const {semaphore,mutexes}=await import('./concurrency.mjs');const limited=semaphore(32),withLock=mutexes();
 let active=0,peak=0;
 const runBankRow=(_index,run)=>limited(async()=>{active++;peak=Math.max(peak,active);try{return await run();}finally{active--;}});
 await Promise.all([0,1].map(async n=>{
  const h=manyRowsHarness(40),originalAsk=h.jev.ask;
  h.jev.ask=async(packet,options)=>{
   if(options.node==='bank_invoice_match')await new Promise(r=>setTimeout(r,2));
   return originalAsk(packet,options);
  };
  return bankRowsFlow({document:{...h.source,sourceSha256:`shared-${n}`},...h,companyId:1,save:()=>{},withLock,runBankRow});
 }));
 assert.equal(peak,32);assert.equal(active,0);
});

// The durable driver uses SQLite; other standalone probes retain their legacy mode.
test('durable row identity reuses native posting after revised OCR and registry reopen',async t=>{
 const {Registry}=await import('../../../packages/workflow-runtime/index.mjs');
 const {mkdtempSync,rmSync}=await import('node:fs');const {tmpdir}=await import('node:os');const {join}=await import('node:path');
 const dir=mkdtempSync(join(tmpdir(),'bank-driver-')),opts={path:join(dir,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1};
 let registry=new Registry(opts);t.after(()=>{registry.close();rmSync(dir,{recursive:true,force:true});});
 const first=harness({nativeMatch:true});await registry.withJob(()=>bankRowsFlow({document,...first,registry,companyId:1,save:()=>{}}));
 const created=first.calls.find(c=>c.method==='create').args[0];registry.close();registry=new Registry(opts);
 const second=harness({existing:[{...created,id:10,is_reconciled:true}]});
 const result=await registry.withJob(()=>bankRowsFlow({document:{...document,text:document.text.replaceAll('\n','\r\n'),textSha256:'corrected-ocr'},...second,registry,companyId:1,save:()=>{}}));
 assert.equal(result.rows[0].status,'existing_source_verified');assert.ok(!second.calls.some(c=>c.method==='create'));
 assert.equal(registry.all('SELECT * FROM bank_movements').length,1);assert.equal(registry.all('SELECT * FROM bank_occurrences').length,2);
 assert.equal(registry.query({status:'completed'}).length,1);
 const bad=harness({ruleError:true});await assert.rejects(registry.withJob(()=>bankRowsFlow({document,...bad,registry,companyId:1,save:()=>{}})),/uncertain native dispatch/);
});
test('durable duplicate batch blocks every row before any native movement creation',async t=>{
 const {Registry}=await import('../../../packages/workflow-runtime/index.mjs');const {mkdtempSync,rmSync}=await import('node:fs');const {tmpdir}=await import('node:os');const {join}=await import('node:path');
 const dir=mkdtempSync(join(tmpdir(),'bank-duplicate-'));const registry=new Registry({path:join(dir,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});t.after(()=>{registry.close();rmSync(dir,{recursive:true,force:true});});
 const h=harness(),source={...document,text:document.text+document.text.split('\n')[1]+'\n'};
 const result=await registry.withJob(()=>bankRowsFlow({document:source,...h,registry,companyId:1,save:()=>{}}));
 assert.equal(result.rows.length,2);assert.ok(result.rows.every(r=>r.reason==='indistinguishable_bank_movements'));assert.ok(!h.calls.some(c=>c.method==='create'));
});
