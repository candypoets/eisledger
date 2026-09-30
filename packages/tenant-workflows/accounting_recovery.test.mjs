import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, getEvent, listEvents, eventAttempts, replayEvent} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {digest} from './document_intake.mjs';

// Findings 1-3: partial payments stay replayable; the mutation guard resumes
// resolved operations and holds uncertain ones; missing evidence parks
// instead of failing. Transport doubles only.
function fixture(t,{nativeRulesReconcile=false,partial=true}={}){
 const root=mkdtempSync(join(tmpdir(),'recovery-')),workspace=join(root,'workspace'),jobPath=join(root,'job.json');
 mkdirSync(join(workspace,'inbox/m1'),{recursive:true});mkdirSync(join(root,'document-extraction'),{recursive:true});
 const options={path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test-tenant',ledgerId:'test-ledger',companyId:1};
 let registry=new Registry(options);const calls=[],questions=[];let move,moveLine,statement,currentBank=null;const bankLines=[];
 const attachments=[],partialLinks=[];
 const rpc=async(model,method,args=[],kwargs={})=>{
  calls.push({model,method,args});
  if(model==='res.company')return [{id:1,name:'Example SARL',currency_id:[2,'EUR'],partner_id:[30,'Example SARL']}];
  if(method==='fields_get')return {acc_number:{},partner_id:{},currency_id:{},company_id:{},name:{},description:{},invoice_repartition_line_ids:{},refund_repartition_line_ids:{},type_tax_use:{}};
  if(model==='res.partner.bank')return [{id:31,acc_number:'SAV-X',partner_id:[30,'Example SARL'],currency_id:[2,'EUR']}];
  if(model==='account.journal')return [{id:32,company_id:[1,'Example'],bank_account_id:[31,'SAV-X'],type:'bank',currency_id:false,name:'Bank',default_account_id:[33,'Bank']}];
  if(model==='account.bank.statement'){
   if(method==='search_read')return statement?[statement]:[];
   if(method==='create'){statement={...args[0],id:40,balance_end:args[0].balance_end_real};return 40;}
   if(method==='read')return [statement];
  }
  if(model==='account.bank.statement.line'){
   if(method==='search_read'){
    const domain=args[0]??[];
    const unreconciledOnly=domain.some(d=>d[0]==='is_reconciled'&&d[2]===false);
    const date=domain.find(d=>d[0]==='date')?.[2],paymentRef=domain.find(d=>d[0]==='payment_ref')?.[2],journalId=domain.find(d=>d[0]==='journal_id')?.[2];
    return bankLines.filter(l=>(!unreconciledOnly||!l.is_reconciled)&&(!date||l.date===date)&&(!paymentRef||l.payment_ref===paymentRef)&&(!journalId||l.journal_id[0]===journalId));
   }
   if(method==='create'){const line={...args[0],id:34+bankLines.length,company_id:[1,'Example'],journal_id:[32,'Bank'],move_id:[35,'Bank movement'],is_reconciled:false,state:'posted',currency_id:[2,'EUR']};bankLines.push(line);return line.id;}
   if(method==='read')return bankLines.filter(l=>args[0].includes(l.id));
   if(method==='eisledger_apply_reconcile_rules'){
    const line=bankLines.find(l=>l.id===args[0][0]);
    if(nativeRulesReconcile&&move?.state==='posted'&&line){line.is_reconciled=true;move.payment_state='paid';move.amount_residual=0;return [{id:line.id,status:'reconciled_native'}];}
    return [{id:args[0][0],status:'imported_needs_allocation'}];
   }
   if(method==='eisledger_reconcile_selected'){
    const line=bankLines.find(l=>l.id===args[0][0]);assert.equal(move?.state,'posted');line.is_reconciled=true;partialLinks.push({id:partialLinks.length+1,debit_move_id:[args[1],'Invoice'],credit_move_id:[35,'Bank movement']});
    if(partial&&line.amount<move.amount_residual){move.amount_residual-=line.amount;move.payment_state='partial';return {partial:true};}
    move.amount_residual=0;move.payment_state='paid';return {partial:false};
   }
  }
  if(model==='account.partial.reconcile')return partialLinks;
  if(model==='res.currency')return [{id:2,name:'EUR'}];
  if(model==='res.partner')return [{id:3,name:'Acme SARL',company_id:[1,'Example']}];
  if(model==='account.group')return [{id:4,name:'Services',code_prefix_start:'70',code_prefix_end:'70',parent_id:false}];
  if(model==='account.account')return [{id:5,name:'Services',code:'700000',account_type:'income',company_id:[1,'Example']}];
  if(model==='account.tax')return [{id:6,name:'Sales VAT',company_id:[1,'Example'],invoice_repartition_line_ids:[],refund_repartition_line_ids:[]}];
  if(model==='account.fiscal.position')return [];
  if(model==='account.move'){
   if(method==='search_read')return move?[move]:[];
   if(method==='create'){
    const v=args[0];move={...v,id:7,company_id:[1,'Example'],partner_id:[3,'Acme'],currency_id:[2,'EUR'],invoice_line_ids:[8],state:'draft',amount_untaxed:100,amount_tax:17,amount_total:117,amount_residual:117,payment_state:'not_paid'};
    const l=v.invoice_line_ids[0][2];moveLine={...l,id:8,company_id:[1,'Example'],move_id:[7,'Invoice'],account_id:[l.account_id,'Services'],tax_ids:l.tax_ids[0][2],amount_residual:117};return 7;
   }
   if(method==='action_post'){move.state='posted';return true;}
   if(method==='read')return [move];
  }
  if(model==='account.move.line'){
   if(method==='search_read')return moveLine&&move?[moveLine]:[];
   if(method==='read')return [moveLine];
  }
  if(model==='ir.attachment'){
   if(method==='search_read')return attachments;
   if(method==='create'){const row={...args[0],id:20+attachments.length};attachments.push(row);return row.id;}
   if(method==='read')return attachments.filter(a=>args[0].includes(a.id));
  }
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 const invoiceText='Invoice INV-840\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-31\nCurrency: EUR\nDescription: Consulting\nQuantity: 1\nUnit price: 100.00\nNet: 100.00\nTax: 17.00\nTotal: 117.00\n';
 const ask=async(packet,{node}={})=>{
  questions.push(node);
  if(node==='invoice.payment_single.v2')return {answers:{relationship:{choice:'payment',confidence:1,probabilities:{payment:1}}}};
  if(node==='bank.unmatched_source_context.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'NONE',confidence:1}]))};
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
  if(node==='retrieve_invoice_context')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'exclude',confidence:1,probabilities:{exclude:1,include:0}}]))};
  const fixed={kind:'invoice',companyRole:'seller',category:'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'id_3',group:'id_4',tax_6:'yes',account:'id_5',tax:'id_6'};
  if(packet.state.source?.text.startsWith('ccy,')||packet.state.source?.text.startsWith('Date |'))Object.assign(fixed,{kind:'bank_statement',companyRole:'account_holder',category:'bank_statements'});
  if(node==='bank_source_columns')Object.assign(fixed,packet.state.document?.text?.includes('|')?{date:'col_0',reference:'col_1',amount:'col_2',currency:'col_3',shape:'supported'}:{date:'col_2',reference:'col_1',amount:'col_3',currency:'col_0',shape:'supported'});
  if(node==='bank_account_source_identity')Object.assign(fixed,{account:packet.state.context.candidates.find(s=>s.text==='SAV-X')?.id??Object.keys(packet.questions.account.criteria)[0],owner:'yes',kind:'bank'});
  const literal={partner:'Acme SARL',reference:'INV-840',date:'2025-01-02',due:'2025-01-31',currency:'EUR',description:'Consulting',quantity:'1',unit_price:'100.00',net:'100.00',tax:'17.00',total:'117.00'};
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   let choice;
   if(node==='invoice_source_inputs')choice=Object.entries(q.criteria).find(([,v])=>v===literal[key])?.[0];
   else if(node==='bank_invoice_match')choice='id_7';
   else if(node==='bank_statement_source_balances')choice=Object.keys(q.criteria).find(k=>q.criteria[k].includes(key==='opening'?'Opening balance':'Closing balance'))??'NONE';
   else choice=fixed[key];
   assert.ok(Object.hasOwn(q.criteria,choice),`unhandled ${node}/${key}`);
   answers[key]={choice,confidence:1,probabilities:{[choice]:1}};
  }
  return {answers};
 };
 function mailJob(id,messageId,{invoice=false,bank=null,subject='Work',ref='Settlement INV-840',date='2025-01-31',format='csv',supporting=null,opening='100.00',closing='217.00'}={}){
  const manifestAttachments=[];const messageAttachments=[];
  if(invoice){
   const p='inbox/m1/invoice.pdf';writeFileSync(join(workspace,p),invoiceText);
   const tp=join(root,'document-extraction/text.txt'),ip=join(root,'document-extraction/page.png');writeFileSync(tp,invoiceText);writeFileSync(ip,'synthetic image placeholder');
   messageAttachments.push({filename:'invoice.pdf',stored_path:p,sha256:digest(invoiceText),size:Buffer.byteLength(invoiceText),content_type:'application/pdf'});
   manifestAttachments.push({source_path:p,sha256:digest(invoiceText),status:'processed',detected_content_type:'application/pdf',visual_review_status:'not_reviewed',warnings:[],page_count:1,page_images:[ip],ocr_text_paths:[],embedded_text_path:tp});
  }
  if(bank){
   const text=format==='pipe'
    ?`Date | Reference | Amount | Currency\n${date} | ${ref} | ${bank} | EUR\n\nAccount SAV-X held by Example SARL\nOpening balance ${opening}\nClosing balance ${closing}\n`
    :`ccy,reference,booked,value,account,holder\nEUR,${ref},${date},${bank},SAV-X,Example SARL\n`;
   const p=`inbox/m1/bank-${bank}.csv`;writeFileSync(join(workspace,p),text);
   const tp=join(root,`document-extraction/bank-${bank}.txt`);writeFileSync(tp,text);
   messageAttachments.push({filename:`bank-${bank}.csv`,stored_path:p,sha256:digest(text),size:Buffer.byteLength(text),content_type:'text/csv'});
   manifestAttachments.push({source_path:p,sha256:digest(text),status:'processed',detected_content_type:'text/csv',visual_review_status:'not_applicable',warnings:[],page_count:0,page_images:[],ocr_text_paths:[],embedded_text_path:tp});
   currentBank=bank;
  }
  if(supporting){
   const p='inbox/m1/status.txt',tp=join(root,'document-extraction/status.txt');writeFileSync(join(workspace,p),supporting);writeFileSync(tp,supporting);
   messageAttachments.push({filename:'status.txt',stored_path:p,sha256:digest(supporting),size:Buffer.byteLength(supporting),content_type:'text/plain'});
   manifestAttachments.push({source_path:p,sha256:digest(supporting),status:'processed',detected_content_type:'text/plain',visual_review_status:'not_applicable',warnings:[],page_count:0,page_images:[],ocr_text_paths:[],embedded_text_path:tp});
  }
  const job={id,tenant:{id:'test-tenant'},message:{external_message_id:messageId,received_at:'2025-02-01T00:00:00Z',subject,body:'Please record and post the attached documents.',attachments:messageAttachments}};
  writeFileSync(jobPath,JSON.stringify(job));
  writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:manifestAttachments}));
  return job;
 }
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 return {workspace,jobPath,company:{name:'Example SARL',fiscalYearEnd:{month:12,day:31}},rpc,ask,calls,questions,mailJob,
  get registry(){return registry;},reopen(){registry.close();registry=new Registry(options);},
  get move(){return move;},bankLines};
}

