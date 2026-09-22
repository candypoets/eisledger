import test from 'node:test';
import assert from 'node:assert/strict';
import {invoiceTreatment} from './accounting/workflows/invoice.mjs';

test('invoice account selection can leave an unsuitable leaf while preserving the selected tax',async()=>{
 const calls=[],groups=[{id:1,name:'Expenses',code_prefix_start:'6',parent_id:false},{id:2,name:'External services',code_prefix_start:'61',parent_id:[1,'Expenses']},{id:3,name:'Rental',code_prefix_start:'611',parent_id:[2,'External services']}];
 const land={id:10,name:'Land',code:'611110',account_type:'expense',company_id:1},software={id:11,name:'IT services',code:'613450',account_type:'expense',company_id:1};
 const tax={id:20,name:'Configured purchase tax',type_tax_use:'purchase',invoice_repartition_line_ids:[]};
 const rpc=async(model,method,args)=>{calls.push({model,method});
  if(model==='account.group')return groups;
  if(method==='fields_get')return model==='account.account'?{company_id:{type:'many2one'}}:{};
  if(model==='account.account')return args[0].find(d=>d[0]==='group_id')[2]===3?[land]:[land,software];
  if(model==='account.tax')return [tax];
  if(model==='account.fiscal.position')return [];
  throw Error(`Unexpected ${model}.${method}`);
 };
 const jev={ask:async(packet,{node})=>{
  if(node.startsWith('line_account_hierarchy:'))return {answers:{group:{choice:'id_'+(Number(node.split(':')[1])+1)}}};
  if(node.startsWith('tax_applicability:'))return {answers:{tax_20:{choice:'yes'}}};
  if(node==='invoice_account_and_tax')return {answers:{account:{choice:'NONE'},tax:{choice:'id_20'}}};
  assert.equal(node,'invoice_account_recovery');assert.equal(packet.questions.account.criteria.id_10,undefined);
  return {answers:{account:{choice:'id_11'}}};
 }};
 const result=await invoiceTreatment({document:{text:'Monthly software access'},facts:{description:{value:'Monthly software access'}},moveType:'in_invoice',direction:'purchase',companyId:1,company:{id:1},rpc,jev});
 assert.equal(result.status,'selected');assert.equal(result.account.id,11);assert.equal(result.tax.id,20);assert.equal(result.treatment.accountRecovery[0].groupId,2);
 assert.ok(calls.every(c=>['search_read','fields_get','read'].includes(c.method)));
});

test('an empty scoped partner search uses the extracted designation without another model decision',async()=>{
 const {invoiceCounterparty}=await import('./accounting/workflows/invoice.mjs');
 const calls=[];const result=await invoiceCounterparty({document:{id:'receipt'},facts:{partner:{value:'Walk-in customer'},reference:{value:'R-1'}},moveType:'out_receipt',currencyId:1,companyId:1,company:{id:1},rpc:async(model,method,args)=>{calls.push({model,method,args});return [];},jev:{ask:()=>{throw Error('No unresolved candidate choice');}}});
 assert.equal(result.status,'resolved');assert.equal(result.newPartner,true);assert.equal(result.partnerId,null);
 assert.deepEqual(calls.map(c=>c.model),['res.partner','account.move']);assert.ok(calls.every(c=>c.method==='search_read'));
 assert.ok(calls[0].args[0].some(part=>Array.isArray(part)&&part[0]==='company_id'&&part[2]===1));
});
