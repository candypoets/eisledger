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