test('finding 1: two partial payments keep the invoice replayable until final settlement',async t=>{
 const f=fixture(t,{partial:true});
 await runTenantJob({...f,...f.mailJob('job-invoice','<inv@test.invalid>',{invoice:true})});
 const reconciliation=()=>listEvents(f.registry,{kind:'invoice.reconciliation'})[0];
 assert.equal(reconciliation().bucket,'replayable');
 const originalEnvelope=JSON.stringify({content:reconciliation().content,dependencies:reconciliation().dependencies,tags:reconciliation().tags});
 // First partial payment: 40 of 117.
 f.reopen();await runTenantJob({...f,...f.mailJob('job-p40','<p40@test.invalid>',{bank:'40.00',ref:'Settlement INV-840 part 1',date:'2025-01-31'})});
 assert.equal(f.move.payment_state,'partial');
 assert.equal(f.move.amount_residual,77);
 const parked=reconciliation();
 assert.equal(parked.bucket,'replayable');
 assert.ok(['partially_reconciled_awaiting_remainder','no_matching_payment'].includes(parked.reason));
 assert.equal(listEvents(f.registry,{kind:'invoice.reconciled'}).length,0,'a partial native payment cannot publish full settlement');
 // Final settlement: 77.
 f.reopen();const result=await runTenantJob({...f,...f.mailJob('job-p77','<p77@test.invalid>',{bank:'77.00',ref:'Settlement INV-840 part 2',date:'2025-02-02'})});
 assert.equal(f.move.payment_state,'paid');
 const settled=reconciliation();
 assert.equal(settled.bucket,'finalized');
 assert.equal(listEvents(f.registry,{kind:'invoice.reconciled'})[0].content.status,'reconciled_native');
 assert.equal(settled.result,null);
 assert.equal(JSON.stringify({content:settled.content,dependencies:settled.dependencies,tags:settled.tags}),originalEnvelope);
 const outcome=listEvents(f.registry,{kind:'invoice.reconciled'})[0];assert.equal(outcome.tags.run_id,'job-p77');assert.equal(outcome.tags.resolved_event_id,settled.id);assert.ok(outcome.tags.unblocked_by.some(e=>e.model==='account.bank.statement.line'));
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,2);
 assert.equal(f.bankLines.length,2);
 // No further automatic work.
 const count=f.calls.length;f.reopen();await runTenantJob({...f,...f.mailJob('job-p77','<p77@test.invalid>',{bank:'77.00',ref:'Settlement INV-840 part 2',date:'2025-02-02'})});
 assert.equal(f.calls.length,count);
});

