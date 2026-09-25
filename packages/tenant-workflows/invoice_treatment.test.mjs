import test from 'node:test';
import assert from 'node:assert/strict';
import {invoiceTreatment,accountLabel} from './accounting/workflows/invoice.mjs';

const decision=choice=>({choice,confidence:1,probabilities:{[choice]:1}});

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
  if(node.startsWith('line_account_hierarchy:'))return {answers:{group:decision('id_'+(Number(node.split(':')[1])+1))}};
  if(node.startsWith('tax_applicability:'))return {answers:{tax_20:decision('yes')}};
  if(node==='invoice_account_selection')return {answers:{account:decision('NONE')}};
  if(node==='invoice_tax_selection')return {answers:{tax:decision('id_20')}};
  assert.equal(node,'invoice_account_recovery');assert.equal(packet.questions.account.criteria.id_10,undefined);
  return {answers:{account:decision('id_11')}};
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


test('generic account labels retain their native parent meaning',()=>{
 const groups=[{id:1,code_prefix_start:'6',name:'Expenses',parent_id:false},{id:2,code_prefix_start:'611',name:'Rents and service charges',parent_id:[1,'Expenses']}];
 const label=accountLabel({id:10,code:'611280',name:'Other',account_type:'expense',group_id:[2,'Rents and service charges']},groups);
 assert.match(label,/6 Expenses > 611 Rents and service charges/);
});

