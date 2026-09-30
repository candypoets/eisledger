import {validateInvoiceAssessment} from './invoice_assessment_interpreter.mjs';
import {invoiceCompanyContext,invoiceCompanyFields} from './invoice_company_context.mjs';
import {paymentDifferenceDependencies} from './invoice_payment_difference.mjs';
import {selectedBatchItems} from './invoice_batch_matching.mjs';
import {requireCurrencyRates} from './currency_rates.mjs';
import {dateInput} from './accounting/workflows/values.mjs';
import {getEvent} from '../workflow-runtime/index.mjs';
import {invoiceExtraction,invoiceCounterparty,invoiceTreatment,invoiceRecord,invoicePost,invoiceTaxCatalog,discardMismatchedInvoiceCandidate} from './accounting/workflows/invoice.mjs';
import {invoiceLineAccountEligible} from './invoice_assessment_interpreter.mjs';
import {invoiceTenantIdentity,tryJevInvoiceAssessment} from './invoice_jev_assessment.mjs';
import {recentInvoiceChoices} from './invoice_candidate_history.mjs';
import {applyInvoiceCompanyIdentity} from './invoice_company_identity.mjs';
import {paymentEvidence,paymentSources,plausiblePayment} from './payment_evidence.mjs';
import {assessPaymentRelationship} from './payment_relationship.mjs';
import {sourceDocument,requireRpc,stageServices,executionServices,readCompany,selectStageContext,attachSources,clean,rid,EVIDENCE_DEPENDENCIES} from './accounting_services.mjs';
export {tenantDocuments,ensureAccountingCase} from './accounting_services.mjs';
export function stopStage(ctx,result){
 const detail={owner:'internal_review',diagnostic:clean(result)};
 if(result.status==='needs_client_input')ctx.park(result.reason??result.unresolved?.join('; ')??'awaiting_client_evidence',{...detail,owner:result.clientRequest?'client':'internal_workflow',...(result.clientRequest?{request:result.clientRequest}:{})});
 if(/^(invoice|credit_note)\./.test(ctx.event.kind)&&['needs_review','unresolved'].includes(result.status))ctx.park(result.reason??result.unresolved?.join('; ')??'accounting_unresolved',detail);
 ctx.fail(result.reason??result.unresolved?.join('; ')??'accounting_unresolved',detail);
}
function resolutionTags(ctx,evidence){return {run_id:ctx.services.runId,resolved_event_id:ctx.event.id,unblocked_by:evidence};}
export function invoiceClientRequest(ctx){
  const root=getEvent(ctx.registry,ctx.event.rootId);
  // The coordinator's optional previous_correspondence is not the durable
  // account history. Earlier immutable intake events retain the engagement
  // scope and subsequent restrictions across email jobs and dependency replay.
  const receivedHistory=ctx.registry.all("SELECT id,content,timestamp FROM domain_events WHERE kind='email.received' AND bucket='finalized' AND id<>? ORDER BY rowid",ctx.event.rootId)
    .map(row=>{const message=JSON.parse(row.content).message;return message?{eventId:row.id,timestamp:row.timestamp,subject:message.subject??'',body:message.body??''}:null;}).filter(Boolean);
  return {currentMessage:root?.content?.message?.body??'',originatingEventId:ctx.event.rootId,
    receivedHistory:receivedHistory.length?receivedHistory:ctx.services.receivedHistory??[]};
}
function enqueueMatching(ctx,prefix,documentId,moveId,result){
 if(prefix==='pos_receipt')ctx.enqueue('pos_receipt.settlement',{documentId,saleId:moveId,result},{dependencies:[...EVIDENCE_DEPENDENCIES,'payments.updated']});
 else ctx.enqueue(`${prefix}.reconciliation`,{documentId,moveId},{dependencies:['payments.updated','invoice.posted','credit_note.posted',...EVIDENCE_DEPENDENCIES]});
}
async function currencyCode(rpc,id){
 const row=(await rpc('res.currency','read',[[id],['name']]))[0];
 if(!row?.name)throw Error('Selected Odoo currency is unavailable');
 return row.name;
}
const posSaleResult = ({ id, pos, facts, readback }) => ({
  id, pos: pos ?? null, tenderEvidence: pos?.tenderEvidence ?? null, facts: facts ?? null, readback: readback ?? null,
});