test('bank import completes before invoice arrival; invoice owns later native matching',async t=>{
 const f=fixture(t,{nativeRulesReconcile:true});
 const bankRun=await runTenantJob({...f,...f.mailJob('job-bank','<bank@test.invalid>',{bank:'117.00',format:'pipe'})});
 const imported=listEvents(f.registry,{kind:'bank_statement.mapped'})[0];
 assert.equal(imported.bucket,'finalized');
 assert.equal(listEvents(f.registry,{kind:'bank_statement.completed'})[0].bucket,'finalized');
 assert.equal(f.bankLines.length,1);assert.equal(f.bankLines[0].is_reconciled,false);
 assert.equal(listEvents(f.registry,{kind:'payments.updated'}).length,1);
 assert.equal(listEvents(f.registry).filter(e=>e.kind.includes('reconciliation')).length,0);
 assert.equal(f.calls.filter(c=>c.method==='eisledger_apply_reconcile_rules'||c.method==='eisledger_reconcile_selected').length,0);
 const firstFinding=listEvents(f.registry,{kind:'bank.unmatched_finding'})[0];assert.ok(firstFinding,JSON.stringify(listEvents(f.registry).filter(e=>e.bucket==='failed').map(e=>({kind:e.kind,reason:e.reason,detail:e.detail}))));assert.equal(firstFinding.content.findings.length,1);
 const importAttempts=eventAttempts(f.registry,imported.id).length;
 f.reopen();const result=await runTenantJob({...f,...f.mailJob('job-invoice','<inv@test.invalid>',{invoice:true})});
 assert.equal(eventAttempts(f.registry,imported.id).length,importAttempts);
 assert.equal(f.bankLines.length,1);assert.equal(f.bankLines[0].is_reconciled,true);
 assert.equal(f.calls.filter(c=>c.method==='eisledger_apply_reconcile_rules').length,0);
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,1);
 assert.equal(listEvents(f.registry,{kind:'invoice.reconciliation'})[0].bucket,'finalized');
 assert.equal(listEvents(f.registry,{kind:'invoice.reconciled'})[0].content.status,'reconciled_native');
 assert.deepEqual(result.snapshot.unmatchedFinding.findings,[]);
 assert.equal(getEvent(f.registry,firstFinding.id).content.findings.length,1,'immutable finding history remains');
 const idle=await runTenantJob({...f,...f.mailJob('job-unrelated','<unrelated@test.invalid>',{})});
 assert.deepEqual(idle.snapshot.accounting.records,[]);
});

