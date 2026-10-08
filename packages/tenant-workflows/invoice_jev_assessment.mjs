import {askDecision} from './accounting/workflows/decision_packet.mjs';
import {interpretationPassages} from './account_interpreter.mjs';
import {validateInvoiceAssessment} from './invoice_assessment_interpreter.mjs';
import {chooseInvoiceLineTreatment} from './invoice_treatment_hierarchy.mjs';
import {invoiceAccountContext} from './invoice_account_context.mjs';
const compact=value=>String(value??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');

export function invoiceTenantIdentity(input){
 if(!['purchase','sale'].includes(input.transaction?.direction)||input.transaction?.relationshipUnresolved)return null;
 const role=input.transaction?.direction==='purchase'?'buyer':'issuer';
 const identityName=input.taxContext?.[role],identityVat=input.taxContext?.[role==='buyer'?'buyer_vat':'seller_vat'];
 const statedVat=String(identityVat?.value??'').replace(/\s/g,'');
 const nameQuote=identityName?.source?.quote,vatQuote=identityVat?.source?.quote;
 return identityName?.value&&/^LU\d{8}$/.test(statedVat)&&
  compact(identityName.value)===compact(input.company?.name)&&nameQuote&&vatQuote&&
  input.primaryInvoice.text.includes(nameQuote)&&input.primaryInvoice.text.includes(vatQuote)&&
  Number.isInteger(identityName.source?.page)&&identityName.source.page>0&&identityName.source.page===identityVat.source?.page?{
   name:identityName.value,vat:statedVat,role:role==='buyer'?'buyer':'seller',name_quote:nameQuote,vat_quote:vatQuote,
   rationale:'The source names the tenant in its transaction role and prints its Luxembourg VAT number.',evidence:[{document_id:input.primaryInvoice.id,quote:nameQuote},{document_id:input.primaryInvoice.id,quote:vatQuote}],
  }:null;
}

export async function selectInvoicePartner(input,jev){
 const candidates=input.partners??[];
 if(!candidates.length)return {status:'selected',choice:'NEW',method:'no_native_candidate'};
 const vat=input.taxContext?.[input.transaction.direction==='purchase'?'seller_vat':'buyer_vat'];
 const sourceVat=vat?.source?.quote&&compact(vat.source.quote).includes(compact(vat.value))?compact(vat.value):null;
 const sameVat=sourceVat?candidates.filter(partner=>compact(partner.vat)===sourceVat):[];
 if(sameVat.length===1)return {status:'selected',choice:sameVat[0].id,method:'source_native_vat'};
 const exact=candidates.filter(partner=>compact(partner.name)===compact(input.facts.partner?.value));
 if(exact.length===1&&(!sourceVat||!exact[0].vat||compact(exact[0].vat)===sourceVat))return {status:'selected',choice:exact[0].id,method:'normalized_exact_identity'};
 const packet={state:{direction:input.transaction.direction,party:input.facts.partner,taxContext:input.taxContext,companyId:input.companyId,candidates},questions:{partner:{type:'choice',
  instructions:'Identify the legal invoice counterparty from the source-cited issuer/buyer roles and VAT identifiers. Select a supplied Odoo partner when its identity matches, including supported spelling, punctuation or commercial-name variants. A ticket distributor and rail operator are not automatically the same company. Existing name similarity alone does not authorize a merge. Prefer the tenant company record over a shared record when both represent the same evidenced party. NEW if none represents this counterparty. NONE or AMBIGUOUS only for missing or conflicting identity. Do not decide account, tax or amounts.',
  criteria:{...Object.fromEntries(candidates.map(partner=>['p_'+partner.id,JSON.stringify(partner)])),NEW:'No supplied native partner represents the evidenced counterparty',NONE:'No supported counterparty identity',AMBIGUOUS:'Conflicting identity prevents selecting a partner'}}}};
 const decision=(await askDecision(jev,packet,{node:'invoice.partner.v1',maxBytes:30000})).partner;
 if(['NONE','AMBIGUOUS'].includes(decision.choice))return {status:'unresolved',reason:'partner_candidate_unresolved',decision};
 return {status:'selected',choice:decision.choice==='NEW'?'NEW':Number(decision.choice.slice(2)),method:'jev_party_identity',decision};
}

// The visual structure has already established the invoice boundary and its
// relationship to the tenant. Jev decides the account hierarchy and native tax
// for each charge. If any decision remains unresolved, the caller retains an
// explicit review result instead of posting a partial decision.
export async function tryJevInvoiceAssessment(input,jev,{onDecision=()=>{}}={}){
 if(input.taxContext?.taxBaseKind==='special_basis'){
  onDecision({status:'fallback',stage:'tax',reason:'tax_base_requires_native_representation',
   taxWording:input.taxContext.tax_wording??null,
   detail:'The source specifies a taxable basis distinct from the line price. Resolve its native representation; applying an ordinary rate to this whole line would not implement that treatment.'});
  return null;
 }
 if(!jev||input.transaction?.relationshipUnresolved||!['purchase','sale'].includes(input.transaction?.direction)||
  !input.sourcePart?.pages?.length||!input.primaryInvoice?.text||!input.lines?.length){onDecision({status:'fallback',stage:'preflight',reason:'required_invoice_context_missing'});return null;}
 const passages=interpretationPassages(input);
 const primary=passages.filter(p=>p.document_id===input.primaryInvoice.id);
 if(!primary.length){onDecision({status:'fallback',stage:'preflight',reason:'source_passage_missing'});return null;}
 const cite=quote=>{
  const value=String(quote??'').trim();
  const passage=primary.find(p=>value&&p.quote.includes(value))??primary[0];
  return [{document_id:passage.document_id,passage_id:passage.id}];
 };
 const partner=await selectInvoicePartner(input,jev);
 if(partner.method==='jev_party_identity'||partner.status!=='selected')onDecision({stage:'partner',...partner});
 if(partner.status!=='selected')return null;
 const tenantIdentity=invoiceTenantIdentity(input);
 if(tenantIdentity)tenantIdentity.evidence=cite(tenantIdentity.name_quote);
 const statedVat=tenantIdentity?.vat;
 if(input.company?.vat&&tenantIdentity&&String(input.company.vat).replace(/\s/g,'')!==statedVat){onDecision({status:'fallback',stage:'identity',reason:'tenant_vat_conflict'});return null;}
 const simulatedVat=input.simulationMode===true&&input.companyVatEvidenceRejected&&
  compact(input.companyVatEvidenceRejected.name)===compact(input.company?.name)?input.companyVatEvidenceRejected.rejectedVat:null;
 const decisionVat=statedVat??simulatedVat;
 const company=decisionVat&&!input.company?.vat&&(!input.companyVatEvidenceRejected||input.simulationMode===true)?
  {...input.company,vat:decisionVat,...(input.companyVatEvidenceRejected?{vatEvidenceSource:'simulation_source'}:{})}:input.company;
 const discountLines=input.lines.filter(line=>line.discount);
 // A bare invoice-level discount has no supported charge allocation. Use the
 // localization's explicitly unallocated purchase-discount account, if present.
 const discountAccount=input.transaction.direction==='purchase'?input.accounts.find(a=>
  /^609900$/.test(String(a.code))&&/unallocated\s+RDR/i.test(a.name)):null;
 if(discountLines.length&&!discountAccount){onDecision({status:'fallback',stage:'discount',reason:'discount_account_missing'});return null;}
 const results=[];
 for(const line of input.lines){
  if(line.discount)continue;
  const accountContext=invoiceAccountContext(input,line);
  const treatment=await chooseInvoiceLineTreatment({
   ...input,company,companyId:input.companyId,direction:input.transaction.direction,line,
   sourcePart:input.sourcePart,clientRequest:input.clientRequest,
   accountSourcePart:accountContext.sourcePart,accountInvoiceEvidence:accountContext.invoiceEvidence,
   accountDefaultTaxIds:[],
  },jev);
  onDecision({line_index:line.line_index,...treatment});
  if(treatment.status!=='selected')return null;
  results.push({line,treatment});
 }
 if(!results.length){onDecision({status:'fallback',stage:'lines',reason:'no_charge_lines'});return null;}
 const selectedTaxes=new Set(results.map(r=>`${r.treatment.tax_disposition}:${r.treatment.tax_id}`));
 if(discountLines.length&&selectedTaxes.size!==1){onDecision({status:'fallback',stage:'discount',reason:'mixed_charge_tax_for_unallocated_discount'});return null;}
 const lines=input.lines.map(line=>{
  const charge=results.find(r=>r.line===line);
  const tax=charge?.treatment??results[0].treatment;
  const sourceQuote=line.description?.source?.quote??line.description?.value;
  return {
   line_index:line.line_index,decision:'selected',
   account_id:charge?.treatment.account_id??discountAccount.id,
   tax_id:tax.tax_id,tax_disposition:tax.tax_disposition,
   discount_scope:line.discount?'invoice_level':null,
   adjusts_line_index:null,link_quote:null,
   rationale:charge?`Jev selected PCN ${charge.treatment.account.code} through the account hierarchy; ${tax.tax.method??'native'} selected its configured tax treatment.`:
    'The source labels this as an invoice-level discount; the configured discount account and the uniform charge tax apply.',
   evidence:cite(sourceQuote),blocker:null,
  };
 });
 const evidence=cite(input.facts.partner?.source?.quote??input.facts.partner?.value);
 const response={
  company_relationship:{status:'supported',rationale:'The visual invoice structure identified this business obligation for the tenant.',request:null,evidence:cite(input.facts.description?.source?.quote)},
  tenant_identity:tenantIdentity,
  partner:{choice:partner.choice,rationale:'The source counterparty matches the selected Odoo partner, or no exact partner exists.',evidence},
  lines,
 };
 return {...validateInvoiceAssessment(response,input),method:'jev_account_tax_hierarchy',jevSelections:results.map(r=>({line_index:r.line.line_index,...r.treatment}))};
}
