import {preserveInvoiceCorrectionIdentity} from './invoice_structure.mjs';
import {getEvent} from '../workflow-runtime/index.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
import {ensureAccountingCase,EVIDENCE_DEPENDENCIES,sourceDocument,stageServices} from './accounting_services.mjs';
import {currencyLookup,numericInput} from './accounting/workflows/values.mjs';
import {invoiceClientRequest} from './accounting_events.mjs';

const invoiceStructureDependencies=Object.freeze([...EVIDENCE_DEPENDENCIES,'hint.invoice']);
const sameParty=(left,right)=>String(left??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'')===
 String(right??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const reviewableRelationship=d=>d.relationship==='unresolved'&&(
 d.kind==='expense_receipt'||d.taxContext?.issuer?.value&&d.facts?.partner?.value&&sameParty(d.taxContext.issuer.value,d.facts.partner.value));
const signedDiscount=discount=>discount.amount.value.trim().startsWith('-')?discount.amount:{...discount.amount,value:'-'+discount.amount.value.trim().replace(/^\+/,''),source:{...discount.amount.source,printedValue:discount.amount.value,signBasis:'explicit source discount'}};
const sameDiscountAmount=(left,right)=>{
 try{return numericInput(left)===numericInput(right)||numericInput(left)===numericInput('-'+String(right).trim().replace(/^[+-]/,''));}catch{return false;}
};
export function mergeStructuredDiscountLines(sourceLines,discounts){
 const lines=sourceLines.map(line=>({...line}));
 for(const discount of discounts){
  const amount=signedDiscount(discount);
  const existing=lines.findIndex(line=>!line.discount&&line.description&&sameParty(line.description.value,discount.description.value)&&line.printed_amount&&sameDiscountAmount(line.printed_amount.value,discount.amount.value));
  const value={description:discount.description,quantity:null,unit_price:null,printed_amount:amount,basis:discount.basis,amountOnly:true,quantityInput:1,unitPriceInput:numericInput(amount.value),discount:true};
  if(existing>=0)lines[existing]={...lines[existing],...value};else lines.push(value);
 }
 return lines;
}

function currentCurrencyHints(ctx,reference){
 const runId=ctx.services.runId;
 if(!runId||!reference)return [];
 const escaped=reference.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
 const referencePattern=new RegExp(`(^|[^\\p{L}\\p{N}])${escaped}(?![\\p{L}\\p{N}])`,'iu');
 return ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='hint.invoice' AND bucket='finalized' AND json_extract(tags,'$.run_id')=? ORDER BY rowid",runId).flatMap(row=>{
  const {hint,source}=JSON.parse(row.content);
  const message=source?.mailEventId&&getEvent(ctx.registry,source.mailEventId)?.content?.message;
  const quote=hint?.quote;
  if(hint?.kind!=='invoice'||!message||typeof quote!=='string'||!`${message.subject??''}\n${message.body??''}`.includes(quote))return [];
  const range=reference.match(/^0*(\d{1,6})$/);
  const inRange=range&&[...quote.matchAll(/(^|[^\d])(\d{1,6})\s*[-–—]\s*(\d{1,6})(?!\d)/g)].some(match=>{
   const lower=Number(match[2]),upper=Number(match[3]);
   return upper>=lower&&upper-lower<=50&&Number(range[1])>=lower&&Number(range[1])<=upper;
  });
  if(!referencePattern.test(quote)&&!inRange)return [];
  if(!/\b(currency|currencies|in|are|is|use|uses|used|denominated)\b|:/i.test(quote))return [];
  const codes=[...new Set(quote.match(/\b[A-Z]{3}\b/g)??[])];
  return codes.length===1?[{eventId:row.id,source,quote,code:codes[0]}]:[];
 });
}

export async function interpretStructuredInvoicePages(ctx,document,company,request,options={}){
 // Gemini reads all original pages together and owns both visual page grouping
 // and structured extraction. Jev begins after this adapter, with the bounded
 // account and tax decisions for each admitted invoice.
 return ctx.services.interpretInvoiceStructure({document,company,request,...options});
}