test('lost native posting response recovers from read-back without reposting',async t=>{
 const f=fixture(t);let lost=false;
 const losingRpc=async(model,method,...rest)=>{const result=await f.rpc(model,method,...rest);if(model==='account.move'&&method==='action_post'&&!lost){lost=true;throw Error('posting response lost after native commit');}return result;};
 await runTenantJob({...f,...f.mailJob('job-invoice','<inv@test.invalid>',{invoice:true}),rpc:losingRpc});
 const recorded=listEvents(f.registry,{kind:'invoice.recorded'})[0];
 assert.equal(lost,true,JSON.stringify(recorded?.detail));assert.equal(f.move.state,'posted');assert.equal(recorded.bucket,'failed');
 assert.equal(listEvents(f.registry,{kind:'invoice.posted'}).length,0,'no unverified completion escaped failed attempt');
 f.reopen();replayEvent(f.registry,recorded.id,{actor:'operator',reason:'recover committed native posting'});
 const result=await runTenantJob({...f,...f.mailJob('job-recover','<recover-post@test.invalid>',{})});
 assert.equal(getEvent(f.registry,recorded.id).bucket,'finalized');
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
 assert.equal(listEvents(f.registry,{kind:'invoice.posted'})[0].content.records[0].state,'posted');
 assert.ok(f.registry.history(recorded.caseId).some(e=>e.type==='accounting_rpc_result'&&e.payload.recovered));
 assert.ok(!result.snapshot.internalBlockers.some(b=>b.reason==='prior_accounting_mutations_require_reconciliation'));
});

