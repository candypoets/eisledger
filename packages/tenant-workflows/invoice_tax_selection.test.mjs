import test from 'node:test';
import assert from 'node:assert/strict';
import {chooseInvoiceTax,invoiceTaxCandidates,sourceSupportedDomesticRegime,sourceSupportedEuGoodsRegime,nativeTaxReporting} from './invoice_tax_selection.mjs';
import {describeTaxCode} from './accounting/workflows/tax_code_context.mjs';

const taxes=[
 {id:51,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% S',active:true,templateMeaning:'Domestic purchase of services'},
 {id:35,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% EC S',active:true,templateMeaning:'Intra-community purchase of services'},
 {id:49,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:0,name:'0% S',active:true,templateMeaning:'Domestic purchase of services'},
 {id:27,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% G',active:true,templateMeaning:'Domestic purchase of goods'},
 {id:999,company_id:[2,'Other'],type_tax_use:'purchase',amount_type:'percent',amount:17,name:'17% S',active:true,templateMeaning:'Domestic purchase of services'},
];
const account={id:377,code:'613200',name:'IT services'};
const facts={tax:{value:'17.42',source:{quote:'VAT (17%) €17.42'}}};
const line={description:{value:'IT services'},basis:'net'};
const input={taxes,account,companyId:1,direction:'purchase',facts,line,company:{name:'Tenant'},sourcePart:{pages:[1],text:'Invoice from supplier. VAT (17%) €17.42.'}};

test('native catalog narrows by owner, printed positive rate, and supported account scope',()=>{
 const result=invoiceTaxCandidates(input);
 assert.deepEqual(result.candidates.map(t=>t.id),[51,35]);
 assert.equal(result.printedRate,17);
 assert.equal(result.nature,'services');
});

test('a small-equipment expense account scopes purchase taxes to goods',()=>{
 const result=invoiceTaxCandidates({...input,account:{id:427,code:'618520',name:'Small equipment'},facts:{tax:{value:'0.00',source:{quote:'VAT 0.00'}}}});
 assert.equal(result.nature,'goods');
 assert.deepEqual(result.candidates.map(tax=>tax.id),[27]);
});

test('source-supported domestic regime gives a unique native tax without Jev',async()=>{
 const result=await chooseInvoiceTax({...input,sourceRegime:'domestic'},null);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);assert.equal(result.calls,0);
});

test('a gross domestic source uses an installed price-included tax or Odoo materializes one',async()=>{
 const gross={...input,line:{...line,basis:'gross'},sourceRegime:'domestic',taxes:[
  {...taxes[0],price_include:false},{...taxes[0],id:201,name:'17% S (gross source price)',price_include:true}]};
 const selected=await chooseInvoiceTax(gross,null);
 assert.equal(selected.status,'selected');assert.equal(selected.tax_id,201);
 const missing=await chooseInvoiceTax({...gross,taxes:[{...taxes[0],price_include:false}]},{ask:async()=>{throw Error('No unsupported tax choice')} });
 assert.equal(missing.status,'selected');assert.equal(missing.tax_id,51);assert.equal(missing.calls,0);
});

test('a cited visual VAT rate narrows the tax catalog when the amount quote lacks a percentage',()=>{
 const result=invoiceTaxCandidates({...input,facts:{tax:{value:'4.08',source:{quote:'Total VAT 4.08'}}},
  taxContext:{printed_vat_rate:{value:'17 %',source:{quote:'23.99 17 % 4.08'}}}});
 assert.equal(result.printedRate,17);
 assert.deepEqual(result.candidates.map(tax=>tax.id),[51,35]);
});

test('one VAT breakdown table rate narrows taxes when extraction omitted the structured rate',()=>{
 const sourcePart={pages:[1],text:'Invoice\nTotal VAT 4.08\nVAT Details\n23.99   17 %   4.08\nTotal (VAT incl.) 28.07'};
 const result=invoiceTaxCandidates({...input,sourcePart,facts:{tax:{value:'4.08',source:{quote:'Total VAT 4.08'}}},
  taxes:[...taxes,{...taxes[0],id:52,name:'14% S',amount:14}]});
 assert.equal(result.printedRate,17);
 assert.equal(result.rateEvidence.quote,'23.99   17 %   4.08');
 assert.deepEqual(result.candidates.map(tax=>tax.id),[51,35]);
});

test('mixed VAT rates or a discount percentage do not manufacture one tax rate',()=>{
 const factsWithoutRate={tax:{value:'4.08',source:{quote:'Total VAT 4.08'}}};
 const mixed=invoiceTaxCandidates({...input,facts:factsWithoutRate,
  sourcePart:{pages:[1],text:'VAT Details\n23.99 17 % 4.08\n10.00 8 % 0.80'}});
 assert.equal(mixed.printedRate,null);
 const discount=invoiceTaxCandidates({...input,facts:factsWithoutRate,
  sourcePart:{pages:[1],text:'Discount 17 % VAT amount 4.08\nTotal VAT 4.08'}});
 assert.equal(discount.printedRate,null);
});

test('a seller-section Luxembourg VAT identifier can establish the domestic shortlist',async()=>{
 const sourcePart={pages:[1],text:'INVOICE Nexus 2050 G.I.E. 10 rue des Gaulois L-1618 Luxembourg VAT: LU35412583 BILL TO: Tenant VAT (17%) €7.26'};
 const domesticInput={...input,company:{name:'Tenant',country_id:[133,'Luxembourg']},facts:{...facts,partner:{value:'Nexus 2050 G.I.E.'}},sourcePart};
 assert.equal(sourceSupportedDomesticRegime(domesticInput)?.regime,'domestic');
 const result=await chooseInvoiceTax(domesticInput,null);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);assert.equal(result.calls,0);
 assert.equal(result.regimeEvidence.sellerVatQuote,'VAT: LU35412583');
});

test('a buyer Luxembourg VAT number does not make a German seller domestic',()=>{
 const sourcePart={pages:[1],text:'SOLD BY Amazon Deutschland TVA DE814584193 BILL TO: Tenant TVA LU26298781 TVA (17%) €7.26'};
 assert.equal(sourceSupportedDomesticRegime({...input,company:{country_id:[133,'Luxembourg']},facts:{...facts,partner:{value:'Amazon Deutschland'}},sourcePart}),null);
});
test('one native EU goods tax is selected without Jev when the invoice establishes the regime',async()=>{
 const goodsTax={id:19,company_id:[1,'Tenant'],type_tax_use:'purchase',amount_type:'percent',amount:17,
  name:'17% IC G',active:true,invoice_repartition_line_ids:[1,2]};
 const sourcePart={pages:[1],text:'Adresse de livraison: Tenant, Luxembourg. Produits expédiés à partir de : Allemagne. TVA exonéré - Livraison intracommunautaire - Article 138 Directive 2006/112/EC'};
 const taxContext={supplyKind:'goods',seller_vat:{value:'DE123456789',source:{quote:'TVA DE123456789'}},
  buyer_vat:{value:'LU12345678',source:{quote:'TVA LU12345678'}},printed_vat_rate:{value:'0 % (1)'},
  shipment_origin:{value:'Allemagne',source:{quote:'Produits expédiés à partir de : Allemagne'}},
  delivery_destination:{value:'Tenant, Luxembourg',source:{quote:'Adresse de livraison: Tenant, Luxembourg'}},
  tax_wording:{value:'TVA exonéré - Livraison intracommunautaire - Article 138 Directive 2006/112/EC',source:{quote:'TVA exonéré - Livraison intracommunautaire - Article 138 Directive 2006/112/EC'}}};
 const native={...input,taxes:[goodsTax],account:{id:340,code:'603800',name:'Other consumable supplies'},
  company:{id:1,country_id:[133,'Luxembourg'],vat:'LU12345678'},sourcePart,taxContext,
  facts:{tax:{value:'0,00',source:{quote:'TVA 0,00 €'}}},
  repartitions:[{id:1,repartition_type:'base',tag_ids:[11]},{id:2,repartition_type:'tax',tag_ids:[12]}],
  tags:[{id:11,name:'+711',nativeReportMeaning:[{path:['Intra-Community acquisitions of goods – base']}]},
   {id:12,name:'+459',nativeReportMeaning:[{path:['Total input tax','Due in respect of intra-Community acquisitions of goods']}]}]};
 assert.equal(sourceSupportedEuGoodsRegime(native)?.regime,'intra_community_goods');
 const selected=await chooseInvoiceTax(native,{ask:async()=>{throw Error('Jev should not run')}});
 assert.equal(selected.status,'selected');assert.equal(selected.tax_id,19);assert.equal(selected.calls,0);
 for(const changed of [
  {taxContext:{...taxContext,buyer_vat:{value:'LU99999999'}}},
  {taxContext:{...taxContext,printed_vat_rate:{value:'17 %'}}},
  {taxContext:{...taxContext,tax_wording:{value:'Livraison standard'}}},
  {taxes:[{...goodsTax,invoice_repartition_line_ids:[2]}],tags:[{id:12,name:'+458',nativeReportMeaning:[{path:['Domestic input tax']}]}]}
 ]){
  const result=await chooseInvoiceTax({...native,...changed},null);
  assert.notEqual(result.status,'selected');
 }
});

test('a labelled VAT identifier in a cited tax field is normalized for EU service treatment',async()=>{
 const serviceTax={...taxes[1],id:43,name:'17% IC S',invoice_repartition_line_ids:[1,2]};
 const taxContext={supplyKind:'service',seller_vat:{value:'IE VAT IE4143435AH',source:{quote:'IE VAT IE4143435AH'}},
  buyer_vat:{value:'LU VAT LU26298781',source:{quote:'LU VAT LU26298781'}},printed_vat_rate:{value:'0%',source:{quote:'Tax 0%'}},
  tax_wording:{value:'Tax to be paid on reverse charge basis',source:{quote:'Tax to be paid on reverse charge basis'}}};
 const sourcePart={pages:[1],text:'OpenAI Ireland Limited. Bill to Actino SARL. Tax 0%. Tax to be paid on reverse charge basis.'};
 const replay={...input,taxes:[serviceTax],company:{id:1,country_id:[133,'Luxembourg'],vat:'LU26298781'},
  facts:{partner:{value:'OpenAI Ireland Limited'}},sourcePart,taxContext,companyDefaultTaxId:51,
  repartitions:[{id:1,repartition_type:'base',tag_ids:[11]},{id:2,repartition_type:'tax',tag_ids:[12]}],
  tags:[{id:11,name:'+741',nativeReportMeaning:[{path:['Supply of services for which the customer is liable']}]},
   {id:12,name:'+461',nativeReportMeaning:[{path:['Total input tax','Due under reverse charge']}]}]};
 const selected=await chooseInvoiceTax(replay,{ask:async()=>{throw Error('Cited facts and native tax are decisive')} });
 assert.equal(selected.tax_id,43);assert.equal(selected.calls,0);
 assert.notEqual((await chooseInvoiceTax({...replay,taxContext:null},null)).status,'selected');
});

test('Odoo account default does not silently turn a foreign invoice into a domestic purchase',()=>{
 const result=invoiceTaxCandidates({...input,accountDefaultTaxIds:[51]});
 assert.deepEqual(result.candidates.map(t=>t.id),[51,35]);
});

test('a selected Odoo fiscal position proposes one native tax for source verification',async()=>{
 const foreignInput={...input,facts:{tax:{value:'0,00',source:{quote:'Sales tax 0,00'}}},
  sourcePart:{pages:[1],text:'Invoice from supplier. Sales tax 0,00.'},
  fiscalPositionId:5,companyDefaultTaxId:51,fiscalMappings:[{id:77,position_id:[5,'Extra-Community'],tax_src_id:[51,'17% S'],tax_dest_id:[35,'17% EC S']}]};
 const result=await chooseInvoiceTax(foreignInput,null);
 assert.equal(result.status,'needs_jev');assert.equal(result.tax_id,undefined);
 assert.deepEqual(result.candidates.map(tax=>tax.id),[35]);
 assert.equal(result.fiscalProposal.fiscalMappingId,77);assert.equal(result.calls,0);
});

test('Odoo default goods rate finds its unique native service counterpart before position mapping',async()=>{
 const foreignInput={...input,facts:{tax:{value:'0,00',source:{quote:'Sales tax 0,00'}}},
  sourcePart:{pages:[1],text:'Invoice from supplier. Sales tax 0,00.'},
  fiscalPositionId:5,companyDefaultTaxId:27,fiscalMappings:[{id:77,position_id:[5,'Extra-Community'],tax_src_id:[51,'17% S'],tax_dest_id:[35,'17% EC S']}]};
 const result=await chooseInvoiceTax(foreignInput,null);
 assert.equal(result.status,'needs_jev');assert.equal(result.fiscalProposal.baseTaxId,51);
 assert.equal(result.fiscalProposal.targetTaxId,35);
});

test('source verification may accept or reject the mapped tax',async()=>{
 const foreignInput={...input,facts:{tax:{value:'0,00',source:{quote:'Sales tax 0,00'}}},
  sourcePart:{pages:[1],text:'Invoice from supplier. Sales tax 0,00.'},
  fiscalPositionId:5,companyDefaultTaxId:51,fiscalMappings:[{id:77,position_id:[5,'Extra-Community'],tax_src_id:[51,'17% S'],tax_dest_id:[35,'17% EC S']}]};
 const answer=choice=>({ask:async()=>({answers:{choice:{choice,confidence:.9,probabilities:{[choice]:.9,AMBIGUOUS:.1}}}})});
 const accepted=await chooseInvoiceTax(foreignInput,answer('t_35'));
 assert.equal(accepted.status,'selected');assert.equal(accepted.tax_id,35);
 assert.equal(accepted.method,'odoo_fiscal_position_source_verified');
 const rejected=await chooseInvoiceTax(foreignInput,answer('AMBIGUOUS'));
 assert.equal(rejected.status,'unresolved');assert.equal(rejected.tax_id,undefined);
});

test('multiple native taxes use one Jev choice among exact shortlisted IDs',async()=>{
 let seen;
 const jev={ask:async(packet)=>{seen=packet;return {answers:{choice:{choice:'t_35',confidence:.92,probabilities:{t_35:.8,t_51:.2}}}};}};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,35);assert.equal(result.calls,1);
 assert.deepEqual(Object.keys(seen.questions.choice.criteria),['NONE','AMBIGUOUS','GROSS_NO_DEDUCTION','NO_VAT','t_51','t_35']);
});
test('native tax decision sees the regime used to narrow its candidates',async()=>{
 let seen;
 await chooseInvoiceTax({...input,taxes:[...taxes,{...taxes[1],id:43,name:'17% IC S'}],
  facts:{tax:{value:'0',source:{quote:'Tax 0%'}}},sourceRegime:'intra_community_services',companyDefaultTaxId:51},
  {ask:async packet=>{seen=packet;return {answers:{choice:{choice:'t_43',confidence:.9,
   probabilities:{t_43:.9,NONE:.04,AMBIGUOUS:.03,GROSS_NO_DEDUCTION:.03}}}};}});
 assert.equal(seen.state.sourceRegime,'intra_community_services');
 assert.deepEqual(Object.keys(seen.questions.choice.criteria),['NONE','AMBIGUOUS','GROSS_NO_DEDUCTION','NO_VAT','t_43']);
});
test('native repartitions explain eCDF effects to Jev without guessing from tax labels',async()=>{
 const ic={...taxes[1],id:43,name:'17% IC S',invoice_repartition_line_ids:[227,228,229]};
 const domestic={...taxes[0],invoice_repartition_line_ids:[271,272]};
 const repartitions=[
  {id:227,repartition_type:'base',factor_percent:100,account_id:false,tag_ids:[195]},
  {id:228,repartition_type:'tax',factor_percent:-100,account_id:[272,'VAT received'],tag_ids:[230]},
  {id:229,repartition_type:'tax',factor_percent:100,account_id:[215,'VAT recoverable'],tag_ids:[285]},
  {id:271,repartition_type:'base',factor_percent:100,account_id:false,tag_ids:[]},
  {id:272,repartition_type:'tax',factor_percent:100,account_id:[215,'VAT recoverable'],tag_ids:[277]}
 ];
 const tags=[
  {id:195,name:'+741',nativeReportMeaning:[{path:['Services customer liable','EU supplier base 17%']}]},
  {id:230,name:'-742',nativeReportMeaning:[{path:['Services customer liable','EU supplier tax 17%']}]},
  {id:285,name:'+461',nativeReportMeaning:[{path:['Input VAT','Due under reverse charge']}]},
  {id:277,name:'+458',nativeReportMeaning:[{path:['Input VAT','Invoiced by supplier']}]}
 ];
 const reporting=nativeTaxReporting(ic,{repartitions,tags});
 assert.deepEqual(reporting.map(row=>row.ecdf.map(field=>field.box)),[['+741'],['-742'],['+461']]);
 let packet;
 await chooseInvoiceTax({...input,taxes:[domestic,ic],repartitions,tags},{ask:async request=>{packet=request;return {answers:{choice:{choice:'AMBIGUOUS',confidence:.9,probabilities:{AMBIGUOUS:.9,t_51:.05,t_43:.05}}}};}});
 assert.match(packet.questions.choice.criteria.t_43,/EU supplier tax 17%/);
 assert.match(packet.questions.choice.criteria.t_51,/Invoiced by supplier/);
 assert.match(packet.state.instructions,/supplier-charged input VAT from reverse charge/);
});
test('tax context gives distinct plain-language meanings to installed reverse charge and supplier VAT',()=>{
 const installed=[
  {id:43,name:'17% IC S',invoice_repartition_line_ids:[1,2,3]},
  {id:51,name:'17% S',invoice_repartition_line_ids:[4]}
 ];
 const repartitions=[
  {id:1,repartition_type:'base',tag_ids:[11]},
  {id:2,repartition_type:'tax',tag_ids:[12]},
  {id:3,repartition_type:'tax',tag_ids:[13]},
  {id:4,repartition_type:'tax',tag_ids:[14]}
 ];
 const tags=[
  {id:11,name:'+741',nativeReportMeaning:[{path:['Section II','409 - Supply of services for which the customer is liable for the payment of VAT – base','741 - base 17%']}]},
  {id:12,name:'-742',nativeReportMeaning:[{path:['Section II','410 - Supply of services for which the customer is liable for the payment of VAT – tax','742 - tax 17%']}]},
  {id:13,name:'+461',nativeReportMeaning:[{path:['Section III','461 - Due under the reverse charge']}]},
  {id:14,name:'+458',nativeReportMeaning:[{path:['Section III','458 - Invoiced by other taxable persons']}]}
 ];
 const reverse=describeTaxCode(installed[0],{repartitions,tags});
 const supplier=describeTaxCode(installed[1],{repartitions,tags});
 assert.match(reverse.treatment,/customer account for VAT on services/);
 assert.match(reverse.explanation,/Supply of services for which the customer is liable/);
 assert.match(reverse.explanation,/\+741/);
 assert.match(supplier.treatment,/VAT invoiced by the supplier/);
 assert.match(supplier.explanation,/\+458/);
 assert.doesNotMatch(supplier.explanation,/reverse charge/);
});
test('tax choice receives cited event roles without treating organizer address as venue',async()=>{
 let seen;
 const taxContext={supplyKind:'event_admission',legalSupplierRole:'unresolved',issuer:{value:'Weezevent SAS',source:{quote:'SENDER Weezevent SAS',page:1}},organizer:{value:'Silicon Luxembourg',source:{quote:'ORGANIZER Silicon Luxembourg',page:1}},event_venue:null};
 const jev={ask:async packet=>{seen=packet;return {answers:{choice:{choice:'AMBIGUOUS',confidence:.9,probabilities:{AMBIGUOUS:.9,t_51:.05,t_35:.05}}}};}};
 const result=await chooseInvoiceTax({...input,taxContext},jev);
 assert.equal(result.status,'unresolved');
 assert.deepEqual(seen.state.taxContext,taxContext);
 assert.match(seen.state.instructions,/organizer address is not an event venue/i);
 assert.match(seen.state.instructions,/unstated venue.*alone does not force AMBIGUOUS/i);
});

