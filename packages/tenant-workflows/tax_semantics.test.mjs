import test from 'node:test';
import assert from 'node:assert/strict';
import {describeInstalledTaxes} from './accounting/workflows/tax_semantics.mjs';
const tax={id:51,name:'17% S',amount:17,amount_type:'percent',type_tax_use:'purchase',tax_scope:false,company_id:[1,'Tenant']};
const binding={module:'account',name:'1_lu_2015_tax_AP-PA-17',res_id:51};

test('verified native Luxembourg template explains service scope without changing tax configuration',async()=>{
 const original=structuredClone(tax),calls=[];
 const [result]=await describeInstalledTaxes({taxes:[tax],companyId:1,rpc:async(model,method,args,kwargs)=>{
  calls.push({model,method});assert.equal(model,'ir.model.data');assert.equal(method,'search_read');
  assert.ok(args[0].some(d=>d[0]==='res_id'&&d[2][0]===51));assert.equal(kwargs.limit,501);return [binding];
 }});
 assert.match(result.templateMeaning,/Domestic purchase of services/);
 assert.equal(result.templateReference,'account.1_lu_2015_tax_AP-PA-17');
 assert.deepEqual(tax,original);assert.equal(result.amount,17);assert.equal(result.tax_scope,false);assert.equal(calls.length,1);
});

for(const [name,changedTax,bindings] of [
 ['custom tax name',{name:'17% Custom'},[binding]],
 ['wrong company',{company_id:[2,'Other']},[binding]],
 ['wrong binding company',{},[{...binding,name:'2_lu_2015_tax_AP-PA-17'}]],
 ['wrong module',{},[{...binding,module:'custom'}]],
 ['modified rate',{amount:16},[binding]],
 ['modified supply scope',{tax_scope:'consu'},[binding]],
 ['modified usage',{type_tax_use:'sale'},[binding]],
 ['non-percent tax',{amount_type:'fixed'},[binding]],
 ['unidentified template',{},[]],
 ['duplicate template identities',{},[binding,binding]],
 ['foreign operation',{},[{...binding,name:'1_lu_2015_tax_AP-IC-17'}]],
 ['truncated identity query',{},Array.from({length:501},()=>binding)],
])test(`template semantics abstain for ${name}`,async()=>{
 const input={...tax,...changedTax};const [result]=await describeInstalledTaxes({taxes:[input],companyId:1,rpc:async()=>bindings});
 assert.equal(result.templateMeaning,undefined);assert.deepEqual(result,input);
});