test('invoice source gaps park for review without a structure interpreter or accounting write',async t=>{
 const f=fixture(t,{});
 const ask=async(packet,options)=>options?.node==='invoice_source_inputs'
  ?{answers:Object.fromEntries(Object.keys(packet.questions).map(key=>[key,{choice:'NONE',confidence:1,probabilities:{NONE:1}}]))}
  :f.ask(packet,options);
 await runTenantJob({...f,...f.mailJob('job-invoice','<inv@test.invalid>',{invoice:true}),ask});
 const event=listEvents(f.registry,{kind:'invoice.received'})[0];
 assert.equal(event.bucket,'replayable');
 assert.match(event.reason,/partner|reference|date/);
 assert.deepEqual(event.dependencies,['currency_rates.updated','document.archived','document.classified','hint.company','hint.company_researched','hint.company_updated','invoice.company_updated']);
 assert.equal(Object.hasOwn(event.detail,'dependencies'),false);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,0);
 const attempts=eventAttempts(f.registry,event.id).length;
 await runTenantJob({...f,ask});assert.equal(eventAttempts(f.registry,event.id).length,attempts);
});

for (const amount of [40,117]) test(`lost reconciliation response recovers native links for payment ${amount}`,async t=>{
 const f=fixture(t);
 await runTenantJob({...f,...f.mailJob('invoice','<invoice@test.invalid>',{invoice:true})});
 const event=()=>listEvents(f.registry,{kind:'invoice.reconciliation'})[0];
 f.bankLines.push({id:34,company_id:[1,'Example'],journal_id:[32,'Bank'],move_id:[35,'Bank movement'],amount,payment_ref:'Settlement INV-840',currency_id:[2,'EUR'],state:'posted',is_reconciled:false});
 replayEvent(f.registry,event().id,{actor:'operator',reason:'payment now available'});
 let lost=false;
 const losingRpc=async(...args)=>{
  const result=await f.rpc(...args);
  if(args[1]==='eisledger_reconcile_selected'&&!lost){lost=true;throw Error('response lost after commit');}
  return result;
 };
 await runTenantJob({...f,rpc:losingRpc,...f.mailJob('lost','<lost@test.invalid>')});
 assert.equal(lost,true,JSON.stringify(event().detail));
 assert.equal(event().bucket,'failed');
 f.reopen();replayEvent(f.registry,event().id,{actor:'operator',reason:'check incomplete recovery evidence'});
 const missingLinks=async(...args)=>args[0]==='account.partial.reconcile'?[]:f.rpc(...args);
 await runTenantJob({...f,rpc:missingLinks,...f.mailJob('unproven','<unproven@test.invalid>')});
 assert.equal(event().bucket,'failed');
 assert.equal(event().reason,'prior_accounting_mutations_require_reconciliation');
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,1);
 f.reopen();replayEvent(f.registry,event().id,{actor:'operator',reason:'recover lost response'});
 await runTenantJob({...f,...f.mailJob('recover','<recover@test.invalid>')});
 assert.equal(event().bucket,amount===117?'finalized':'replayable');
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,1);
 assert.ok(f.calls.some(c=>c.model==='account.partial.reconcile'));
 assert.ok(f.registry.history(event().caseId).some(e=>e.type==='accounting_rpc_result'&&e.payload.recovered));
});

