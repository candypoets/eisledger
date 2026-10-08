import {documentClassificationDependencies} from './document_events.mjs';
import {getEvent} from '../workflow-runtime/index.mjs';
import {stageServices} from './accounting_services.mjs';

const normalized=value=>String(value??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
const compactName=value=>normalized(value).replace(/\s+/gu,'');
const normalizedRcs=value=>String(value??'').replace(/\s+/gu,'').toUpperCase();
const placeholder=value=>!value||/^company name pending verification$/i.test(value)||/^eisledger tenant tnt_[a-z0-9]+$/i.test(value);

export async function mailInterpretRequested(ctx){
 if(typeof ctx.services.interpretMail!=='function')ctx.fail('mail_interpreter_unavailable',{owner:'internal_workflow'});
 const message=getEvent(ctx.registry,ctx.event.parentId)?.content?.message;
 if(!message)ctx.fail('mail_source_unavailable',{owner:'internal_workflow'});
 const result=await ctx.services.interpretMail(message);
 const source={mailEventId:ctx.event.parentId,messageId:ctx.services.job?.message?.external_message_id??null};
 ctx.enqueue('email.interpreted',{source,goal:result.goal,hints:result.hints},{id:`${ctx.event.id}:interpreted`});
 for(const [index,hint] of result.hints.entries())
  ctx.enqueue(`hint.${hint.kind}`,{source,hint,index},{id:`${ctx.event.id}:hint:${index}`});
 // Hints exist before any first-pass classifier can be dispatched. They need
 // not have finished: classifiers can park and wake on hint.company finalization.
 for(const document of getEvent(ctx.registry,ctx.event.parentId)?.content.documents??[])
  if(!ctx.services.operatorPlan?.document_hashes||ctx.services.operatorPlan.document_hashes.includes(document.sourceHash))
  if(!getEvent(ctx.registry,`${document.caseId}:${document.extractionId}`))ctx.enqueue('document.received',{documentId:document.documentId,extractionId:document.extractionId},
   {id:`${document.caseId}:${document.extractionId}`,caseId:document.caseId,parentId:ctx.event.parentId,dependencies:documentClassificationDependencies});
 ctx.finalize();
}

// Each domain receives a separate, source-bound event. A hint alone never
// proves a ledger fact or authorizes an Odoo write. Domain reconciliation can
// later consume these immutable records at its own recoverable boundary.
function recordHint(kind){return async ctx=>{
 const {source,hint,index}=ctx.event.content;
 const message=getEvent(ctx.registry,source?.mailEventId)?.content?.message;
 if(hint?.kind!==kind||!message||typeof hint.quote!=='string'||
    !`${message.subject??''}\n${message.body??''}`.includes(hint.quote))
  ctx.fail('hint_source_unavailable',{owner:'internal_workflow'});
 ctx.enqueue('hint.recorded',{source,hint,index,disposition:'context_only'},{id:`${ctx.event.id}:recorded`});
 ctx.finalize();
};}

export async function companyHint(ctx){
 const {source,hint,index}=ctx.event.content;
 const message=getEvent(ctx.registry,source?.mailEventId)?.content?.message;
 if(hint?.kind!=='company'||!message||typeof hint.quote!=='string'||
    !`${message.subject??''}\n${message.body??''}`.includes(hint.quote))
  ctx.fail('hint_source_unavailable',{owner:'internal_workflow'});
 if(typeof ctx.services.resolveCompanyHint!=='function'||!ctx.services.companyResearch)
  ctx.fail('company_research_adapter_unavailable',{owner:'internal_workflow'});
 const recovered=ctx.registry.all("SELECT content FROM domain_events WHERE kind='accounting.recovery_decided' AND bucket='finalized' ORDER BY rowid DESC")
  .map(row=>JSON.parse(row.content)).find(row=>row.eventId===ctx.event.id&&row.companyIdentity);
 const identity=recovered?recovered.companyIdentity:await ctx.services.resolveCompanyHint(hint);
 let odoo=null;
 if(ctx.services.rpc){
  const rows=await ctx.read({model:'res.company',method:'read',fields:['name','company_registry']},()=>
   ctx.services.rpc('res.company','read',[[ctx.registry.identity.companyId],['name','company_registry']]));
  odoo=rows?.[0]??null;
 }
 let response=identity.rcs?await ctx.read({source:'statec',operation:'search_rcs',rcs:identity.rcs},()=>ctx.services.companyResearch.searchRcs(identity.rcs)):
  identity.name?await ctx.read({source:'statec',operation:'search_name',name:identity.name},()=>ctx.services.companyResearch.searchName(identity.name)):null;
 let queryUsed=identity.rcs?{rcs:identity.rcs}:identity.name?{name:identity.name}:null;
 if(identity.name&&!identity.rcs&&Array.isArray(response?.results)&&response.results.length===0){
  const distinctive=identity.name.match(/[\p{L}\p{N}]{4,}/u)?.[0];
  if(distinctive&&normalized(distinctive)!==normalized(identity.name)){
   response=await ctx.read({source:'statec',operation:'search_name',name:distinctive},()=>ctx.services.companyResearch.searchName(distinctive));
   queryUsed={name:distinctive,fallbackFrom:identity.name};
  }
 }
 const candidates=response?.results??[];
 if(!Array.isArray(candidates)||candidates.length>10)ctx.fail('company_research_invalid_response',{owner:'internal_workflow'});
 const exact=candidates.filter(candidate=>identity.rcs?
  normalizedRcs(candidate.rcs_number)===normalizedRcs(identity.rcs):
  [candidate.legal_name,...(candidate.published_names??[])].some(name=>compactName(name)===compactName(identity.name)));
 const match=exact.length===1?exact[0]:null;
 const status=!identity.name&&!identity.rcs?'identity_unstated':
  exact.length>1?'ambiguous_public_identity':!match?(candidates.length?'candidate_requires_review':'no_public_candidate'):
  odoo?.company_registry&&normalizedRcs(odoo.company_registry)!==normalizedRcs(match.rcs_number)?'odoo_rcs_conflict':
  odoo?.company_registry&&normalizedRcs(odoo.company_registry)===normalizedRcs(match.rcs_number)?'odoo_rcs_aligned':
  identity.rcs?'client_rcs_public_match':'name_candidate_only';
 let publicEvidence=null;
 if(match&&typeof ctx.services.companyResearch.profile==='function'&&typeof ctx.services.companyResearch.filing==='function'){
  const profile=await ctx.read({source:'statec',operation:'profile',rcs:match.rcs_number},()=>ctx.services.companyResearch.profile(match.rcs_number));
  if(normalizedRcs(profile?.rcs_number)!==normalizedRcs(match.rcs_number)||!profile.identity_filing_id)
   ctx.fail('company_research_invalid_profile',{owner:'internal_workflow'});
  const filing=await ctx.read({source:'statec',operation:'identity_filing',filingId:profile.identity_filing_id},()=>ctx.services.companyResearch.filing(profile.identity_filing_id));
  if(filing?.filing_id!==profile.identity_filing_id||normalizedRcs(filing.rcs_number)!==normalizedRcs(match.rcs_number)||
     compactName(filing.legal_name)!==compactName(profile.legal_name)||
     !Array.isArray(filing.sources)||!filing.sources.some(item=>/^[a-f0-9]{64}$/i.test(item.archive_sha256??'')))
   ctx.fail('company_research_invalid_filing',{owner:'internal_workflow'});
  publicEvidence={identityFilingId:profile.identity_filing_id,identityDepositedAt:profile.identity_deposited_at??null,
   legalName:profile.legal_name,publishedNames:profile.published_names??[],sources:filing.sources};
 }
 const research={source,hint,index,identity,odoo,candidates,queryUsed,retrievedAt:new Date().toISOString(),
  matching:response?.matching??null,status,matchedRcs:match?.rcs_number??null,publicEvidence,
  conclusion:'Public historical filings and an email assertion support the selected company identity; conflicting established Odoo identities require review.'};
 await (ctx.services.withLock??((_key,run)=>run()))(`company-identity:${ctx.registry.identity.companyId}`,()=>applyCompanyResearch(ctx,research));
}

export async function companyResearched(ctx){
 // Compatibility for previously persisted research events; new hints perform
 // the native operation themselves before signaling their dependencies.
 return applyCompanyResearch(ctx,ctx.event.content);
}
async function applyCompanyResearch(ctx,research){
 const {status,identity,matchedRcs,publicEvidence}=research;
 if(!['name_candidate_only','client_rcs_public_match','odoo_rcs_aligned','odoo_rcs_conflict'].includes(status)||!matchedRcs){ctx.enqueue('hint.recorded',research,{id:`${ctx.event.id}:recorded`});ctx.finalize();return;}
 if(!ctx.services.rpc||!publicEvidence){ctx.fail('company_identity_write_unavailable',{owner:'internal_workflow'});}
 const candidate=research.candidates.find(item=>normalizedRcs(item.rcs_number)===normalizedRcs(matchedRcs));
 if(!candidate||!publicEvidence.legalName||![candidate.legal_name,...(candidate.published_names??[])].some(name=>compactName(name)===compactName(publicEvidence.legalName)))
  ctx.fail('company_identity_evidence_conflict',{owner:'internal_review'});
 if(identity.name&&![candidate.legal_name,...(candidate.published_names??[])].some(name=>compactName(name)===compactName(identity.name))&&
    normalizedRcs(identity.rcs)!==normalizedRcs(matchedRcs))
  ctx.fail('company_identity_evidence_conflict',{owner:'internal_review'});
 const services=stageServices(ctx,`company-hint-${ctx.event.id}`);
 const [current]=await services.rpc('res.company','read',[[services.companyId],['name','company_registry']]);
 if(!current||current.id!==services.companyId)ctx.fail('company_odoo_identity_unavailable',{owner:'internal_workflow'});
 const named=!placeholder(current.name);
 const alignedName=[publicEvidence.legalName,...(candidate.published_names??[])].some(name=>compactName(name)===compactName(current.name));
 const alignedRcs=current.company_registry&&normalizedRcs(current.company_registry)===normalizedRcs(matchedRcs);
 const enrich=named&&!current.company_registry&&alignedName;
 const values=enrich?{company_registry:matchedRcs}:{name:publicEvidence.legalName,company_registry:matchedRcs};
 if((named||current.company_registry)&&!enrich){
  const prior=services.confirmedResult('res.company','write',[[services.companyId],values]);
  const recovered=prior.known&&prior.value===true&&Object.entries(values).every(([key,value])=>current[key]===value);
  const verifiedExisting=alignedRcs&&alignedName;
  if(!recovered&&!verifiedExisting){
   ctx.enqueue('hint.recorded',{...research,researchEventId:ctx.event.id,source:research.source,
    odoo:{model:'res.company',id:services.companyId,name:current.name,companyRegistry:current.company_registry},
    disposition:'unchanged_existing_company'}, {id:`${ctx.event.id}:recorded`});
   ctx.finalize();return;
  }
 }else if(await services.rpc('res.company','write',[[services.companyId],values])!==true)
  ctx.fail('company_odoo_identity_write_failed',{owner:'internal_workflow'});
 const [readback]=await services.rpc('res.company','read',[[services.companyId],['name','company_registry']]);
 if(!readback||readback.id!==services.companyId||
    Object.entries(values).some(([key,value])=>readback[key]!==value)||
    normalizedRcs(readback.company_registry)!==normalizedRcs(matchedRcs))
  ctx.fail('company_odoo_identity_readback_mismatch',{owner:'internal_workflow'});
 ctx.enqueue('hint.recorded',{...research,disposition:'verified_company',researchEventId:ctx.event.id,source:research.source,
  odoo:{model:'res.company',id:services.companyId,name:readback.name,companyRegistry:readback.company_registry},
  records:[{model:'res.company',id:services.companyId,state:'verified',name:readback.name,company_registry:readback.company_registry}],
  values,fieldSources:{name:{mailQuote:research.hint.quote,mailEventId:research.source.mailEventId,messageId:research.source.messageId??null,
   filingId:publicEvidence.identityFilingId,sources:publicEvidence.sources},
   company_registry:{mailQuote:research.hint.quote,mailEventId:research.source.mailEventId,messageId:research.source.messageId??null,
    filingId:publicEvidence.identityFilingId,sources:publicEvidence.sources}}},
  {id:`${ctx.event.id}:recorded`});
 ctx.finalize();
}
export const mailHintCatalog={
 'email.interpret_requested':{handler:mailInterpretRequested,version:'4'},
 'email.interpreted':{terminal:true},
 'hint.company':{handler:companyHint,version:'4'},
 'hint.company_researched':{handler:companyResearched,version:'2'},
 'hint.company_updated':{terminal:true},
 'hint.company_existing':{terminal:true},
 'hint.invoice':{handler:recordHint('invoice'),version:'1'},
 'hint.bank':{handler:recordHint('bank'),version:'1'},
 'hint.other':{handler:recordHint('other'),version:'1'},
 'hint.recorded':{terminal:true},
};
