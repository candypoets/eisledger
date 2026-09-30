import test from 'node:test';
import assert from 'node:assert/strict';
import {applyInvoiceCompanyIdentity} from './invoice_company_identity.mjs';
const identity={name:'Actino SARL',vat:'LU12345678',evidence:[{document_id:'invoice',quote:'Actino SARL TVA LU12345678'}]};
test('invoice evidence fills only a missing tenant VAT and verifies Odoo readback',async()=>{
 let company={id:1,name:'ACTINO s.à r.l.',vat:false},writes=0;
 const services={companyId:1,rpc:async(model,method,args)=>{assert.equal(model,'res.company');if(method==='read')return [{...company}];writes++;Object.assign(company,args[1]);return true;}};
 assert.equal((await applyInvoiceCompanyIdentity({identity,services})).status,'updated');assert.equal(company.vat,identity.vat);assert.equal(writes,1);
 assert.equal((await applyInvoiceCompanyIdentity({identity,services})).status,'existing');assert.equal(writes,1);
});
test('invoice evidence does not overwrite an existing or differently named company',async()=>{
 let company={id:1,name:'Another Company',vat:false},writes=0;
 const services={companyId:1,rpc:async(_model,method,args)=>{if(method==='read')return [{...company}];writes++;Object.assign(company,args[1]);return true;}};
 assert.equal((await applyInvoiceCompanyIdentity({identity,services})).status,'unverified_company_name');assert.equal(writes,0);
 company={id:1,name:'Actino SARL',vat:'LU99999999'};
 assert.equal((await applyInvoiceCompanyIdentity({identity,services})).status,'conflict');assert.equal(writes,0);
});

const vatRejection=()=>Object.assign(Error('RPC failed'),{code:'ODOO_VALIDATION_REJECTED',odooReason:'The VAT number LU12345678 is invalid.'});
test('a confirmed VAT rejection preserves evidence and unchanged company',async()=>{
 let reads=0;
 const services={companyId:1,rpc:async(_model,method)=>{if(method==='read'){reads++;return [{id:1,name:identity.name,vat:false}];}throw vatRejection();}};
 const result=await applyInvoiceCompanyIdentity({identity,services});
 assert.equal(result.status,'rejected');assert.equal(result.rejectedVat,identity.vat);
 assert.match(result.reason,/VAT number/);assert.deepEqual(result.evidence,identity.evidence);assert.equal(reads,2);
});
test('a durable confirmed rejection prevents repeating the same invalid VAT write',async()=>{
 const services={companyId:1,confirmedRejection:()=>({reason:'VAT number is invalid'}),rpc:async(_model,method)=>{assert.equal(method,'read');return [{id:1,name:identity.name,vat:false}];}};
 assert.equal((await applyInvoiceCompanyIdentity({identity,services})).status,'rejected');
});
test('unknown outcomes, non-VAT rejections and unexpected readbacks remain failures',async()=>{
 for(const error of [Error('Connection lost'),Object.assign(vatRejection(),{odooReason:'Company name is invalid'})]){
  const services={companyId:1,rpc:async(_model,method)=>{if(method==='read')return [{id:1,name:identity.name,vat:false}];throw error;}};
  await assert.rejects(applyInvoiceCompanyIdentity({identity,services}),e=>e===error);
 }
 let reads=0;
 const services={companyId:1,rpc:async(_model,method)=>{if(method==='read')return [{id:1,name:identity.name,vat:reads++?identity.vat:false}];throw vatRejection();}};
 await assert.rejects(applyInvoiceCompanyIdentity({identity,services}),/unexpected readback/);
});
