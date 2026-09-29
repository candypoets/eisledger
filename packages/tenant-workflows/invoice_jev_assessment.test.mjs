import test from 'node:test';
import assert from 'node:assert/strict';
import {tryJevInvoiceAssessment} from './invoice_jev_assessment.mjs';

test('the normal Jev path classifies each charge from its own cited line and uses Odoo tax context',async()=>{
 const text='Vendu par Seller VAT DE123456789\nAdresse de livraison\nTenant, Luxembourg\nTVA LU12345678\nServiettes\nLivraison\nRemise\nProduits expédiés à partir de : Allemagne\n0 %\nExonération § 6a UStG';
 const fact=(value,quote,page=1)=>({value,source:{quote,page}});
 const accounts=[
  {id:1,code:'603800',name:'Other consumable supplies',account_type:'expense'},
  {id:2,code:'616100',name:'Transportation of purchased goods',account_type:'expense'},
  {id:3,code:'609900',name:'Unallocated RDR',account_type:'expense'},
 ];
 const tax={id:19,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% IC G',active:true,price_include:false,
  invoice_repartition_line_ids:[1,2],templateMeaning:'Intra-community acquisition of goods'};
 const input={companyId:1,company:{name:'Tenant',vat:'LU12345678',country_id:[133,'Luxembourg'],account_purchase_tax_id:[51,'17% S']},
  transaction:{direction:'purchase',moveType:'in_invoice',relationshipUnresolved:false},
  facts:{partner:fact('Seller','Seller'),description:fact('Serviettes','Serviettes'),tax:fact('0 %','0 %')},
  taxContext:{supplyKind:'goods',seller_vat:fact('DE123456789','VAT DE123456789'),buyer_vat:fact('LU12345678','TVA LU12345678'),printed_vat_rate:fact('0 %','0 %')},
  lines:[{line_index:0,description:fact('Towels','Serviettes'),basis:'gross',printed_amount:fact('5.82','5.82')},
   {line_index:1,description:fact('Delivery','Livraison'),basis:'gross',printed_amount:fact('1.49','1.49')},
   {line_index:2,description:fact('Discount','Remise'),basis:'gross',printed_amount:fact('-1.49','-1.49'),discount:true}],
  sourcePart:{pages:[1],text},primaryInvoice:{id:'invoice',text},supportingEvidence:[],partners:[],accounts,
  taxes:[tax,{id:51,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% S',active:true,price_include:false,templateMeaning:'Domestic purchase of services'}],
  repartitions:[{id:1,repartition_type:'base',tag_ids:[]},{id:2,repartition_type:'tax',tag_ids:[1,2]}],
  tags:[{id:1,name:'Intra-community acquisitions of goods',ecdf:[{path:['Intra-community acquisitions of goods']}]},{id:2,name:'Input tax',ecdf:[{path:['Input tax']}]}],
 };
 const states=[],answers=['k_60','g_6038','a_1','k_61','g_6161','a_2'];
 const jev={ask:async packet=>{
  states.push(packet.state);
  const choice=packet.state.task==='invoice_tax_selection.v1'?'t_19':answers.shift();
  return {answers:{choice:{choice,confidence:.9,probabilities:{[choice]:.9,NONE:.1}}}};
 }};
 const result=await tryJevInvoiceAssessment(input,jev);
 assert.equal(result.method,'jev_account_tax_hierarchy');
 assert.deepEqual(result.lines.map(line=>[line.account_id,line.tax_id,line.discount_scope]),[[1,19,null],[2,19,null],[3,19,'invoice_level']]);
 assert.deepEqual(states.filter(state=>state.stage==='kind').map(state=>state.sourcePart.text),['Serviettes','Livraison']);
});