test('a clear leading native tax with moderate confidence is selected and its scores retained',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'t_51',confidence:.53,probabilities:{t_51:.58,t_35:.27,AMBIGUOUS:.05,NONE:.1}}}})};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);
 assert.equal(result.decision.confidence,.53);
 assert.equal(result.decision.probability,.58);
});

test('a decisive native lead can outweigh a lower absolute score',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'t_51',confidence:.46,probabilities:{t_51:.52,AMBIGUOUS:.21,t_35:.17,t_107:.1}}}})};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);
});

test('a unique narrow native lead is selected without a margin gate',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'t_51',confidence:.6,probabilities:{t_51:.56,t_35:.42,AMBIGUOUS:.02}}}})};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);
});

test('a unique native leader is selected regardless of confidence',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'t_51',confidence:.09,probabilities:{t_51:.53,t_35:.47}}}})};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);assert.equal(result.decision.confidence,.09);
});

test('a leading NONE remains an abstention and preserves low confidence',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'NONE',confidence:.09,probabilities:{NONE:.32,AMBIGUOUS:.31,t_51:.2,t_35:.17}}}})};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'no_supported_native_tax');assert.equal(result.decision.confidence,.09);
});

test('printed zero tax amount does not force a 0% Odoo tax',()=>{
 const result=invoiceTaxCandidates({...input,facts:{tax:{value:'0,00',source:{quote:'TVA 0,00 €'}}},sourcePart:{pages:[1],text:'TVA 0,00 €'}});
 assert.deepEqual(result.candidates.map(t=>t.id),[51,35,49]);
});

