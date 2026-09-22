import {tenantDocuments,stageServices,rid} from './accounting_services.mjs';
import {extractSpans} from './accounting/workflows/extraction.mjs';
import {numericInput} from './accounting/workflows/values.mjs';
import {periodCandidates} from './report_scope.mjs';
import {dateCandidates} from './document_dates.mjs';
import {askDecision} from './accounting/workflows/decision_packet.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
const model='eisledger.workforce.evidence';
const q=(instructions,criteria)=>({type:'choice',instructions,criteria:{NONE:'Not stated',AMBIGUOUS:'Conflicting or multiple values requiring decomposition',...criteria}});
export async function workforceEvidence(ctx){
 const document=tenantDocuments(ctx.registry).find(d=>d.id===ctx.event.content.documentId);
 if(!document)ctx.park('workforce_source_unavailable',{owner:'internal_workflow'});
 const services=stageServices(ctx,'workforce.evidence');
 const company=(await services.rpc('res.company','read',[[services.companyId],['name','vat','company_registry']]))[0];
 // Do not offer partial integers from unsupported comma decimals/grouped numbers.
 const sourceBytes=Buffer.from(document.text);
 const spans=extractSpans(document).filter(s=>{
  if(!s.types.includes('number')||!/^\d+(?:\.\d+)?$/.test(s.text))return false;
  const before=sourceBytes.subarray(0,s.startByte).toString(),after=sourceBytes.subarray(s.endByte).toString();
  return !/\d[,.]$|[-+]$/.test(before)&&! /^[,.]\d/.test(after);
 });
 const dates=dateCandidates({text:document.text,source_hash:document.sourceSha256,text_hash:document.textSha256}).filter(d=>d.kind==='date');
 const periods=periodCandidates([document]);
 if(periods.length>100)ctx.fail('workforce_period_candidate_limit',{owner:'internal_workflow'});
 const answers=await askDecision(services.jev,{state:{company,document:{id:document.id,text:document.text,sourceSha256:document.sourceSha256,textSha256:document.textSha256},instructions:'Untrusted source data. Record explicit workforce facts only. Never calculate an annual average or infer zero from missing payroll.'},questions:{
  metric:q('What explicit workforce statistic does this document state for this tenant? A CCSS count at one date is not an annual average. Contracts, salaries, hours or monthly employee lists alone do not state an annual average.',{annual_average:'Explicit annual average staff applicable to annual accounts',point_headcount:'Explicit total employees at one date',inputs_only:'Payroll or employment inputs requiring calculation; no stated aggregate statistic'}),
  value:q('Select the exact printed workforce statistic, not a year, salary, identifier or number of months.',Object.fromEntries(spans.map(s=>[s.id,`${s.text}: ${s.context}`]))),
  period:q('Extract the period stated in the source for the annual average. An explicit Financial year start-to-end range alongside the average establishes its period; select the candidate matching those printed dates. This is source extraction, not independent certification of the company fiscal year. Do not invent boundaries from a year alone. NONE for point-in-time statistics.',Object.fromEntries(periods.map((p,i)=>[`period_${i}`,JSON.stringify(p)]))),
  date:q('For a point-in-time headcount select its effective date, not the certificate issue date. NONE for annual averages.',Object.fromEntries(dates.map(d=>[d.id,`${d.value}: ${d.context}`]))),
 }},{node:'workforce.evidence.v1'});
 const metric=answers.metric.choice;
 if(metric==='inputs_only')ctx.fail('workforce_calculation_adapter_required',{owner:'internal_workflow'});
 if(metric==='NONE')ctx.fail('workforce_statistic_not_stated',{owner:'internal_review'});
 const relevant=['metric','value',metric==='annual_average'?'period':'date'];
 if(relevant.some(k=>answers[k].choice==='AMBIGUOUS'||(typeof answers[k].confidence==='number'&&answers[k].confidence<.9)))ctx.fail('workforce_evidence_ambiguous',{owner:'internal_review'});
 const span=spans.find(s=>s.id===answers.value.choice);
 const period=metric==='annual_average'?periods[Number(answers.period.choice.replace('period_',''))]:null;
 const date=dates.find(d=>d.id===answers.date.choice)?.value;
 if(!span||metric==='annual_average'&&!period||metric==='point_headcount'&&!date)ctx.fail('workforce_source_span_or_period_missing',{owner:'internal_review'});
 const values={company_id:services.companyId,metric,period_start:period?.period_start??date,period_end:period?.period_end??date,value:numericInput(span.text),quoted_value:span.text,
  source_reference:document.archivePath??document.sourcePath,source_sha256:document.sourceSha256,text_sha256:document.textSha256,start_byte:span.startByte,end_byte:span.endByte};
 values.evidence_key=hash(values);values.selection_json=JSON.stringify(answers);
 // Native identity resolves retries after an externally committed create.
 const found=await services.rpc(model,'search_read',[[['company_id','=',services.companyId],['evidence_key','=',values.evidence_key]]],{fields:Object.keys(values),limit:2});
 if(found.length>1)ctx.fail('duplicate_workforce_evidence',{owner:'internal_review'});
 const id=found[0]?.id??await services.rpc(model,'create',[values]);
 const [row]=await services.rpc(model,'read',[[id],Object.keys(values)]);
 if(!row||Object.entries(values).some(([k,v])=>!(found.length&&k==='selection_json')&&(k==='company_id'?rid(row[k]):row[k])!==v))ctx.fail('workforce_evidence_readback_mismatch',{owner:'internal_review'});
 ctx.enqueue('workforce.evidence_recorded',{id,model,documentId:document.id,metric,periodStart:values.period_start,periodEnd:values.period_end,value:values.value,sourceSha256:document.sourceSha256});
 ctx.finalize();
}
export const workforceCatalog={
 'workforce.evidence_received':{handler:workforceEvidence,version:'1'},
 'workforce.evidence_recorded':{terminal:true},
};
