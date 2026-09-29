import test from 'node:test';
import assert from 'node:assert/strict';
import {invoicePost} from './accounting/workflows/invoice.mjs';

test('source-verified invoice posts without another model decision',async()=>{
 const line={name:'Supplies',account_id:5,quantity:1,price_unit:10,tax_ids:[[6,0,[]]]};
 const values={company_id:1,move_type:'in_invoice',partner_id:3,ref:'INV-1',invoice_date:'2026-02-23',currency_id:1,invoice_line_ids:[[0,0,line]]};
 let state='draft',posted=0;
 const rpc=async(model,method)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.move'&&method==='read')return [{...values,id:9,state,amount_untaxed:10,amount_tax:0,amount_total:10,invoice_line_ids:[11]}];
  if(model==='account.move'&&method==='action_post'){posted++;state='posted';return true;}
  if(model==='account.move.line')return [{id:11,company_id:[1,'Company'],move_id:[9,'Bill'],account_id:[5,'Supplies'],tax_ids:[],name:'Supplies',quantity:1,price_unit:10,price_subtotal:10,price_total:10}];
  throw Error(model+'.'+method);
 };
 const result=await invoicePost({id:9,values,verifiedInvoice:null,facts:{total:{value:'10.00'}},rpc,companyId:1});
 assert.equal(posted,1);
 assert.equal(result.status,'posted_verified');
 assert.equal(result.posted.state,'posted');
});
