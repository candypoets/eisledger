import {bankMapping} from './accounting/workflows/bank_rows.mjs';
import {dateInput,numericInput} from './accounting/workflows/values.mjs';
import {stageServices,clean,rid} from './accounting_services.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
import {currentBankHints} from './bank_hints.mjs';
export const bankContextDependencies=Object.freeze(['document.classified','document.archived','bank_statement.completed','payments.updated','hint.bank']);
const key=source=>JSON.stringify([dateInput(source.date.value),source.reference.value,numericInput(source.amount.value),source.currency.value]);
const rowSet=rows=>rows.map(row=>key(row.source)).sort();

export async function bankContextRequested(ctx){
 const extraction=ctx.evidence.find(e=>e.document_id===ctx.event.content.documentId&&e.source_hash===ctx.event.content.sourceHash);
 if(!extraction)ctx.fail('bank_export_source_unavailable',{owner:'internal_review'});
 const document={id:extraction.document_id,text:extraction.text,sourceSha256:extraction.source_hash,textSha256:extraction.text_hash,sourcePath:extraction.provenance?.sourcePath};
 const mapped=await bankMapping({...stageServices(ctx,'bank.export.map'),document,resolveIdentity:false});
 if(mapped.status!=='mapped_unbound')ctx.park(mapped.reason??'bank_export_mapping_unresolved',{owner:'internal_workflow'});
 ctx.enqueue('bank_statement.context_mapped',{...ctx.event.content,rows:clean(mapped.rows)},{dependencies:bankContextDependencies});ctx.finalize();
}

// A headerless export can corroborate a verified statement. Every row must
// match by date/reference/currency/amount, including multiplicity, on one
// identified account. No identity is inferred from the sender or filename.
export async function bankContextMapped(ctx){
 const {rows}=ctx.event.content,expected=JSON.stringify(rowSet(rows));
 if(!rows.length)ctx.park('bank_export_rows_required',{owner:'internal_workflow'});
 const extraction=ctx.evidence.find(e=>e.document_id===ctx.event.content.documentId&&e.source_hash===ctx.event.content.sourceHash);
 const classified=ctx.registry.all("SELECT content FROM domain_events WHERE case_id=? AND kind='document.classified' ORDER BY rowid DESC",ctx.event.caseId)
  .map(r=>JSON.parse(r.content)).find(c=>c.classification?.sourceHash===ctx.event.content.sourceHash);
 const hints=currentBankHints(ctx);
 // Existing document admission owns dispatch. Reassess its relationship using
 // current-run hints, then publish a new classification rather than rewriting
 // the original event or configuring Odoo from the hint itself.
 if(extraction&&classified&&hints.length){
  const services=stageServices(ctx,'bank.relationship');
  const [company]=await services.rpc('res.company','read',[[services.companyId],['name','company_registry']]);
  if(!ctx.services.resolveBankRelationship)ctx.fail('bank_relationship_interpreter_unavailable',{owner:'internal_workflow'});
  const answer=await ctx.services.resolveBankRelationship({company,document:{id:extraction.document_id,text:extraction.text},hints});
  if(answer?.decision==='confirmed'){
   const usedHints=hints.filter(h=>answer.hint_ids.includes(h.eventId));
   const evidence={hints:usedHints,decision:answer,runId:ctx.services.runId};
   ctx.enqueue('document.classified',{documentId:extraction.document_id,sourceId:extraction.id,
    classification:{...classified.classification,scope:'tenant',companyRole:'account_holder',category:'bank_statements',reason:null,bankRelationshipEvidence:evidence}},
    {tags:{run_id:ctx.services.runId,resolved_event_id:ctx.event.id,unblocked_by:usedHints.map(h=>({eventId:h.eventId}))}});
   ctx.finalize();return;
  }
 }
 const candidates=new Map();
 for(const event of ctx.registry.all("SELECT id,case_id,content FROM domain_events WHERE kind='bank_statement.completed' AND bucket='finalized'")){
  const content=JSON.parse(event.content);
  if(!content.sourceRows?.length||JSON.stringify(rowSet(content.sourceRows))!==expected)continue;
  const ids=(content.records??[]).filter(r=>r.model==='account.bank.statement.line').map(r=>r.id).sort((a,b)=>a-b);
  if(ids.length!==rows.length||new Set(ids).size!==ids.length)continue;
  candidates.set(hash([content.journalId,ids]),{event,content,ids});
 }
 if(candidates.size!==1){
  if(!candidates.size&&extraction&&classified){
   const services=stageServices(ctx,'bank.relationship.request');
   const [company]=await services.rpc('res.company','read',[[services.companyId],['name']]);
   ctx.park('bank_account_relationship_requires_confirmation',{owner:'client',request:`Please confirm whether the bank accounts on the supplied statements are used for ${company.name}'s company bookkeeping, or are personal accounts containing some company transactions.`,documentId:extraction.document_id});
  }
  ctx.park(candidates.size?'bank_export_account_identity_ambiguous':'bank_export_account_identity_required',{owner:'internal_workflow'});
 }
 const [{event,content,ids}]=candidates.values(),services=stageServices(ctx,'bank.export.verify');
 const [journal]=await services.rpc('account.journal','read',[[content.journalId],['company_id','type','currency_id']]);
 const [company]=await services.rpc('res.company','read',[[services.companyId],['currency_id']]);
 const currency=(journal?.currency_id||company?.currency_id)?.[1];
 const native=await services.rpc('account.bank.statement.line','read',[ids,['company_id','journal_id','date','payment_ref','amount']]);
 if(rid(journal?.company_id)!==services.companyId||!['bank','cash'].includes(journal.type)||native.length!==ids.length||native.some(row=>rid(row.company_id)!==services.companyId||rid(row.journal_id)!==content.journalId))ctx.fail('bank_export_native_scope_mismatch',{owner:'internal_review'});
 const observed=native.map(row=>({source:{date:{value:row.date},reference:{value:row.payment_ref},amount:{value:String(row.amount)},currency:{value:currency}}}));
 if(JSON.stringify(rowSet(observed))!==expected)ctx.fail('bank_export_native_rows_changed',{owner:'internal_review'});
 ctx.registry.linkCases(event.case_id,ctx.event.caseId,'corroborated_evidence');
 const evidence=[{documentId:ctx.event.content.documentId,sha256:ctx.event.content.sourceHash},{eventId:event.id,sha256:content.sourceHash},...ids.map(id=>({model:'account.bank.statement.line',id}))];
 ctx.enqueue('bank_statement.corroborated',{documentId:ctx.event.content.documentId,sourceHash:ctx.event.content.sourceHash,supportingEventId:event.id,records:ids.map(id=>({model:'account.bank.statement.line',id})),evidence},{tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:evidence},dependencies:[]});
 ctx.finalize();
}

export const bankContextCatalog={
 'bank_statement.context_requested':{version:'1',handler:bankContextRequested,description:'Map an export whose account identity requires companion statement evidence.'},
 'bank_statement.context_mapped':{version:'3',handler:bankContextMapped,description:'Resolve statement relationship from current-run bank hints or corroborating imported rows.'},
 'bank_statement.corroborated':{terminal:true,description:'A supplemental export corroborates verified native statement data.'},
};
