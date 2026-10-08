import {unmatchedEvidenceContext} from './bank_review_context.mjs';
import {referenceAnchor} from './accounting/workflows/source_table.mjs';
import {selectReportInputs} from './report_inputs.mjs';
import {resolveReportScope} from './report_scope.mjs';
import {automaticReportScopes} from './automatic_report_scope.mjs';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync,existsSync,lstatSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {hash,json} from '../workflow-runtime/registry.mjs';
import {stageServices,requireRpc,rid,tenantDocuments,EVIDENCE_DEPENDENCIES} from './accounting_services.mjs';
import {payrollDependencies} from './payroll_events.mjs';
import {exportPayrollArtifacts} from './generated_artifacts.mjs';

const bytesHash=bytes=>createHash('sha256').update(bytes).digest('hex');
const reportModels={vat:'lu.vat.declaration',year_end:'lu.annual.accounts',financial_report:'lu.annual.accounts'};
const dependencies=[...EVIDENCE_DEPENDENCIES,'workforce.evidence_recorded','opening_balance.recorded','accounting.configuration_updated','accounting.ledger_adjusted'];
export function publishArtifact(workspace,path,bytes,expected){
 if(!path.startsWith('reports/')||path.split('/').some(p=>['..','.',''].includes(p)))throw Error('Invalid artifact path');
 if(bytesHash(bytes)!==expected)throw Error('Native artifact hash mismatch');
 let current=workspace;
 for(const part of path.split('/')){current=join(current,part);if(existsSync(current)&&lstatSync(current).isSymbolicLink())throw Error('Symlinked artifact path');}
 mkdirSync(dirname(join(workspace,path)),{recursive:true,mode:0o700});
 if(existsSync(join(workspace,path))){if(bytesHash(readFileSync(join(workspace,path)))!==expected)throw Error('Immutable artifact conflict');}
 else writeFileSync(join(workspace,path),bytes,{flag:'wx',mode:0o600,flush:true});
}
async function allRows(rpc,model,domain,fields){
 const rows=[];let after=0;
 for(;;){const batch=await rpc(model,'search_read',[[...domain,['id','>',after]]],{fields,order:'id',limit:200});
  if(!batch.length)return rows;
  if(batch.some(r=>!Number.isSafeInteger(r.id)||r.id<=after))throw Error('Non-advancing native pagination');
  rows.push(...batch);after=batch.at(-1).id;if(batch.length<200)return rows;
 }
}
async function ledgerFingerprint(ctx){
 const rpc=requireRpc(ctx);
 const rows=await allRows(rpc,'account.move',[['company_id','=',ctx.registry.identity.companyId]],['write_date','state']);
 return hash(rows);
}
function completed(ctx,kind){return ctx.registry.all("SELECT * FROM domain_events WHERE kind=? AND bucket='finalized' ORDER BY rowid",kind).map(r=>({...r,content:JSON.parse(r.content),tags:JSON.parse(r.tags??'{}')}));}
export async function accountingSettled(ctx){
 ctx.enqueue('vault.unmatched_review',{runId:ctx.services.runId},{id:`${ctx.event.id}_unmatched`});
 ctx.enqueue('vault.plan',{runId:ctx.services.runId,mailEventId:ctx.event.content.mailEventId},{id:`${ctx.event.id}_plan`,dependencies});
 ctx.finalize();
}
export async function unmatchedReview(ctx){
 if(!ctx.services.rpc){ctx.finalize();return;}
 const services=stageServices(ctx,'vault.unmatched'),rpc=services.rpc;
 const lines=await allRows(rpc,'account.bank.statement.line',[
  ['company_id','=',ctx.registry.identity.companyId],['is_reconciled','=',false],
 ],['date','amount','payment_ref','journal_id','statement_id','partner_id','eisledger_import_key','currency_id','foreign_currency_id','amount_currency']);
 let findings=lines.map(line=>({model:'account.bank.statement.line',id:line.id,date:line.date??null,
  amount:line.amount??null,currencyId:rid(line.currency_id)??null,currency:line.currency_id?.[1]??null,foreignCurrencyId:rid(line.foreign_currency_id)??null,amountCurrency:line.amount_currency??null,reference:line.payment_ref??null,journalId:rid(line.journal_id)??null,
  statementId:rid(line.statement_id)??null,sourceReference:line.eisledger_import_key??null,
  explanation:'Not yet matched in Odoo. This may be an invoice payment, a fee, a transfer, or another transaction requiring clarification.'}));
 if(findings.length){
  const invoiceSources=new Set();
  for(const row of ctx.registry.all("SELECT content FROM domain_events WHERE kind IN ('invoice.extracted','credit_note.extracted')")){
   const value=JSON.parse(row.content),reference=value.facts?.reference?.value;
   if(reference&&findings.some(f=>referenceAnchor(f.reference,reference)))invoiceSources.add(value.documentId);
  }
  const documents=tenantDocuments(ctx.registry).filter(d=>invoiceSources.has(d.id)||['supporting','company_information','correspondence','employer','payroll_inputs'].includes(d.kind));
  const [company]=await rpc('res.company','read',[[ctx.registry.identity.companyId],['name','vat']]);
  findings=await unmatchedEvidenceContext({findings,documents,company,jev:services.jev});
 }
 const path=`reports/review/unmatched-${hash(ctx.services.runId)}-${hash(findings)}.json`;
 const bytes=Buffer.from(json({runId:ctx.services.runId,findings}));publishArtifact(ctx.services.workspace,path,bytes,bytesHash(bytes));
 ctx.enqueue('bank.unmatched_finding',{runId:ctx.services.runId,findings,artifact:{path,sha256:bytesHash(bytes),contentType:'application/json'}},{tags:{run_id:ctx.services.runId}});
 ctx.finalize();
}
export async function vaultPlan(ctx){
 const runId=ctx.services.runId;
 const epoch=ctx.services.operatorPlan?{operatorEpoch:hash(ctx.services.operatorPlan)}:{};
 // Cached native payroll artifacts are selected by immutable preparation identity.
 for(const prepared of completed(ctx,'payroll.prepared')){
  const key=`vault:payroll:${prepared.id}`;
  ctx.enqueue('vault.payroll_export',{preparedEventId:prepared.id,result:prepared.content.result},{id:key,dependencies:[]});
 }
 const routing=completed(ctx,'email.routed').find(e=>e.content.messageId===ctx.event.content.mailEventId)?.content;
 if(routing?.route==='spam'){ctx.finalize({reason:'spam_does_not_prepare_reports'});return;}
 const requested=new Set();
 if(routing?.decisions?.tvaPreparation)requested.add('vat');
 if(routing?.decisions?.yearEndPreparation)requested.add('year_end');
 // Both supported requests use the same annual-accounts artifact.
 if(routing?.decisions?.financialReports)requested.add('year_end');
 // Explicit coordinator policy carries due scope; source-supported client requests
 // are resolved against native drafts. Never manufacture dates or filing frequency.
 const policies=ctx.services.job?.vault_requests??[];
 for(const policy of policies){if(!reportModels[policy.kind])ctx.fail('unknown_vault_request_kind',{owner:'internal_workflow'});requested.add(policy.kind);}
 // Previously requested scopes become stale when the ledger changes, not on every email.
 const known=completed(ctx,'vault.scope_resolved').map(e=>e.content.request);
 const scopes=[...policies,...known];
 for(const kind of requested){
  const explicit=scopes.filter(p=>p.kind===kind);
  if(explicit.length)for(const request of explicit)ctx.enqueue('vault.scope_requested',{request},{id:`vault:scope:${hash({runId,request,...epoch})}`,dependencies});
  else ctx.enqueue('vault.scope_requested',{request:{kind}},{id:`vault:scope:${hash({runId,kind,...epoch})}`,dependencies});
 }
 for(const request of known.filter(p=>!requested.has(p.kind)))ctx.enqueue('vault.scope_requested',{request},{id:`vault:scope:${hash({runId,request,...epoch})}`,dependencies});
 ctx.finalize();
}
function reportSourceFingerprint(ctx){return hash(tenantDocuments(ctx.registry).map(d=>({id:d.id,sha256:d.sourceSha256,textSha256:d.textSha256})).sort((a,b)=>a.id.localeCompare(b.id)));}
export async function vaultScope(ctx){
 const request={...ctx.event.content.request};const model=reportModels[request.kind];
 if(!model)ctx.fail('unsupported_vault_report',{owner:'internal_workflow'});
 const services=stageServices(ctx,'vault.scope'),companyId=ctx.registry.identity.companyId;
 if(request.policy==='ledger_activity'){
  const resolved=await automaticReportScopes({rpc:services.rpc,companyId,kind:request.kind});
  if(resolved.reason&&resolved.reason!=='no_posted_activity'){
   if(resolved.owner==='client')ctx.park(resolved.reason,resolved);
   ctx.fail(resolved.reason,resolved);
  }
  for(const values of resolved.scopes)ctx.enqueue('vault.scope_requested',{request:{kind:request.kind,values},scopeEvidence:resolved.provenance},{dependencies});
  ctx.finalize({reason:resolved.reason??'automatic_report_scopes_resolved'});return;
 }
 if(!request.id&&!request.values){
  const candidates=await services.rpc(model,'search_read',[[['company_id','=',companyId],['state','not in',['externally_submitted','authority_platform_validated']]]],{fields:['name','period_start','period_end'],limit:100});
  if(candidates.length>=100)ctx.fail('report_scope_candidate_limit',{owner:'internal_workflow'});
  let choice='NEW';
  if(candidates.length){
   const packet={state:{request,companyId,message:ctx.services.job?.message?.body??'',sources:tenantDocuments(ctx.registry).map(d=>({id:d.id,text:d.text})),candidates},questions:{scope:{type:'choice',instructions:'Select an existing report only if its exact period matches the requested scope. Choose NEW if no report matches, including a request spanning several VAT periods.',criteria:{NEW:'Resolve a new scope from supplied evidence',AMBIGUOUS:'Conflicting or ambiguous period',...Object.fromEntries(candidates.map(r=>[`id_${r.id}`,JSON.stringify(r)]))}}}};
   choice=(await ctx.ask(packet,{node:'vault.scope.v1'}))?.answers?.scope?.choice;
  }
  if(choice==='NEW'){
   const resolved=await resolveReportScope({kind:request.kind,message:ctx.services.job?.message?.body??'',sources:tenantDocuments(ctx.registry).map(d=>({id:d.id,text:d.text})),jev:services.jev,company:ctx.services.company});
   if(resolved.reason){
    if(resolved.owner==='client')ctx.park(resolved.reason,resolved);
    ctx.fail(resolved.reason,resolved);
   }
   for(const values of resolved.scopes)ctx.enqueue('vault.scope_requested',{request:{kind:request.kind,values},scopeEvidence:resolved.provenance},{dependencies});
   ctx.finalize();return;
  }
  if(choice==='AMBIGUOUS')ctx.fail('report_period_ambiguous',{owner:'internal_review'});
  const selected=candidates.find(r=>`id_${r.id}`===choice);if(!selected)ctx.fail('report_scope_selection_invalid',{owner:'internal_review'});
  request.id=selected.id;
 }
 if(request.values){
  const values=request.values;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(values.period_start??'')||!/^\d{4}-\d{2}-\d{2}$/.test(values.period_end??''))ctx.park('report_period_required',{owner:'internal_workflow'});
  if(model==='lu.vat.declaration'&&!['monthly','quarterly'].includes(values.filing_frequency))ctx.park('filing_frequency_required',{owner:'internal_workflow'});
  // Only supported input fields reach a native draft. Odoo owns calculations.
  const allowed=['period_start','period_end','previous_period_start','previous_period_end','filing_frequency','accounting_regime','language'];
  request.values=Object.fromEntries(Object.entries(values).filter(([key])=>allowed.includes(key)));
 }
 const fingerprint=await ledgerFingerprint(ctx);
 const sourceFingerprint=reportSourceFingerprint(ctx);
 const key=hash({model,request,fingerprint,sourceFingerprint});
 ctx.enqueue('vault.scope_resolved',{request,model,fingerprint,scopeEvidence:ctx.event.content.scopeEvidence??null});
 ctx.enqueue('vault.report_requested',{request,model,fingerprint,sourceFingerprint,key},{id:`vault:report:${key}`,dependencies});
 ctx.finalize();
}
export async function reportRequested(ctx){
 const {request,model,fingerprint,key}=ctx.event.content;
 const services=stageServices(ctx,`vault.report.${key}`),companyId=ctx.registry.identity.companyId;
 if(await ledgerFingerprint(ctx)!==fingerprint){ctx.fail('report_ledger_changed_before_preparation',{owner:'internal_workflow'});}
 let id=request.id;
 if(!id){
  // One editable native draft per economic report scope; immutable versions
  // carry evidence/ledger revisions. New source arrivals must not create copies.
  const name=`Eisledger draft ${hash({model,scope:request.values})}`;
  const found=await services.rpc(model,'search_read',[[['company_id','=',companyId],['name','=',name],['state','not in',['externally_submitted','authority_platform_validated']]]],{fields:['id'],limit:2});
  if(found.length>1)ctx.fail('duplicate_report_identity',{owner:'internal_review'});
  id=found[0]?.id??await services.rpc(model,'create',[{...request.values,company_id:companyId,name}]);
 }
 const [native]=await services.rpc(model,'read',[[id],['company_id','period_start','period_end','state']]);
 if(!native||rid(native.company_id)!==companyId)ctx.fail('report_tenant_mismatch',{owner:'internal_review'});
 if(request.values&&(native.period_start!==request.values.period_start||native.period_end!==request.values.period_end))ctx.fail('report_period_readback_mismatch',{owner:'internal_review'});
 if(['externally_submitted','authority_platform_validated'].includes(native.state))ctx.fail('authoritative_report_requires_new_draft',{owner:'internal_review'});
 ctx.enqueue('vault.report_inputs_requested',{...ctx.event.content,id},{dependencies});ctx.finalize();
}
export async function reportInputs(ctx){
 const {model,id,key}=ctx.event.content,services=stageServices(ctx,`vault.inputs.${key}`);
 let usedEvidence=[];
 if(model==='lu.annual.accounts'){
  const [current]=await services.rpc(model,'read',[[id],['company_id','period_start','period_end','average_staff','average_staff_confirmed','small_entity_confirmed','xml_source_evidence_json']]);
  if(rid(current?.company_id)!==services.companyId)ctx.fail('report_tenant_mismatch');
  const evidence=await services.rpc('eisledger.workforce.evidence','search_read',[[['company_id','=',services.companyId],['metric','=','annual_average'],['period_start','=',current.period_start],['period_end','=',current.period_end]]],{fields:['value','source_reference','source_sha256'],limit:101});
  if(evidence.length>100)ctx.fail('workforce_evidence_candidate_limit',{owner:'internal_review'});
  if(new Set(evidence.map(e=>e.value)).size>1)ctx.fail('workforce_evidence_conflict',{owner:'internal_review',ids:evidence.map(e=>e.id)});
  const retained=evidence.length?{average_staff:evidence[0].value,average_staff_confirmed:true}:{};
  const selected=await selectReportInputs({sources:tenantDocuments(ctx.registry),request:{...ctx.event.content.request,values:current},annual:true,current:{...current,...retained},jev:services.jev});
  if(evidence.length&&selected.values?.average_staff!==undefined&&selected.values.average_staff!==evidence[0].value)ctx.fail('workforce_evidence_conflict',{owner:'internal_review'});
  selected.values={...retained,...selected.values};
  if(evidence.length)selected.values.xml_source_evidence_json=JSON.stringify([...evidence.map(e=>({reference:e.source_reference,sha256:e.source_sha256})),...tenantDocuments(ctx.registry).map(d=>({reference:d.id,sha256:d.sourceSha256}))]);
  services.save('annual-inputs.json',selected);
  usedEvidence=[...evidence.map(e=>({model:'eisledger.workforce.evidence',id:e.id,sha256:e.source_sha256})),...(selected.used??[]).map(e=>({documentId:e.doc,sha256:e.sourceSha256}))];
  if(Object.keys(selected.values).length){
   await services.rpc(model,'write',[[id],selected.values]);
   const [readback]=await services.rpc(model,'read',[[id],Object.keys(selected.values)]);
   if(Object.entries(selected.values).some(([k,v])=>readback[k]!==v))ctx.fail('annual_input_readback_mismatch',{owner:'internal_review'});
  }
  if(selected.reason){if(selected.owner==='client')ctx.park(selected.reason,selected);ctx.fail(selected.reason,selected);}
 }
 const fingerprint=await ledgerFingerprint(ctx),sourceFingerprint=reportSourceFingerprint(ctx);
 await services.rpc(model,'action_prepare_review',[[id]]);
 const tags=ctx.event.tags.run_id!==ctx.services.runId&&usedEvidence.length?{run_id:ctx.services.runId,resolved_event_id:ctx.event.id,unblocked_by:usedEvidence}:undefined;
 ctx.enqueue('vault.report_computed',{...ctx.event.content,fingerprint,sourceFingerprint},{dependencies,...(tags?{tags}:{})});ctx.finalize();
}
export async function reportComputed(ctx){
 const {model,id,key}=ctx.event.content,services=stageServices(ctx,`vault.render.${key}`);
 await services.rpc(model,model==='lu.vat.declaration'?'action_generate_review_pdf':'action_generate_review_pdfs',[[id]]);
 const [record]=await services.rpc(model,'read',[[id],['company_id','filing_version_id','generation_exceptions']]);
 if(rid(record?.company_id)!==ctx.registry.identity.companyId)ctx.fail('report_tenant_mismatch');
 const versionId=rid(record.filing_version_id);if(!versionId)ctx.fail('native_report_version_unavailable',{owner:'internal_workflow',diagnostic:record.generation_exceptions??null});
 ctx.enqueue('vault.report_export',{...ctx.event.content,versionId,purpose:'review_only'},{dependencies});
 ctx.enqueue('vault.filing_inputs_requested',ctx.event.content,{dependencies});
 ctx.finalize();
}
export async function filingInputs(ctx){
 const {model,id,key}=ctx.event.content,services=stageServices(ctx,`vault.filing.${key}`);
 // Identity/transport metadata only. This stage never changes ledger entries,
 // tax settings or accounting calculations.
 await services.withLock('company-filing-identity',async()=>{
  const fields=['l10n_lu_ecdf_interface','l10n_lu_ecdf_file_prefix','l10n_lu_ecdf_matricule','company_registry','vat'];
  const [current]=await services.rpc('res.company','read',[[services.companyId],['name',...fields]]);
  const selected=await selectReportInputs({sources:tenantDocuments(ctx.registry),request:ctx.event.content.request,annual:false,current,jev:services.jev});
  if(selected.reason&&selected.reason!=='filing_configuration_required')ctx.fail(selected.reason,selected);
  services.save('filing-inputs.json',selected);
  selected.values=Object.fromEntries(Object.entries(selected.values??{}).filter(([key,value])=>current[key]!==value));
  if(Object.keys(selected.values).length){
   await services.rpc('res.company','write',[[services.companyId],selected.values]);
   const [readback]=await services.rpc('res.company','read',[[services.companyId],Object.keys(selected.values)]);
   if(Object.entries(selected.values).some(([k,v])=>readback[k]!==v))ctx.fail('filing_input_readback_mismatch',{owner:'internal_review'});
  }
  if(selected.reason)ctx.park(selected.reason,{owner:'internal_workflow',missing:selected.missing});
 });
 ctx.enqueue('vault.filing_package_requested',ctx.event.content,{dependencies});ctx.finalize();
}
export async function filingPackage(ctx){
 const {model,id,key}=ctx.event.content,services=stageServices(ctx,`vault.package.${key}`);
 if(model==='lu.vat.declaration'){
  await services.rpc(model,'action_generate_xml',[[id]]);await services.rpc(model,'action_generate_pdf',[[id]]);
 }else{
  await services.rpc(model,'action_prepare_xml_package',[[id]]);await services.rpc(model,'action_generate_pdfs',[[id]]);
 }
 const [record]=await services.rpc(model,'read',[[id],['company_id','filing_version_id']]);
 if(rid(record?.company_id)!==services.companyId||!rid(record.filing_version_id))ctx.fail('native_report_version_unavailable');
 ctx.enqueue('vault.report_export',{...ctx.event.content,versionId:rid(record.filing_version_id),purpose:'filing_package'},{dependencies});ctx.finalize();
}
export async function reportExport(ctx){
 if(ctx.event.content.sourceFingerprint&&reportSourceFingerprint(ctx)!==ctx.event.content.sourceFingerprint)ctx.fail('report_evidence_changed_before_publication',{owner:'internal_review'});
 const {versionId,fingerprint,model,key}=ctx.event.content;
 if(await ledgerFingerprint(ctx)!==fingerprint)ctx.fail('report_ledger_changed_before_publication',{owner:'internal_workflow'});
 const fields=['company_id','source_model','source_id','xml_content','xml_sha256','pdf_file','pdf_sha256',...(model==='lu.annual.accounts'?['annual_statement_pdfs']:[])];
 const [version]=await requireRpc(ctx)('ecdf.filing.version','read',[[versionId],fields],{context:{bin_size:false}});
 if(rid(version?.company_id)!==ctx.registry.identity.companyId||version.source_model!==model||version.source_id!==ctx.event.content.id)ctx.fail('artifact_owner_mismatch');
 if(ctx.event.content.purpose==='filing_package'&&!version.xml_content)ctx.fail('filing_xml_missing');
 const specs=version.xml_content?[['xml',Buffer.from(version.xml_content),version.xml_sha256,'application/xml']]:[];
 if(version.pdf_file)specs.push(['pdf',Buffer.from(version.pdf_file,'base64'),version.pdf_sha256,'application/pdf']);
 for(const [name,a] of Object.entries(version.annual_statement_pdfs??{}))if(['pcn','balance','pnl'].includes(name))specs.push([`${name}.pdf`,Buffer.from(a.data,'base64'),a.sha256,'application/pdf']);
 const artifacts=[];
 for(const [extension,bytes,digest,contentType] of specs){
  if(contentType==='application/pdf'&&!bytes.subarray(0,5).equals(Buffer.from('%PDF-')))throw Error('Invalid native PDF');
  const path=`reports/financial/${hash({model,id:ctx.event.content.id})}/${versionId}.${extension}`;publishArtifact(ctx.services.workspace,path,bytes,digest);
  artifacts.push({path,sha256:digest,contentType,model:'ecdf.filing.version',id:versionId});
 }
 if(!artifacts.length)ctx.fail('report_artifacts_missing');
 ctx.enqueue('vault.artifact_published',{request:ctx.event.content.request,purpose:ctx.event.content.purpose??'filing_package',filingReady:false,fingerprint,artifacts,records:[{model,id:ctx.event.content.id,state:'draft_prepared'}]});ctx.finalize();
}
export async function payrollExport(ctx){
 const artifacts=await exportPayrollArtifacts({rpc:requireRpc(ctx),result:ctx.event.content.result,workspace:ctx.services.workspace});
 ctx.enqueue('vault.artifact_published',{preparedEventId:ctx.event.content.preparedEventId,artifacts});ctx.finalize();
}
// A trusted preparation adapter can discover evidenced ledger work. It names an
// existing accounting kind; it cannot execute it recursively or publish artifacts.
export async function ledgerWorkRequired(ctx){
 const {kind,content,dependencies:declared=[],evidence=[]}=ctx.event.content;
 const allowed=['invoice.received','credit_note.received','pos_exception.received','payroll_inputs.received'];
 if(!allowed.includes(kind)||!evidence.length)ctx.fail('unsupported_artifact_ledger_work',{owner:'internal_workflow'});
 ctx.enqueue(kind,content,{dependencies:[...new Set([...(kind==='payroll_inputs.received'?payrollDependencies:EVIDENCE_DEPENDENCIES),...declared])],tags:{run_id:ctx.services.runId,requested_by:ctx.event.id,evidence}});
 ctx.finalize();
}
const stage=(handler)=>({handler,version:'1',phase:'vault'});
export const vaultCatalog={
 'accounting.settled':stage(accountingSettled),'vault.plan':stage(vaultPlan),'vault.unmatched_review':stage(unmatchedReview),
 'bank.unmatched_finding':{terminal:true,phase:'vault'},'vault.scope_requested':stage(vaultScope),'vault.scope_resolved':{terminal:true,phase:'vault'},
 'vault.report_requested':stage(reportRequested),'vault.report_inputs_requested':stage(reportInputs),'vault.filing_inputs_requested':{...stage(filingInputs),version:'2'},'vault.filing_package_requested':stage(filingPackage),'vault.report_computed':stage(reportComputed),'vault.report_export':stage(reportExport),
 'vault.payroll_export':stage(payrollExport),'vault.artifact_published':{terminal:true,phase:'vault'},'vault.ledger_work_required':stage(ledgerWorkRequired),
 'vault.settled':{terminal:true,phase:'vault'},'accounting.configuration_updated':{terminal:true},'accounting.ledger_adjusted':{terminal:true},
};
