import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createInvoiceAssessmentInterpreter,validateInvoiceAssessment} from './invoice_assessment_interpreter.mjs';

const input={primaryInvoice:{id:'invoice',text:'Invoice for towel, delivery 1.49 and delivery discount 1.49'},supportingEvidence:[],facts:{partner:{value:'Supplier'}},transaction:{direction:'purchase',moveType:'in_invoice'},partners:[],accounts:[{id:10,account_type:'expense',meaning:'Towels'},{id:11,account_type:'expense',meaning:'Transport'},{id:12,account_type:'expense',name:'Unallocated RDR',meaning:'Discounts'}],taxes:[{id:19}],lines:[{line_index:0,description:{value:'Towel'}},{line_index:1,description:{value:'Delivery'}},{line_index:2,description:{value:'Discount'},discount:true}]};
const evidence=[{document_id:'invoice',passage_id:'d0_p0'}];
const choice=(line_index,account_id,discount_scope=null,adjusts_line_index=null,link_quote=null)=>({line_index,decision:'selected',account_id,tax_id:19,tax_disposition:'native',discount_scope,adjusts_line_index,link_quote,rationale:'Supported by the invoice',evidence,blocker:null});
const response={company_relationship:{status:'supported',rationale:'Client submitted this purchase for company accounting.',request:null,evidence},tenant_identity:null,partner:{choice:'NEW',rationale:'Printed supplier',evidence},lines:[choice(0,10),choice(1,11),choice(2,12,'invoice_level')]};
test('one invoice assessment selects partner and an invoice-level discount account',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-assessment-test-'));let calls=0;
 try{
  const assess=createInvoiceAssessmentInterpreter({out,execute:async({input:wire})=>{calls++;assert.equal(wire.lines.length,3);assert.equal(wire.accounts.length,3);return response;}});
  const result=await assess(input);assert.equal(calls,1);assert.deepEqual(result.lines.map(l=>l.account_id),[10,11,12]);assert.equal(result.lines[2].discount_scope,'invoice_level');assert.equal(result.lines[2].evidence[0].quote,input.primaryInvoice.text);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('assessment retries a selected line whose tax remains unresolved',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-assessment-retry-'));let calls=0;
 const blocker={kind:'missing_source',request:'Where was the event held?'};
 const bad={...response,lines:[{...choice(0,10),tax_id:null,tax_disposition:'unresolved',blocker},choice(1,11),choice(2,12,'invoice_level')]};
 const corrected={...response,lines:[{...bad.lines[0],decision:'unresolved'},...bad.lines.slice(1)]};
 try{
  const assess=createInvoiceAssessmentInterpreter({out,execute:async({prompt})=>{calls++;if(calls===2)assert.match(prompt,/selected invoice line cannot have unresolved tax/);return calls===1?bad:corrected;}});
  const result=await assess(input);
  assert.equal(calls,2);assert.equal(result.lines[0].decision,'unresolved');assert.equal(result.lines[0].tax_id,null);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('assessment rejects isolated discounts and unsupported native choices',()=>{
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,10),choice(1,11),choice(2,11,'invoice_level')]},input),/configured discount account/);
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,10),choice(1,11),choice(2,10,'linked_charge',1,'delivery discount')]},input),/Linked discount treatment must match/);
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,999),choice(1,11),choice(2,12,'invoice_level')]},input),/native treatment/);
 assert.throws(()=>validateInvoiceAssessment({...response,lines:[choice(0,10),choice(1,11)]},input),/omitted/);
});
test('discount evidence checks the printed label when extraction uses a semantic description',()=>{
 const semantic={...input,primaryInvoice:{...input.primaryInvoice,text:'Invoice for towel, delivery 1.49 and Discount Inc VAT 1.49'},lines:[...input.lines.slice(0,2),{...input.lines[2],description:{value:'Discount including VAT',source:{quote:'Discount Inc VAT'}}}]};
 assert.equal(validateInvoiceAssessment(response,semantic).lines[2].discount_scope,'invoice_level');
});
test('supported relationship ignores a quoted client request rather than failing accounting',()=>{
 const withQuote={...response,company_relationship:{...response.company_relationship,request:'Please account for the attached invoices.'}};
 assert.equal(validateInvoiceAssessment(withQuote,input).companyRelationship.request,null);
});
test('invoice-level gross discount may use the inclusive variant of the same native tax',()=>{
 const tax={amount:17,amount_type:'percent',type_tax_use:'purchase',company_id:[1,'Company'],country_id:[133,'Luxembourg'],tax_group_id:[12,'17% VAT'],tax_exigibility:'on_invoice'};
 const variants={...input,taxes:[{...tax,id:19,price_include:false},{...tax,id:20,price_include:true}]};
 const inclusive={...response,lines:[choice(0,10),choice(1,11),{...choice(2,12,'invoice_level'),tax_id:20}]};
 assert.equal(validateInvoiceAssessment(inclusive,variants).lines[2].tax_id,20);
 const wrongRate={...variants,taxes:[variants.taxes[0],{...variants.taxes[1],amount:8}]};
 assert.throws(()=>validateInvoiceAssessment(inclusive,wrongRate),/uniform supported tax/);
});
test('sole item can have an explicitly printed unit discount',()=>{
 const discounted={...input,primaryInvoice:{id:'invoice',text:'Unit Price Unit Discount Amount EUR\nDomain registration 1.00 39.00 15.01 23.99\nUnit Discount 15.01'},lines:[{line_index:0,description:{value:'Domain registration',source:{quote:'Domain registration'}}},{line_index:1,description:{value:'Unit Discount',source:{quote:'Unit Discount 15.01'}},discount:true}]};
 const selected={...response,lines:[choice(0,10),{...choice(1,10,'linked_charge',0,'Unit Discount')} ]};
 assert.equal(validateInvoiceAssessment(selected,discounted).lines[1].discount_scope,'linked_charge');
});
test('assessment accepts only source-cited tenant VAT for the tenant role',()=>{
 const withIdentity={...input,primaryInvoice:{id:'invoice',text:'Buyer Actino SARL TVA LU12345678. Invoice for towel, delivery 1.49 and delivery discount 1.49'}};
 const tenant_identity={name:'Actino SARL',vat:'LU12345678',role:'buyer',name_quote:'Actino SARL',vat_quote:'TVA LU12345678',rationale:'Printed buyer identity',evidence};
 assert.equal(validateInvoiceAssessment({...response,tenant_identity},withIdentity).tenantIdentity.vat,'LU12345678');
 const wrongRole=validateInvoiceAssessment({...response,tenant_identity:{...tenant_identity,role:'seller'}},withIdentity);
 const wrongVat=validateInvoiceAssessment({...response,tenant_identity:{...tenant_identity,vat:'LU87654321'}},withIdentity);
 assert.equal(wrongRole.tenantIdentity,null);assert.equal(wrongVat.tenantIdentity,null);
 assert.equal(wrongRole.identityWarning,'tenant_vat_identity_lacks_role_bound_source_evidence');
});
test('an unresolved tax retains the supported account and an internal blocker',()=>{
 const partial={...response,lines:[{...choice(0,10),decision:'unresolved',tax_id:null,tax_disposition:'unresolved',blocker:{kind:'configuration',request:null}},choice(1,11),choice(2,12,'invoice_level')]};
 const result=validateInvoiceAssessment(partial,input);
 assert.equal(result.lines[0].account_id,10);assert.equal(result.lines[0].tax_id,null);
});
test('printed gross purchase may be recorded without an unsupported VAT claim',()=>{
 const gross={...input,lines:[{...input.lines[0],basis:'gross',printed_amount:{value:'50.00'}}]};
 const noDeduction={...response,lines:[{...choice(0,10),tax_id:null,tax_disposition:'gross_no_deduction'}]};
 assert.equal(validateInvoiceAssessment(noDeduction,gross).lines[0].tax_id,null);
 assert.throws(()=>validateInvoiceAssessment(noDeduction,{...gross,transaction:{direction:'sale',moveType:'out_invoice'}}),/source or native treatment/);
 assert.throws(()=>validateInvoiceAssessment(noDeduction,{...gross,lines:[{...gross.lines[0],basis:'net'}]}),/source or native treatment/);
});
test('uncited company relationship is held without discarding account work',()=>{
 const provisional={...input,transaction:{...input.transaction,relationshipUnresolved:true}};
 const result=validateInvoiceAssessment(response,provisional);
 assert.equal(result.companyRelationship.status,'unresolved');
 assert.deepEqual(result.lines.map(line=>line.decision),['selected','selected','selected']);
});
test('provisional traveler receipt requires receipt and client-message evidence',()=>{
 const provisional={...input,transaction:{...input.transaction,relationshipUnresolved:true},supportingEvidence:[{id:'mail',kind:'correspondence',text:'Please record this travel for my company.'}]};
 const cited={...response,company_relationship:{...response.company_relationship,evidence:[...evidence,{document_id:'mail',passage_id:'d1_p1'}]}};
 assert.equal(validateInvoiceAssessment(cited,provisional).companyRelationship.status,'supported');
});

test('source-cited no-VAT lines may be net-labelled; amounts and source evidence remain mandatory',()=>{
 const i=structuredClone(input),r=structuredClone(response);
 i.lines.forEach(l=>{l.basis='net';l.printed_amount={value:'50.00'};});
 r.lines.forEach(l=>{l.tax_id=null;l.tax_disposition='no_vat';});
 assert.equal(validateInvoiceAssessment(r,i).lines[0].tax_disposition,'no_vat');
 delete i.lines[0].printed_amount;
 assert.throws(()=>validateInvoiceAssessment(r,i),/source or native treatment/);
});