test('unsupported gross disposition is rejected for a net-priced line',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'GROSS_NO_DEDUCTION',confidence:.9,probabilities:{GROSS_NO_DEDUCTION:.9,NONE:.1}}}})};
 const result=await chooseInvoiceTax(input,jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'gross_no_deduction_not_applicable');
});
test('oversized wire evidence remains an internal segmentation gap without calling Jev',async()=>{
 let called=false;
 const jev={ask:async()=>{called=true;return {answers:{choice:{choice:'AMBIGUOUS',confidence:.9,probabilities:{AMBIGUOUS:.9,t_51:.05,t_35:.05}}}};}};
 const result=await chooseInvoiceTax({...input,sourcePart:{pages:[1],text:'Invoice '+('source detail '.repeat(25000))}},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'tax_evidence_requires_segmentation');
 assert.equal(result.calls,0);assert.equal(called,false);
});

test('48 native candidates get one decision, preserving every candidate and scores',async()=>{
 const many=Array.from({length:48},(_,index)=>({...taxes[0],id:1000+index,name:`${index}% S`,amount:index,description:'VAT return meaning'}));
 let calls=0;
 const jev={ask:async packet=>{calls++;assert.equal(packet.state.taxes.length,48);assert.equal(Object.keys(packet.questions.choice.criteria).length,52);
  return {answers:{choice:{choice:'t_1017',confidence:.9,probabilities:{t_1017:.9,AMBIGUOUS:.1}}}};}};
 const result=await chooseInvoiceTax({...input,taxes:many,facts:{},sourcePart:{pages:[1],text:'Invoice without printed rate'}},jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,1017);assert.equal(result.calls,1);assert.equal(calls,1);
 assert.equal(result.decision.confidence,.9);
});

