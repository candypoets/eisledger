import {validateAccountInterpretation} from './account_interpreter.mjs';
import {requireRpc,stageServices,rid} from './accounting_services.mjs';

const ids=value=>(value??[]).map(rid).sort((a,b)=>a-b);
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);

// A source-backed correction of an already posted POS revenue line. The
// immutable request names the exact line and its prior native state; Odoo
// performs the ledger change and readback. No amount or tax is recalculated.
export async function posAccountCorrection(ctx){
 requireRpc(ctx);
 const c=ctx.event.content,companyId=ctx.registry.identity.companyId;
 const integer=value=>Number.isSafeInteger(value)&&value>0;
 if(![c.moveId,c.lineId,c.expectedAccountId,c.targetAccountId].every(integer)||
    c.expectedAccountId===c.targetAccountId||typeof c.sourceReference!=='string'||!c.sourceReference||
    typeof c.sourceHash!=='string'||!c.sourceHash||typeof c.documentId!=='string'||!c.documentId||
    typeof c.extractionId!=='string'||!c.extractionId||!integer(c.expectedLine?.id))
   ctx.review('pos_account_correction_invalid_request',{owner:'internal_review'});
 const extraction=ctx.registry.extraction(c.extractionId);
 if(!extraction||extraction.document_id!==c.documentId||extraction.source_hash!==c.sourceHash||
    extraction.provenance?.sourcePath!==c.sourcePath||!extraction.text.includes(c.sourceReference))
   ctx.review('pos_account_correction_source_mismatch',{owner:'internal_review'});
 await ctx.read({source:'workspace',operation:'verify_original',sourceHash:c.sourceHash},
   ()=>ctx.services.archive.verifySource({sourcePath:c.sourcePath,sourceHash:c.sourceHash}));
 const services=stageServices(ctx,'pos.account_correction');
 const run=async()=>{
  const [move]=await services.rpc('account.move','read',[[c.moveId],['company_id','state','move_type','ref','amount_total']]);
  if(!move||rid(move.company_id)!==companyId||move.state!=='posted'||move.move_type!=='out_receipt'||move.ref!==c.sourceReference)
    ctx.review('pos_account_correction_move_mismatch',{owner:'internal_review'});
  const accounts=await services.rpc('account.account','read',[[c.expectedAccountId,c.targetAccountId],['company_id','code','name','account_type','deprecated']]);
  const prior=accounts.find(a=>a.id===c.expectedAccountId),target=accounts.find(a=>a.id===c.targetAccountId);
  if(!prior||!target||accounts.length!==2||accounts.some(a=>rid(a.company_id)!==companyId||a.account_type!=='income'||a.deprecated)||
     typeof c.targetCode!=='string'||target.code!==c.targetCode)
    ctx.review('pos_account_correction_account_mismatch',{owner:'internal_review'});
  const candidates=[{id:target.id,meaning:`${target.code} ${target.name}`}];
  const evidence=[];
  for(const item of c.interpretation?.evidence??[]){
   const row=ctx.registry.get('SELECT id FROM extractions WHERE document_id=? AND text LIKE ? ORDER BY rowid DESC LIMIT 1',item.document_id,`%${item.quote}%`);
   if(!row)ctx.review('pos_account_correction_evidence_unavailable',{owner:'internal_review'});
   const source=ctx.registry.extraction(row.id);
   evidence.push({id:source.document_id,text:source.text});
  }
  let validated;
  try { validated=validateAccountInterpretation(c.interpretation,
   {primaryInvoice:{id:c.documentId,text:extraction.text},supportingEvidence:evidence.filter(e=>e.id!==c.documentId),accounts:candidates}); }
  catch { ctx.review('pos_account_correction_interpretation_invalid',{owner:'internal_review'}); }
  if(validated.account_id!==target.id)ctx.review('pos_account_correction_target_mismatch',{owner:'internal_review'});
  const fields=['move_id','company_id','account_id','debit','credit','tax_ids','matched_debit_ids','matched_credit_ids'];
  const [before]=await services.rpc('account.move.line','read',[[c.lineId],fields]);
  const stable=line=>({id:line?.id,moveId:rid(line?.move_id),companyId:rid(line?.company_id),debit:line?.debit,credit:line?.credit,taxIds:ids(line?.tax_ids)});
  const expected={id:c.expectedLine.id,moveId:c.moveId,companyId,debit:c.expectedLine.debit,credit:c.expectedLine.credit,taxIds:ids(c.expectedLine.taxIds)};
  if(!before||!same(stable(before),expected)||before.id!==c.lineId||before.credit<=0||
     (before.matched_debit_ids??[]).length||(before.matched_credit_ids??[]).length||
     ![c.expectedAccountId,c.targetAccountId].includes(rid(before.account_id)))
    ctx.review('pos_account_correction_line_mismatch',{owner:'internal_review'});
  if(rid(before.account_id)===c.expectedAccountId)
   await services.rpc('account.move.line','write',[[c.lineId],{account_id:c.targetAccountId}]);
  const [after]=await services.rpc('account.move.line','read',[[c.lineId],fields]);
  const [moveAfter]=await services.rpc('account.move','read',[[c.moveId],['company_id','state','move_type','ref','amount_total']]);
  if(!same(stable(after),expected)||rid(after.account_id)!==c.targetAccountId||
     moveAfter?.state!=='posted'||rid(moveAfter.company_id)!==companyId||
     moveAfter.move_type!==move.move_type||moveAfter.ref!==move.ref||moveAfter.amount_total!==move.amount_total)
    ctx.review('pos_account_correction_native_readback_mismatch',{owner:'internal_review'});
  ctx.enqueue('pos_receipt.account_reclassified',{
   moveId:c.moveId,lineId:c.lineId,fromAccountId:c.expectedAccountId,toAccountId:c.targetAccountId,
   accountCode:target.code,sourceHash:c.sourceHash,sourceDocumentId:c.documentId,
   records:[{model:'account.move.line',id:c.lineId},{model:'account.move',id:c.moveId}]},
   {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:c.originalTreatmentEventId??ctx.event.id,
    unblocked_by:[{document_id:c.documentId,sha256:c.sourceHash},{model:'account.move.line',id:c.lineId,account_id:c.targetAccountId}]}});
  ctx.finalize();
 };
 return (ctx.services.withLock??((_key,fn)=>fn()))(`pos-account-correction:${c.moveId}`,run);
}

export const posAccountCorrectionCatalog={
 'pos_receipt.account_reclassification_requested':{handler:posAccountCorrection,version:'1'},
 'pos_receipt.account_reclassified':{terminal:true},
};
