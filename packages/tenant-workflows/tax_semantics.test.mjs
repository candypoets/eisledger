import test from 'node:test';
import assert from 'node:assert/strict';
import {describeInstalledTaxes,describeTaxTags} from './accounting/workflows/tax_semantics.mjs';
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

for(const mode of ['available','absent_models','foreign_report','truncated_lines','cycle','unknown_line'])test(`tax context uses native report ancestry safely: ${mode}`,async()=>{
 const tags=[{id:45,name:'+456',applicability:'taxes'},{id:46,name:'-456',applicability:'taxes'},{id:47,name:'+999',applicability:'taxes'}],before=structuredClone(tags);
 const rpc=async(model,method,args,kwargs)=>{
  assert.equal(method,'search_read');
  if(model==='ir.model')return mode==='absent_models'?[]:['account.report','account.report.line','account.report.expression'].map(model=>({model}));
  if(model==='account.report'){assert.deepEqual(args,[[['country_id','=',133]]]);return [{id:1,name:'Native VAT report',country_id:[mode==='foreign_report'?99:133,'Country']}];}
  if(model==='account.report.line'){
   const lines=[{id:6,name:'Domestic transactions',parent_id:mode==='cycle'?[7,'Private use']:false,report_id:[1,'VAT']},{id:7,name:'Non-business use and free services',parent_id:[6,'Domestic transactions'],report_id:[1,'VAT']}];
   return mode==='truncated_lines'?Array.from({length:1001},()=>lines[0]):lines;
  }
  assert.equal(model,'account.report.expression');assert.deepEqual(args[0].find(d=>d[0]==='formula')[2],['456','999']);
  return [{formula:'456',report_line_id:[mode==='unknown_line'?999:7,'Label']}];
 };
 const explained=await describeTaxTags({tags,rpc,countryId:133});
 if(mode==='available'){
  assert.deepEqual(explained[0].nativeReportMeaning,[{reportId:1,lineId:7,path:['Native VAT report','Domestic transactions','Non-business use and free services']}]);
  assert.deepEqual(explained[1].nativeReportMeaning,explained[0].nativeReportMeaning);
  assert.equal(explained[2].nativeReportMeaning,undefined);
 }else assert.deepEqual(explained,tags);
 assert.deepEqual(tags,before);
});