// p.received (p ∈ {invoice, credit_note}): extraction stage — classification
// reuse, company role and source fact selection. No Odoo
// mutation; the extracted facts travel in the next event's immutable content.
async function invoiceReceived(ctx) {
  const prefix = ctx.event.kind.split(".")[0];
  const primary = sourceDocument(ctx);
  requireRpc(ctx);
  if(prefix!=='pos_receipt'&&ctx.services.interpretInvoiceStructure){
    ctx.enqueue('invoice.structure_requested',{documentId:primary.id,sourceId:primary.classification.sourceId,sourceHash:primary.sourceSha256,classification:primary.classification,fromExtraction:true},{dependencies:EVIDENCE_DEPENDENCIES});
    ctx.finalize();return;
  }
  const services = stageServices(ctx, "extract");
  const contextDocuments = await selectStageContext(ctx, services, primary);
  let extraction;
  try { extraction = await invoiceExtraction({
    documents: [primary], contextDocuments, rpc: services.rpc, jev: services.jev,
    companyId: services.companyId, save: services.save,
    receiptMode: ctx.event.content.receiptMode === true, initialClassification: primary.classification, interpretInvoice:ctx.services.interpretInvoice,
  });
  }catch(error){if(error.code==='invoice_extraction_response_invalid'&&ctx.services.interpretInvoiceStructure){extraction={status:'needs_review'};}else if(error.code==='invoice_extraction_response_invalid')ctx.park('invoice_extraction_response_invalid',{owner:'internal_workflow',message:error.message});else throw error;}
  if(extraction.status!=="extracted"&&ctx.services.interpretInvoiceStructure){
    ctx.enqueue('invoice.structure_requested',{documentId:primary.id,sourceId:primary.classification.sourceId,sourceHash:primary.sourceSha256,classification:primary.classification,fromExtraction:true},{dependencies:EVIDENCE_DEPENDENCIES});
    ctx.finalize();return;
  }
  if (extraction.status !== "extracted") stopStage(ctx, extraction);
  ctx.enqueue(`${prefix}.extracted`, {
    documentId: primary.id, sourceHash: ctx.event.content.sourceHash ?? primary.sourceSha256,
    facts: extraction.facts, absentFields: extraction.absentFields??[], moveType: extraction.moveType, direction: extraction.direction,
    currencyId: extraction.currencies[0].id, ...(extraction.quantity===undefined?{}:{quantity:extraction.quantity}), lines: extraction.lines ?? null,
    receiptMode: ctx.event.content.receiptMode === true, pos: ctx.event.content.pos ?? null,
  }, {dependencies:[...EVIDENCE_DEPENDENCIES,'email.interpreted','hint.company_researched','hint.company_updated']});
  ctx.finalize();
}

export const invoiceReceivedHandler = invoiceReceived;

