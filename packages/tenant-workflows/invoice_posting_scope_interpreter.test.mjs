import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createInvoicePostingScopeInterpreter,validateInvoicePostingScope} from './invoice_posting_scope_interpreter.mjs';

const request={currentMessage:'Please register and account for all attached invoices this week.',receivedHistory:[]};
test('posting fallback cites the client request and selects internal posting',async()=>{
 const out=mkdtempSync(join(tmpdir(),'posting-scope-'));
 try{
  const assess=createInvoicePostingScopeInterpreter({out,execute:async({input})=>{
   assert.equal(input.invoice.ref,'INV-1');
   return {decision:'post',evidence_quote:'register and account for all attached invoices',rationale:'The client requested internal accounting.'};
  }});
  assert.equal((await assess({request,invoice:{ref:'INV-1',move_type:'in_invoice',invoice_date:'2026-02-23'}})).decision,'post');
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('posting fallback rejects a fabricated client instruction',()=>{
 assert.throws(()=>validateInvoicePostingScope({decision:'draft',evidence_quote:'keep every invoice in draft',rationale:'Restriction'},request),/client-message evidence/);
 assert.equal(validateInvoicePostingScope({decision:'unresolved',evidence_quote:null,rationale:'No decisive request'},request).decision,'unresolved');
});
test('low-confidence Jev draft yields to a source-backed posting assessment',async()=>{
 const {invoicePost}=await import('./accounting/workflows/invoice.mjs');
 const line={name:'Supplies',account_id:5,quantity:1,price_unit:10,tax_ids:[[6,0,[]]]};
 const values={company_id:1,move_type:'in_invoice',partner_id:3,ref:'INV-1',invoice_date:'2026-02-23',currency_id:1,invoice_line_ids:[[0,0,line]]};
 let state='draft',fallbackCalls=0;
 const rpc=async(model,method)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.move'&&method==='read')return [{...values,id:9,state,amount_untaxed:10,amount_tax:0,amount_total:10,invoice_line_ids:[11]}];
  if(model==='account.move'&&method==='action_post'){state='posted';return true;}
  if(model==='account.move.line')return [{id:11,company_id:[1,'Company'],move_id:[9,'Bill'],account_id:[5,'Supplies'],tax_ids:[],name:'Supplies',quantity:1,price_unit:10,price_subtotal:10,price_total:10}];
  throw Error(model+'.'+method);
 };
 const jev={ask:async()=>({answers:{scope:{choice:'draft',confidence:.35,probabilities:{draft:.51,post:.38}}}})};
 const result=await invoicePost({id:9,values,verifiedInvoice:null,facts:{total:{value:'10.00'}},request,rpc,jev,company:{name:'Company'},sources:[],companyId:1,assessPostingScope:async()=>{fallbackCalls++;return {decision:'post',evidence_quote:'register and account for all attached invoices',rationale:'Internal bookkeeping is requested.'};}});
 assert.equal(fallbackCalls,1);assert.equal(result.status,'posted_verified');assert.equal(state,'posted');
});
