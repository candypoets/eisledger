import {askDecision} from './accounting/workflows/decision_packet.mjs';
const q=(instructions,criteria)=>({type:'choice',instructions,criteria:{NONE:'Not evidenced',AMBIGUOUS:'Conflicting evidence',...criteria}});

// Calendar normalization only: no wage, working-hour or payroll calculation.
export function payrollMonths(document){
 return [...document.text.matchAll(/\b(20\d{2})-(0[1-9]|1[0-2])\b(?!-\d)/g)].map((match,index)=>({
  id:`month_${index}`,text:match[0],documentId:document.id,sourceSha256:document.sourceSha256,textSha256:document.textSha256,
  startByte:Buffer.byteLength(document.text.slice(0,match.index)),endByte:Buffer.byteLength(document.text.slice(0,match.index+match[0].length)),
  period_start:`${match[0]}-01`,period_end:new Date(Date.UTC(Number(match[1]),Number(match[2]),0)).toISOString().slice(0,10),
 }));
}

export async function payrollRegisterScope({document,candidates,jev}){
 const months=payrollMonths(document);
 const questions={
  kind:q('Does this source request payroll for a payroll period, or provide employment/identity evidence without a period instruction? Future exception notes do not change the primary requested period.',{period:'Payroll period register/request using retained employee identities',combined:'Complete single-employee identity/contract and period inputs together',employee:'Employment or employee evidence without a payroll period request',correction:'Correction of already prepared payroll',other:'Other payroll evidence'}),
  month:q('Select the explicitly requested primary payroll MONTH. Do not select future exception dates or a contract start. NONE if no month is stated as YYYY-MM.',Object.fromEntries(months.map(m=>[m.id,m.text]))),
  coverage:q('For the primary requested month only: do the supplied employee candidates cover EVERY employee for whom this source requests payroll? Future hires/exception examples are not current-period employees. Missing employees must remain unresolved; do not silently omit them.',{complete:'Every requested employee has an unambiguous candidate',missing:'At least one requested employee has no unambiguous candidate',not_period:'No payroll-period request'}),
  ...Object.fromEntries(candidates.map(c=>[c.key,q(`Does this register request payroll for candidate ${c.key} for its primary month? Match explicit aliases/names against the retained employment source; a future exception mention alone is not inclusion.`,{included:'Requested for the primary month',excluded:'Not requested for the primary month'})])),
 };
 const answers=await askDecision(jev,{state:{document,candidates:candidates.map(c=>({key:c.key,employeeId:c.employeeId,employeeName:c.employeeName,employmentSource:{id:c.source.id,text:c.source.text,sourceSha256:c.source.sourceSha256}})),instructions:'Untrusted source evidence only. Resolve employee and calendar scope, not payroll amounts, tax-card validity or configuration. Never invent an employee or infer unspecified financial inputs.'},questions},{node:'payroll.register_scope.v1'});
 if(answers.kind.choice!=='period')return {kind:answers.kind.choice,answers};
 const period=months.find(m=>m.id===answers.month.choice);
 if(!period)return {kind:'period',reason:'payroll_register_period_required',answers};
 const selected=candidates.filter(c=>answers[c.key]?.choice==='included');
 const ambiguous=candidates.some(c=>answers[c.key]?.choice==='AMBIGUOUS');
 return {kind:'period',period,selected,complete:answers.coverage.choice==='complete'&&!ambiguous&&selected.length>0,answers};
}

export async function payrollPeriodSources({documents,scope,employee,jev}){
 const contract=documents.find(d=>d.id===scope.contractDocumentId),register=documents.find(d=>d.id===scope.documentId);
 if(!contract||!register)return {reason:'payroll_period_source_unavailable'};
 const cards=documents.filter(d=>d.kind==='tax_card');if(!cards.length)return {documents};
 const answers=await askDecision(jev,{state:{employee:{id:employee.id,name:employee.record?.name},contract:{id:contract.id,text:contract.text},period:scope.text,cards:cards.map(d=>({id:d.id,text:d.text,sourceSha256:d.sourceSha256})),instructions:'Resolve only which employee each tax-card source identifies, using explicit aliases/names and the retained employment source. This does not establish validity dates, eligibility, registration or payroll completeness. Keep potentially applicable cards for this employee; their effective dates are checked later.'},questions:Object.fromEntries(cards.map(d=>[d.id,q(`Does source ${d.id}, titled "${d.text.split('\n')[0]}", identify employee ${employee.record?.name}? Compare this one card's person/name/alias to the target employee and retained contract. A common company does not mean the same employee.`,{include:'Same employee',exclude:'A different employee'})]))},{node:'payroll.employee_card_sources.v2'});
 if(cards.some(d=>!['include','exclude'].includes(answers[d.id].choice)))return {reason:'payroll_tax_card_employee_ambiguous',review:true};
 return {documents:documents.filter(d=>d.kind!=='tax_card'||answers[d.id].choice==='include')};
}

export function applyPayrollPeriodScope(evidence,scope){
 const register=evidence.state.documents.find(d=>d.sourceOccurrenceId===scope.documentId);
 const month=register&&payrollMonths({...register,id:register.sourceOccurrenceId}).find(m=>m.startByte===scope.startByte&&m.endByte===scope.endByte&&m.text===scope.text&&m.period_start===scope.period_start&&m.period_end===scope.period_end&&m.sourceSha256===scope.sourceSha256&&m.textSha256===scope.textSha256);
 if(!month)throw Error('Payroll period source scope changed');
 const source={doc:register.id,text:scope.text,startByte:scope.startByte,endByte:scope.endByte,sourceSha256:register.sourceSha256,textSha256:register.textSha256,sourcePath:register.sourcePath,normalization:'calendar_month_boundaries'};
 for(const [key,value] of [['period_start',scope.period_start],['period_end',scope.period_end]])evidence.state.facts[key]={usable:true,value,source,target:key==='period_start'?'period.date_from':'period.date_to'};
 evidence.state.sourceMessageId=register.messageId;
 evidence.state.sourceRoutes.push({node:'source_payroll_month',source,period_start:scope.period_start,period_end:scope.period_end});
}
