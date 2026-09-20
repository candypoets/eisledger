import {classifyPos} from './pos_classification.mjs';
import {selectPosContext} from './pos_context.mjs';

export const supportedTender=r=>['cash','card','bank','mixed'].includes(r.pos?.tender?.choice)&&Boolean(r.tenderEvidence);
export const posContextCandidates=(known,source)=>[...known].filter(d=>d.id!==source.id&&!['pos_sales','pos_receipt','bank_statement'].includes(d.kind));

// Read-only classification: never re-enter sale creation or payment operations.
// Context retrieval remains conservative within the tenant; unknown relevance is
// not excluded using guessed dates or guessed references.
export async function resumePosTender({receipt,candidates,company,jev,save}){
 const warnings=[];
 const contextDocuments=await selectPosContext({document:receipt.source,company,candidates,jev,onWarning:w=>warnings.push(w)});
 save('context.json',contextDocuments);save('context-warnings.json',warnings);
 const decisions=await classifyPos({documents:[receipt.source],contextDocuments,company,jev,save});
 const evidence=[receipt.source,...contextDocuments].find(d=>d.id===decisions.tenderEvidence.choice);
 // A new interpretation of an already-posted sale requires review, not a
 // silent account change or a second posting.
 if(decisions.form.choice!=='sale'||decisions.economicOrigin.choice!==receipt.result.pos?.economicOrigin?.choice){
  return {resolved:false,review:true,reason:'new_evidence_conflicts_with_posted_sale',decisions};
 }
 if(!evidence||!['cash','card','bank','mixed'].includes(decisions.tender.choice))return {resolved:false,decisions};
 receipt.result.pos={...receipt.result.pos,tender:decisions.tender,tenderEvidence:decisions.tenderEvidence};
 receipt.result.tenderEvidence=evidence;
 receipt.result.remaining=(receipt.result.remaining??[]).filter(x=>x!=='tender_evidence_unresolved');
 return {resolved:true,tender:decisions.tender.choice,evidenceId:evidence.id,decisions};
}

