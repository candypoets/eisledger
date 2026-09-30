import {dispatchStructuredInvoices} from './invoice_structure_events.mjs';
import {openingDependencies} from './opening_events.mjs';
import {bankContextDependencies} from './bank_context_events.mjs';
import {relationshipDependencies} from './document_relationship.mjs';
import { extname } from "node:path";
import { getEvent } from "../workflow-runtime/index.mjs";
import { hash } from "../workflow-runtime/registry.mjs";
import { classifyDocument } from "./document_intake.mjs";
import { payrollDependencies } from "./payroll_events.mjs";
import { ensureAccountingCase, EVIDENCE_DEPENDENCIES } from "./accounting_services.mjs";
import {PERIOD_KINDS,PERIOD_DEPENDENCIES,downstreamDocumentDates,dateFacets} from './document_period.mjs';

export const documentClassificationDependencies=Object.freeze(['hint.company','invoice.company_updated']);

// document.received: register-derived classification of one source
// occurrence (the former document-intake classify node). Always emits
// document.classified carrying the outcome; the classification itself is the
// finalized result. The envelope references the current extraction so a
// re-extracted source earns a new dispatch.
export async function documentReceived(ctx) {
  // Case evidence stays immutable. Each attempt reads the current native identity.
  let company=ctx.case.data.company;
  if(ctx.services.rpc){
    const [current]=await ctx.read({model:'res.company',method:'read',purpose:'classification_identity'},()=>
      ctx.services.rpc('res.company','read',[[ctx.registry.identity.companyId],['name','company_registry','vat']]));
    if(!current||current.id!==ctx.registry.identity.companyId)ctx.fail('company_context_unavailable',{owner:'internal_workflow'});
    company={...company,name:current.name,companyRegistry:current.company_registry??null,vat:current.vat??null};
  }
  const classification = await classifyDocument({...ctx,case:{...ctx.case,data:{...ctx.case.data,company}}});
  if(classification.reason==='company_identity_required')
    ctx.park('company_identity_required',{owner:'internal_workflow',documentId:ctx.event.content.documentId});
  if(ctx.services.interpretInvoiceStructure&&ctx.services.admitAccounting!==false&&
     (classification.kind==='expense_receipt'||classification.completeness==='mixed'&&['invoice','credit_note','expense_receipt','NONE'].includes(classification.kind)||
      classification.reason&&['invoice','credit_note','NONE',null].includes(classification.kind)||
      classification.reason&&/\.(jpe?g|png)$/i.test(ctx.registry.extraction(classification.sourceId)?.provenance.sourcePath??''))){
    ctx.enqueue('invoice.structure_requested',{documentId:ctx.event.content.documentId,sourceId:classification.sourceId,sourceHash:classification.sourceHash,classification},{dependencies:EVIDENCE_DEPENDENCIES});
    ctx.finalize();return;
  }
  ctx.enqueue("document.classified", { documentId: ctx.event.content.documentId, sourceId: classification.sourceId, classification,companyContext:company },
    { id: `${ctx.event.id}:classified`, caseId: ctx.event.caseId,
      tags:{run_id:ctx.services.runId??ctx.event.tags.run_id??null,resolved_event_id:ctx.event.id} });
  ctx.finalize();
}

const ACCOUNTING_SOURCE_KINDS = new Set(["invoice", "credit_note", "pos_receipt", "pos_exception", "bank_statement", "opening_balance"]);

