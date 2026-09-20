import {posExceptionFlow} from './pos_exception_flow.mjs';
import {classifyPosRoute} from './pos_routes.mjs';
import {invoiceFlow} from './invoice.mjs';
import {classifyPos} from './pos_classification.mjs';

// POS-specific source and tender decisions; reuse the native sale input contract.
// A settlement advice is never a second sale. No payment is inferred from a total.
export async function posFlow(args){
 const {documents,contextDocuments=[],rpc,companyId,jev,save}=args;
 if(documents.length!==1)return {status:'unresolved',unresolved:['pos_source_requires_decomposition']};
 const source=({id,text,sourceSha256,textSha256})=>({id,text,sourceSha256,textSha256});
 const company=(await rpc('res.company','read',[[companyId],['name','currency_id','partner_id','transfer_account_id']]))[0];
 const route=await classifyPosRoute({document:documents[0],contextDocuments,company,jev,save});
 if(route.executor==='pos_exception')return posExceptionFlow({document:documents[0],route,company,rpc,jev,save,decisionDirectory:args.decisionDirectory});
 if(route.branch!=='sale')return {status:route.status==='needs_review'?'needs_review':'unresolved',route,unresolved:[route.reason??'pos_'+route.branch+'_requires_separate_operation']};
 const decisions=await classifyPos({documents,contextDocuments,company,jev,save});
 if(decisions.form.choice!=='sale')return {status:'unresolved',pos:decisions,unresolved:['pos_'+decisions.form.choice+'_requires_separate_operation']};
 if(['NONE','AMBIGUOUS'].includes(decisions.economicOrigin.choice))return {status:'unresolved',pos:decisions,unresolved:['pos_economic_origin']};
 const result=await invoiceFlow({...args,receiptMode:true,classificationContext:{economicOrigin:decisions.economicOrigin,instruction:'Match the revenue account to this source-supported origin: bought-in merchandise is resale, not own production. Select only supplied Odoo accounts; never infer manufacturing from the word goods.'}});
 const evidence=[...documents,...contextDocuments].find(d=>d.id===decisions.tenderEvidence.choice);
 return {...result,route,pos:decisions,tenderEvidence:evidence?source(evidence):null,saleStatus:result.status,
  paymentStatus:'unresolved',remaining:[...(result.remaining??[]),evidence&&['cash','card','bank'].includes(decisions.tender.choice)?'native_'+decisions.tender.choice+'_settlement_and_reconciliation':'tender_evidence_unresolved'],
  completePos:false};
}

