import {readFileSync} from 'node:fs';
import {payrollPeriodSources,applyPayrollPeriodScope} from './payroll_scope.mjs';
import {join} from 'node:path';
import {PayrollEvidence} from './accounting/branching/payroll_evidence.mjs';
import {ReadOnlyContext} from './accounting/branching/context.mjs';
import {employeeTask} from './accounting/branching/actions.mjs';
import {planBuilder} from './accounting/branching/plan.mjs';
import {rpcTasks} from './accounting/branching/rpc_actions.mjs';
import {resultDependencies} from './accounting/branching/dependencies.mjs';
import {hash} from './accounting/mapping/packet.mjs';
import {loadConfiguration,configPacket,validateSelection,CONFIG_ROLES,configurationReadiness} from './accounting/branching/configuration.mjs';
import {createConfigurationAccount} from './accounting/branching/account_creation.mjs';
import {scheduledHoursRoute,theoreticalHoursRoute} from './accounting/branching/period.mjs';
const roles={company_information:'employer',payroll_inputs:'contract-and-period',tax_card:'tax-card',employer:'employer',acd_employer:'acd-employer-notice',aaa_notice:'aaa-notice'};
const relation=value=>Array.isArray(value)?value[0]:value;
const checkpointOf=(evidence,context,extra={})=>JSON.parse(JSON.stringify({state:evidence.state,metadata:evidence.metadata,contextAudit:context.audit,...extra}));
const sourceInputs=documents=>documents.map((d,index)=>({...d,id:`source_${index}`,sourceOccurrenceId:d.id,primary:true,role:roles[d.kind],origin:'tenant source'}));
function contextFor({tenant,rpc}){return new ReadOnlyContext({tenant,transport:async q=>{const records=await rpc(q.model,q.method,q.args,q.kwargs);return {records,complete:records.length<=q.limit,origin:'current tenant Odoo'};}});}
function restore({checkpoint,rpc,jev,tenant,companyId}){
 if(!checkpoint?.state||!checkpoint.metadata)throw Error('Payroll evidence unavailable');
 if(checkpoint.state.tenant!==tenant||checkpoint.state.companyId!==companyId)throw Error('Payroll evidence tenant mismatch');
 const context=contextFor({tenant,rpc});context.audit=structuredClone(checkpoint.contextAudit??[]);
 const evidence=new PayrollEvidence({tenant,companyId,documents:structuredClone(checkpoint.state.documents),metadata:structuredClone(checkpoint.metadata),context,evaluate:jev.ask});
 evidence.state=structuredClone(checkpoint.state);return {evidence,context};
}
async function refreshSources(evidence,documents,{force=false}={}){
 if(!force&&JSON.stringify(evidence.documents.map(d=>[d.sourceOccurrenceId,d.sourceSha256,d.textSha256]))===JSON.stringify(documents.map(d=>[d.id,d.sourceSha256,d.textSha256])))return;
 evidence.documents=sourceInputs(documents);evidence.state.documents=evidence.documents;evidence.state.facts={};evidence.state.handoffs=[];evidence.state.sourceRoutes=[];evidence.state.stopped=false;await evidence.extractFacts();
}
export async function payrollIdentity({documents,rpc,jev,save,tenant,companyId}){
 const primary=documents.filter(d=>d.kind==='payroll_inputs');if(primary.length!==1)return {status:'unresolved',reason:'payroll_employee_period_decomposition_required'};
 const metadata={fields:{},evidenceContracts:{},message:{id:primary[0].messageId,receivedAt:primary[0].receivedAt}};
 for(const model of ['hr.employee','hr.contract','eisledger.lu.tax.card','res.company','hr.payslip'])metadata.fields[model]=await rpc(model,'fields_get',[],{attributes:['type','required','relation','selection','help']});
 for(const [key,model] of [['company','res.company'],['taxCard','eisledger.lu.tax.card']])metadata.evidenceContracts[key]=await rpc('eisledger.authority.document','describe_application',[model]);
 // Tax cards are period configuration, not evidence of this contract's new
 // employee identity. Other employees' cards may arrive in the same email;
 // matching them here can contaminate the identity packet before a period is
 // known. The configuration stage reloads all currently archived sources.
 const context=contextFor({tenant,rpc}),sources=sourceInputs(documents.filter(d=>d.kind!=='tax_card'));
 save('source-aliases.json',sources.map(d=>({id:d.id,sourceOccurrenceId:d.sourceOccurrenceId,sourceSha256:d.sourceSha256,textSha256:d.textSha256,sourcePath:d.sourcePath})));
 const evidence=new PayrollEvidence({tenant,companyId,documents:sources,metadata,context,evaluate:jev.ask});evidence.state.documents=sources;evidence.state.sourceMessageId=primary[0].messageId;
 await evidence.extractFacts();await evidence.match('company');await evidence.match('employee',['company']);
 if(evidence.state.stopped||!evidence.state.records.employee)return {status:'unresolved',reason:'employee_identity_missing',state:evidence.state};
 return {status:'identity_resolved',checkpoint:checkpointOf(evidence,context)};
}
export async function payrollEmployee(args){
 const {evidence,context}=restore(args),{rpc,companyId}=args;
 if(evidence.state.records.employee?.choice==='NEW'){
  const f=evidence.state.facts;if(['employee_name','employee_ccss','employee_birth'].some(k=>!f[k]?.usable))return {status:'unresolved',reason:'employee_identity_missing',state:evidence.state};
  const values={name:f.employee_name.value,lu_ccss_matricule:f.employee_ccss.value,birthday:f.employee_birth.value,lu_identity_evidence_reference:f.employee_ccss.source.sourcePath,lu_identity_evidence_sha256:f.employee_ccss.source.sourceSha256};
  const operation=employeeTask({rpc}),input={'company.id':companyId,'employee.inputs':values},output=await operation.run(input);
  if(!await operation.verify(output,input))throw Error('Employee read-back mismatch');
  const id=output['employee.id'],record=(await rpc('hr.employee','read',[[id],['id','name','company_id','birthday','lu_ccss_matricule']]))[0];evidence.state.records.employee={choice:`employee_${id}`,id,record};
 }
 return {status:'employee_recorded',checkpoint:checkpointOf(evidence,context)};
}
export async function payrollConfiguration(args){
 const {evidence,context}=restore(args),{tenant,companyId,workspace,save}=args;let {documents}=args;
 if(args.payrollScope){
  const scoped=await payrollPeriodSources({documents,scope:args.payrollScope,employee:evidence.state.records.employee,jev:args.jev});
  if(!scoped.documents)return {status:'unresolved',...scoped};documents=scoped.documents;evidence.state.payrollScope=args.payrollScope;
 }
 const cardFields=await args.rpc('eisledger.lu.tax.card','fields_get',[],{attributes:['type','required','relation','selection','help']});
 const cardSchemaChanged=JSON.stringify(evidence.metadata.fields['eisledger.lu.tax.card'])!==JSON.stringify(cardFields);
 evidence.metadata.fields['eisledger.lu.tax.card']=cardFields;
 await refreshSources(evidence,documents,{force:cardSchemaChanged});
 if(args.payrollScope){applyPayrollPeriodScope(evidence,args.payrollScope);evidence.state.selectedSourceIds=documents.map(d=>d.id);}
 // A contract alone is not a payroll-period instruction. Defer period-specific
 // tax-card/configuration selection until its period is evidenced.
 if(!evidence.state.facts.period_start?.usable||!evidence.state.facts.period_end?.usable)return {status:'unresolved',reason:'payroll_period_inputs_required',waitingForPeriod:true,state:evidence.state};
 for(const kind of ['contract','tax_card','structure','calendar'])await evidence.match(kind,['company',...(['contract','tax_card'].includes(kind)?['employee']:[])]);
 await evidence.configuration();
 if(evidence.state.stopped||['company','employee','contract','tax_card','structure','calendar'].some(k=>!evidence.state.records[k]))return {status:'unresolved',reason:'payroll_identity_or_contract_unresolved',state:evidence.state};
 const records=context.audit.flatMap(s=>s.records.map(r=>({...r,model:s.query.model,tenant,origin:'current Odoo'}))),er=evidence.state.records.employee;records.push({...er.record,key:`employee_${er.id}`,model:'hr.employee',tenant,origin:'verified employee'});
 const compiled=planBuilder({tenant,sources:evidence.documents,records,recordScope:{company:companyId,employeesComplete:true,contractsComplete:true,taxCardsComplete:true}},evidence.metadata)(evidence.state);save('compiled.json',compiled);
 for(const file of compiled.filePreconditions)if(!file.destination.startsWith('archive/')||file.destination.split('/').includes('..')||hash(readFileSync(join(workspace,file.destination)))!==file.sha256)throw Error('Payroll evidence must already be archived and verified');
 // Validate the immutable operation data before dispatch; missing source-backed
 // prerequisites park here so a future document can recompile fresh inputs.
 const available=new Set(['result.employee']);
 for(const step of compiled.rpcPlan.steps){const missing=resultDependencies(step).filter(key=>!available.has(key));if(missing.length)return {status:'unresolved',reason:'payroll_inputs_require_resolution',state:evidence.state,missing};available.add('result.'+step.id);}
 return {status:'configuration_resolved',checkpoint:checkpointOf(evidence,context,{compiled}),facts:{'result.employee':er.id}};
}
// Executes exactly one already-compiled, source-backed operation. The JS runner
// persists its output in the successor event before dispatching the next step.
export async function payrollInputOperation(args){
 const {checkpoint,index=0,facts={},rpc,audit,tenant,companyId}=args,{evidence,context}=restore(args),step=checkpoint.compiled.rpcPlan.steps[index];
 if(!step)throw Error('Payroll input operation missing');
 const local={...facts};
 if(['contract','card_evidence'].includes(step.id)){const kind=step.id==='contract'?'contract':'tax_card';local['context.'+kind]=await context.fetch(kind,{tenant,companyId,employeeId:evidence.state.records.employee.id});}
 const op=rpcTasks({steps:[step]},{rpc,context,audit,tenant,companyId})[0];
 if(op.requires.some(key=>!Object.hasOwn(local,key)))throw Error('Payroll input reference missing');
 const output=await op.run(local);if(op.verify&&!await op.verify(output,local))throw Error(`Payroll ${step.id} read-back mismatch`);
 return {facts:{...facts,...output}};
}
export async function payrollPostingConfiguration(args){
 return (args.withLock??((_key,run)=>run()))(`payroll-posting-configuration:${args.companyId}`,()=>configurePayrollPosting(args));
}
async function configurePayrollPosting({rpc,jev,audit,save,companyId}){
 const context=await loadConfiguration({rpc,companyId});save('configuration-context.json',context);
 const packet=configPacket(context,{groups:true}),response=await jev.ask(packet,{node:'configuration_candidates_with_hierarchy'}),selection=validateSelection(context,response.answers);
 const values={...selection.values};
 if(selection.createJournal){
  const existing=await rpc('account.journal','search_read',[[['company_id','=',companyId],['code','=','PAY']]],{fields:['id','name','company_id','code','type'],limit:2});
  const matches=row=>Number.isInteger(row?.id)&&row.id>0&&relation(row.company_id)===companyId&&row.name===packet.state.newJournal.name&&row.code==='PAY'&&row.type==='general';
  if(existing.length>1||existing.length===1&&!matches(existing[0]))throw Error('Journal identity requires resolution');
  const id=existing[0]?.id??await rpc('account.journal','create',[packet.state.newJournal]);
  const rows=await rpc('account.journal','read',[[id],['name','company_id','code','type']]);if(rows.length!==1||rows[0].id!==id||!matches(rows[0]))throw Error('Journal read-back mismatch');values.lu_payroll_journal_id=id;
 }
 if(Object.keys(values).length){if(await rpc('res.company','write',[[companyId],values])!==true)throw Error('Configuration write failed');const [row]=await rpc('res.company','read',[[companyId],Object.keys(values)]);if(!Object.entries(values).every(([key,v])=>relation(row[key])===v))throw Error('Configuration read-back mismatch');}
 const accountCreation={};
 for(const missing of selection.unresolved){if(missing.role==='journal')continue;const definition=CONFIG_ROLES[missing.role];accountCreation[missing.role]=await createConfigurationAccount({rpc,jev,audit,companyId,role:missing.role,definition,installedField:context.installed[definition.field],groups:context.groups,candidateAccounts:context.accounts});}
 return {selection,accountCreation};
}
export function periodInputs(state,fields){
 if(['period_start','period_end','period_paid'].some(k=>!state.facts[k]?.usable))return {status:'unresolved',reason:'required_source_period_input_missing'};
 const f=state.facts,route=scheduledHoursRoute({explicitSource:f.period_scheduled?.usable?f.period_scheduled:null,field:fields.lu_contract_scheduled_hours});if(route.owner==='unresolved')return {status:'unresolved',reason:route.reason};
 const theoretical=theoreticalHoursRoute({explicitSource:f.period_theoretical?.usable?f.period_theoretical:null,field:fields.lu_theoretical_hours});if(theoretical.owner==='unresolved')return {status:'unresolved',reason:theoretical.reason};
 return {status:'supported',dateFrom:f.period_start.value,dateTo:f.period_end.value,values:{lu_paid_hours:f.period_paid.value,...(theoretical.owner==='source'?{lu_theoretical_hours:theoretical.value}:{}),...(route.owner==='source'?{lu_contract_scheduled_hours:route.value}:{})},scheduled:route,theoretical};
}
export async function payrollPeriod(args){
 const {evidence,context}=restore(args),{rpc,companyId}=args;
 const documents=args.payrollScope?args.documents.filter(d=>evidence.state.selectedSourceIds?.includes(d.id)):args.documents;
 const cardFields=await args.rpc('eisledger.lu.tax.card','fields_get',[],{attributes:['type','required','relation','selection','help']});
 const cardSchemaChanged=JSON.stringify(evidence.metadata.fields['eisledger.lu.tax.card'])!==JSON.stringify(cardFields);
 evidence.metadata.fields['eisledger.lu.tax.card']=cardFields;
 await refreshSources(evidence,documents,{force:cardSchemaChanged});if(args.payrollScope)applyPayrollPeriodScope(evidence,args.payrollScope);
 const state=evidence.state,employeeId=state.records.employee.id;
 const [current]=await rpc('res.company','read',[[companyId],['resource_calendar_id',...Object.values(CONFIG_ROLES).map(r=>r.field)]]);
 const finalContext={};for(const kind of ['contract','tax_card']){finalContext[kind]=await context.fetch(kind,{tenant:args.tenant,companyId,employeeId});const selected=state.records[kind]?.id;if(selected)finalContext[kind].records=finalContext[kind].records.filter(r=>r.id===selected);}
 const contracts=finalContext.contract.records,cards=finalContext.tax_card.records;
 if(!finalContext.contract.complete||!finalContext.tax_card.complete||contracts.length!==1||cards.length!==1||cards[0].state!=='recorded')return {status:'unresolved',reason:'applicable_contract_or_card_requires_resolution'};
 const contract=contracts[0],card=cards[0],journalId=relation(current.lu_payroll_journal_id),fields=await rpc('hr.payslip','fields_get',[['lu_paid_hours','lu_theoretical_hours','lu_contract_scheduled_hours']],{attributes:['type','help']}),period=periodInputs(state,fields);
 if(period.status!=='supported'||!journalId||!relation(contract.resource_calendar_id)||!relation(current.resource_calendar_id))return {status:'unresolved',reason:period.reason??'period_or_journal_or_calendar_dependency'};
 if(!state.sourceMessageId)throw Error('Source identity unresolved');
 if(await rpc('hr.contract','write',[[contract.id],{journal_id:journalId}])!==true)throw Error('Contract journal write failed');
 const [verified]=await rpc('hr.contract','read',[[contract.id],['company_id','employee_id','journal_id']]);if(relation(verified.company_id)!==companyId||relation(verified.employee_id)!==employeeId||relation(verified.journal_id)!==journalId)throw Error('Contract journal read-back mismatch');
 const setup=await rpc('eisledger.lu.payroll.case','ensure_period_cases',[period.dateFrom,period.dateTo,state.sourceMessageId],{employee_ids:[employeeId],structure_id:relation(contract.struct_id),journal_id:journalId});
 if(setup.issues?.length||setup.cases?.length!==1)return {status:'unresolved',reason:'odoo_period_setup_issues',setup};
 const caseId=setup.cases[0].case_id,inspection=await rpc('eisledger.lu.payroll.case','inspect',[[caseId]]),c=inspection.cases?.[0];
 if(c?.id!==caseId||c.company_id!==companyId||c.employee_id!==employeeId||c.period.from!==period.dateFrom||c.period.to!==period.dateTo||c.source_message_id!==state.sourceMessageId||c.run_id!==setup.run_id)throw Error('Case read-back identity mismatch');
 return {status:'period_recorded',period,contract,card,case:c,checkpoint:checkpointOf(evidence,context,{compiled:args.checkpoint.compiled}),configurationReadiness:configurationReadiness(current)};
}
export async function payrollPayslip({rpc,companyId,period,contract,card,case:c}){
 const employeeId=c.employee_id,values={employee_id:employeeId,struct_id:relation(contract.struct_id),contract_id:contract.id,date_from:period.dateFrom,date_to:period.dateTo,company_id:companyId,payslip_run_id:c.run_id,lu_source_message_id:c.source_message_id,lu_request_key:c.request_key,lu_tax_card_id:card.id,...period.values};
 const existing=await rpc('hr.payslip','search_read',[[['company_id','=',companyId],['lu_request_key','=',c.request_key]]],{fields:['id'],limit:2});
 if(existing.length>1)throw Error('Duplicate payslip request identity');
 const slipId=existing[0]?.id??await rpc('hr.payslip','create',[values]);
 // An existing native record is accepted only when every source-backed input
 // and economic identity matches; input drift never triggers a blind rewrite.
 const fields=Object.keys(values),verify=async()=>{const [slip]=await rpc('hr.payslip','read',[[slipId],fields]);const equal=(a,b)=>String(relation(a)).replace(/\.0+$/,'')===String(b).replace(/\.0+$/,'');if(!slip||!Object.entries(values).every(([key,value])=>equal(slip[key],value)))throw Error('Payslip input read-back mismatch');};
 await verify();await rpc('hr.payslip','onchange_employee',[[slipId]],{context:{contract:true,struct_id:relation(contract.struct_id)}});await verify();return {slipId,values};
}
export async function payrollPrepare({rpc,case:c,slipId}){
 const preparation=await rpc('eisledger.lu.payroll.case','prepare_maximally',[[c.id]]),inspection=await rpc('eisledger.lu.payroll.case','inspect',[[c.id]]),observed=inspection.cases?.[0],attempt=preparation.cases?.[0];
 if(observed?.id!==c.id||observed.latest_attempt?.id!==attempt?.attempt_id||observed.latest_attempt?.payload_sha256!==attempt?.attempt_digest)throw Error('Preparation attempt read-back mismatch');
 const payslip=await rpc('hr.payslip','read',[[slipId],['state','line_ids','lu_effective_paid_hours','lu_effective_theoretical_hours','lu_effective_scheduled_hours','lu_input_digest','lu_output_digest','lu_payslip_pdf_sha256']]);
 return {status:observed.preparation_state,preparation,inspection,payslip};
}
export async function payrollReviewPackage({rpc,case:c,continuation}){
 const current=await rpc('eisledger.lu.payroll.case','inspect',[[c.id]]),observed=current.cases?.[0];
 if(observed?.id!==c.id||observed.company_id!==c.company_id||observed.employee_id!==c.employee_id)throw Error('Payroll review case identity mismatch');
 if(observed.preparation_state!=='prepared'||!['ready','ready_with_exceptions'].includes(observed.expert_review_readiness))return {status:'unresolved',reason:'payroll_review_readiness_requires_resolution'};
 const result={...continuation,package:await rpc('eisledger.lu.payroll.case','build_review_package',[[c.id]])};result.finalInspection=await rpc('eisledger.lu.payroll.case','inspect',[[c.id]]);
 for(const item of result.finalInspection.cases??[]){if(!item.latest_review_package?.id)throw Error('Payroll package absent after build');const [p]=await rpc('eisledger.lu.payroll.review.package','read',[[item.latest_review_package.id],['name','case_id','state','payload_sha256']]);if(relation(p.case_id)!==item.id||p.payload_sha256!==item.latest_review_package.payload_sha256)throw Error('Payroll package identity mismatch');item.latest_review_package.reference=p.name;}
 return {status:'prepared',continuation:result};
}