// document.classified: archive publication and the accounting admission gate
// (the former archive and readiness nodes). The archived copy is a durable
// emission: it is the record of a file side effect and survives a later
// park/failure of this same event. Admitted sources fan out to the typed
// accounting event for their economic kind.
export async function documentClassified(ctx) {
  const classification = ctx.event.content.classification ?? getEvent(ctx.registry, ctx.event.parentId)?.result;
  if (!classification) ctx.fail("classification_unavailable", { owner: "internal_review" });
  if (classification.kind !== "correspondence" && classification.scope === "unrelated") ctx.skip("unrelated_document_retained_privately");
  const source = ctx.evidence.find((e) => e.id === classification.sourceId) ?? ctx.registry.extraction(classification.sourceId);
  if(!source||(ctx.event.content.documentId&&source.document_id!==ctx.event.content.documentId)||source.source_hash!==classification.sourceHash)
    ctx.fail('classification_source_unavailable',{owner:'internal_review'});
  const extension = extname(source.provenance.sourcePath).toLowerCase();
  if (!/^\.[a-z0-9]{1,10}$/.test(extension)) ctx.fail("unsupported_source_extension");
  const period = classification.category === "payroll_social" ? `/${classification.period ?? "undated"}` : "";
  const plan = { documentId: source.document_id, sourcePath: source.provenance.sourcePath, sourceHash: source.source_hash,
    archivePath: `archive/${classification.category}/${classification.fiscalYear ?? "undated"}${period}/${source.document_id}${extension}` };
  // Native effects require real Odoo record identities. File publication
  // instead owns an immutable private intent and exact hash recovery.
  let archive;
  try {
    archive = await ctx.services.archive.copy(plan);
  } catch (error) {
    ctx.fail("archive_publication_requires_review", { owner: "internal_review", message: error.message, plan });
  }
  ctx.enqueue("document.archived", { documentId: plan.documentId, category: classification.category, ...archive },
    { caseId: ctx.event.caseId, durable: true });
  if(ctx.event.content.invoiceStructures){
    await dispatchStructuredInvoices(ctx,ctx.event.content.invoiceStructures,{id:source.document_id,sourceSha256:source.source_hash,intakeCaseId:ctx.event.caseId,text:source.text,extraction:source.provenance.extractionContext});
    ctx.finalize();return;
  }
  if (classification.reason) {
    if(classification.kind==='supporting'&&classification.completeness==='single'&&
      ['uncertain_classification','tenant_relationship_requires_review'].includes(classification.reason)&&
      (!classification.scope||classification.scope==='unclear')){
      ctx.enqueue('document.relationship_required',{classification},{dependencies:relationshipDependencies});
      ctx.finalize();return;
    }
    if(classification.kind==='bank_statement'&&classification.completeness==='single'&&
      ['uncertain_classification','tenant_relationship_requires_review','tenant_role_unresolved'].includes(classification.reason)&&
      (classification.scope==='unclear'||classification.scope==null||classification.companyRole==='NONE')){
      ctx.enqueue('bank_statement.context_requested',{documentId:source.document_id,sourceHash:source.source_hash},{dependencies:bankContextDependencies});
      ctx.finalize();return;
    }
    ctx.enqueue("document.review_required", {reason:classification.reason,classification});
    ctx.finalize();return;
  }
  const kind = classification.kind;
  if(kind==='workforce_information'){
    ctx.enqueue('workforce.evidence_received',{documentId:source.document_id},{id:`workforce:${source.source_hash}`,dependencies:['document.classified','document.archived']});
    ctx.finalize();return;
  }
  if(kind==='correspondence'){
    ctx.enqueue('administrative_correspondence.received',{documentId:source.document_id,sourceId:source.id,sourceHash:source.source_hash});
    ctx.finalize();return;
  }
  if (ctx.services.admitAccounting !== false && (ACCOUNTING_SOURCE_KINDS.has(kind) || kind === "payroll_inputs")) {
    const caseKind = kind === "payroll_inputs" ? "payroll" : kind;
    const caseId = `accounting:${caseKind}:${hash([source.source_hash])}`;
    ensureAccountingCase(ctx.registry, { kind: caseKind, caseId, sourceIds: [source.document_id], intakeCaseId: ctx.event.caseId });
    // The same bytes can arrive again under a new document occurrence. The
    // economic event belongs to the source hash and keeps its original
    // immutable documentId and creation run; the new occurrence is archived
    // above without trying to replace that envelope.
    const admitted = getEvent(ctx.registry, caseId);
    if (admitted && (admitted.kind !== `${kind}.received` || admitted.content.sourceHash !== source.source_hash))
      ctx.fail('accounting_source_identity_conflict', {caseId, sourceHash:source.source_hash});
    // Durable: accounting candidacy does not depend on fiscal-period dating.
    // The envelope pins the business identity (source file), not the
    // extraction, so re-classification deduplicates instead of conflicting.
    if (!admitted) ctx.enqueue(`${kind}.received`, { documentId: source.document_id, sourceHash: source.source_hash },
      { id: caseId, caseId, dependencies: kind === "opening_balance" ? openingDependencies : kind === "payroll_inputs" ? payrollDependencies : kind==='bank_statement'?['document.classified','document.archived','hint.bank']:['invoice','credit_note'].includes(kind)?EVIDENCE_DEPENDENCIES:["document.classified", "document.archived"], durable: true });
  }
  // Dating and economic-case linking are subsequent workflows. Never use
  // a filename, current year, or email date as a fiscal-year assignment.
  if (PERIOD_KINDS.has(kind)&&(!classification.fiscalYear || (classification.category === "payroll_social" && !classification.period)))
    ctx.enqueue("document.period_required", {documentId:source.document_id}, {dependencies:PERIOD_DEPENDENCIES});
  ctx.finalize();
}
export async function documentReview(ctx){ctx.fail(ctx.event.content.reason,{owner:'internal_review',classification:ctx.event.content.classification});}
export async function documentPeriod(ctx){
 const rows=ctx.registry.all("SELECT id,content FROM domain_events WHERE case_id=? AND kind='document.classified' ORDER BY rowid DESC",ctx.event.caseId);
 const row=rows.find(r=>JSON.parse(r.content).classification),classification=row&&JSON.parse(row.content).classification;
 if(!classification)ctx.park('fiscal_period_resolution_required',{owner:'internal_workflow'});
 const source=ctx.evidence.find(e=>e.id===classification.sourceId&&e.document_id===ctx.event.content.documentId)??ctx.registry.extraction(classification.sourceId);
 if(!source||source.document_id!==ctx.event.content.documentId||source.source_hash!==classification.sourceHash)ctx.park('document_period_source_unavailable',{owner:'internal_workflow'});
 let facets=null,evidence=null,applicability='dated';
 if(classification.fiscalYear&&(classification.category!=='payroll_social'||classification.period))facets={fiscalYear:classification.fiscalYear,period:classification.period};
 else if(!PERIOD_KINDS.has(classification.kind))applicability='reference';
 else{
  evidence=downstreamDocumentDates(ctx.registry,source);
  if(!evidence)ctx.park('fiscal_period_resolution_required',{owner:'internal_workflow'});
  facets=dateFacets(evidence,ctx.case.data.company);
  if(!facets)ctx.park('company_fiscal_period_unresolved',{owner:'internal_workflow'});
 }
 ctx.enqueue('document.period_resolved',{documentId:source.document_id,sourceHash:source.source_hash,classificationEventId:row.id,applicability,...facets,evidence:evidence??{eventId:row.id,kind:'document.classified',sourceId:source.id}},
  {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:[{eventId:evidence?.eventId??row.id,documentId:source.document_id,sha256:source.source_hash}]}});
 ctx.finalize();
}