test('a narrow tax shortlist retains structured Odoo reporting context',async()=>{
 const narrow=Array.from({length:8},(_,index)=>({...taxes[0],id:1000+index,name:`17% S ${index}`,description:'VAT return meaning'}));
 let packet;
 const jev={ask:async request=>{packet=request;return {answers:{choice:{choice:'AMBIGUOUS',confidence:.9,probabilities:{AMBIGUOUS:.9}}}};}};
 const result=await chooseInvoiceTax({...input,taxes:narrow},jev);
 assert.equal(result.reason,'tax_treatment_ambiguous');assert.equal(result.calls,1);
 assert.equal(packet.state.taxes.length,8);
 assert.deepEqual(Object.keys(packet.state.taxes[0]),['id','label','direction','ratePercent','active','meaning','scope','templateReference','treatment','reporting','explanation']);
});

const rejectedVat={status:'rejected',companyId:1,rejectedVat:'LU12345678',reason:'Invalid VAT number',evidence:[{quote:'TVA LU12345678'}]};
test('rejected company VAT blocks input VAT but retains proposed treatment and rejection evidence',async()=>{
 const result=await chooseInvoiceTax({...input,sourceRegime:'domestic',companyVatEvidenceRejected:rejectedVat},null);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'company_vat_registration_requires_review');
 assert.equal(result.proposedTaxId,51);assert.equal(result.tax_id,null);assert.deepEqual(result.companyVatEvidenceRejected,rejectedVat);
});
test('rejected company VAT does not block supported domestic output VAT',async()=>{
 const sale={...input,direction:'sale',account:{id:7,code:'703300',name:'Services'},sourceRegime:'domestic',
  taxes:[{...taxes[0],type_tax_use:'sale',templateMeaning:'Domestic sale of services'}],companyVatEvidenceRejected:rejectedVat};
 const result=await chooseInvoiceTax(sale,null);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);
 const corrected=await chooseInvoiceTax({...input,sourceRegime:'domestic',companyVatEvidenceRejected:rejectedVat,company:{vat:'LU26298781'}},null);
 assert.equal(corrected.status,'selected');
});
test('gross expense without deduction continues with rejected VAT; exempt EU treatment stays under review',async()=>{
 const gross={...input,line:{...line,basis:'gross'},companyVatEvidenceRejected:rejectedVat};
 const jev={ask:async()=>({answers:{choice:{choice:'GROSS_NO_DEDUCTION',confidence:.99,probabilities:{GROSS_NO_DEDUCTION:.99,NONE:.01}}}})};
 const result=await chooseInvoiceTax(gross,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,null);
 const exempt={...input,direction:'sale',account:{id:7,code:'703300',name:'Services'},facts:{},sourcePart:{pages:[1],text:'EU services exempt'},
  taxes:[{...taxes[0],type_tax_use:'sale',amount:0,templateMeaning:'Intra-community sale of services'}],companyVatEvidenceRejected:rejectedVat};
 const native={ask:async()=>({answers:{choice:{choice:'t_51',confidence:.99,probabilities:{t_51:.99,NONE:.01}}}})};
 assert.equal((await chooseInvoiceTax(exempt,native)).reason,'company_vat_registration_requires_review');
});

