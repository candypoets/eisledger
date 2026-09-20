import {loadConfiguration,configPacket,validateSelection,CONFIG_ROLES,configurationReadiness} from './configuration.mjs';
import {schedule} from './scheduler.mjs';
import {scheduledHoursRoute} from './period.mjs';
import {createConfigurationAccount} from './account_creation.mjs';

const relation=value=>Array.isArray(value)?value[0]:value;
export function periodInputs(state,fields){
 const names=['period_start','period_end','period_paid','period_theoretical'];
 if(names.some(k=>!state.facts[k]?.usable))return {status:'unresolved',reason:'required_source_period_input_missing'};
 const f=state.facts,route=scheduledHoursRoute({explicitSource:f.period_scheduled?.usable?f.period_scheduled:null,field:fields.lu_contract_scheduled_hours});
 if(route.owner==='unresolved')return {status:'unresolved',reason:route.reason};
 return {status:'supported',dateFrom:f.period_start.value,dateTo:f.period_end.value,
  values:{lu_paid_hours:f.period_paid.value,lu_theoretical_hours:f.period_theoretical.value,
   ...(route.owner==='source'?{lu_contract_scheduled_hours:route.value}:{})},scheduled:route};
}

export async function payrollContinuation({rpc,jev,audit,save,state,finalContext,companyId}){
 const result={status:'started'};
 const context=await loadConfiguration({rpc,companyId});save('configuration-context.json',context);
 const packet=configPacket(context,{groups:true});
 const response=await jev.ask(packet,{node:'configuration_candidates_with_hierarchy'});
 const selection=validateSelection(context,response.answers);result.configurationSelection=selection;
 const actions=[];
 if(selection.createJournal)actions.push({id:'create_payroll_journal',kind:'write',requires:[],produces:['journal.id'],
  async run(){const existing=await rpc('account.journal','search_read',[[['company_id','=',companyId],['code','=','PAY']]],{fields:['id'],limit:2});if(existing.length)throw Error('Journal identity requires resolution');return {'journal.id':await rpc('account.journal','create',[packet.state.newJournal])};},
  async verify(o){const rows=await rpc('account.journal','read',[[o['journal.id']],['company_id','code','type']]);return rows.length===1&&relation(rows[0].company_id)===companyId&&rows[0].code==='PAY'&&rows[0].type==='general';}});
 if(selection.createJournal||Object.keys(selection.values).length)actions.push({id:'apply_payroll_configuration',kind:'write',requires:selection.createJournal?['journal.id']:[],produces:['configuration.values'],
  async run(f){const values={...selection.values,...(selection.createJournal?{lu_payroll_journal_id:f['journal.id']}:{})};if(await rpc('res.company','write',[[companyId],values])!==true)throw Error('Configuration write failed');return {'configuration.values':values};},
  async verify(o){const values=o['configuration.values'],r=(await rpc('res.company','read',[[companyId],Object.keys(values)]))[0];return Object.entries(values).every(([k,v])=>relation(r[k])===v);}});
 result.configurationWrites=await schedule(actions,{audit});if(result.configurationWrites.errors.length)throw Error('Configuration reconciliation required');
 result.accountCreation={};
 for(const missing of selection.unresolved){
  const definition=CONFIG_ROLES[missing.role];if(missing.role==='journal')continue;
  result.accountCreation[missing.role]=await createConfigurationAccount({rpc,jev,audit,companyId,role:missing.role,definition,installedField:context.installed[definition.field],groups:context.groups,candidateAccounts:context.accounts});
 }
 return preparePayroll({rpc,audit,save,state,finalContext,companyId,result});
}