// p.extracted: counterparty stage — partner match and duplicate
// business-identity detection, including the identical-move short-circuit.
async function invoiceCounterpartyStage(ctx) {
  const prefix = ctx.event.kind.split(".")[0];
  const content = ctx.event.content;
  const primary = sourceDocument(ctx);
  const services = stageServices(ctx, "counterparty");
  const companySchema=await services.rpc('res.company','fields_get',[],{attributes:['type']});
  let company = await readCompany(services, ["name", "vat", "company_registry", "country_id", "currency_id",...invoiceCompanyFields.filter(key=>companySchema[key]),...(companySchema.account_purchase_tax_id?["account_purchase_tax_id"]:[])]);
  const mailInterpretation=ctx.registry.get("SELECT bucket,claim FROM domain_events WHERE root_id=? AND kind='email.interpret_requested' LIMIT 1",ctx.event.rootId);
  if(mailInterpretation&&mailInterpretation.bucket!=='finalized'){
    if(mailInterpretation.bucket==='ready'||mailInterpretation.claim)ctx.park('awaiting_mail_interpretation',{owner:'internal_workflow'});
    ctx.fail('mail_interpretation_incomplete',{owner:'internal_workflow'});
  }
  const pendingCompany=ctx.registry.get("SELECT id FROM domain_events WHERE root_id=? AND kind IN ('hint.company','hint.company_researched') AND (bucket='ready' OR claim IS NOT NULL) LIMIT 1",ctx.event.rootId);
  if(pendingCompany)ctx.park('awaiting_company_hint',{owner:'internal_workflow'});
  if((!company?.name||/^company name pending verification$/i.test(company.name)||/^eisledger tenant tnt_[a-z0-9]+$/i.test(company.name))&&
     ctx.registry.get("SELECT id FROM domain_events WHERE root_id=? AND kind='hint.company' LIMIT 1",ctx.event.rootId))
    ctx.park('company_identity_requires_review',{owner:'internal_review'});
  // Company facts are independent of account/tax selection. Persist supported
  // missing VAT before context retrieval and treatment decisions.
  const identityInput={company,transaction:{direction:content.direction,relationshipUnresolved:content.relationshipUnresolved},taxContext:content.taxContext,
    primaryInvoice:{...primary,text:content.sourcePart?.text??primary.text}};
  const tenantIdentity=invoiceTenantIdentity(identityInput);
  let companyVatEvidenceRejected=company?.vat?null:ctx.registry.all(
    "SELECT content FROM domain_events WHERE kind='invoice.company_identity_rejected' ORDER BY rowid DESC")
    .map(row=>JSON.parse(row.content)).find(value=>value.companyId===services.companyId)??null;
  if(tenantIdentity){
    const identity=await applyInvoiceCompanyIdentity({identity:tenantIdentity,services,withLock:ctx.services.withLock});
    services.save('invoice-company-identity.json',identity);
    if(identity.status==='updated'){
      company.vat=identity.vat;
      ctx.enqueue('invoice.company_updated',{documentId:primary.id,sourceHash:primary.sourceSha256,companyId:identity.companyId,name:identity.name,vat:identity.vat,evidence:identity.evidence},{durable:true});
    }
    if(identity.status==='rejected'){
      companyVatEvidenceRejected=identity;
      ctx.enqueue('invoice.company_identity_rejected',{documentId:primary.id,sourceHash:primary.sourceSha256,...identity},{durable:true});
    }
    if(identity.status==='conflict')stopStage(ctx,{status:'needs_review',unresolved:['invoice_company_vat_conflicts_with_odoo']});
  }
  company=await invoiceCompanyContext({company,services,registry:ctx.registry,rootId:ctx.event.rootId});
  const contextDocuments = await selectStageContext(ctx, services, primary);
  let assessment=null;
  // Gemini has already established the invoice boundary and structured source
  // facts. The accounting decision is exclusively the staged Jev account and
  // native-tax path. An unresolved stage stays reviewable; it must not launch
  // another visual accounting pass over the same invoice.
  if(prefix!=='pos_receipt'&&ctx.services.interpretInvoiceStructure){
    const originatingMail=getEvent(ctx.registry,ctx.event.rootId)?.content?.message;
    if(originatingMail?.body)contextDocuments.push({id:ctx.event.rootId,kind:'correspondence',text:originatingMail.body});
    const groups=await services.rpc('account.group','search_read',[[]],{fields:['id','name','code_prefix_start','code_prefix_end','parent_id'],limit:2001});
    if(groups.length>2000)stopStage(ctx,{status:'needs_review',unresolved:['chart_hierarchy_incomplete']});
    const accountSchema=await services.rpc('account.account','fields_get',[],{attributes:['type']});
    const companyField=accountSchema.company_id?'company_id':'company_ids';
    const accounts=await services.rpc('account.account','search_read',[[[companyField,companyField==='company_id'?'=':'in',companyField==='company_id'?services.companyId:[services.companyId]],['deprecated','=',false]]],{fields:['id','name','code','account_type','group_id',...(accountSchema.tax_ids?['tax_ids']:[]),companyField],limit:2001});
    if(accounts.length>2000||accounts.some(a=>companyField==='company_id'?rid(a.company_id)!==services.companyId:!a.company_ids?.includes(services.companyId)))stopStage(ctx,{status:'needs_review',unresolved:['company_chart_candidates_incomplete']});
    const groupById=new Map(groups.map(group=>[group.id,group]));
    const eligibleAccounts=accounts.filter(a=>invoiceLineAccountEligible(a,content.direction)).map(a=>{
      const group=groupById.get(rid(a.group_id));
      return {id:a.id,code:a.code,name:a.name,account_type:a.account_type,group:group?.name??null,parent:groupById.get(rid(group?.parent_id))?.name??null,tax_ids:a.tax_ids??[]};
    });
    if(!eligibleAccounts.length)stopStage(ctx,{status:'needs_review',unresolved:['no_configured_account_candidate']});
    const catalog=await invoiceTaxCatalog({rpc:services.rpc,companyId:services.companyId,company,moveType:content.moveType,direction:content.direction});
    if(catalog.status==='unresolved')stopStage(ctx,catalog);
    if(!catalog.taxes.length)stopStage(ctx,{status:'needs_review',unresolved:['no_configured_tax_candidate']});
    const partners=await services.rpc('res.partner','search_read',[[['name','ilike',content.facts.partner.value],'|',['company_id','=',false],['company_id','=',services.companyId]]],{fields:['name','vat','company_id','is_company','country_id','street','zip','city'],limit:31});
    if(partners.length>30)stopStage(ctx,{status:'needs_review',unresolved:['partner_candidate_pagination']});
    const source=d=>Object.fromEntries(['id','text','kind','sourceSha256','textSha256'].filter(key=>d[key]!==undefined).map(key=>[key,d[key]]));
    const invoiceLines=content.lines?.length?content.lines:[{description:content.facts.description,quantity:content.facts.quantity,unit_price:content.facts.unit_price}];
    let candidateHistory=null;
    if(content.direction==='purchase'&&invoiceLines.length===1&&!invoiceLines[0].discount&&company?.vat){
      try{candidateHistory=await recentInvoiceChoices({rpc:services.rpc,companyId:services.companyId,direction:content.direction,accounts:eligibleAccounts,taxes:catalog.taxes});}
      catch(error){services.save('invoice-candidate-history-error.json',{message:error.message});}
    }
    const groupLabels=Object.fromEntries(groups.filter(g=>g.code_prefix_start&&g.code_prefix_start===g.code_prefix_end).map(g=>[g.code_prefix_start,g.name]));
    let input={company,simulationMode:ctx.services.simulationMode===true,companyVatEvidenceRejected,companyId:services.companyId,transaction:{direction:content.direction,moveType:content.moveType,relationshipUnresolved:content.relationshipUnresolved===true},facts:content.facts,taxContext:content.taxContext??null,invoiceContext:content.invoiceContext??[],lines:invoiceLines.map((line,index)=>({line_index:index,...line})),sourcePart:content.sourcePart??null,clientRequest:originatingMail?.body??null,groupLabels,primaryInvoice:{...source(primary),text:content.sourcePart?.text??primary.text},supportingEvidence:contextDocuments.map(source),sourcePages:content.sourcePart?.pages??null,document:primary,accounts:eligibleAccounts,partners,candidateHistory,...catalog};
    services.save('invoice-jev-input.json',input);
    let jevAssessment=null,assessmentError=null;
    const jevTrace=[];
    try{
      const recovery=ctx.registry.all("SELECT content FROM domain_events WHERE kind='accounting.recovery_decided' AND bucket='finalized' ORDER BY rowid DESC").map(r=>JSON.parse(r.content)).find(r=>r.eventId===ctx.event.id&&r.assessment);
      jevAssessment=recovery?validateInvoiceAssessment(recovery.assessmentResponse,input):await tryJevInvoiceAssessment(input,services.jev,{onDecision:decision=>jevTrace.push(decision)});
    }catch(error){assessmentError={message:error.message,code:error.code??null};services.save('invoice-jev-assessment-error.json',assessmentError);}
    services.save('invoice-jev-trace.json',jevTrace);
    if(!jevAssessment)stopStage(ctx,{status:'needs_review',reason:'invoice_jev_assessment_unresolved',unresolved:jevTrace.length?jevTrace:[{stage:'assessment',reason:'no_supported_jev_decision'}],assessmentError,decisionContext:{company,simulationMode:input.simulationMode,companyVatEvidenceRejected,transaction:input.transaction,facts:input.facts,taxContext:input.taxContext,invoiceContext:input.invoiceContext,lines:input.lines,sourcePart:input.sourcePart,clientRequest:input.clientRequest,supportingEvidence:input.supportingEvidence}});
    assessment=jevAssessment;
    services.save('invoice-assessment.json',assessment);
    if(assessment.companyRelationship.status!=='supported')stopStage(ctx,{status:assessment.companyRelationship.request?'needs_client_input':'needs_review',reason:'invoice_company_relationship_unresolved',unresolved:[assessment.companyRelationship],...(assessment.companyRelationship.request?{clientRequest:assessment.companyRelationship.request}:{})});
    const unresolved=assessment.lines.filter(line=>line.decision!=='selected');
    if(unresolved.length){
      const request=unresolved.find(line=>line.blocker?.kind==='missing_source')?.blocker?.request;
      stopStage(ctx,{status:request?'needs_client_input':'needs_review',reason:'invoice_assessment_unresolved',unresolved:unresolved.map(line=>({line_index:line.line_index,blocker:line.blocker})),...(request?{clientRequest:request}:{})});
    }
  }
  const result = await invoiceCounterparty({
    document: primary, facts: content.facts, moveType: content.moveType, currencyId: content.currencyId,
    rpc: services.rpc, jev: services.jev, companyId: services.companyId, company,
    sources: [primary], contextDocuments, classificationContext: content.classificationContext ?? null,partnerSelection:assessment?.partner?.choice??null,
  });
  if (result.status === "existing_source_verified") {
    const records = [{ model: "account.move", id: result.readback.id, state: result.readback.state }];
    const attachments = await attachSources(ctx, records, [primary]);
    const sale=posSaleResult({id:result.readback.id,pos:content.pos,facts:content.facts,readback:result.readback});
    ctx.enqueue(`${prefix}.source_verified`, {documentId:primary.id,records,attachments,result:clean(result)});
    if(result.readback.state==='posted') enqueueMatching(ctx,prefix,primary.id,result.readback.id,sale);
    ctx.finalize();
    return;
  }
  if (result.status !== "resolved") stopStage(ctx, result);
  ctx.enqueue(`${prefix}.counterparty_resolved`, { ...content, partnerId: result.partnerId, newPartner: result.newPartner,...(assessment?{assessment}:{}) }, {dependencies:EVIDENCE_DEPENDENCIES});
  ctx.finalize();
}