test('configured simulation uses fictional VAT evidence despite rejected company field',async()=>{
 const result=await chooseInvoiceTax({...input,sourceRegime:'domestic',companyVatEvidenceRejected:rejectedVat,simulationMode:true},null);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,51);
 // A source document's claim is not runner configuration.
 const real=await chooseInvoiceTax({...input,sourceRegime:'domestic',companyVatEvidenceRejected:rejectedVat,
  sourcePart:{pages:[1],text:'TEST / SIMULATION VAT (17%) €17.42'}},null);
 assert.equal(real.reason,'company_vat_registration_requires_review');
});

test('sales service accounts narrow by supply; unknown native tax metadata remains available',()=>{
 const result=invoiceTaxCandidates({...input,direction:'sale',facts:{},account:{code:'703300'},taxes:[
  {...taxes[0],type_tax_use:'sale'}, {...taxes[3],type_tax_use:'sale'},
  {...taxes[0],id:71,type_tax_use:'sale',name:'Unclassified',templateMeaning:null}]});
 assert.equal(result.nature,'services');assert.deepEqual(result.candidates.map(t=>t.id),[51,71]);
});
test('Gemini supply kind narrows accounts with no useful PCN supply scope',()=>{
 const result=invoiceTaxCandidates({...input,facts:{},account:{code:'221312'},taxContext:{supplyKind:'goods'}});
 assert.equal(result.nature,'goods');assert.deepEqual(result.candidates.map(t=>t.id),[27]);
});
test('large menus choose one treatment family then an exact native ID; no tax disappears',async()=>{
 const many=[...Array.from({length:70},(_,i)=>({...taxes[0],id:1000+i})),
  ...Array.from({length:70},(_,i)=>({...taxes[1],id:2000+i}))];
 let calls=0;
 const jev={ask:async(packet,{node})=>{
  calls++;
  if(node==='invoice.tax.family.v1'){
   assert.equal(packet.state.families.flatMap(g=>g.taxes).length,140);
   assert.deepEqual(Object.keys(packet.questions.choice.criteria),['NONE','AMBIGUOUS','NO_VAT','supplier_vat','reverse_charge']);
   return {answers:{choice:{choice:'reverse_charge',confidence:.9,probabilities:{reverse_charge:.9,supplier_vat:.1}}}};
  }
  assert.equal(packet.state.taxes.length,70);assert.ok(packet.state.taxes.every(t=>t.id>=2000));
  return {answers:{choice:{choice:'t_2001',confidence:.9,probabilities:{t_2001:.9,AMBIGUOUS:.1}}}};
 }};
 const result=await chooseInvoiceTax({...input,taxes:many,facts:{},sourcePart:{text:'Cross-border service'}},jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_id,2001);assert.equal(result.calls,2);assert.equal(calls,2);
 assert.equal(result.treatmentDecision.choice,'reverse_charge');assert.equal(result.decision.confidence,.9);
});
test('ambiguous treatment family remains unresolved without trying individual IDs',async()=>{
 const many=Array.from({length:140},(_,i)=>({...taxes[i%2],id:1000+i}));let calls=0;
 const result=await chooseInvoiceTax({...input,taxes:many,facts:{}},{ask:async()=>{calls++;return {answers:{choice:{choice:'AMBIGUOUS',confidence:.9,probabilities:{AMBIGUOUS:.9}}}};}});
 assert.equal(result.reason,'tax_family_ambiguous');assert.equal(result.calls,1);assert.equal(calls,1);
});