export async function assessInvoiceStructure(ctx){
 const pendingCompany=ctx.registry.get("SELECT id FROM domain_events WHERE root_id=? AND kind='hint.company' AND (bucket='ready' OR claim IS NOT NULL) LIMIT 1",ctx.event.rootId);
 if(pendingCompany)ctx.park('awaiting_company_hint',{owner:'internal_workflow'});
 const source=ctx.registry.extraction(ctx.event.content.sourceId);
 if(!source||source.source_hash!==ctx.event.content.sourceHash)ctx.fail('invoice_structure_source_unavailable');
 const document={id:source.document_id,text:source.text,sourceSha256:source.source_hash,textSha256:source.text_hash,sourcePath:source.provenance.sourcePath,extraction:source.provenance.extractionContext};
 const [company]=await ctx.services.rpc('res.company','read',[[ctx.registry.identity.companyId],['name','vat','company_registry']]);
 const documents=await interpretStructuredInvoicePages(ctx,document,company,invoiceClientRequest(ctx));
 if(!documents.length){
  if(ctx.event.content.fromExtraction)ctx.fail('no_invoice_obligation_in_source',{owner:'internal_review'});
  ctx.enqueue('document.classified',{documentId:document.id,sourceId:source.id,classification:ctx.event.content.classification});
  ctx.finalize();return;
 }
 // Persist the visual assessment before using it. Each resulting obligation
 // owns its own source boundary and ordinary recoverable accounting stages.
 ctx.enqueue('invoice.structure_assessed',{documentId:document.id,sourceId:source.id,sourceHash:source.source_hash,documents});
 if(ctx.event.content.fromExtraction){
  await dispatchStructuredInvoices(ctx,documents,document);
 }else{
  const classification={...ctx.event.content.classification,kind:'invoice',category:'purchase_invoices',scope:'tenant',companyRole:'buyer',reason:null,completeness:documents.length===1?'single':'decomposed',visualVerification:true};
  // Relationship is enforced for each business obligation below, not inferred
  // for another invoice merely because it shares a file.
  if(!documents.some(d=>['buyer','seller'].includes(d.relationship)||reviewableRelationship(d)))ctx.park('invoice_structure_relationship_unresolved',{owner:'internal_review',documents});
  ctx.enqueue('document.classified',{documentId:document.id,sourceId:source.id,classification,invoiceStructures:documents});
 }
 ctx.finalize();
}
export async function dispatchStructuredInvoices(ctx,documents,primary,{indexOffset=0,structureRevision=0}={}){
 const services=stageServices(ctx,'structure-admission');
 for(const [localIndex,d] of documents.entries()){
  const index=localIndex+indexOffset;
  const caseId=`accounting:invoice:${hash([primary.sourceSha256,index])}`;
  ensureAccountingCase(ctx.registry,{kind:'invoice',caseId,sourceIds:[primary.id],intakeCaseId:primary.intakeCaseId??ctx.event.caseId});
  if(d.posting_status&&d.posting_status!=='eligible'){
   ctx.enqueue('invoice.structure_blocked',{documentId:primary.id,sourceHash:primary.sourceSha256,index,reference:d.facts.reference?.value??null,partner:d.facts.partner?.value??null,missing:[],issues:[d.posting_reason],postingStatus:d.posting_status,sourceContext:d.context??[]},{caseId,dependencies:invoiceStructureDependencies});continue;
  }
  const missing=['partner','reference','date','currency','total'].filter(k=>!d.facts[k]);
  // Preserve an unresolved tenant relationship as reviewable evidence. Jev
  // cannot select accounting treatment until the relationship is supported.
  const reviewRelationship=reviewableRelationship(d);
  if(!d.complete||missing.length||!d.lines.length||!(['buyer','seller'].includes(d.relationship)||reviewRelationship)){
   ctx.enqueue('invoice.structure_blocked',{documentId:primary.id,sourceHash:primary.sourceSha256,index,missing,issues:d.issues,relationship:d.relationship,reference:d.facts.reference?.value??null,partner:d.facts.partner?.value??null},{caseId,dependencies:invoiceStructureDependencies});continue;
  }
  const currency=currencyLookup(d.facts.currency.value);
  const currencies=await services.rpc('res.currency','search_read',[[[currency.field,'=',currency.value]]],{fields:['name'],limit:2,context:{active_test:false}});
  if(currencies.length!==1){ctx.enqueue('invoice.structure_blocked',{documentId:primary.id,sourceHash:primary.sourceSha256,index,missing:['currency'],issues:['currency_not_configured_in_odoo'],reference:d.facts.reference?.value??null,partner:d.facts.partner?.value??null},{caseId,dependencies:invoiceStructureDependencies});continue;}
  // Gemini may expose the same printed discount as both a line and a separate
  // discount object. Merge only an exact source-backed description/amount pair;
  // otherwise retain both economic rows for Odoo verification.
  const lines=mergeStructuredDiscountLines(d.lines,d.discounts);
  const direction=d.relationship==='seller'?'sale':'purchase',prefix=d.kind==='credit_note'?'credit_note':'invoice';
  const moveType=direction==='purchase'?(prefix==='credit_note'?'in_refund':'in_invoice'):(prefix==='credit_note'?'out_refund':'out_invoice');
  const embedded=primary.extraction?.embedded?.text;
  const embeddedPages=embedded?.split('\f');
  const fullSource=embedded?.trim()?(d.pages.length===primary.extraction?.pageCount?embedded:
    embeddedPages.length>=primary.extraction.pageCount?d.pages.map(page=>embeddedPages[page-1]).join('\f'):
    d.pages.map(page=>primary.extraction.ocr?.[page-1]?.text??'').join('\n\n')):'';
  const sourcePart={pages:d.pages,economicKind:d.kind,relationshipEvidence:d.relationship_evidence,text:(fullSource?fullSource+'\n\nVerified visual excerpts:\n':'')+[...new Set([...Object.values(d.facts),...d.lines.flatMap(line=>[line.description,line.quantity,line.unit_price,line.printed_amount,line.vat_rate,line.vat_amount]),...d.discounts.flatMap(discount=>[discount.description,discount.amount]),...(d.context??[]),...Object.values(d.taxContext??{})].filter(fact=>Number.isInteger(fact?.source?.page)).map(fact=>`[Source page ${fact.source.page}]\n${fact.source.quote}`))].join('\n\n')};
  const eventId=structureRevision?`${caseId}:structure-correction:${structureRevision}`:caseId;
  if(!getEvent(ctx.registry,eventId))ctx.enqueue(`${prefix}.extracted`,{documentId:primary.id,sourceHash:primary.sourceSha256,facts:d.facts,lines,posting_status:d.posting_status??'eligible',taxContext:d.taxContext??null,invoiceContext:d.context??[],direction,moveType,currencyId:currencies[0].id,relationshipUnresolved:reviewRelationship,sourcePart,structureIndex:index,structureRevision},{id:eventId,caseId,dependencies:[...EVIDENCE_DEPENDENCIES,'hint.company','hint.company_researched'],
   ...(d.facts.currency?.source?.evidenceKind==='client_clarification'?{tags:{run_id:ctx.services.runId,resolved_event_id:ctx.event.id,unblocked_by:d.facts.currency.source.hintEventIds.map(eventId=>({eventId}))}}:{})});
 }
}

