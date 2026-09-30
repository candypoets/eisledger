import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, replayEvent, getEvent, eventAttempts, upsertEvent} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {digest} from './document_intake.mjs';

// Deterministic transport doubles, not Jev accuracy or Odoo calculation tests.
// Native totals below are literal fixture outputs; the coordinator only compares.
function fixture(t,{losePostingReply=false}={}){
 const root=mkdtempSync(join(tmpdir(),'accounting-mail-')),workspace=join(root,'workspace'),jobPath=join(root,'job.json');
 mkdirSync(join(workspace,'inbox/m1'),{recursive:true});mkdirSync(join(root,'document-extraction'),{recursive:true});
 const text='Invoice INV-840\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-31\nCurrency: EUR\nDescription: Consulting\nQuantity: 1\nUnit price: 100.00\nNet: 100.00\nTax: 17.00\nTotal: 117.00\n';
 const sourcePath='inbox/m1/invoice.pdf';writeFileSync(join(workspace,sourcePath),text);
 const textPath=join(root,'document-extraction/text.txt'),imagePath=join(root,'document-extraction/page.png');writeFileSync(textPath,text);writeFileSync(imagePath,'synthetic image placeholder');
 const job={id:'job-one',tenant:{id:'test-tenant'},message:{external_message_id:'<one@test.invalid>',received_at:'2025-02-01T00:00:00Z',subject:'Book this invoice',body:'Please record and post the attached invoice.',attachments:[{filename:'invoice.pdf',stored_path:sourcePath,sha256:digest(text),size:Buffer.byteLength(text),content_type:'application/pdf'}]}};
 writeFileSync(jobPath,JSON.stringify(job));
 writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:[{source_path:sourcePath,sha256:digest(text),status:'processed',detected_content_type:'application/pdf',visual_review_status:'not_reviewed',warnings:[],page_count:1,page_images:[imagePath],ocr_text_paths:[],embedded_text_path:textPath}]}));
 const options={path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test-tenant',ledgerId:'test-ledger',companyId:1};
 let registry=new Registry(options);const calls=[],questions=[],attachments=[];let move,moveLine,bankLine;
 const rpc=async(model,method,args=[],kwargs={})=>{
  calls.push({model,method,args});
  if(model==='res.company')return [{id:1,name:'Example SARL',currency_id:[2,'EUR'],partner_id:[30,'Example SARL']}];
  if(method==='fields_get')return {acc_number:{},partner_id:{},currency_id:{},company_id:{},name:{},description:{},invoice_repartition_line_ids:{},refund_repartition_line_ids:{},type_tax_use:{}};
  if(model==='res.partner.bank')return [{id:31,acc_number:'SAV-X',partner_id:[30,'Example SARL'],currency_id:[2,'EUR']}];
  if(model==='account.journal')return [{id:32,company_id:[1,'Example'],bank_account_id:[31,'SAV-X'],type:'bank',currency_id:false,name:'Bank',default_account_id:[33,'Bank']}];
  if(model==='account.bank.statement.line'){
   if(method==='search_read'){
    if(!bankLine)return [];
    const unreconciledOnly=(args[0]??[]).some(d=>d[0]==='is_reconciled'&&d[2]===false);
    return unreconciledOnly&&bankLine.is_reconciled?[]:[bankLine];
   }
   if(method==='create'){bankLine={...args[0],id:34,company_id:[1,'Example'],journal_id:[32,'Bank'],move_id:[35,'Bank movement'],is_reconciled:false,state:'posted',currency_id:[2,'EUR']};return 34;}
   if(method==='read')return [bankLine];
   if(method==='eisledger_apply_reconcile_rules'){assert.equal(move?.state,'posted');bankLine.is_reconciled=true;move.payment_state='paid';move.amount_residual=0;return [{id:34,status:'reconciled_native'}];}
   if(method==='eisledger_reconcile_selected'){assert.equal(move?.state,'posted');bankLine.is_reconciled=true;move.payment_state='paid';move.amount_residual=0;return {partial:false};}
  }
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
   if(method==='action_post'){move.state='posted';if(losePostingReply)throw Error('lost reply after commit');return true;}
   if(method==='read')return [move];
  }
  if(model==='account.move.line'){
   if(method==='search_read')return moveLine&&move?[moveLine]:[];
   if(method==='read')return [moveLine];
  }
  if(model==='ir.attachment'){
   if(method==='search_read')return attachments;
   if(method==='create'){assert.equal(kwargs.context?.image_no_postprocess,true,'original evidence must bypass Odoo image resizing');const row={...args[0],id:20+attachments.length};attachments.push(row);return row.id;}
   if(method==='read')return attachments.filter(a=>args[0].includes(a.id));
  }
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 const ask=async(packet,{node}={})=>{
  questions.push(node);
  if(node==='invoice.payment_single.v2')return {answers:{relationship:{choice:'payment',confidence:1,probabilities:{payment:1}}}};
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
  const fixed={kind:'invoice',companyRole:'seller',category:'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'id_3',group:'id_4',tax_6:'yes',account:'id_5',tax:'id_6'};
  if(packet.state.source?.text.startsWith('ccy,'))Object.assign(fixed,{kind:'bank_statement',companyRole:'account_holder',category:'bank_statements'});
  if(node==='bank_source_columns')Object.assign(fixed,{date:'col_2',reference:'col_1',amount:'col_3',currency:'col_0',shape:'supported'});
  if(node==='bank_account_source_identity')Object.assign(fixed,{account:packet.state.context.candidates.find(s=>s.text==='SAV-X').id,owner:'yes',kind:'bank'});
  if(node==='bank_statement_source_balances')Object.assign(fixed,{opening:'NONE',closing:'NONE'});
  const literal={partner:'Acme SARL',reference:'INV-840',date:'2025-01-02',due:'2025-01-31',currency:'EUR',description:'Consulting',quantity:'1',unit_price:'100.00',net:'100.00',tax:'17.00',total:'117.00'};
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   let choice=node==='invoice_source_inputs'?Object.entries(q.criteria).find(([,v])=>v===literal[key])?.[0]:fixed[key];
   assert.ok(Object.hasOwn(q.criteria,choice),`unhandled ${node}/${key}`);
   answers[key]={choice,confidence:1,probabilities:{[choice]:1}};
  }
  return {answers};
 };
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 return {workspace,jobPath,job,company:{name:'Example SARL',fiscalYearEnd:{month:12,day:31}},rpc,ask,calls,questions,get registry(){return registry;},reopen(){registry.close();registry=new Registry(options);}};
}

