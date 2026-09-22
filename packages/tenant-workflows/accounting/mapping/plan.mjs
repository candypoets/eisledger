import { FIELDS, VERSION } from './contract.mjs';
import { selected, hash } from './packet.mjs';
const ref=(id,path)=>({$ref:id,...(path?{path}:{})});
// No RPC client exists in this module. These are inert review artifacts.
export function construct(packet,answers,metadata,threshold=.8) {
 const decoded=selected(packet,answers,threshold),v=decoded.values,state=JSON.parse(packet.request.state),issues=[...decoded.errors],steps=[],evidence=[],inputs={},filePreconditions=[];
 const openCard=metadata.fields?.['eisledger.lu.tax.card']?.valid_to?.required===false&&metadata.sourceRoutes?.some(r=>r.node==='tax_card_open_end'&&r.owner==='odoo');
 const value=k=>v[k]?.accepted?v[k].value:undefined;
 const record=k=>v['record_'+k]?.accepted?v['record_'+k].record:undefined;
 const issue=(s)=>{if(!issues.includes(s))issues.push(s);};
 for(const f of FIELDS){const d=v[f.id];if(!d?.accepted&&!(f.id==='card_to'&&openCard))issue(`${f.id}:unresolved`);if(d?.source){const doc=state.sources.find(s=>s.id===d.source.doc);if(hash(doc.text)!==doc.textSha256||Buffer.from(doc.text).subarray(d.source.startByte,d.source.endByte).toString()!==d.value)issue(`${f.id}:source_integrity`);else if(d.accepted)inputs[f.id]={target:f.target,value:d.value,source:d.source};}}
 const company=record('company');if(!company||company.tenant!==state.tenant||company.id!==state.recordScope.company)issue('company:scope');
 const companyId=company?.id;
 for(const [k,d] of Object.entries(v).filter(([k])=>k.startsWith('record_'))){const r=d.record;if(r&&(r.tenant!==state.tenant||(r.company_id&&(Array.isArray(r.company_id)?r.company_id[0]:r.company_id)!==companyId)))issue(`${k}:wrong_company_or_tenant`);}
 const matches=state.records.filter(r=>r.model==='hr.employee'&&r.tenant===state.tenant&&r.company_id?.[0]===companyId&&r.name===value('employee_name')&&r.lu_ccss_matricule===value('employee_ccss'));
 if(matches.length>1)issue('employee:duplicate_identity');
 if(value('employee_ccss')&&value('card_ccss')&&value('employee_ccss')!==value('card_ccss'))issue('employee:card_identity_mismatch');
 const emp=record('employee');if(emp&&(emp.name!==value('employee_name')||emp.lu_ccss_matricule!==value('employee_ccss')))issue('employee:identity_mismatch');
 if(v.record_employee?.choice==='NEW'&&matches.length)issue('employee:new_conflicts_existing');
 for(const k of ['company_ccss','employee_ccss','card_ccss'])if(value(k)&&!/^\d{13}$/.test(value(k)))issue(`${k}:invalid_identifier`);
 // Detect explicit conflicts without using expected labels or doing arithmetic.
 const contractText=state.sources.filter(s=>s.role==='contract-and-period'&&s.primary).map(s=>s.text).join('\n');
 const paid=[...contractText.matchAll(/Paid hours (\d+(?:\.\d+)?)/gi)].map(m=>m[1]);if(new Set(paid).size>1)issue('period_paid:conflicting_source_literals');
 const cardText=state.sources.filter(s=>s.role==='tax-card'&&s.primary).map(s=>s.text).join('\n');
 if(new Set([...cardText.matchAll(/tax class (1a|1|2)\b/g)].map(m=>m[1])).size>1)issue('card_class:conflicting_source_literals');
 function add(id,model,method,args,kwargs={}){steps.push({id,model,method,args,kwargs});return ref(id);}
 function need(keys){return keys.every(k=>value(k)!==undefined)&&companyId!==undefined;}
 function facts(keys){return keys.filter(k=>inputs[k]).map(k=>({fact_key:k,value_type:'text',value_text:value(k),source_locator:JSON.stringify(inputs[k].source)}));}
 function ingest(id,role,authority,type,domain,keys,dates,employeeId){const doc=state.sources.find(s=>s.role===role&&s.primary);if(!doc||!need(keys))return null;
  const payload={name:doc.role,company_id:companyId,authority,document_type:type,accounting_domain:domain,source_message_id:doc.messageId??metadata.message.id,archive_path:doc.archivePath??`archive/jev-mapping/${doc.sourceSha256}/${doc.sourcePath.split('/').at(-1)}`,source_sha256:doc.sourceSha256,source_filename:doc.sourcePath.split('/').at(-1),source_mimetype:doc.contentType??(doc.sourcePath.endsWith('.pdf')?'application/pdf':'text/plain'),received_at:doc.receivedAt??metadata.message.receivedAt,facts:facts(keys),...(dates?{effective_from:value(dates[0]),effective_to:value(dates[1])}:{}),...(employeeId?{employee_ids:[employeeId]}:{})};
  filePreconditions.push({action:'archive_copy_and_verify_sha256',source:doc.sourcePath,destination:payload.archive_path,sha256:doc.sourceSha256,executed:false});evidence.push({id,payload});return add(id,'eisledger.authority.document','ingest_document',[payload]);
 }
 function apply(id,evidenceId,model,vals,ids){return add(id,'eisledger.authority.document','record_and_apply',[[evidenceId],model,vals,...(ids?[ids]:[])]);}
 // Preserve extra source facts even if this local contract cannot safely normalize them into native fields.
 const companyDirect={};for(const k of ['company_name','company_rcs','company_declarant','company_vat'])if(inputs[k])companyDirect[inputs[k].target.split('.').at(-1)]=value(k);
 if(companyId&&Object.keys(companyDirect).length)add('company_identity','res.company','write',[[companyId],companyDirect]);
 const bundles=[
  ['ccss','employer','ccss','ccss_payroll_configuration_notice',['company_ccss','company_seculine','company_mde','company_health'],['employer_from','employer_to'],{company_ccss:'ccss_employer_matricule',company_seculine:'seculine_id',company_mde:'mde_class',company_health:'occupational_health_applicable'},['lu_ccss_registration_document_id','lu_mde_class_document_id','lu_occupational_health_document_id']],
  ['acd','acd-employer-notice','acd','acd_employer_identifier_notice',['company_acd'],['acd_from','acd_to'],{company_acd:'acd_employer_identifier'},['lu_acd_registration_document_id']],
  ['aaa','aaa-notice','aaa','aaa_bonus_malus_notice',['company_accident'],['aaa_from','aaa_to'],{company_accident:'accident_factor'},['lu_accident_factor_document_id']]
 ];
 for(const [id,role,authority,type,keys,dates,factNames,links] of bundles){if(!need([...keys,...dates]))continue;const vals=Object.fromEntries(keys.map(k=>[inputs[k].target.split('.').at(-1),k==='company_health'?value(k)==='Occupational health contributions apply':value(k)]));
  if(id==='ccss'&&value('company_health')!=='Occupational health contributions apply'){issue('company_health:unsupported_semantics');continue;}
  const e=ingest(id,role,authority,type,id==='acd'?'direct_tax':'payroll_social',keys,dates);
  const payload=evidence.at(-1).payload;payload.facts=keys.map(k=>({fact_key:factNames[k],value_type:k==='company_accident'?'decimal':k==='company_health'?'boolean':'text',[k==='company_accident'?'value_decimal':k==='company_health'?'value_boolean':'value_text']:vals[inputs[k].target.split('.').at(-1)],valid_from:value(dates[0]),valid_to:value(dates[1]),source_locator:JSON.stringify(inputs[k].source)}));
  for(const link of links)vals[link]=e;apply(id+'_apply',e,'res.company',vals,[companyId]);
 }
 let employeeId=emp?.id;
 if(v.record_employee?.accepted&&v.record_employee.choice==='NEW'&&need(['employee_name','employee_ccss','employee_birth'])&&!issues.some(s=>s.startsWith('employee:'))){employeeId=add('employee','hr.employee','create',[{name:value('employee_name'),company_id:companyId,lu_ccss_matricule:value('employee_ccss'),birthday:value('employee_birth'),lu_identity_evidence_reference:inputs.employee_ccss.source.sourcePath,lu_identity_evidence_sha256:inputs.employee_ccss.source.sourceSha256}]);}
 if(!employeeId)issue('employee:unresolved_dependency');
 const calendar=record('calendar'),structure=record('structure');
 let contractId=record('contract')?.id;
 if(v.record_contract?.accepted&&v.record_contract.choice==='NEW'&&employeeId&&calendar&&structure&&need(['contract_start','contract_salary','contract_monthly','contract_scheme','contract_minimum'])){
  if(value('contract_scheme')!=='standard Luxembourg employment scheme.'||!value('contract_minimum').startsWith('Adult unqualified worker:'))issue('contract:unsupported_semantics');
  else contractId=add('contract','hr.contract','create',[{name:`${value('employee_name')} ${value('contract_start')}`,employee_id:employeeId,company_id:companyId,date_start:value('contract_start'),wage:value('contract_salary'),resource_calendar_id:calendar.id,struct_id:structure.id,state:'open',lu_standard_monthly_hours:value('contract_monthly'),lu_employment_scheme:'standard',lu_employment_scheme_confirmed:false,lu_minimum_wage_status:'adult_unqualified',lu_minimum_wage_status_confirmed:true,lu_payroll_evidence_reference:inputs.contract_salary.source.sourcePath,lu_payroll_evidence_sha256:inputs.contract_salary.source.sourceSha256}]);
 }
 if(!contractId)issue('contract:unresolved_dependency');
 let cardId=record('tax_card')?.id;
 if(v.record_tax_card?.accepted&&v.record_tax_card.choice==='NEW'&&employeeId&&need(['card_from',...(openCard?[]:['card_to']),'card_mode','card_class','card_deduction','card_credits','card_exclusions'])){
  if(value('card_mode')!=='main employment'||!['1','1a','2'].includes(value('card_class'))||value('card_credits')!=='CIS, CO2 credit and CISSM eligibility: yes.'||value('card_exclusions')!=='No CIM, no AMVP, no additional allowances or fixed withholding percentage.')issue('card:unsupported_semantics');
  else{const e=ingest('card_evidence','tax-card','acd','electronic_tax_card','direct_tax',['card_employee','card_ccss','card_mode','card_class','card_deduction','card_credits','card_exclusions'],['card_from','card_to'],employeeId);
   if(e){apply('card_apply',e,'eisledger.lu.tax.card',{company_id:companyId,employee_id:employeeId,authority_document_id:e,valid_from:value('card_from'),valid_to:value('card_to')??false,mode:'main',tax_class:value('card_class'),monthly_deduction:value('card_deduction'),cis_eligible:true,co2_credit_eligible:true,cissm_eligible:true,cim_amount:0,amvp_amount:0,additional_rate:0,source_reference:evidence.at(-1).payload.archive_path,source_sha256:inputs.card_deduction.source.sourceSha256});cardId=ref('card_apply',['ids',0]);add('card_record','eisledger.lu.tax.card','action_record',[[cardId]]);add('card_check','eisledger.lu.tax.card','read',[[cardId],['state','employee_id','company_id','authority_document_id','valid_from','valid_to']]);}
  }
 }
 if(!cardId)issue('card:unresolved_dependency');
 for(const key of ['journal','salary_account','employer_account','net_account','withholding_account','social_account'])if(!record(key))issue(`configuration:${key}_unresolved`);
 if(employeeId&&structure&&record('journal')&&need(['period_start','period_end']))add('period','eisledger.lu.payroll.case','ensure_period_cases',[value('period_start'),value('period_end'),metadata.message.id],{employee_ids:[employeeId],structure_id:structure.id,journal_id:record('journal').id});
 const periodInputs=Object.fromEntries(['period_paid','period_theoretical','period_scheduled'].filter(k=>inputs[k]).map(k=>[inputs[k].target.split('.').at(-1),value(k)]));
 // Deliberately no invented payslip ID or unverified create payload.
 issue('payslip:native_get_payslip_vals_and_returned_id_required');
 issue('identity:legal_name_parts_and_native_address_mapping_unverified');
 const requiredFields=FIELDS.filter(f=>!(f.id==='card_to'&&openCard));
 const requiredCoverage={fields:requiredFields.length,mapped:requiredFields.filter(f=>inputs[f.id]).length,missing:requiredFields.filter(f=>!inputs[f.id]).map(f=>f.id)};
 return {version:VERSION,mode:'DRY-RUN ONLY',inputs,evidence,filePreconditions,rpcPlan:{steps},periodInputs,requiredCoverage,issues,complete:false,arithmeticValidation:'unavailable — Odoo owns all calculations; no arithmetic executed',deferred:[{dependency:'Resolve journal and account configuration from authorized tenant configuration; ledger labels alone do not establish intended accounts',owner:'configuration or semantic resolver'},{dependency:'Odoo get_payslip_vals then deterministic structural copying of returned input/worked-day defaults into payslip.create; apply separate source period hours, link returned payslip ID to case and validate relationships',owner:'Odoo runtime/code; cannot be established by another Jev request'},{dependency:'Resolve source gaps or conflicts; re-extract missing candidates before a new selection request',owner:'source extraction, source clarification or Sol for unresolved semantics'}],assertions:['All created/read IDs must be same tenant and company','Tax card state recorded after its own action_record','Period and employee relationships match source facts','No computation, posting, payment or filing is authorized by this plan'],scalarConversions:'Decimal and hour literals remain strings. Explicit no-CIM/no-AMVP/no-fixed-percentage statements map to zero by contract, without arithmetic.'};
}
export function validateReferences(plan){const seen=new Set();function walk(x){if(!x||typeof x!=='object')return;if('$ref'in x){if(!seen.has(x.$ref)||Object.keys(x).some(k=>!['$ref','path'].includes(k)))throw Error('invalid reference');if(x.path&&!x.path.every(k=>typeof k==='string'||Number.isInteger(k)&&k>=0))throw Error('invalid reference path');}else Object.values(x).forEach(walk);}
 for(const s of plan.steps){if(!/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(s.id)||seen.has(s.id))throw Error('invalid step');walk(s.args);walk(s.kwargs);seen.add(s.id);}return true;}