// p.counterparty_resolved: treatment stage — chart-of-accounts hierarchy and
// tax selection. No Odoo mutation.
async function invoiceTreatmentStage(ctx) {
  const prefix = ctx.event.kind.split(".")[0];
  const content = ctx.event.content;
  const primary = sourceDocument(ctx);
  const services = stageServices(ctx, "treatment");
  if(content.assessment){
    const treatments=content.assessment.lines;
    const lines=content.lines?.length?content.lines.map((line,index)=>({...line,accountId:treatments[index].account_id,taxId:treatments[index].tax_id,taxDisposition:treatments[index].tax_disposition,discountScope:treatments[index].discount_scope,adjustsLineIndex:treatments[index].adjusts_line_index})):null;
    const evidence=[...content.assessment.partner.evidence,...treatments.flatMap(line=>line.evidence)];
    services.save('invoice-treatment.json',content.assessment);
    ctx.enqueue(`${prefix}.treatment_selected`,{...content,lines,accountId:treatments[0].account_id,taxId:treatments[0].tax_id,...(evidence.length?{treatmentEvidence:evidence}:{})},{dependencies:EVIDENCE_DEPENDENCIES,tags:resolutionTags(ctx,[{document_id:primary.id,sha256:primary.sourceSha256},...evidence])});
    ctx.finalize();return;
  }
  const company = await readCompany(services, ["name", "vat", "company_registry", "country_id", "currency_id"]);
  const contextDocuments = await selectStageContext(ctx, services, primary);
  const originatingMail=getEvent(ctx.registry,ctx.event.rootId)?.content?.message;
  if(originatingMail?.body)contextDocuments.push({id:ctx.event.rootId,kind:'correspondence',text:originatingMail.body});
  const invoiceLines=content.lines?.length?content.lines:[null];
  let selectedTaxes=null;
  if(ctx.services.interpretInvoiceTaxes){
    const catalog=await invoiceTaxCatalog({rpc:services.rpc,companyId:services.companyId,company,moveType:content.moveType,direction:content.direction});
    if(catalog.status==='unresolved')stopStage(ctx,catalog);
    if(!catalog.taxes.length)stopStage(ctx,{status:'needs_review',unresolved:['no_configured_tax_candidate']});
    const source=d=>Object.fromEntries(['id','text','kind','sourceSha256','textSha256'].filter(key=>d[key]!==undefined).map(key=>[key,d[key]]));
    const input={company,transaction:{direction:content.direction,moveType:content.moveType},sourceInputs:content.facts,lines:invoiceLines.map((line,index)=>({line_index:index,...(line??{description:content.facts.description,quantity:content.facts.quantity,unit_price:content.facts.unit_price})})),priorClassification:content.classificationContext??null,primaryInvoice:source(primary),supportingEvidence:contextDocuments.map(source),...catalog};
    selectedTaxes=await ctx.services.interpretInvoiceTaxes(input);
    services.save('invoice-tax-interpretation.json',selectedTaxes);
    const unresolved=selectedTaxes.filter(line=>line.decision!=='selected');
    if(unresolved.length){
      const request=unresolved.find(line=>line.blocker?.kind==='missing_source')?.blocker?.request;
      stopStage(ctx,{status:request?'needs_client_input':'needs_review',reason:'invoice_tax_treatment_unresolved',unresolved:unresolved.map(line=>({line_index:line.line_index,blocker:line.blocker})),...(request?{clientRequest:request}:{})});
    }
    selectedTaxes=selectedTaxes.map(line=>({tax:catalog.taxes.find(tax=>tax.id===line.tax_id),interpretation:{decision:line.decision,rationale:line.rationale,evidence:line.evidence}}));
  }
  const options={
    document: primary, moveType: content.moveType, direction: content.direction,
    rpc: services.rpc, jev: services.jev, companyId: services.companyId, company,
    sources: [primary], contextDocuments, interpretAccount:ctx.services.interpretAccount?async input=>{
      try{const response=await ctx.services.interpretAccount(input);services.save('account-interpretation.json',response);return response;}
      catch(error){services.save('account-interpretation-failed.json',{invocation:error.invocation??null,attempt:error.attempt??null,reason:'account_interpretation_failed'});throw error;}
    }:null, interpretTax:ctx.services.interpretTax?async input=>{
      try{const response=await ctx.services.interpretTax(input);services.save('tax-interpretation.json',response);return response;}
      catch(error){services.save('tax-interpretation-failed.json',{invocation:error.invocation??null,attempt:error.attempt??null,reason:'tax_interpretation_failed'});throw error;}
    }:null, classificationContext: content.classificationContext ?? null,
  };
  const lineTreatments=[];
  for(const [index,line] of invoiceLines.entries()){
    if(line?.discount){
      if(lineTreatments.length&&new Set(lineTreatments.map(t=>JSON.stringify([t.account.id,t.tax.id]))).size===1&&(!selectedTaxes||selectedTaxes[index].tax.id===lineTreatments[0].tax.id)){
        lineTreatments.push(lineTreatments[0]);continue;
      }
      // Distinct purchase accounts can use a source-supported commercial
      // discount account. Let the ordinary classifier assess that line;
      // do not force it onto the first product's account or derive allocations.

    }
    const facts=line?{...content.facts,description:line.description,quantity:line.quantity,unit_price:line.unit_price,...(line.discount?{invoiceDiscount:true}:{})}:content.facts;
    const result=await invoiceTreatment({...options,facts,preselectedTax:selectedTaxes?.[index]?.tax??null,taxInterpretationInput:selectedTaxes?.[index]?.interpretation??null});
    if(result.status!=='selected')stopStage(ctx,{...result,line:line?.description?.value??null});
    lineTreatments.push(result);
  }
  services.save('invoice-treatment.json',lineTreatments.map(result=>result.treatment));
  const lines=content.lines?.length?content.lines.map((line,i)=>({...line,accountId:lineTreatments[i].account.id,taxId:lineTreatments[i].tax.id})):null;
  const evidence=lineTreatments.flatMap(result=>[...(result.treatment?.accountInterpretation?.evidence??[]),...(result.treatment?.taxInterpretation?.evidence??[])]);
  ctx.enqueue(`${prefix}.treatment_selected`, { ...content, lines, accountId: lineTreatments[0].account.id, taxId: lineTreatments[0].tax.id, ...(evidence.length?{treatmentEvidence:evidence}:{}) }, {dependencies:EVIDENCE_DEPENDENCIES,tags:resolutionTags(ctx,[{document_id:primary.id,sha256:primary.sourceSha256},...evidence])});
  ctx.finalize();
}

