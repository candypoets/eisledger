import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createInvoiceAssessmentInterpreter,validateInvoiceAssessment} from './invoice_assessment_interpreter.mjs';

const input={primaryInvoice:{id:'invoice',text:'Invoice for towel, delivery 1.49 and delivery discount 1.49'},supportingEvidence:[],facts:{partner:{value:'Supplier'}},transaction:{direction:'purchase',moveType:'in_invoice'},partners:[],accounts:[{id:10,account_type:'expense',meaning:'Towels'},{id:11,account_type:'expense',meaning:'Transport'},{id:12,account_type:'expense',name:'Unallocated RDR',meaning:'Discounts'}],taxes:[{id:19}],lines:[{line_index:0,description:{value:'Towel'}},{line_index:1,description:{value:'Delivery'}},{line_index:2,description:{value:'Discount'},discount:true}]};
const evidence=[{document_id:'invoice',passage_id:'d0_p0'}];
const choice=(line_index,account_id,discount_scope=null,adjusts_line_index=null,link_quote=null)=>({line_index,decision:'selected',account_id,tax_id:19,discount_scope,adjusts_line_index,link_quote,rationale:'Supported by the invoice',evidence,blocker:null});
const response={tenant_identity:null,partner:{choice:'NEW',rationale:'Printed supplier',evidence},lines:[choice(0,10),choice(1,11),choice(2,12,'invoice_level')]};
test('one invoice assessment selects partner and an invoice-level discount account',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-assessment-test-'));let calls=0;
 try{
  const assess=createInvoiceAssessmentInterpreter({out,execute:async({input:wire})=>{calls++;assert.equal(wire.lines.length,3);assert.equal(wire.accounts.length,3);return response;}});
  const result=await assess(input);assert.equal(calls,1);assert.deepEqual(result.lines.map(l=>l.account_id),[10,11,12]);assert.equal(result.lines[2].discount_scope,'invoice_level');assert.equal(result.lines[2].evidence[0].quote,input.primaryInvoice.text);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('assessment rejects isolated discounts and unsupported native choices',()=>{
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,10),choice(1,11),choice(2,11,'invoice_level')]},input),/configured discount account/);
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,10),choice(1,11),choice(2,10,'linked_charge',1,'delivery discount')]},input),/Linked discount treatment must match/);
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,999),choice(1,11),choice(2,12,'invoice_level')]},input),/native treatment/);
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,10),choice(1,11)]},input),/omitted/);
});
test('assessment accepts only source-cited tenant VAT for the tenant role',()=>{
 const withIdentity={...input,primaryInvoice:{id:'invoice',text:'Buyer Actino SARL TVA LU12345678. Invoice for towel, delivery 1.49 and delivery discount 1.49'}};
 const tenant_identity={name:'Actino SARL',vat:'LU12345678',role:'buyer',name_quote:'Actino SARL',vat_quote:'TVA LU12345678',rationale:'Printed buyer identity',evidence};
 assert.equal(validateInvoiceAssessment({...response,tenant_identity},withIdentity).tenantIdentity.vat,'LU12345678');
 assert.throws(()=>validateInvoiceAssessment({...response,tenant_identity:{...tenant_identity,role:'seller'}},withIdentity),/role-bound/);
 assert.throws(()=>validateInvoiceAssessment({...response,tenant_identity:{...tenant_identity,vat:'LU87654321'}},withIdentity),/role-bound/);
});
test('an unresolved tax retains the supported account and an internal blocker',()=>{
 const partial={...response,lines:[{...choice(0,10),decision:'unresolved',tax_id:null,blocker:{kind:'configuration',request:null}},choice(1,11),choice(2,12,'invoice_level')]};
 const result=validateInvoiceAssessment(partial,input);
 assert.equal(result.lines[0].account_id,10);assert.equal(result.lines[0].tax_id,null);
});