test('an exact native tie remains unresolved without inventing a winner',async()=>{
 const result=await chooseInvoiceTax(input,{ask:async()=>({answers:{choice:{choice:'t_51',confidence:.9,probabilities:{t_51:.5,t_35:.5}}}})});
 assert.equal(result.reason,'tax_treatment_ambiguous');assert.equal(result.status,'unresolved');
});
test('a low-confidence leading treatment family proceeds to an exact tax ID',async()=>{
 const many=[...Array.from({length:70},(_,i)=>({...taxes[0],id:1000+i})),...Array.from({length:70},(_,i)=>({...taxes[1],id:2000+i}))];
 const result=await chooseInvoiceTax({...input,taxes:many,facts:{}},{ask:async(_packet,{node})=>({answers:{choice:node==='invoice.tax.family.v1'?
  {choice:'supplier_vat',confidence:.1,probabilities:{supplier_vat:.35,reverse_charge:.34,NONE:.16,AMBIGUOUS:.15}}:
  {choice:'t_1000',confidence:.1,probabilities:{t_1000:.35,AMBIGUOUS:.34,NONE:.31}}}})});
 assert.equal(result.tax_id,1000);assert.equal(result.calls,2);assert.equal(result.treatmentDecision.confidence,.1);
});

test('domestic geography retains taxable and exempt native options',()=>{
 const result=invoiceTaxCandidates({...input,sourceGeography:'domestic',facts:{},sourcePart:{text:'Local supply, no printed VAT rate'},taxes:[taxes[0],taxes[1],taxes[2],{...taxes[2],id:201,templateMeaning:'Exempt insurance service'}]});
 assert.deepEqual(result.candidates.map(t=>t.id),[51,49,201]);
});
test('a source-supported no-VAT outcome accepts net-labelled charges and retains scores',async()=>{
 const result=await chooseInvoiceTax({...input,facts:{},sourcePart:{text:'Exempt obligation; printed net charge 50.00'},line:{...line,basis:'net',printed_amount:{value:'50.00'}}},
  {ask:async()=>({answers:{choice:{choice:'NO_VAT',confidence:.2,probabilities:{NO_VAT:.4,NONE:.35,AMBIGUOUS:.25}}}})});
 assert.equal(result.status,'selected');assert.equal(result.tax_id,null);assert.equal(result.tax_disposition,'no_vat');assert.equal(result.decision.confidence,.2);
});
test('no-VAT cannot replace an evidenced reverse-charge obligation or printed positive VAT rate',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'NO_VAT',confidence:.9,probabilities:{NO_VAT:.9,NONE:.1}}}})};
 const base={...input,line:{...line,printed_amount:{value:'50.00'}}};
 assert.equal((await chooseInvoiceTax(base,jev)).reason,'no_vat_conflicts_with_printed_vat_rate');
 assert.equal((await chooseInvoiceTax({...base,facts:{},sourcePart:{text:'Reverse charge'},sourceRegime:'intra_community_services',taxes:[{...taxes[1],name:'17% IC S'}]},jev)).reason,'no_vat_conflicts_with_supported_reverse_charge');
});
test('oversized catalogs can choose a no-VAT accounting effect directly without a tax-ID call',async()=>{
 const many=Array.from({length:140},(_,i)=>({...taxes[i%2],id:1000+i}));let calls=0;
 const result=await chooseInvoiceTax({...input,taxes:many,facts:{},sourcePart:{text:'Exempt obligation'},line:{...line,printed_amount:{value:'50.00'}}},
  {ask:async packet=>{calls++;assert.ok(packet.questions.choice.criteria.NO_VAT);return {answers:{choice:{choice:'NO_VAT',confidence:.5,probabilities:{NO_VAT:.5,supplier_vat:.3,reverse_charge:.2}}}};}});
 assert.equal(result.tax_disposition,'no_vat');assert.equal(result.calls,1);assert.equal(calls,1);
});