test('successful native create checkpoint survives a subsequent read-back failure',async t=>{
 const f=fixture(t);let failed=false;
 const rpc=async(model,method,...rest)=>{
  if(model==='account.move'&&method==='read'&&f.move&&!failed){failed=true;throw Error('transport failed during read-back');}
  return f.rpc(model,method,...rest);
 };
 await runTenantJob({...f,...f.mailJob('checkpoint','<checkpoint@test.invalid>',{invoice:true}),rpc});
 const event=listEvents(f.registry,{kind:'invoice.treatment_selected'})[0];
 assert.equal(failed,true);assert.equal(event.bucket,'failed');
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 f.reopen();replayEvent(f.registry,event.id,{actor:'operator',reason:'resume saved native creation'});
 await runTenantJob({...f,...f.mailJob('resume','<resume@test.invalid>')});
 assert.equal(getEvent(f.registry,event.id).bucket,'finalized',JSON.stringify(getEvent(f.registry,event.id).detail));
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 assert.equal(listEvents(f.registry,{kind:'invoice.posted'})[0].content.records[0].id,7);
});

for(const relationship of ['instalments','ambiguous'])test(`two payments already imported before invoice: ${relationship}`,async t=>{
 const f=fixture(t,{partial:true});
 await runTenantJob({...f,...f.mailJob('bank40','<bank40@test.invalid>',{bank:'40.00',ref:'Settlement INV-840 part 1',date:'2025-01-31'})});
 f.reopen();await runTenantJob({...f,...f.mailJob('bank77','<bank77@test.invalid>',{bank:'77.00',ref:'Settlement INV-840 part 2',date:'2025-02-02'})});
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,0);
 const ask=async(packet,options)=>options.node==='invoice.payment_multiple.v2'?{answers:{relationship:{choice:relationship==='ambiguous'?'unresolved':relationship,confidence:1,probabilities:{[relationship==='ambiguous'?'unresolved':relationship]:1}}}}:f.ask(packet,options);
 f.reopen();await runTenantJob({...f,ask,...f.mailJob('invoice','<invoice@test.invalid>',{invoice:true})});
 const event=listEvents(f.registry,{kind:'invoice.reconciliation'})[0];
 if(relationship==='ambiguous'){
  assert.equal(event.reason,'ambiguous_payment_candidates');assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,0);return;
 }
 assert.equal(event.bucket,'finalized');assert.equal(f.move.amount_residual,0);
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,2);
 const outcome=listEvents(f.registry,{kind:'invoice.reconciled'})[0];assert.equal(outcome.content.applied.length,2);
 assert.equal(outcome.tags.unblocked_by.filter(e=>e.model==='account.bank.statement.line').length,2);
});