for(const weak of ['account_probability','tax_confidence','missing_metadata','none'])test(`actual treatment rejects uncertain selected candidates: ${weak}`,async()=>{
 const calls=[];
 const rpc=async(model,method)=>{
  calls.push(method);
  if(model==='account.group')return [{id:1,name:'Rents',code_prefix_start:'611',parent_id:false}];
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:{};
  if(model==='account.account')return [{id:10,name:'Office premises rent',code:'611100',account_type:'expense',group_id:[1,'Rents'],company_id:1}];
  if(model==='account.tax')return [{id:20,name:'Configured tax',invoice_repartition_line_ids:[]}];
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const jev={ask:async(packet,{node})=>{
  if(node.startsWith('line_account_hierarchy'))return {answers:{group:decision('id_1')}};
  if(node.startsWith('tax_applicability'))return {answers:{tax_20:decision('yes')}};
  assert.ok(['invoice_account_selection','invoice_tax_selection'].includes(node));
  if(node==='invoice_account_selection')assert.match(packet.questions.account.criteria.id_10,/chart path: 611 Rents/);
  const account=decision('id_10'),tax=decision('id_20');
  if(weak==='account_probability')account.probabilities={id_10:.4,AMBIGUOUS:.6};
  if(weak==='tax_confidence')tax.confidence=.4;
  if(weak==='missing_metadata'){delete account.confidence;delete account.probabilities;}
  return {answers:node==='invoice_account_selection'?{account}:{tax}};
 }};
 const result=await invoiceTreatment({document:{id:'source',text:'Office premises rent'},facts:{description:{value:'Office premises rent'}},moveType:'in_invoice',direction:'purchase',companyId:1,company:{id:1},rpc,jev});
 assert.equal(result.status,weak==='none'?'selected':'needs_review');
 if(weak!=='none')assert.deepEqual(result.unresolved,['account_or_tax_treatment_uncertain']);
 assert.ok(calls.every(method=>['search_read','fields_get','read'].includes(method)));
});

test('uncertain hierarchy keeps a broad native group and separates account candidates from tax metadata',async()=>{
 const groups=[{id:1,name:'Expenses',code_prefix_start:'6',parent_id:false},{id:2,name:'External charges',code_prefix_start:'61',parent_id:[1,'Expenses']},{id:3,name:'Rent',code_prefix_start:'611',parent_id:[2,'External charges']}];
 const accounts=Array.from({length:73},(_,i)=>({id:100+i,name:'Configured service '+i,code:'61'+i,account_type:'expense',group_id:[2,'External charges'],company_id:1}));
 const rpc=async(model,method,args)=>{
  if(model==='account.group')return groups;
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:{};
  if(model==='account.account'){assert.equal(args[0].find(d=>d[0]==='group_id')[2],2);return accounts;}
  if(model==='account.tax')return [{id:20,name:'Configured tax',invoice_repartition_line_ids:[]}];
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const nodes=[];
 const jev={ask:async(packet,{node})=>{
  nodes.push(node);
  assert.equal(packet.state.documents[0].classification,undefined);
  assert.equal(packet.state.supportingEvidence[0].intakeCaseId,undefined);
  assert.equal(packet.state.supportingEvidence[0].text,'Source policy, retained exactly');
  if(node==='line_account_hierarchy:0')return {answers:{group:decision('id_1')}};
  if(node==='line_account_hierarchy:1')return {answers:{group:decision('id_2')}};
  if(node==='line_account_hierarchy:2')return {answers:{group:{choice:'id_3',confidence:.2,probabilities:{id_3:.3,CURRENT:.7}}}};
  if(node.startsWith('tax_applicability'))return {answers:{tax_20:decision('yes')}};
  if(node==='invoice_account_selection'){
   assert.equal(Object.keys(packet.questions.account.criteria).length,75);
   assert.equal(packet.state.context.accounts,undefined);
   assert.equal(packet.state.context.taxes,undefined);
   return {answers:{account:decision('id_100')}};
  }
  assert.equal(node,'invoice_tax_selection');assert.equal(packet.state.context.accounts,undefined);
  assert.equal(packet.state.context.taxes[0].id,20);
  return {answers:{tax:decision('id_20')}};
 }};
 const result=await invoiceTreatment({document:{id:'invoice',text:'Actual source',classification:{probabilities:'x'.repeat(70000)}},contextDocuments:[{id:'policy',text:'Source policy, retained exactly',intakeCaseId:'x'.repeat(70000)}],facts:{description:{value:'Service'}},moveType:'in_invoice',direction:'purchase',companyId:1,company:{id:1},rpc,jev});
 assert.equal(result.status,'selected');assert.equal(result.account.id,100);
 assert.ok(nodes.includes('invoice_account_selection'));assert.ok(nodes.includes('invoice_tax_selection'));
});

test('source-dated treatment can select an installed archived tax without activating it',async()=>{
 const tax={id:20,name:'17% G',active:false,invoice_repartition_line_ids:[]};
 const rpc=async(model,method,args,kwargs)=>{
  assert.ok(['search_read','fields_get','read'].includes(method));
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:model==='account.tax'?{active:{},name:{}}:{};
  if(model==='account.group')return [{id:1,name:'Goods revenue',code_prefix_start:'7',parent_id:false}];
  if(model==='account.account')return [{id:10,name:'Goods revenue',code:'700',company_id:1}];
  if(model==='account.tax'){assert.deepEqual(kwargs.context,{active_test:false});assert.ok(kwargs.fields.includes('active'));return [tax];}
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const jev={ask:async(packet,{node})=>{
  if(node.startsWith('line_account_hierarchy'))return {answers:{group:decision('id_1')}};
  if(node==='invoice_account_selection')return {answers:{account:decision('id_10')}};
  assert.equal(packet.state.context.taxes[0].active,false);
  assert.match(packet.state.context.selectionRule,/source date/);
  return {answers:node.startsWith('tax_applicability')?{tax_20:decision('yes')}:{tax:decision('id_20')}};
 }};
 const selected=await invoiceTreatment({document:{id:'receipt',text:'Domestic goods sale, 2025-03-04; VAT 17%'},facts:{description:{value:'Goods sale'}},moveType:'out_receipt',direction:'sale',companyId:1,company:{id:1},rpc,jev});
 assert.equal(selected.status,'selected');assert.equal(selected.tax.id,20);assert.equal(selected.tax.active,false);
});

for(const mode of ['selected','broader','screened_out','provider_rejected','unresolved','missing_source','foreign','invented'])test(`production tax interpretation boundary: ${mode}`,async()=>{
 let invocations=0;const calls=[];
 const taxes=[{id:20,name:'Special use tax',company_id:1,invoice_repartition_line_ids:[]},{id:21,name:'Goods sale tax',company_id:mode==='foreign'?2:1,active:false,invoice_repartition_line_ids:[]}];
 const rpc=async(model,method)=>{
  calls.push(method);
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:{};
  if(model==='account.group')return [{id:1,name:'Revenue',code_prefix_start:'7',parent_id:false}];
  if(model==='account.account')return [{id:10,name:'Goods revenue',code:'700',company_id:1}];
  if(model==='account.tax')return taxes;
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const jev={ask:async(packet,{node})=>{
  if(node.startsWith('line_account_hierarchy'))return {answers:{group:decision('id_1')}};
  if(node==='invoice_account_selection')return {answers:{account:decision('id_10')}};
  if(node.startsWith('tax_applicability')&&mode==='provider_rejected')throw Object.assign(Error('Provider context window exceeded'),{name:'JevDecisionError'});
  if(node.startsWith('tax_applicability'))return {answers:{tax_20:decision(mode==='screened_out'?'no':'yes'),tax_21:decision(mode==='broader'||mode==='screened_out'?'no':'yes')}};
  assert.equal(node,'invoice_tax_selection');return {answers:{tax:{choice:'id_20',confidence:.3,probabilities:{id_20:.4,NONE:.6}}}};
 }};
 const run=()=>invoiceTreatment({document:{id:'receipt',text:'Domestic goods sale; VAT 17%'},facts:{description:{value:'Goods sale'}},moveType:'out_receipt',direction:'sale',companyId:1,company:{id:1},rpc,jev,interpretTax:async input=>{
  invocations++;
  assert.equal(input.candidateScope.completeCompanyTaxes,true);
  assert.deepEqual(input.sourceInputs,{description:{value:'Goods sale'}});
  assert.deepEqual(input.taxes.map(t=>t.id),[20,21]);
  if(mode==='missing_source')return {decision:'unresolved',tax_id:null,rationale:'The required dated status is outstanding',blocker:{kind:'missing_source',request:'Please provide customer status evidence for Q2.'},evidence:[{document_id:'receipt',quote:'Domestic goods sale; VAT 17%'}]};
  return {decision:mode==='unresolved'?'unresolved':'selected',tax_id:mode==='unresolved'?null:mode==='invented'?999:21,rationale:'Source supports native goods-sale treatment',evidence:[{document_id:'receipt',quote:'Domestic goods sale; VAT 17%'}]};
 }});
 if(mode==='foreign')await assert.rejects(run(),/company mismatch/);
 else if(mode==='invented')await assert.rejects(run(),/native candidate/);
 else{const selected=await run();assert.equal(selected.status,mode==='missing_source'?'needs_client_input':mode==='unresolved'?'needs_review':'selected');if(mode==='missing_source')assert.equal(selected.clientRequest,'Please provide customer status evidence for Q2.');if(!['unresolved','missing_source'].includes(mode)){assert.equal(selected.tax.id,21);assert.equal(selected.treatment.taxInterpretation.evidence[0].document_id,'receipt');}}
 assert.equal(invocations,mode==='foreign'?0:1);
 assert.ok(calls.every(method=>['search_read','fields_get','read'].includes(method)));
});

test('production treatment screens a complete tax catalog in bounded larger batches',async()=>{
 const taxes=Array.from({length:19},(_,i)=>({id:20+i,name:'Tax '+i,company_id:1,invoice_repartition_line_ids:[]}));
 const batches=[];
 const rpc=async(model,method)=>{
  assert.ok(['search_read','fields_get','read'].includes(method));
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:{};
  if(model==='account.group')return [{id:1,name:'Revenue',code_prefix_start:'7',parent_id:false}];
  if(model==='account.account')return [{id:10,name:'Goods revenue',code:'700',company_id:1}];
  if(model==='account.tax')return taxes;
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const jev={ask:async(packet,{node})=>{
  if(node.startsWith('line_account_hierarchy'))return {answers:{group:decision('id_1')}};
  if(node==='invoice_account_selection')return {answers:{account:decision('id_10')}};
  if(node==='invoice_tax_selection')return {answers:{tax:decision('id_20')}};
  assert.ok(node.startsWith('tax_applicability'));
  const keys=Object.keys(packet.questions);batches.push(keys);
  return {answers:Object.fromEntries(keys.map(k=>[k,decision(k==='tax_20'?'yes':'no')]))};
 }};
 const result=await invoiceTreatment({document:{id:'receipt',text:'Ordinary paid goods sale'},facts:{description:{value:'Goods'}},moveType:'out_receipt',direction:'sale',companyId:1,company:{id:1},rpc,jev});
 assert.equal(result.status,'selected');assert.equal(result.tax.id,20);
 assert.deepEqual(batches.map(b=>b.length),[18,1]);
 assert.deepEqual(batches.flat(),taxes.map(t=>'tax_'+t.id));
});

test('source-cited tax interpreter sees every eligible native tax without Jev screening',async()=>{
 const taxes=Array.from({length:19},(_,i)=>({id:20+i,name:'Tax '+i,company_id:1,invoice_repartition_line_ids:[]}));
 const taxNodes=[];
 const rpc=async(model,method)=>{
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:{};
  if(model==='account.group')return [{id:1,name:'Expenses',code_prefix_start:'6',parent_id:false}];
  if(model==='account.account')return [{id:10,name:'Services',code:'610000',account_type:'expense',company_id:1}];
  if(model==='account.tax')return taxes;
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const jev={ask:async(_packet,{node})=>{
  if(node.startsWith('tax_')||node==='invoice_tax_selection')throw Error('Tax screening must not run');
  taxNodes.push(node);
  if(node.startsWith('line_account_hierarchy'))return {answers:{group:decision('id_1')}};
  if(node==='invoice_account_selection')return {answers:{account:decision('id_10')}};
  throw Error(`Unexpected decision ${node}`);
 }};
 let interpretations=0;
 const result=await invoiceTreatment({document:{id:'invoice',text:'Company service invoice; VAT 17%'},facts:{description:{value:'Service'}},moveType:'in_invoice',direction:'purchase',companyId:1,company:{id:1},rpc,jev,
  interpretTax:async input=>{interpretations++;assert.deepEqual(input.taxes.map(t=>t.id),taxes.map(t=>t.id));return {decision:'selected',tax_id:38,rationale:'Supported by the invoice and native configuration',evidence:[{document_id:'invoice',quote:'Company service invoice; VAT 17%'}]};}});
 assert.equal(result.status,'selected');assert.equal(result.tax.id,38);assert.equal(interpretations,1);
 assert.ok(taxNodes.every(node=>!node.startsWith('tax_')));
});

test('invoice-wide preselected tax avoids per-line tax model calls and repeats no catalog read',async()=>{
 const tax={id:20,name:'Native purchase tax',company_id:1,type_tax_use:'purchase',invoice_repartition_line_ids:[]};
 const calls=[];
 const rpc=async(model,method)=>{
  calls.push(model+'.'+method);
  if(model==='account.group')return [{id:1,name:'Expenses',code_prefix_start:'6',parent_id:false}];
  if(model==='account.account'&&method==='fields_get')return {company_id:{}};
  if(model==='account.account')return [{id:10,name:'Service expense',code:'610000',account_type:'expense',group_id:[1,'Expenses'],company_id:1}];
  throw Error('Unexpected RPC '+model+'.'+method);
 };
 const jev={ask:async(_packet,{node})=>{
  if(node==='line_account_hierarchy:0')return {answers:{group:decision('id_1')}};
  if(node==='invoice_account_selection')return {answers:{account:decision('id_10')}};
  throw Error('Tax decision must be invoice-wide: '+node);
 }};
 const result=await invoiceTreatment({document:{id:'source',text:'Service expense'},facts:{description:{value:'Service expense'}},moveType:'in_invoice',direction:'purchase',companyId:1,company:{id:1},rpc,jev,preselectedTax:tax,taxInterpretationInput:{decision:'selected',rationale:'Source-supported',evidence:[{document_id:'source',quote:'Service expense'}]}});
 assert.equal(result.status,'selected');assert.equal(result.tax.id,20);assert.equal(result.treatment.taxInterpretation.rationale,'Source-supported');
 assert.ok(calls.every(call=>!call.startsWith('account.tax.')));
});