test('a supported exempt charge needs no invented native tax ID when none is eligible',async()=>{
 const result=await chooseInvoiceTax({...input,taxes:[],facts:{},sourcePart:{text:'Exempt charge'},line:{...line,printed_amount:{value:'50.00'}}},
  {ask:async packet=>{assert.deepEqual(packet.state.taxes,[]);return {answers:{choice:{choice:'NO_VAT',confidence:.5,probabilities:{NO_VAT:.6,NONE:.4}}}};}});
 assert.equal(result.status,'selected');assert.equal(result.tax_disposition,'no_vat');assert.equal(result.tax_id,null);
});

test('invoice-wide VAT permits independent no-VAT statutory charges, but line VAT remains binding',async()=>{
 const charge={description:{value:'Registration duty'},basis:'net',printed_amount:{value:'26950.00'}};
 const fee={description:{value:'Professional fees'},basis:'net',printed_amount:{value:'4200.00'}};
 const jev={ask:async()=>({answers:{choice:{choice:'NO_VAT',confidence:.95,probabilities:{NO_VAT:.95,NONE:.05}}}})};
 const mixed={...input,line:charge,lines:[fee,charge],sourceRegime:'domestic'};
 const result=await chooseInvoiceTax(mixed,jev);
 assert.equal(result.status,'selected');assert.equal(result.tax_disposition,'no_vat');assert.equal(result.invoiceWideRate,true);
 assert.ok(result.candidates.some(t=>t.amount===0));assert.ok(result.candidates.some(t=>t.amount===17));
 const quoted=value=>({value,source:{quote:value}});
 assert.equal((await chooseInvoiceTax({...mixed,line:{...charge,vat_rate:quoted('17%')}},jev)).tax_id,51);
 assert.equal((await chooseInvoiceTax({...mixed,line:{...charge,vat_amount:quoted('714.00')}},jev)).reason,'no_vat_conflicts_with_printed_line_vat_amount');
});