test('mail executes shared invoice flow, attaches original, exposes native records and reuses completed postings after restart',async t=>{
 const f=fixture(t);let result=await runTenantJob(f);
 const execution=result.snapshot.cases.find(c=>c.workflow==='accounting-invoice');assert.ok(execution,JSON.stringify(f.registry.all('SELECT * FROM cases')));
 assert.equal(execution.nodes.find(n=>n.branch==='invoice.received').status,'completed',JSON.stringify(f.registry.history(execution.id).slice(-12)));
 assert.deepEqual(result.snapshot.accounting.records,[{model:'account.move',id:7,state:'posted'}]);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 assert.equal(f.calls.filter(c=>c.model==='ir.attachment'&&c.method==='create').length,1);
 assert.ok(!f.questions.includes('document_classification'));assert.ok(!f.questions.includes('invoice_company_role'));
 const count=f.calls.length,questionCount=f.questions.length;f.reopen();result=await runTenantJob(f);
 assert.equal(f.calls.length,count);assert.equal(f.questions.length,questionCount);
 assert.equal(result.snapshot.accounting.records[0].state,'posted');
});

test('a lost posting reply recovers verified native state on explicit retry without reposting',async t=>{
 const f=fixture(t,{losePostingReply:true});let result=await runTenantJob(f);
 assert.ok(result.snapshot.internalBlockers.some(b=>b.status==='failed'));
 f.reopen();result=await runTenantJob(f);
 // Failed work is held visibly; a later job neither hides nor re-executes it.
 assert.ok(result.snapshot.internalBlockers.some(b=>b.status==='failed'));
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
 // The draft recorded by the earlier stage stays visible; the uncertain
 // posting is never presented as posted.
 assert.deepEqual(result.snapshot.accounting.records,[{model:'account.move',id:7,state:'draft'}]);
 // Explicit reprocessing verifies the posted native record and resumes
 // from that outcome without issuing a second posting operation.
 const failed=f.registry.get("SELECT id FROM domain_events WHERE kind='invoice.recorded'");
 replayEvent(f.registry,failed.id,{actor:'operator:test',reason:'retry after crash investigation'});
 result=await runTenantJob(f);
 assert.ok(!result.snapshot.internalBlockers.some(b=>b.reason==='prior_accounting_mutations_require_reconciliation'));
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
 assert.deepEqual(result.snapshot.accounting.records,[{model:'account.move',id:7,state:'posted'}]);
});

