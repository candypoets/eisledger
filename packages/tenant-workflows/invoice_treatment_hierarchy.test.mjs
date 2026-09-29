import test from 'node:test';
import assert from 'node:assert/strict';
import {chooseInvoiceLineTreatment} from './invoice_treatment_hierarchy.mjs';

const accounts=[{id:419,code:'618200',name:'Costs of conferences',account_type:'expense'},{id:337,code:'603500',name:'Office supplies',account_type:'expense'}];
const taxes=[
 {id:51,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% S',active:true,price_include:true,templateMeaning:'Domestic purchase of services'},
 {id:35,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% EC S',active:true,templateMeaning:'Extra-community purchase of services'},
];
const sourcePart={pages:[1],text:'INVOICE Nexus G.I.E. Luxembourg VAT: LU35412583 BILL TO: Tenant Startup conference participation VAT (17%) €7.26'};
const facts={partner:{value:'Nexus G.I.E.'},tax:{value:'7.26',source:{quote:'VAT (17%) €7.26'}}};
const input={accounts,taxes,direction:'purchase',line:{description:{value:'Startup conference participation'},basis:'gross'},facts,sourcePart,
 company:{name:'Tenant',country_id:[133,'Luxembourg']},companyId:1,groupLabels:{'61':'External operating costs','618':'Other external costs','6182':'Conferences'}};
const accountChoices=['k_61','g_6182','a_419'];
const mock=extra=>{const seen=[];return {seen,jev:{ask:async(packet)=>{
  seen.push(packet.state.stage??'tax');const choice=accountChoices[seen.length-1]??extra;
  return {answers:{choice:{choice,confidence:.9,probabilities:{[choice]:.9,NONE:.1}}}};
 }}};};

test('account choice flows into one source-backed native Odoo tax without another Jev call',async()=>{
 const {jev,seen}=mock();const result=await chooseInvoiceLineTreatment(input,jev);
 assert.equal(result.status,'selected');assert.equal(result.account_id,419);assert.equal(result.tax_id,51);
 assert.equal(result.tax.method,'native_unique');assert.equal(result.calls,3);
 assert.deepEqual(seen,['kind','parent','account']);
});

test('an unresolved tax leaves the account decision intact and prevents treatment completion',async()=>{
 const {jev,seen}=mock('AMBIGUOUS');
 const result=await chooseInvoiceLineTreatment({...input,sourcePart:{pages:[1],text:'INVOICE Nexus G.I.E. VAT (17%) €7.26'}},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.stage,'tax');assert.equal(result.account.account_id,419);
 assert.equal(result.tax_id,undefined);assert.equal(result.calls,4);
 assert.deepEqual(seen,['kind','parent','account','tax']);
});