// p.treatment_selected: draft recording stage — ledger section with fresh
// identity recheck, partner creation and move creation with read-back
// verification. The prior-mutation guard is scoped to node "record".
async function invoiceRecordStage(ctx) {
  const prefix = ctx.event.kind.split(".")[0];
  const content = ctx.event.content;
  const primary = sourceDocument(ctx);
  const services = stageServices(ctx, "record");
  await requireCurrencyRates(ctx,[{currency:await currencyCode(services.rpc,content.currencyId),date_from:dateInput(content.facts.date.value)}]);
  const result = await invoiceRecord({
    document: primary, facts: content.facts, moveType: content.moveType,
    partnerId: content.partnerId ?? null, newPartner: content.newPartner === true,
    account: { id: content.accountId }, tax: { id: content.taxId },
    currencyId: content.currencyId, quantity: content.quantity, lines:content.lines,
    rpc: services.rpc, companyId: services.companyId, withLock: ctx.services.withLock,
    recoverCreate:values=>services.confirmedResult("account.move","create",[values]).value??null,
  });
  if(result.status==='needs_review'&&result.unresolved?.length===1&&result.unresolved[0]==='source_to_odoo_verification_failed'&&
    ctx.services.interpretInvoiceStructure&&(content.structureRevision??0)<1){
    const discarded=result.candidateDiscarded?{status:'discarded',reason:'deterministic_candidates_exhausted'}:
      await discardMismatchedInvoiceCandidate({result,rpc:services.rpc,companyId:services.companyId});
    services.save('invoice-structure-mismatch.json',{discarded,result});
    if(discarded.status==='discarded'){
      ctx.enqueue('invoice.structure_correction_requested',{
        documentId:primary.id,sourceHash:content.sourceHash??primary.sourceSha256,
        structureIndex:content.structureIndex??0,structureRevision:(content.structureRevision??0)+1,
        reference:content.facts.reference.value,pages:content.sourcePart?.pages??[],
        expected:{facts:content.facts,lines:content.lines??[],direction:content.direction,moveType:content.moveType},
        odoo:{verification:result.verification,readback:result.readback,lineReadback:result.lineReadback},
      },{dependencies:EVIDENCE_DEPENDENCIES});
      ctx.finalize();return;
    }
  }
  if (result.status !== "draft_recorded") stopStage(ctx, result);
  const records = [{ model: "account.move", id: result.id, state: "draft" }];
  const attachments = await attachSources(ctx, records, [primary]);
  ctx.enqueue(`${prefix}.recorded`, {
    documentId: primary.id, sourceHash: content.sourceHash ?? primary.sourceSha256,
    moveId: result.id, values: result.values, facts: content.facts, sourceLines:result.effectiveLines??content.lines??null,
    ...(content.sourcePart?{sourcePart:content.sourcePart}:{}),
    receiptMode: content.receiptMode === true, pos: content.pos ?? null,
    classificationContext: content.classificationContext ?? null, records, attachments,
  }, {dependencies:EVIDENCE_DEPENDENCIES});
  ctx.finalize();
}