test('a later bank email uses native reconciliation against the earlier invoice without rerunning its posting',async t=>{
 const f=fixture(t);await runTenantJob(f);
 const text='ccy,reference,booked,value,account,holder\nEUR,Settlement INV-840,2025-01-31,117.00,SAV-X,Example SARL\n';
 const sourcePath='inbox/m1/bank.csv';writeFileSync(join(f.workspace,sourcePath),text);
 const root=join(f.jobPath,'..'),textPath=join(root,'document-extraction/bank.txt');writeFileSync(textPath,text);
 const attachment={filename:'bank.csv',stored_path:sourcePath,sha256:digest(text),size:Buffer.byteLength(text),content_type:'text/csv'};
 f.job.id='job-two';f.job.message={...f.job.message,external_message_id:'<two@test.invalid>',attachments:[attachment]};writeFileSync(f.jobPath,JSON.stringify(f.job));
 writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:[{source_path:sourcePath,sha256:digest(text),status:'processed',detected_content_type:'text/csv',visual_review_status:'not_applicable',warnings:[],page_count:0,page_images:[],ocr_text_paths:[],embedded_text_path:textPath}]}));
 f.reopen();const result=await runTenantJob(f);
 const bank=result.snapshot.accounting.records.find(r=>r.model==='account.bank.statement.line');
 assert.deepEqual(bank,{model:'account.bank.statement.line',id:34,state:'imported_source_verified'},JSON.stringify(result.snapshot.internalBlockers));
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
 assert.equal(f.calls.filter(c=>c.method==='eisledger_apply_reconcile_rules').length,0);
 assert.ok(!result.snapshot.internalBlockers.some(b=>b.nodeId==='imported'));
 const statement=f.registry.get("SELECT bucket,reason FROM domain_events WHERE kind='bank_statement.imported'");
 assert.equal(statement.bucket,'replayable');
 assert.equal(statement.reason,'statement_source_balances_missing');
 // The bank import's payments.updated signal woke the parked invoice
 // reconciliation, which found the invoice already natively reconciled.
 const reconciliation=f.registry.get("SELECT bucket,result FROM domain_events WHERE kind='invoice.reconciliation'");
 assert.equal(reconciliation.bucket,'finalized');
 assert.equal(reconciliation.result,null);
 const outcome=f.registry.get("SELECT content FROM domain_events WHERE kind='invoice.reconciled'");
 assert.equal(JSON.parse(outcome.content).status,'reconciled_native');
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,1);
 await runTenantJob(f);assert.equal(f.calls.filter(c=>c.model==='account.bank.statement.line'&&c.method==='create').length,1);
});

test('historical invoice success does not complete a new body-only accounting instruction',async t=>{
 const f=fixture(t);await runTenantJob(f);
 f.job.id='job-instruction';f.job.message={...f.job.message,external_message_id:'<instruction@test.invalid>',body:'Please prepare another accounting period.',attachments:[]};
 writeFileSync(f.jobPath,JSON.stringify(f.job));writeFileSync(join(f.jobPath,'..','document-extraction.json'),JSON.stringify({version:2,attachments:[]}));
 const result=await runTenantJob(f);
 assert.ok(result.snapshot.internalBlockers.some(b=>b.caseId===result.snapshot.mailCaseId&&b.reason==='message_requires_accounting_instruction_mapping'));
 assert.equal(result.snapshot.accountingComplete,false);
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
});