for(const kind of ['account','tax'])test(`actual ${kind} interpretation stays in flight before recording, settlement and final reply, and is not repeated on retry`,async t=>{
 const f=fixture(t);f.mailJob('job-account-model','<account-model@test.invalid>',{invoice:true});
 let release,entered,finished=false,invocations=0,drafts=0;
 const admitted=new Promise(resolve=>{entered=resolve;});const pending=new Promise(resolve=>{release=resolve;});
 const ask=async(packet,options)=>options.node===`invoice_${kind}_selection`?{answers:{[kind]:{choice:kind==='tax'?'id_6':'id_5',confidence:.3,probabilities:{[kind==='tax'?'id_6':'id_5']:.4,NONE:.6}}}}:f.ask(packet,options);
 const interpret=async input=>{invocations++;entered();await pending;finished=true;return {decision:'selected',[kind==='tax'?'tax_id':'account_id']:kind==='tax'?6:5,rationale:'The source explicitly supplies consulting services.',evidence:[{document_id:input.primaryInvoice.id,quote:'Consulting'}]};};
 const draftReply=async({snapshot})=>{assert.equal(finished,true);drafts++;return {outcome:'drafted',subject:'Recorded work',body:'Invoice recorded. Remaining work is listed in the persisted findings.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};};
 const service=kind==='tax'?{interpretTax:interpret}:{interpretAccount:interpret};
 const running=runTenantJob({...f,ask,...service,draftReply,concurrency:3});
 await admitted;
 assert.equal(f.move,undefined);assert.equal(drafts,0);
 assert.equal(f.registry.get("SELECT count(*) n FROM domain_events WHERE kind='accounting.settled'").n,0);
 assert.equal(f.registry.get("SELECT count(*) n FROM domain_events WHERE kind='invoice.counterparty_resolved' AND claim IS NOT NULL").n,1);
 release();const completed=await running;
 assert.equal(completed.execution.complete,true);assert.ok(completed.replyPath);assert.equal(f.move.state,'posted');assert.equal(invocations,1);assert.equal(drafts,1);
 const selected=listEvents(f.registry).find(e=>e.kind==='invoice.treatment_selected');
 assert.equal(selected.content.treatment,undefined);assert.equal(selected.content.accountId,5);assert.equal(selected.content.treatmentEvidence[0].quote,'Consulting');
 const creations=f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length;
 f.reopen();const retried=await runTenantJob({...f,ask,...service,draftReply});
 assert.equal(retried.execution.complete,true);assert.equal(invocations,1);assert.equal(drafts,1);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,creations);
});

test('missing tax source parks durably and later evidence resolves with immutable provenance',async t=>{
 const f=fixture(t),statusText='Example SARL: Acme customer status confirmed for January 2025.';
 const ask=async(packet,options)=>{
  if(options.node==='invoice_tax_selection')return {answers:{tax:{choice:'id_6',confidence:.3,probabilities:{id_6:.4,NONE:.6}}}};
  if(options.node==='retrieve_invoice_context')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'include',confidence:1,probabilities:{include:1}}]))};
  const response=await f.ask(packet,options);
  if(packet.state.source?.text===statusText)for(const [key,value] of Object.entries({kind:'supporting',companyRole:'other',category:'company_records'}))response.answers[key]={choice:value,confidence:1,probabilities:{[value]:1}};
  return response;
 };
 const interpretTax=async input=>{
  const status=input.supportingEvidence.find(d=>d.text===statusText);
  return {decision:status?'selected':'unresolved',tax_id:status?6:null,rationale:status?'Dated status supplied':'Dated status required',blocker:status?null:{kind:'missing_source',request:'Please provide Acme customer status for January 2025.'},evidence:[{document_id:input.primaryInvoice.id,quote:'Consulting'},...(status?[{document_id:status.id,quote:statusText}]:[])]};
 };
 await runTenantJob({...f,ask,interpretTax,...f.mailJob('before-status','<before-status@test.invalid>',{invoice:true})});
 const old=listEvents(f.registry,{kind:'invoice.counterparty_resolved'})[0];
 assert.equal(old.bucket,'replayable');assert.equal(old.reason,'tax_source_evidence_required');assert.equal(old.detail.owner,'client');assert.match(old.detail.request,/January 2025/);assert.equal(f.move,undefined);
 const envelope=e=>Object.fromEntries(['id','timestamp','kind','content','dependencies','tags'].map(k=>[k,e[k]]));
 f.reopen();
 await runTenantJob({...f,ask,interpretTax,...f.mailJob('with-status','<with-status@test.invalid>',{supporting:statusText})});
 assert.equal(getEvent(f.registry,old.id).bucket,'finalized');assert.deepEqual(envelope(getEvent(f.registry,old.id)),envelope(old));
 assert.equal(f.move.state,'posted');
 const selected=listEvents(f.registry,{kind:'invoice.treatment_selected'})[0];
 assert.equal(selected.tags.run_id,'with-status');assert.equal(selected.tags.resolved_event_id,old.id);
 assert.ok(selected.tags.unblocked_by.some(e=>e.quote===statusText));
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
});

