import {tenantDocuments} from './accounting_services.mjs';

export const correctionDependencies=Object.freeze(['document.classified','document.archived','credit_note.posted','invoice.posted','accounting.ledger_adjusted']);

function mentionsReference(text,reference){
 const escaped=reference.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
 return new RegExp(`(?<![\\p{L}\\p{N}])${escaped}(?![\\p{L}\\p{N}])`,'iu').test(text);
}

export async function correctionRequested(ctx){
 const documents=new Map(tenantDocuments(ctx.registry).map(document=>[document.id,document]));
 const ids=ctx.event.content.documentIds??[];
 if(!ids.length)ctx.park('correction_source_missing',{owner:'client',request:'Please provide the correction document and identify the record it changes.'});
 const missing=ids.filter(id=>!documents.has(id));
 if(missing.length)ctx.park('correction_evidence_awaiting_archive',{owner:'internal_workflow',documentIds:missing});
 const posted=ctx.registry.all("SELECT kind,content FROM domain_events WHERE root_id=? AND kind IN ('credit_note.posted','invoice.posted') AND bucket='finalized'",ctx.event.rootId)
  .map(row=>({kind:row.kind,...JSON.parse(row.content)}));
 const byDocument=new Map(posted.map(event=>[event.documentId,event]));
 const references=posted.map(event=>({reference:event.result?.posted?.ref,documentId:event.documentId,records:event.records??[]}))
  .filter(item=>typeof item.reference==='string'&&item.reference.trim());
 const awaiting=ids.filter(id=>['credit_note','invoice'].includes(documents.get(id).kind)&&!byDocument.has(id));
 if(awaiting.length)ctx.park('correction_transaction_awaiting_posting',{owner:'internal_workflow',documentIds:awaiting});
 if(!posted.some(event=>event.kind==='credit_note.posted'))
  ctx.park('correction_credit_or_ledger_route_unavailable',{owner:'internal_workflow',documentIds:ids});
 const unmapped=ids.filter(id=>{
  const document=documents.get(id);
  return !['credit_note','invoice'].includes(document.kind)&&
   !references.some(item=>mentionsReference(document.text,item.reference));
 });
 if(unmapped.length)ctx.park('correction_accounting_route_unavailable',{
  owner:'internal_workflow',documentIds:unmapped,
  explanation:'The retained correction changes earlier accounting beyond the posted credit/replacement documents; a source-backed ledger adjustment handler is not yet available.'});
 const evidence=ids.map(id=>({documentId:id,sha256:documents.get(id).sourceSha256}));
 const records=posted.flatMap(event=>event.records??[]);
 ctx.enqueue('accounting.correction_context_recorded',{documentIds:ids,evidence,records,status:'posted_documents_and_context_verified'},
  {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:[...evidence,...records]}});
 ctx.finalize();
}

export const correctionCatalog={
 'accounting.correction_requested':{handler:correctionRequested,version:'1'},
 'accounting.correction_context_recorded':{terminal:true},
};
