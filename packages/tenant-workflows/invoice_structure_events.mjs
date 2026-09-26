import {getEvent} from '../workflow-runtime/index.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
import {ensureAccountingCase,EVIDENCE_DEPENDENCIES,sourceDocument,stageServices} from './accounting_services.mjs';
import {currencyLookup,numericInput} from './accounting/workflows/values.mjs';
import {invoiceClientRequest} from './accounting_events.mjs';
import {assessInvoicePageBoundaries} from './invoice_page_boundaries.mjs';

function groupText(extraction,pages){
 const embedded=extraction?.embedded?.text?.split('\f');
 const content=embedded?.length>=extraction.pageCount?embedded:extraction?.ocr?.map(p=>p.text);
 return pages.map(page=>`[Original PDF page ${page}]\n${content?.[page-1]??''}`).join('\n\n');
}

export async function interpretStructuredInvoicePages(ctx,document,company,request){
 let whole=null,wholeError=null;
 try{
  whole=await ctx.services.interpretInvoiceStructure({document,company,request});
  if(whole.length&&whole.every(d=>d.complete))return whole;
 }catch(error){wholeError=error;}
 let boundaries;
 try{boundaries=await assessInvoicePageBoundaries(document.extraction,{ask:(packet,options)=>ctx.ask(packet,options)});}
 catch(error){boundaries={groups:null,reason:'jev_error',error:error.message};}
 if(boundaries.reason!=='ocr_or_jev_unavailable')ctx.enqueue('invoice.page_boundaries_assessed',{documentId:document.id,sourceHash:document.sourceSha256,...boundaries});
 if(!boundaries.groups||boundaries.groups.length<2){if(wholeError)throw wholeError;return whole;}
 try{
  const documents=[];
  for(const pageGroup of boundaries.groups){
   const part=await ctx.services.interpretInvoiceStructure({document:{...document,text:groupText(document.extraction,pageGroup)},company,request,pageGroup});
   if(!part.length||part.some(d=>!d.complete))throw Error('Jev page group did not yield a complete invoice');
   documents.push(...part);
  }
  return documents;
 }catch(error){
  ctx.enqueue('invoice.page_boundaries_fallback',{documentId:document.id,sourceHash:document.sourceSha256,reason:error.message});
  if(wholeError)throw wholeError;
  return whole;
 }
}

export async function assessInvoiceStructure(ctx){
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
  if(!documents.some(d=>['buyer','seller'].includes(d.relationship)||d.kind==='expense_receipt'&&d.relationship==='unresolved'))ctx.fail('invoice_structure_relationship_unresolved',{owner:'internal_review',documents});
  ctx.enqueue('document.classified',{documentId:document.id,sourceId:source.id,classification,invoiceStructures:documents});
 }
 ctx.finalize();
}
export async function dispatchStructuredInvoices(ctx,documents,primary){
 const services=stageServices(ctx,'structure-admission');
 for(const [index,d] of documents.entries()){
  const missing=['partner','reference','date','currency','total'].filter(k=>!d.facts[k]);
  const caseId=`accounting:invoice:${hash([primary.sourceSha256,index])}`;
  ensureAccountingCase(ctx.registry,{kind:'invoice',caseId,sourceIds:[primary.id],intakeCaseId:primary.intakeCaseId??ctx.event.caseId});
  const reviewRelationship=d.kind==='expense_receipt'&&d.relationship==='unresolved';
  if(!d.complete||missing.length||!d.lines.length||!(['buyer','seller'].includes(d.relationship)||reviewRelationship)){
   ctx.enqueue('invoice.structure_blocked',{documentId:primary.id,index,missing,issues:d.issues,relationship:d.relationship},{caseId});continue;
  }
  const currency=currencyLookup(d.facts.currency.value);
  const currencies=await services.rpc('res.currency','search_read',[[[currency.field,'=',currency.value]]],{fields:['name'],limit:2,context:{active_test:false}});
  if(currencies.length!==1){ctx.enqueue('invoice.structure_blocked',{documentId:primary.id,index,missing:['currency']},{caseId});continue;}
  const lines=[...d.lines];
  for(const discount of d.discounts){
   // A positively displayed DISCOUNT is a reduction, not a charge. This is
   // lexical sign representation of the labelled source fact, not a computed
   // discount/net value. Keep its original literal with the source quotation.
   const amount=discount.amount.value.trim().startsWith('-')?discount.amount:{...discount.amount,value:'-'+discount.amount.value.trim().replace(/^\+/,''),source:{...discount.amount.source,printedValue:discount.amount.value,signBasis:'explicit source discount'}};
   lines.push({description:discount.description,quantity:null,unit_price:null,printed_amount:amount,basis:discount.basis,amountOnly:true,quantityInput:1,unitPriceInput:numericInput(amount.value),discount:true});
  }
  const direction=d.relationship==='seller'?'sale':'purchase',prefix=d.kind==='credit_note'?'credit_note':'invoice';
  const moveType=direction==='purchase'?(prefix==='credit_note'?'in_refund':'in_invoice'):(prefix==='credit_note'?'out_refund':'out_invoice');
  const embedded=primary.extraction?.embedded?.text;
  const embeddedPages=embedded?.split('\f');
  const fullSource=embedded?.trim()?(documents.length===1?embedded:
    embeddedPages.length>=primary.extraction.pageCount?d.pages.map(page=>embeddedPages[page-1]).join('\f'):
    d.pages.map(page=>primary.extraction.ocr?.[page-1]?.text??'').join('\n\n')):'';
  const sourcePart={pages:d.pages,economicKind:d.kind,relationshipEvidence:d.relationship_evidence,text:(fullSource?fullSource+'\n\nVerified visual excerpts:\n':'')+[...new Set([...Object.values(d.facts),...d.lines.flatMap(line=>[line.description,line.quantity,line.unit_price,line.printed_amount]),...d.discounts.flatMap(discount=>[discount.description,discount.amount]),...(d.context??[])].filter(Boolean).map(fact=>`[Source page ${fact.source.page}]\n${fact.source.quote}`))].join('\n\n')};
  if(!getEvent(ctx.registry,caseId))ctx.enqueue(`${prefix}.extracted`,{documentId:primary.id,sourceHash:primary.sourceSha256,facts:d.facts,lines,direction,moveType,currencyId:currencies[0].id,relationshipUnresolved:reviewRelationship,sourcePart},{id:caseId,caseId,dependencies:EVIDENCE_DEPENDENCIES});
 }
}
export const invoiceStructureCatalog={
 'invoice.structure_requested':{handler:assessInvoiceStructure,version:'1'},
 'invoice.structure_assessed':{terminal:true},
 'invoice.structure_blocked':{handler:ctx=>ctx.fail('invoice_source_structure_unresolved',{owner:'internal_review',...ctx.event.content}),version:'1'},
 'invoice.page_boundaries_assessed':{terminal:true},
 'invoice.page_boundaries_fallback':{terminal:true},
};