test('production treatment waits through provider timeout recovery before native writes and settlement',async t=>{
 const {createAccountInterpreter}=await import('./account_interpreter.mjs');
 const f=fixture(t);f.mailJob('timeout-recovery','<timeout-recovery@test.invalid>',{invoice:true});
 let release,entered,calls=0,drafts=0;
 const admitted=new Promise(resolve=>{entered=resolve;});const pending=new Promise(resolve=>{release=resolve;});
 const interpretAccount=createAccountInterpreter({out:join(f.workspace,'internal/interpretation-test'),maxCalls:2,execute:async({input})=>{
  if(++calls===1)throw Object.assign(Error('deadline'),{code:'interpretation_timeout'});
  entered();await pending;
  return {decision:'selected',account_id:5,blocker:null,rationale:'Primary consulting services source supports services account.',evidence:[{document_id:input.primaryInvoice.id,passage_id:input.sourcePassages[0].id}]};
 }});
 const ask=async(packet,options)=>options.node==='invoice_account_selection'?{answers:{account:{choice:'id_5',confidence:.3,probabilities:{id_5:.4,NONE:.6}}}}:f.ask(packet,options);
 const draftReply=async({snapshot})=>{drafts++;return {outcome:'drafted',subject:'Recorded work',body:'Invoice recorded.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};};
 const running=runTenantJob({...f,ask,interpretAccount,draftReply,concurrency:3});
 await admitted;
 assert.equal(f.move,undefined);assert.equal(drafts,0);
 assert.equal(f.registry.get("SELECT count(*) n FROM domain_events WHERE kind='accounting.settled'").n,0);
 assert.equal(f.registry.get("SELECT count(*) n FROM domain_events WHERE kind='invoice.counterparty_resolved' AND claim IS NOT NULL").n,1);
 release();const completed=await running;
 assert.equal(completed.execution.complete,true);assert.ok(completed.replyPath);
 assert.equal(interpretAccount.budget.calls,2);assert.equal(interpretAccount.budget.failed,1);assert.equal(interpretAccount.budget.selected,1);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='action_post').length,1);
 f.reopen();await runTenantJob({...f,ask,interpretAccount,draftReply});
 assert.equal(calls,2);assert.equal(drafts,1);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
});

for(const recovery of ['unique','duplicate','foreign','absent','archived'])test(`lost partner-create reply recovers only verified identity: ${recovery}`,async t=>{
 const f=fixture(t);f.mailJob('partner-timeout','<partner-timeout@test.invalid>',{invoice:true});
 let creates=0,committed=[];
 const rpc=async(model,method,args=[],kwargs={})=>{
  if(model==='res.partner'){
   if(method==='search_read')return committed;
   if(method==='create'){
    creates++;
    committed=recovery==='absent'?[]:[{id:3,name:args[0].name,company_id:[recovery==='foreign'?2:1,'Company'],active:recovery!=='archived'}];
    if(recovery==='duplicate')committed.push({...committed[0],id:30});
    throw Error('Lost partner-create response after native commit');
   }
   if(method==='read')return committed;
  }
  return f.rpc(model,method,args,kwargs);
 };
 await runTenantJob({...f,rpc});
 const event=listEvents(f.registry,{kind:'invoice.treatment_selected'})[0];
 assert.equal(event.bucket,'failed');assert.equal(creates,1);assert.equal(f.move,undefined);
 f.reopen();replayEvent(f.registry,event.id,{actor:'test',reason:'Verify native partner outcome'});
 await runTenantJob({...f,rpc});
 assert.equal(creates,1,'Unknown outcomes never repeat the create');
 if(recovery==='unique'){
  assert.equal(getEvent(f.registry,event.id).bucket,'finalized');assert.equal(f.move.state,'posted');
  assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 }else{
  assert.equal(getEvent(f.registry,event.id).reason,'prior_accounting_mutations_require_reconciliation');assert.equal(f.move,undefined);
 }
});