export async function preparePayroll({rpc,audit,save,state,finalContext,companyId,result={}}){
 const current=(await rpc('res.company','read',[[companyId],['resource_calendar_id',...Object.values(CONFIG_ROLES).map(r=>r.field)]]))[0];
 result.configurationReadiness=configurationReadiness(current);
 const contracts=finalContext.contract.records,cards=finalContext.tax_card.records;
 if(contracts.length!==1||cards.length!==1||cards[0].state!=='recorded')return {...result,status:'unresolved',reason:'applicable_contract_or_card_requires_resolution'};
 const contract=contracts[0],employeeId=state.records.employee.id,journalId=relation(current.lu_payroll_journal_id);
 const fields=await rpc('hr.payslip','fields_get',[['lu_paid_hours','lu_theoretical_hours','lu_contract_scheduled_hours']],{attributes:['type','help']});
 const period=periodInputs(state,fields);result.period=period;
 if(period.status!=='supported'||!journalId||!relation(contract.resource_calendar_id)||!relation(current.resource_calendar_id))return {...result,status:'unresolved',reason:'period_or_journal_or_calendar_dependency'};
 // Identity comes from already recorded source evidence, not a fabricated lab Message-ID.
 const docs=state.sourceMessageId?[]:await rpc('eisledger.authority.document','search_read',[[['company_id','=',companyId],['state','=','recorded']]],{fields:['source_message_id'],limit:100});
 const messages=state.sourceMessageId?[state.sourceMessageId]:[...new Set(docs.map(d=>d.source_message_id))];if(messages.length!==1||!messages[0]||docs.length===100)throw Error('Source identity unresolved');
 const runTask={id:'bind_contract_journal',kind:'write',requires:[],produces:['contract.journal'],
  async run(){if(await rpc('hr.contract','write',[[contract.id],{journal_id:journalId}])!==true)throw Error('Contract write failed');return {'contract.journal':journalId};},
  async verify(){const r=(await rpc('hr.contract','read',[[contract.id],['company_id','employee_id','journal_id']]))[0];return relation(r.company_id)===companyId&&relation(r.employee_id)===employeeId&&relation(r.journal_id)===journalId;}};
 result.contractJournal=await schedule([runTask],{audit});if(result.contractJournal.errors.length)throw Error('Contract reconciliation required');
 result.setup=await rpc('eisledger.lu.payroll.case','ensure_period_cases',[period.dateFrom,period.dateTo,messages[0]],{employee_ids:[employeeId],structure_id:relation(contract.struct_id),journal_id:journalId});
 save('period-setup.json',result.setup);
 if(result.setup.issues?.length||result.setup.cases?.length!==1)return {...result,status:'unresolved',reason:'odoo_period_setup_issues'};
 const caseId=result.setup.cases[0].case_id;
 const before=await rpc('eisledger.lu.payroll.case','inspect',[[caseId]]);const c=before.cases?.[0];
 if(c?.id!==caseId||c.company_id!==companyId||c.employee_id!==employeeId||c.period.from!==period.dateFrom||c.period.to!==period.dateTo||c.source_message_id!==messages[0]||c.run_id!==result.setup.run_id)throw Error('Case read-back identity mismatch');
 if(c.payslip)return {...result,status:'unresolved',reason:'existing_payslip_requires_resume_branch'};
 // get_payslip_vals expects Python dates and is not JSON-RPC compatible on this
 // installation. Create typed ORM dates, then use Odoo's record onchange methods
 // for native name/worked-day/input preparation. No calendar math in this code.
 const existing=await rpc('hr.payslip','search_read',[[['company_id','=',companyId],['lu_request_key','=',c.request_key]]],{fields:['id'],limit:2});
 if(existing.length)return {...result,status:'unresolved',reason:'existing_payslip_requires_resume_branch'};
 const values={employee_id:employeeId,struct_id:relation(contract.struct_id),contract_id:contract.id,
  date_from:period.dateFrom,date_to:period.dateTo,company_id:companyId,payslip_run_id:c.run_id,lu_source_message_id:c.source_message_id,lu_request_key:c.request_key,
  lu_tax_card_id:cards[0].id,...period.values};
 save('payslip-source-inputs.json',{values,sourceFacts:state.facts,scheduledHoursOwner:period.scheduled.owner});
 const slipId=await rpc('hr.payslip','create',[values]);
 await rpc('hr.payslip','onchange_employee',[[slipId]],{context:{contract:true,struct_id:relation(contract.struct_id)}});
 const slip=(await rpc('hr.payslip','read',[[slipId],['employee_id','company_id','contract_id','lu_request_key','lu_paid_hours','lu_theoretical_hours','lu_tax_card_id']]))[0];
 const equalNumber=(a,b)=>String(a).replace(/\.0+$/,'')===String(b).replace(/\.0+$/,'');
 if(relation(slip.employee_id)!==employeeId||relation(slip.company_id)!==companyId||relation(slip.contract_id)!==contract.id||slip.lu_request_key!==c.request_key||relation(slip.lu_tax_card_id)!==cards[0].id||!equalNumber(slip.lu_paid_hours,period.values.lu_paid_hours)||!equalNumber(slip.lu_theoretical_hours,period.values.lu_theoretical_hours))throw Error('Payslip input read-back mismatch');
 result.preparation=await rpc('eisledger.lu.payroll.case','prepare_maximally',[[caseId]]);
 result.inspection=await rpc('eisledger.lu.payroll.case','inspect',[[caseId]]);
 result.payslip=await rpc('hr.payslip','read',[[slipId],['state','line_ids','lu_effective_paid_hours','lu_effective_theoretical_hours','lu_effective_scheduled_hours','lu_input_digest','lu_output_digest','lu_payslip_pdf_sha256']]);
 const observed=result.inspection.cases?.[0],attempt=result.preparation.cases?.[0];
 if(observed?.id!==caseId||observed.latest_attempt?.id!==attempt?.attempt_id||observed.latest_attempt?.payload_sha256!==attempt?.attempt_digest)throw Error('Preparation attempt read-back mismatch');
 if(observed.preparation_state==='prepared'&&['ready','ready_with_exceptions'].includes(observed.expert_review_readiness)){
  result.package=await rpc('eisledger.lu.payroll.case','build_review_package',[[caseId]]);
  result.finalInspection=await rpc('eisledger.lu.payroll.case','inspect',[[caseId]]);
 }
 result.status=observed.preparation_state;save('payroll-continuation.json',result);return result;
}
