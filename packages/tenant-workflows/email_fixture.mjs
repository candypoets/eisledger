import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, upsertEvent, getEvent, listEvents, eventAttempts, inspectTree, replayTree} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {eventCatalog} from './event_catalog.mjs';
import {digest} from './document_intake.mjs';

export function fixture(t,{nativeRulesReconcile=true}={}){
 const root=mkdtempSync(join(tmpdir(),'event-flows-')),workspace=join(root,'workspace'),jobPath=join(root,'job.json');
 mkdirSync(join(workspace,'inbox/m1'),{recursive:true});mkdirSync(join(root,'document-extraction'),{recursive:true});
 const text='Invoice INV-840\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-31\nCurrency: EUR\nDescription: Consulting\nQuantity: 1\nUnit price: 100.00\nNet: 100.00\nTax: 17.00\nTotal: 117.00\n';
 const sourcePath='inbox/m1/invoice.pdf';writeFileSync(join(workspace,sourcePath),text);
 const textPath=join(root,'document-extraction/text.txt'),imagePath=join(root,'document-extraction/page.png');writeFileSync(textPath,text);writeFileSync(imagePath,'synthetic image placeholder');
 const attachment={filename:'invoice.pdf',stored_path:sourcePath,sha256:digest(text),size:Buffer.byteLength(text),content_type:'application/pdf'};
 const job={id:'job-one',tenant:{id:'test-tenant'},message:{external_message_id:'<one@test.invalid>',received_at:'2025-02-01T00:00:00Z',subject:'Book this invoice',body:'Please record and post the attached invoice.',attachments:[attachment]}};
 writeFileSync(jobPath,JSON.stringify(job));
 writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:[{source_path:sourcePath,sha256:digest(text),status:'processed',detected_content_type:'application/pdf',visual_review_status:'not_reviewed',warnings:[],page_count:1,page_images:[imagePath],ocr_text_paths:[],embedded_text_path:textPath}]}));
 const options={path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test-tenant',ledgerId:'test-ledger',companyId:1};
 let registry=new Registry(options);const calls=[],questions=[];let move,moveLine,bankLine;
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
   if(method==='eisledger_apply_reconcile_rules'){
    if(nativeRulesReconcile){bankLine.is_reconciled=true;move.payment_state='paid';move.amount_residual=0;return [{id:34,status:'reconciled_native'}];}
    return [{id:34,status:'needs_review'}];
   }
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
   if(method==='action_post'){move.state='posted';return true;}
   if(method==='read')return [move];
  }
  if(model==='account.move.line'){
   if(method==='search_read')return moveLine&&move?[moveLine]:[];
   if(method==='read')return [moveLine];
  }
  if(model==='ir.attachment'){
   if(method==='search_read')return [];
   if(method==='create')return 20;
   if(method==='read')return [{id:20,res_model:args[1]?.[0]==='res_model'?'account.move':'account.move',res_id:7,datas:Buffer.from(text).toString('base64')}];
  }
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 const ask=async(packet,{node}={})=>{
  questions.push(node);
  if(node==='invoice.payment_single.v2')return {answers:{relationship:{choice:'payment',confidence:1,probabilities:{payment:1}}}};
  if(node==='retrieve_invoice_context')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'exclude'}]))};
  if(node==='bank.unmatched_source_context.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'NONE',confidence:1}]))};
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
  const fixed={kind:'invoice',companyRole:'seller',category:'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'id_3',group:'id_4',tax_6:'yes',account:'id_5',tax:'id_6'};
  if(packet.state.source?.text.startsWith('ccy,'))Object.assign(fixed,{kind:'bank_statement',companyRole:'account_holder',category:'bank_statements'});
  if(node==='bank_source_columns')Object.assign(fixed,{date:'col_2',reference:'col_1',amount:'col_3',currency:'col_0',shape:'supported'});
  if(node==='bank_account_source_identity')Object.assign(fixed,{account:packet.state.context.candidates.find(s=>s.text==='SAV-X').id,owner:'yes',kind:'bank'});
  if(node==='bank_statement_source_balances')Object.assign(fixed,{opening:'NONE',closing:'NONE'});
  const literal={partner:'Acme SARL',reference:'INV-840',date:'2025-01-02',due:'2025-01-31',currency:'EUR',description:'Consulting',quantity:'1',unit_price:'100.00',net:'100.00',tax:'17.00',total:'117.00'};
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   let choice=node==='invoice_source_inputs'?Object.entries(q.criteria).find(([,v])=>v===literal[key])?.[0]:node==='invoice_posting_scope'?'post':node==='bank_invoice_match'?'id_7':fixed[key];
   assert.ok(Object.hasOwn(q.criteria,choice),`unhandled ${node}/${key}`);
   answers[key]={choice,confidence:1,probabilities:{[choice]:1}};
  }
  return {answers};
 };
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 return {workspace,jobPath,job,company:{name:'Example SARL',fiscalYearEnd:{month:12,day:31}},rpc,ask,calls,questions,get registry(){return registry;},reopen(){registry.close();registry=new Registry(options);},
  bankEmail(){
   const text2='ccy,reference,booked,value,account,holder\nEUR,Settlement INV-840,2025-01-31,117.00,SAV-X,Example SARL\n';
   const p='inbox/m1/bank.csv';writeFileSync(join(workspace,p),text2);
   const tp=join(root,'document-extraction/bank.txt');writeFileSync(tp,text2);
   const att={filename:'bank.csv',stored_path:p,sha256:digest(text2),size:Buffer.byteLength(text2),content_type:'text/csv'};
   job.id='job-two';job.message={...job.message,external_message_id:'<two@test.invalid>',attachments:[att]};writeFileSync(jobPath,JSON.stringify(job));
   writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:[{source_path:p,sha256:digest(text2),status:'processed',detected_content_type:'text/csv',visual_review_status:'not_applicable',warnings:[],page_count:0,page_images:[],ocr_text_paths:[],embedded_text_path:tp}]}));
  }};
}