// p.recorded: post the already source-verified draft with read-back
// verification (guard scoped to node "post"). A posted invoice/credit note
// hands payment matching to p.reconciliation; a posted POS sale hands its
// settlement to the durable pos_receipt.settlement event.
async function invoicePostStage(ctx) {
  const prefix = ctx.event.kind.split(".")[0];
  const content = ctx.event.content;
  const primary = sourceDocument(ctx);
  const services = stageServices(ctx, "post");
  const fields = ["company_id", "move_type", "partner_id", "ref", "date", "invoice_date", "invoice_date_due", "currency_id", "amount_untaxed", "amount_tax", "amount_total", "state", "invoice_line_ids"];
  const readback = (await services.rpc("account.move", "read", [[content.moveId], fields]))[0];
  const company = await readCompany(services, ["name", "vat", "company_registry", "country_id", "currency_id"]);
  await requireCurrencyRates(ctx,[{currency:await currencyCode(services.rpc,content.values.currency_id),date_from:readback.date??dateInput(content.facts.date.value)}],company);
  const result = await invoicePost({
    id: content.moveId, values: content.values, verifiedInvoice: readback, facts: content.facts, sourceLines:content.sourceLines,
    rpc: services.rpc, companyId: services.companyId,
  });
  if (result.status !== "posted_verified") stopStage(ctx, result);
  const records=[{model:'account.move',id:content.moveId,state:'posted'}];
  const sale=posSaleResult({id:content.moveId,pos:content.pos,facts:content.facts,readback:result.posted??readback});
  ctx.enqueue(`${prefix}.posted`, {
    documentId:primary.id,records,result:clean(result),sourceHash:primary.sourceSha256,
  }, {tags:resolutionTags(ctx,[{document_id:primary.id,sha256:primary.sourceSha256}])});
  enqueueMatching(ctx,prefix,primary.id,content.moveId,sale);
  ctx.finalize();
}
function finalizedNativeSettlement(ctx,moveId,move){
 ctx.enqueue(`${ctx.event.kind.split('.')[0]}.reconciled`,{moveId,records:[{model:'account.move',id:moveId,state:move.state}],status:'already_reconciled',readback:move},{tags:resolutionTags(ctx,[{model:'account.move',id:moveId,payment_state:move.payment_state,residual:move.amount_residual}])});
 ctx.finalize();
}
async function invoiceReconciliation(ctx) {
  const { registry } = ctx;
  const rpc = requireRpc(ctx);
  const companyId = registry.identity.companyId;
  const services = executionServices(ctx, rpc, ctx.services.withLock, "reconciliation");
  const { moveId } = ctx.event.content;
  const move = (await services.rpc("account.move", "read", [[moveId], ["state", "ref", "partner_id", "move_type", "amount_residual", "payment_state", "currency_id", "company_id"]]))[0];
  if (!move || rid(move.company_id) !== companyId) ctx.fail("invoice_move_missing", { owner: "internal_review" });
  if (move.state !== "posted") ctx.park("invoice_not_posted");
  if (["paid", "reversed"].includes(move.payment_state) || move.amount_residual === 0)
    {finalizedNativeSettlement(ctx,moveId,move);return;}
  const items = await services.rpc("account.move.line", "search_read",
    [[["company_id", "=", companyId], ["move_id", "=", moveId], ["account_id.account_type", "in", ["asset_receivable", "liability_payable"]], ["reconciled", "=", false]]],
    { fields: ["account_id", "partner_id", "amount_residual"], limit: 3 });
  if (items.length !== 1) {
    const [latest]=await services.rpc('account.move','read',[[moveId],['state','company_id','amount_residual','payment_state']]);
    if(!latest||rid(latest.company_id)!==companyId)ctx.fail('invoice_move_missing',{owner:'internal_review'});
    if(latest.state==='posted'&&(latest.amount_residual===0||['paid','reversed'].includes(latest.payment_state))){finalizedNativeSettlement(ctx,moveId,latest);return;}
    ctx.fail("invoice_open_item_unresolved", { owner: "internal_review" });
  }
  const item = items[0];
  const lines = await services.rpc("account.bank.statement.line", "search_read",
    [[["company_id", "=", companyId], ["is_reconciled", "=", false]]],
    { fields: ["amount", "payment_ref", "date", "journal_id", "currency_id", "partner_id"], limit: 500 });
  if (lines.length >= 500) ctx.fail("payment_candidate_limit_requires_review", { owner: "internal_review" });
  const sources=paymentSources(registry);
  const evidenceFor=line=>paymentEvidence(line,sources.get(line.id));
  let candidates = lines.filter(line=>plausiblePayment(evidenceFor(line),line,move,item));
  if (!candidates.length) {
    // A peer may have consumed a combined payment after our initial invoice
    // read. Prove the current invoice state before parking on missing data.
    const [latest]=await services.rpc('account.move','read',[[moveId],['state','company_id','amount_residual','payment_state']]);
    if(!latest||rid(latest.company_id)!==companyId)ctx.fail('invoice_move_missing',{owner:'internal_review'});
    if(latest.state!=='posted')ctx.park('invoice_not_posted');
    if(latest.amount_residual===0||['paid','reversed'].includes(latest.payment_state)){finalizedNativeSettlement(ctx,moveId,latest);return;}
    ctx.park('no_matching_payment',{residual:latest.amount_residual});
  }
  candidates.sort((a,b)=>a.date.localeCompare(b.date)||a.id-b.id);
  const verified=[];
  let unresolved=false;
  const otherInvoiceEvidence=registry.all("SELECT content FROM domain_events WHERE kind IN ('invoice.extracted','credit_note.extracted')").map(row=>{const value=JSON.parse(row.content);return {documentId:value.documentId,facts:Object.fromEntries(['reference','partner','date','currency','description','total'].filter(k=>value.facts?.[k]).map(k=>[k,value.facts[k].value]))};});
  const invoiceEvidence=registry.all('SELECT document_id,text,source_hash FROM extractions WHERE document_id=? ORDER BY rowid DESC LIMIT 1',ctx.event.content.documentId??'').map(e=>({documentId:e.document_id,text:e.text,sourceHash:e.source_hash}));
  for(const line of candidates){
    const decision=await assessPaymentRelationship(ctx,services,{task:'single',invoice:move,invoiceEvidence,otherInvoiceEvidence,payments:[evidenceFor(line)]});
    if(decision.decision==='payment')verified.push({...line,paymentDecision:decision});
    else if(decision.decision!=='unrelated')unresolved=true;
  }
  candidates=verified;
  if(!candidates.length)ctx.park(unresolved?'payment_relationship_requires_review':'no_supported_payment_relationship',{owner:'internal_review'});
  if(candidates.length>1){
    const decision=await assessPaymentRelationship(ctx,services,{task:'multiple',invoice:move,invoiceEvidence,otherInvoiceEvidence,payments:candidates.map(evidenceFor)});
    if(decision.decision!=='instalments')ctx.park('ambiguous_payment_candidates',{owner:'internal_review',candidates:candidates.map(c=>c.id)});
  }
  const applied=[];let settled=move;
  for(const line of candidates){
    // Re-read native eligibility after each payment. Odoo owns the residual and
    // partial reconciliation; neither sums nor balancing amounts are derived here.
    settled=(await services.rpc("account.move", "read", [[moveId], ["state", "amount_residual", "payment_state"]]))[0];
    if(settled.amount_residual===0||["paid","reversed"].includes(settled.payment_state))break;
    const selectedItems=await selectedBatchItems(ctx,services,line,move,item,evidenceFor(line));
    if(selectedItems?.settled){finalizedNativeSettlement(ctx,moveId,selectedItems.settled);return;}
    const crossCurrency=rid(line.currency_id)!==rid(move.currency_id);
    const reconciliation = await services.rpc("account.bank.statement.line", "eisledger_reconcile_selected", [[line.id], selectedItems],crossCurrency?{allow_cross_currency:true}:{});
    const selectedItemIds=Array.isArray(selectedItems)?selectedItems:[selectedItems];
    if(reconciliation.reason==='native_plan_incomplete'&&candidates.length===1&&selectedItemIds.length===1){
      ctx.enqueue(`${ctx.event.kind.split('.')[0]}.payment_difference`,{moveId,bankLineId:line.id,itemIds:selectedItemIds,documentId:ctx.event.content.documentId,relationship:line.paymentDecision,initialPlan:reconciliation},{dependencies:paymentDifferenceDependencies});
      ctx.finalize();return;
    }
    if(reconciliation.status==='unresolved')ctx.park(reconciliation.reason??'native_payment_plan_unresolved',{owner:'internal_review',reconciliation});
    const readback = (await services.rpc("account.bank.statement.line", "read", [[line.id], ["amount", "payment_ref", "is_reconciled", "state"]]))[0];
    if (!readback?.is_reconciled) {
      if(reconciliation?.reason==='native_plan_incomplete')ctx.park("payment_allocation_requires_more_evidence",{owner:"internal_review",reconciliation,readback});
      ctx.fail("reconciliation_incomplete", { owner: "internal_review", reconciliation, readback });
    }
    applied.push({bankLineId:line.id,relationship:line.paymentDecision,reconciliation,readback});
  }
  settled = (await services.rpc("account.move", "read", [[moveId], ["state", "amount_residual", "payment_state"]]))[0];
  if(settled.amount_residual!==0&&!["paid","reversed"].includes(settled.payment_state))
    ctx.park("partially_reconciled_awaiting_remainder", { applied, residual: settled.amount_residual });
  ctx.enqueue(`${ctx.event.kind.split('.')[0]}.reconciled`,{status:'reconciled_native',moveId,...applied.at(-1),applied,settled,records:[{model:'account.move',id:moveId,state:settled.state}]},{tags:resolutionTags(ctx,[...applied.map(p=>({model:'account.bank.statement.line',id:p.bankLineId})),{model:'account.move.line',id:item.id}])});
  ctx.finalize();
}


export const handlers={invoiceReceived,invoiceCounterpartyStage,invoiceTreatmentStage,invoiceRecordStage,invoicePostStage,invoiceReconciliation};
