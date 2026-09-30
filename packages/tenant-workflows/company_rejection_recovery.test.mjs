import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry} from '../workflow-runtime/index.mjs';
import {executionServices} from './accounting_services.mjs';
import {applyInvoiceCompanyIdentity} from './invoice_company_identity.mjs';
import {odooTransport} from './accounting/branching/transport.mjs';

test('confirmed company VAT rejection survives reopening the accounting stage',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'company-rejection-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 registry.createCase({caseId:'c',workflow:'test',version:'1',data:{}});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 let writes=0;
 const ctx={registry,case:registry.case('c'),services:{workspace},read:async(_q,fn)=>fn(),review:reason=>{throw Error(reason);}};
 const rpc=async(_model,method)=>{
  if(method==='read')return [{id:1,name:'Tenant',vat:false}];
  writes++;throw Object.assign(Error('RPC rejected'),{code:'ODOO_VALIDATION_REJECTED',odooReason:'VAT number is invalid',odooException:'odoo.exceptions.ValidationError'});
 };
 const identity={name:'Tenant',vat:'LU12345678',evidence:[{quote:'VAT LU12345678'}]};
 const make=()=>executionServices(ctx,rpc,async(_key,fn)=>fn(),'invoice-counterparty');
 assert.equal((await applyInvoiceCompanyIdentity({identity,services:make()})).status,'rejected');
 const reopened=make();
 assert.equal((await applyInvoiceCompanyIdentity({identity,services:reopened})).status,'rejected');
 assert.equal((await reopened.rpc('res.company','read',[[1],['name']]))[0].name,'Tenant');
 assert.equal(writes,1);
 assert.equal(registry.history('c').filter(e=>e.type==='accounting_rpc_uncertain').length,0);
});

for(const remoteException of ['odoo.exceptions.ValidationError','odoo.exceptions.UserError',null])test(`transport preserves only confirmed validation rejection: ${remoteException}`,async t=>{
 const folder=mkdtempSync(join(tmpdir(),'rpc-rejection-'));
 t.after(()=>rmSync(folder,{recursive:true,force:true}));
 const executable=join(folder,'fake-bridge');
 const diagnostic={ok:false,error:{type:'OdooProvisioningError',message:'VAT number is invalid',remoteException}};
 writeFileSync(executable,`#!/bin/sh\ncat >/dev/null\nprintf '%s' '${JSON.stringify(diagnostic)}'\n`,{mode:0o700});
 const audit=[];
 const {rpc}=odooTransport({python:executable,secret:'unused',tenant:'test',database:'test',companyId:1,audit:{append:event=>audit.push(event)}});
 await assert.rejects(rpc('res.company','write',[[1],{vat:'LU12345678'}]),error=>{
  if(remoteException==='odoo.exceptions.ValidationError'){
   assert.equal(error.code,'ODOO_VALIDATION_REJECTED');assert.equal(error.odooReason,'VAT number is invalid');
  }else assert.equal(error.code,undefined);
  return true;
 });
 assert.ok(audit.some(event=>event.event==='rpc_diagnostic'));
});
