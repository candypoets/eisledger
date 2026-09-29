import {interpretationPassages} from './account_interpreter.mjs';
import {validateInvoiceAssessment} from './invoice_assessment_interpreter.mjs';
import {chooseInvoiceLineTreatment} from './invoice_treatment_hierarchy.mjs';
const compact=value=>String(value??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');

// The visual structure has already established the invoice boundary and its
// relationship to the tenant. Jev decides the account hierarchy and native tax
// for each charge. If any decision needs broader interpretation, the caller
// hands the complete invoice to the visual assessor instead of posting a
// partial Jev result.
export async function tryJevInvoiceAssessment(input,jev,{onDecision=()=>{}}={}){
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
 const exactPartners=input.partners.filter(p=>p.name===input.facts.partner?.value);
 if(exactPartners.length>1||input.partners.length&&!exactPartners.length){onDecision({status:'fallback',stage:'preflight',reason:'partner_candidate_unresolved'});return null;}
 const role=input.transaction.direction==='purchase'?'buyer':'issuer';
 const identityName=input.taxContext?.[role],identityVat=input.taxContext?.[role==='buyer'?'buyer_vat':'seller_vat'];
 const statedVat=String(identityVat?.value??'').replace(/\s/g,'');
 const nameQuote=identityName?.source?.quote,vatQuote=identityVat?.source?.quote;
 const tenantIdentity=identityName?.value&&/^LU\d{8}$/.test(statedVat)&&
  compact(identityName.value)===compact(input.company?.name)&&nameQuote&&vatQuote&&
  input.primaryInvoice.text.includes(nameQuote)&&input.primaryInvoice.text.includes(vatQuote)&&
  identityName.source?.page===identityVat.source?.page?{
   name:identityName.value,vat:statedVat,role:role==='buyer'?'buyer':'seller',name_quote:nameQuote,vat_quote:vatQuote,
   rationale:'The source names the tenant in its transaction role and prints its Luxembourg VAT number.',evidence:cite(nameQuote),
  }:null;
 if(input.company?.vat&&tenantIdentity&&String(input.company.vat).replace(/\s/g,'')!==statedVat){onDecision({status:'fallback',stage:'identity',reason:'tenant_vat_conflict'});return null;}
 const company=tenantIdentity&&!input.company?.vat?{...input.company,vat:statedVat}:input.company;
 const discountLines=input.lines.filter(line=>line.discount);
 // A bare invoice-level discount has no supported charge allocation. Use the
 // localization's explicitly unallocated purchase-discount account, if present.
 const discountAccount=input.transaction.direction==='purchase'?input.accounts.find(a=>
  /^609900$/.test(String(a.code))&&/unallocated\s+RDR/i.test(a.name)):null;
 if(discountLines.length&&!discountAccount){onDecision({status:'fallback',stage:'discount',reason:'discount_account_missing'});return null;}
 const results=[];
 for(const line of input.lines){
  if(line.discount)continue;
  const treatment=await chooseInvoiceLineTreatment({
   ...input,company,companyId:input.companyId,direction:input.transaction.direction,line,
   sourcePart:input.sourcePart,clientRequest:input.clientRequest,
   accountSourcePart:{pages:[line.description?.source?.page].filter(Number.isInteger),text:line.description?.source?.quote??''},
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
  partner:{choice:exactPartners[0]?.id??'NEW',rationale:'The source counterparty matches the selected Odoo partner, or no exact partner exists.',evidence},
  lines,
 };
 return {...validateInvoiceAssessment(response,input),method:'jev_account_tax_hierarchy',jevSelections:results.map(r=>({line_index:r.line.line_index,...r.treatment}))};
}
