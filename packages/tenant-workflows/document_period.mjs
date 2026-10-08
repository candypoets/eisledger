import {dateInput} from './accounting/workflows/values.mjs';
import {resolveDating} from './document_dates.mjs';

export const PERIOD_KINDS=new Set(['invoice','credit_note','pos_receipt','bank_statement','opening_balance','payroll_inputs']);
export const PERIOD_DEPENDENCIES=Object.freeze(['document.classified','document.archived','invoice.received','invoice.extracted','credit_note.received','credit_note.extracted','pos_receipt.classified','pos_receipt.extracted','bank_statement.received','bank_statement.mapped','bank_statement.imported','payroll_inputs.received','payroll.register_routed','payroll.identity_resolved','payroll.employee_recorded','opening_balance.received','opening_balance.recorded','accounting.configuration_updated']);

// Reuse accepted primary-source date selections. Notifications only schedule
// reassessment; matching source identity and exact bytes establish evidence.
export function downstreamDocumentDates(registry,source){
 const rows=registry.all("SELECT e.id,e.kind,e.content FROM domain_events e LEFT JOIN domain_events p ON p.id=e.parent_id WHERE (e.bucket='finalized' OR p.bucket='finalized') AND e.kind IN ('invoice.extracted','credit_note.extracted','pos_receipt.extracted','bank_statement.mapped','bank_statement.imported','payroll.register_routed','payroll.employee_recorded','opening_balance.recorded') AND json_extract(e.content,'$.documentId')=? AND json_extract(e.content,'$.sourceHash')=? ORDER BY e.rowid DESC",source.document_id,source.source_hash);
 for(const row of rows){
  const c=JSON.parse(row.content);
  if(c.documentId!==source.document_id||c.sourceHash!==source.source_hash)continue;
  let facts=[];
  if(row.kind.endsWith('.extracted'))facts=[c.facts?.date];
  if(row.kind==='bank_statement.imported')facts=(c.rows??[]).map(r=>({value:r.readback?.date,source:r.source?.date,importedRow:true}));
  if(row.kind==='bank_statement.mapped')facts=c.emptyStatement?[c.emptyStatement.facts?.dateFrom,c.emptyStatement.facts?.dateTo]:(c.rows??[]).map(r=>r.source?.date);
  if(row.kind==='payroll.register_routed')facts=[{value:c.period?.text,source:c.period,month:true}];
  if(row.kind==='payroll.employee_recorded'&&c.checkpoint?.state?.facts?.contract_start?.usable)facts=[c.checkpoint.state.facts.contract_start];
  if(row.kind==='opening_balance.recorded')facts=[c.date];
  if(!facts.length)continue;
  const dates=[];
  for(const fact of facts){
   const span=fact?.source??fact,raw=span?.text??span?.raw;
   // Visual extraction already used by posting has image/page provenance, not
   // OCR offsets. Reuse its accepted canonical date without another reader.
   if(['model_structured_extraction','visual_transcription'].includes(span?.evidenceKind)
      &&span.doc===source.document_id&&span.sourceSha256===source.source_hash
      &&Number.isSafeInteger(span.page)&&span.page>0&&/^[a-f0-9]{64}$/i.test(span.imageSha256??'')
      &&typeof span.quote==='string'&&span.quote.trim()){
    const value=dateInput(fact.value);
    if(!value){dates.length=0;break;}
    dates.push({value,kind:'date',source:span});
    continue;
   }
   // Imported PDF adapters cite a full row plus a literal field inside it.
   // Reuse the date already verified in native Odoo, not a new OCR inference.
   if(fact?.importedRow&&span?.sourceSha256===source.source_hash&&span.textSha256===source.text_hash
      &&Number.isSafeInteger(span.startByte)&&Number.isSafeInteger(span.endByte)&&span.startByte>=0
      &&span.endByte>span.startByte&&span.endByte<=Buffer.byteLength(source.text)
      &&typeof span.quote==='string'&&Buffer.from(source.text).subarray(span.startByte,span.endByte).toString()===span.quote
      &&typeof span.raw==='string'&&span.raw.length>0&&span.quote.includes(span.raw)
      &&fact.value===span.value&&dateInput(fact.value)){
    dates.push({value:fact.value,kind:'date',source:span});
    continue;
   }
   if(!span||span.sourceSha256!==source.source_hash||span.textSha256!==source.text_hash||!Number.isSafeInteger(span.startByte)||!Number.isSafeInteger(span.endByte)||span.startByte<0||span.endByte<=span.startByte||span.endByte>Buffer.byteLength(source.text)||Buffer.from(source.text).subarray(span.startByte,span.endByte).toString()!==raw){dates.length=0;break;}
   const value=fact.month&&/^\d{4}-(0[1-9]|1[0-2])$/.test(raw)?raw:dateInput(raw);
   if(!value||value!==(fact.month?fact.value:dateInput(fact.value))){dates.length=0;break;}
   dates.push({value,kind:fact.month?'month':'date',source:span});
  }
  if(dates.length)return {eventId:row.id,kind:row.kind,basis:row.kind==='payroll.employee_recorded'?'contract_effective_date':['bank_statement.mapped','bank_statement.imported'].includes(row.kind)?(c.emptyStatement?'statement_period':'movement_dates'):row.kind==='payroll.register_routed'?'payroll_period':row.kind==='opening_balance.recorded'?'opening_balance_date':'document_date',dates};
 }
 return null;
}

export function dateFacets(evidence,company){
 const dated=evidence.dates.map((date,index)=>{
  const candidate={...date,id:`evidence_${index}`};
  return resolveDating({company:company??{},candidates:[candidate],selected:{documentDate:candidate.kind==='date'?candidate.id:null,accountingPeriod:candidate.id,periodBasis:candidate.kind==='date'?'document_date':'reporting_period'}});
 });
 if(dated.some(d=>!d.fiscalYear))return null;
 const fiscalYears=[...new Set(dated.map(d=>d.fiscalYear))].sort(),periods=[...new Set(dated.map(d=>d.period))].sort();
 return {fiscalYear:fiscalYears.length===1?fiscalYears[0]:null,period:periods.length===1?periods[0]:null,fiscalYears,periods};
}