for (const [choice,bucket] of [['NONE','replayable'],['AMBIGUOUS','replayable']]) {
 test(`real invoice extraction keeps ${choice} source facts ${bucket}`,async t=>{
  const f=fixture(t),ask=f.ask;
  f.ask=async(packet,options)=>{
   const response=await ask(packet,options);
   if(options?.node==='invoice_source_inputs')response.answers.due={choice,confidence:1,probabilities:{[choice]:1}};
   return response;
  };
  await runTenantJob(f);
  const event=f.registry.get("SELECT bucket FROM domain_events WHERE kind='invoice.received'");
  assert.equal(event.bucket,bucket);
  assert.equal(f.calls.filter(c=>c.method==='create'&&c.model==='account.move').length,0);
 });
}

for(const [field,value] of [['company_id',[999,'Other tenant']],['amount_total',999]]) {
 test(`posting stage verifies ${field} again before any posting`,async t=>{
  const f=fixture(t),rpc=f.rpc;
  f.rpc=async(model,method,...args)=>{
   const response=await rpc(model,method,...args);
   if(model==='account.move'&&method==='read'&&f.calls.some(c=>c.model==='ir.attachment'&&c.method==='create'))
    return response.map(row=>({...row,[field]:value}));
   return response;
  };
  const result=await runTenantJob(f);
  assert.equal(f.calls.filter(c=>c.method==='action_post').length,0);
  assert.ok(result.snapshot.blockedCases.some(b=>b.reason==='pre_post_invoice_verification_failed'));
 });
}

test('company update wakes a review-blocked invoice, reads fresh Odoo, and never reposts completed work',async t=>{
 const f=fixture(t),rpc=f.rpc;
 let vat=null;
 f.rpc=async(model,method,...args)=>{
  if(model==='account.tax'&&method==='search_read'&&!vat)return [];
  const result=await rpc(model,method,...args);
  return model==='res.company'&&method==='read'?result.map(row=>({...row,vat})):result;
 };
 await runTenantJob(f);
 const blocked=f.registry.get("SELECT id FROM domain_events WHERE kind='invoice.counterparty_resolved'");
 assert.ok(blocked);
 const original=getEvent(f.registry,blocked.id);
 assert.equal(original.bucket,'replayable');
 assert.ok(original.dependencies.includes('invoice.company_updated'));
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,0);
 const attempts=eventAttempts(f.registry,blocked.id).length;
 await runTenantJob(f);
 assert.equal(eventAttempts(f.registry,blocked.id).length,attempts,'parking must not spin without new evidence');
 vat='LU12345678';
 f.job.id='job-company-update';writeFileSync(f.jobPath,JSON.stringify(f.job));
 upsertEvent(f.registry,{id:'company-update',kind:'invoice.company_updated',content:{companyId:1,vat},tags:{run_id:'company-update'}},{actor:'test'});
 await runTenantJob(f);
 const resolved=getEvent(f.registry,blocked.id);
 assert.equal(resolved.bucket,'finalized',JSON.stringify(resolved));
 assert.deepEqual(resolved.content,original.content);assert.deepEqual(resolved.dependencies,original.dependencies);assert.deepEqual(resolved.tags,original.tags);
 assert.ok(eventAttempts(f.registry,blocked.id).length>attempts);
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
 assert.equal(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length,1);
 const posted=f.registry.get("SELECT tags FROM domain_events WHERE kind='invoice.posted'");
 assert.equal(JSON.parse(posted.tags).run_id,'job-company-update');
 const count=eventAttempts(f.registry,blocked.id).length;
 upsertEvent(f.registry,{id:'company-update-again',kind:'invoice.company_updated',content:{companyId:1,vat},tags:{run_id:'later'}},{actor:'test'});
 await runTenantJob(f);
 assert.equal(eventAttempts(f.registry,blocked.id).length,count);
 assert.equal(f.calls.filter(c=>c.method==='action_post').length,1);
});
