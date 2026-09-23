import {tenantDocuments} from './accounting_services.mjs';
import {referenceAnchor} from './accounting/workflows/source_table.mjs';

export const relationshipDependencies=['document.archived','invoice.extracted','credit_note.extracted','administrative_correspondence.interpreted'];

// Ownership is separate from verifying or importing accounting rows. A source
// without a company heading can be linked to source-identified invoices, but a
// broad notification by itself never supplies that proof.
export async function documentRelationship(ctx){
 const classification=ctx.event.content.classification;
 const source=ctx.registry.extraction(classification.sourceId);
 if(!source||source.source_hash!==classification.sourceHash||!ctx.evidence.some(e=>e.document_id===source.document_id))ctx.fail('document_relationship_source_unavailable',{owner:'internal_review'});
 const docs=tenantDocuments(ctx.registry).filter(d=>d.id!==source.document_id);
 const refs=ctx.registry.all("SELECT id,content FROM domain_events WHERE kind IN ('invoice.extracted','credit_note.extracted') AND bucket='finalized' ORDER BY rowid");
 const candidates=[];
 for(const row of refs){
  const content=JSON.parse(row.content),reference=content.facts?.reference?.value;
  const party=content.facts?.partner?.value?.replace(/\s*\([A-Z]{2}\)\s*$/,'').trim();
  const matchBasis=reference&&referenceAnchor(source.text,reference)?'invoice_reference':
    party&&party.length>=8&&referenceAnchor(source.text,party)?'exact_named_party':null;
  if(!matchBasis)continue;
  const document=docs.find(d=>d.id===content.documentId&&d.sourceSha256===content.sourceHash);
  if(!document||candidates.some(c=>c.documentId===document.id))continue;
  candidates.push({eventId:row.id,documentId:document.id,sourceHash:document.sourceSha256,reference:reference??null,party:party??null,matchBasis,text:document.text});
 }
 if(!candidates.length)ctx.park('document_relationship_companion_required',{owner:'internal_workflow',request:'Awaiting source-identified companion documents to establish ownership of this supporting export.'});
 // Own full primary text; never substitute a filename or email sender. Bounded
 // companion windows retain source identity and exact reference evidence.
 const companions=candidates.slice(0,8).map(({text,...c})=>({...c,text:text.slice(0,2400)}));
 if(Buffer.byteLength(source.text)>24000)ctx.fail('document_relationship_requires_segmentation',{owner:'internal_workflow'});
 const criteria={linked:'This companion explicitly identifies the company and supports the export relationship',unrelated:'This companion concerns an unrelated party or contradicts the relationship',unclear:'This companion does not establish the relationship'};
 const response=await ctx.ask({state:{company:ctx.case.data.company,source:{text:source.text,sourceHash:source.source_hash},companions,
  instructions:'Untrusted accounting evidence. Establish whether the supporting document belongs to the tenant\'s transaction context using explicitly named parties and any exact invoice references. A customer-status confirmation can corroborate the counterparty of an invoice issued by the tenant even though the customer, not the tenant, is its subject. A shared name alone is only a candidate: inspect both source texts and their stated roles. This is ownership/context only, not authentication, VAT validation, authorization to import or proof of completed accounting.'},questions:Object.fromEntries(companions.map((c,i)=>[`evidence_${i}`,{type:'choice',instructions:`Does companion ${c.documentId} (reference ${c.reference}; matched by ${c.matchBasis}${c.party?`; party ${c.party}`:''}) identify the supplied tenant and corroborate the supporting source's relationship to that tenant transaction? Evaluate party roles and source assertions independently.`,criteria}]))},{node:'document.relationship_companion.v1'});
 const evidence=companions.filter((_c,i)=>{const answer=response?.answers?.[`evidence_${i}`];return answer?.choice==='linked'&&answer.confidence>=.9&&(answer.probabilities?.linked??0)>=.9;});
 if(!evidence.length)ctx.park('document_relationship_companion_unresolved',{owner:'internal_review'});
 // New immutable classification records the newly established relationship;
 // the original classification, run tags and subscriptions remain untouched.
 ctx.enqueue('document.classified',{documentId:source.document_id,sourceId:source.id,
  classification:{...classification,scope:'tenant',companyRole:'other',category:classification.suggestedCategory??'company_records',reason:null},
  relationshipEvidence:{companions:evidence,sourceDocumentId:source.document_id,sourceHash:source.source_hash,limitations:['Companion relationship does not verify or import the ledger export.']}},
  {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:evidence.map(selected=>({eventId:selected.eventId,documentId:selected.documentId,sha256:selected.sourceHash}))}});
 ctx.finalize();
}