export async function correctInvoiceStructure(ctx){
 const {documentId,sourceHash,reference,pages,structureIndex,structureRevision,expected,odoo}=ctx.event.content;
 if(structureRevision!==1||!reference||!Array.isArray(pages)||!pages.length)ctx.fail('invoice_structure_correction_invalid',{owner:'internal_workflow'});
 const primary=sourceDocument(ctx);
 if(primary.id!==documentId||primary.sourceSha256!==sourceHash)ctx.fail('invoice_structure_source_unavailable',{owner:'internal_workflow'});
 const services=stageServices(ctx,'structure-correction');
 const [company]=await services.rpc('res.company','read',[[ctx.registry.identity.companyId],['name','vat','company_registry']]);
 const correction={reference,expected,odoo,instructions:'Correct only the invoice line structure that caused Odoo totals or source-line verification to disagree. Preserve source-backed identity facts. Do not select accounts or taxes and do not calculate replacement amounts.'};
 const documents=await interpretStructuredInvoicePages(ctx,primary,company,invoiceClientRequest(ctx),{pageGroup:pages,correction});
 const matches=documents.filter(d=>d.facts?.reference?.value===reference&&d.pages?.every(page=>pages.includes(page)));
 if(matches.length!==1)ctx.fail('invoice_structure_correction_unresolved',{owner:'internal_review',reference,pages,documents});
 const parent=getEvent(ctx.registry,ctx.event.parentId)?.content??{};
 const corrected=preserveInvoiceCorrectionIdentity(matches[0],{...parent,...expected,kind:parent.sourcePart?.economicKind,taxContext:parent.taxContext,direction:expected.direction??parent.direction});
 services.save('invoice-correction-identity.json',{originalDirection:expected.direction??parent.direction,modelRelationship:matches[0].relationship,retainedRelationship:corrected.relationship});
 if(!corrected.complete||!corrected.lines?.length)ctx.fail('invoice_structure_correction_unresolved',{owner:'internal_review',reference,pages,issues:corrected.issues});
 ctx.enqueue('invoice.structure_corrected',{documentId,sourceHash,reference,pages,structureIndex,structureRevision,documents:[corrected],odoo});
 await dispatchStructuredInvoices(ctx,[corrected],primary,{indexOffset:structureIndex,structureRevision});
 ctx.finalize();
}
export async function invoiceStructureBlocked(ctx){
 const {missing,reference,partner,issues,documentId,sourceHash,index,postingStatus}=ctx.event.content;
 if(postingStatus){
  if(postingStatus==='proforma')ctx.park('final_invoice_required',{owner:'client',request:`Please send the final invoice replacing pro forma ${reference??''}${partner?` from ${partner}`:''}.`,...ctx.event.content});
  ctx.park('invoice_not_admitted_to_requested_bookkeeping',{owner:'internal_review',...ctx.event.content});
 }
 if(missing?.length!==1||missing[0]!=='currency'||issues?.includes('currency_not_configured_in_odoo')||!reference)
  ctx.fail('invoice_source_structure_unresolved',{owner:'internal_review',...ctx.event.content});
 const assessment=ctx.registry.all("SELECT content FROM domain_events WHERE kind='invoice.structure_assessed' AND bucket='finalized' AND json_extract(content,'$.documentId')=? ORDER BY rowid DESC",documentId)
  .map(row=>JSON.parse(row.content)).find(item=>(!sourceHash||item.sourceHash===sourceHash)&&item.documents?.[index]?.facts?.reference?.value===reference);
 const original=assessment?.documents?.[index];
 if(!original||original.facts?.reference?.value!==reference||original.facts.currency)
  ctx.fail('invoice_structure_assessment_unavailable',{owner:'internal_workflow'});
 if(!original.complete||!original.lines?.length||!['buyer','seller'].includes(original.relationship))
  ctx.fail('invoice_source_structure_unresolved',{owner:'internal_review',...ctx.event.content});
 const hints=currentCurrencyHints(ctx,reference);
 const codes=[...new Set(hints.map(h=>h.code))];
 if(codes.length===1){
  const services=stageServices(ctx,'currency-clarification');
  const currencies=await services.rpc('res.currency','search_read',[[['name','=',codes[0]]]],{fields:['name'],limit:2,context:{active_test:false}});
  if(currencies.length===1){
   const used=hints.filter(h=>h.code===codes[0]);
   const source={evidenceKind:'client_clarification',quote:used[0].quote,mailEventId:used[0].source.mailEventId,messageId:used[0].source.messageId??null,hintEventIds:used.map(h=>h.eventId)};
   const extraction=ctx.registry.extraction(assessment.sourceId);
   if(!extraction||extraction.source_hash!==assessment.sourceHash)ctx.fail('invoice_structure_source_unavailable',{owner:'internal_workflow'});
   const document={id:documentId,sourceSha256:assessment.sourceHash,extraction:extraction.provenance.extractionContext};
   await dispatchStructuredInvoices(ctx,[{...original,facts:{...original.facts,currency:{value:codes[0],source}}}],document,{indexOffset:index});
   ctx.finalize();return;
  }
 }
 ctx.park('invoice_currency_required',{owner:'client',request:`Please confirm the currency for invoice ${reference}${partner?` from ${partner}`:''}. The invoice shows an amount without a currency; please include the invoice reference and three-letter currency code in your reply.`,documentId,index,reference,partner,missing:['currency']});
}
export const invoiceStructureCatalog={
 'invoice.structure_requested':{handler:assessInvoiceStructure,version:'3'},
 'invoice.structure_assessed':{terminal:true},
 'invoice.structure_correction_requested':{handler:correctInvoiceStructure,version:'1'},
 'invoice.structure_corrected':{terminal:true},
 'invoice.structure_blocked':{handler:invoiceStructureBlocked,version:'2'},
 'invoice.page_boundaries_assessed':{terminal:true},
 'invoice.page_boundaries_fallback':{terminal:true},
};
