import {interpretationPassages} from './account_interpreter.mjs';
import {invoiceAssessmentSchema} from './invoice_assessment_interpreter.mjs';
import {describeTaxCode} from './accounting/workflows/tax_code_context.mjs';
import {companyHintSchema} from './company_hint_interpreter.mjs';

// Large evidence remains available through explicit fragments, never rejected
// or silently clipped. Every reader page has a hard byte bound.
export function recoveryRecords(records){
 return records.flatMap((record,index)=>{
  const json=JSON.stringify(record);
  if(Buffer.byteLength(json)<12000)return [record];
  const characters=Array.from(json),parts=[];
  for(let start=0;start<characters.length;start+=1200)parts.push(characters.slice(start,start+1200).join(''));
  return parts.map((json,part)=>({record:index,part,parts:parts.length,json_fragment:json}));
 });
}

export function genericRecoveryContext({event,sources=[]}){
 return {summary:[{eventId:event.id,kind:event.kind,reason:event.reason,owner:event.detail?.owner??'internal_workflow',
  available_actions:event.kind==='hint.company'?['company_identity','retry','defer']:['retry','defer'],
  sourceRefs:sources.map(s=>({documentId:s.document_id,sourceHash:s.source_hash}))}],
  content:[event.content],diagnostics:[event.detail??{}],
  passages:sources.map(s=>({document_id:s.document_id,sourceHash:s.source_hash,text:s.text})),
  retained:[],lines:[],schema:event.kind==='hint.company'?[companyHintSchema]:[]};
}

// The first review read is a bundle, not four shell round trips per event.
// Shared source documents occur once. Large fields remain addressable through
// the original case reader, so this projection never loses audit evidence.
export function recoveryBriefing(cases){
 const documents=new Map(),rows=[];
 for(const {event,context,key} of cases){
  const small=(value,section)=>Buffer.byteLength(JSON.stringify(value))<=4000?value:{reader:{key,section,offset:0}};
  rows.push({type:'case',key,eventId:event.id,kind:event.kind,reason:event.reason,
   summary:small(context.summary,'summary'),
   ...(context.content?{content:small(context.content,'content'),diagnostics:small(context.diagnostics,'diagnostics')}:{})});
  if(context.content)for(const source of context.passages??[]){
   const id=source.document_id??source.documentId;
   const sourceKey=JSON.stringify([id,source.sourceHash,source.text]);
   if(!documents.has(sourceKey))documents.set(sourceKey,{type:'source',...source});
  }
 }
 return recoveryRecords([...rows,...documents.values()]);
}

// Keep the original packet for validation/audit. The recovery reader exposes
// facts once, without image hashes, repeated decision prompts or chart dumps.
function evidenceFields(value){
 if(Array.isArray(value))return value.map(evidenceFields);
 if(!value||typeof value!=='object')return value;
 return Object.fromEntries(Object.entries(value).filter(([k])=>!['imageSha256','sourceSha256','startByte','endByte'].includes(k)).map(([k,v])=>[k,evidenceFields(v)]));
}
export function recoveryContext({event,input}){
 const passages=interpretationPassages(input);
 const decisions=event.detail?.diagnostic?.unresolved??[];
 const cite=line=>{
  const quote=line.description?.source?.quote??line.description?.value;
  const p=passages.find(p=>p.document_id===input.primaryInvoice.id&&quote&&p.quote.includes(quote));
  return p?[{document_id:p.document_id,passage_id:p.id}]:null;
 };
 const retained=decisions.filter(d=>d.status==='selected'&&Number.isInteger(d.line_index)&&cite(input.lines[d.line_index])).map(d=>({
  line_index:d.line_index,decision:'selected',account_id:d.account_id,tax_id:d.tax_id,tax_disposition:d.tax_disposition,
  discount_scope:null,adjusts_line_index:null,link_quote:null,
  rationale:'Retained source-cited account and tax decisions from the completed Jev stages.',
  evidence:cite(input.lines[d.line_index]),blocker:null,
 }));
 const schema=invoiceAssessmentSchema(input);
 // Native IDs and citations are checked against the original packet by the
 // runner, rather than repeating hundreds of IDs in every schema position.
 const stripEnums=value=>{
  if(Array.isArray(value))return value.map(stripEnums);
  if(!value||typeof value!=='object')return value;
  return Object.fromEntries(Object.entries(value).filter(([k,v])=>k!=='enum'||!v.every(x=>typeof x==='number')&&v.length<20).map(([k,v])=>[k,stripEnums(v)]));
 };
 const compactSchema=stripEnums(schema);
 const row=compactSchema.properties.lines.items;
 delete row.properties.line_index;
 row.properties.line_indices={type:'array',minItems:1,items:{type:'integer',minimum:0,maximum:input.lines.length-1}};
 row.required=row.required.map(k=>k==='line_index'?'line_indices':k);
 compactSchema.properties.lines.minItems=0;
 const taxOptions={repartitions:input.repartitions,tags:input.tags,moveType:input.transaction.direction==='purchase'?'in_invoice':'out_invoice'};
 return {
  summary:[evidenceFields({eventId:event.id,reason:event.reason,company:input.company,simulationMode:input.simulationMode,
   companyVatEvidenceRejected:input.companyVatEvidenceRejected,transaction:input.transaction,facts:input.facts,
   taxContext:input.taxContext,invoiceContext:input.invoiceContext,clientRequest:input.clientRequest,
   partners:input.partners,
   decisions:decisions.map(d=>({line_index:d.line_index,status:d.status,stage:d.stage,reason:d.reason,
    account_id:d.account_id??d.account?.account_id,tax_id:d.tax_id,tax_disposition:d.tax_disposition})),
   retained_line_indices:retained.map(r=>r.line_index),line_count:input.lines.length})],
  lines:evidenceFields(input.lines),passages,retained,schema:[compactSchema],
  fiscalPositions:input.fiscalPositions??[],fiscalMappings:input.fiscalMappings??[],
  accounts:input.accounts.map(a=>({id:a.id,code:a.code,name:a.name,account_type:a.account_type,tax_ids:a.tax_ids,group_id:a.group_id})),
  taxes:input.taxes.map(t=>{const d=describeTaxCode(t,taxOptions);return {id:t.id,label:d.label,direction:d.direction,ratePercent:d.ratePercent,price_include:t.price_include,meaning:d.meaning,treatment:d.treatment};}),
  tax_detail:input.taxes.map(t=>({...t,descriptionContext:describeTaxCode(t,taxOptions)})),
 };
}

// Groups reduce repeated output for long invoices. Expansion copies decisions;
// it performs no accounting calculations and still requires complete coverage.
export function expandRecoveryAssessment(response,context){
 if(!response||!Array.isArray(response.lines))throw Error('Recovery omitted line decisions');
 // An ownership question precedes accounting decisions. Preserve it without
 // requiring the model to manufacture treatments for an unrelated company.
 if(['unresolved','conflicting'].includes(response.company_relationship?.status))return {...response,lines:[]};
 const retained=new Map(context.retained.map(r=>[r.line_index,r]));
 const seen=new Set(),lines=[];
 for(const row of response.lines){
  const indices=row.line_indices??[row.line_index];
  if(!Array.isArray(indices)||!indices.length)throw Error('Recovery line group is empty');
  for(const line_index of indices){
   if(!Number.isInteger(line_index)||line_index<0||line_index>=context.lines.length||seen.has(line_index))throw Error('Recovery line group overlaps or references an invalid line');
   seen.add(line_index);
   const {line_indices,...fields}=row;
   lines.push({...fields,line_index});retained.delete(line_index);
  }
 }
 lines.push(...retained.values());
 if(lines.length!==context.lines.length)throw Error('Recovery omitted unresolved lines');
 return {...response,lines:lines.sort((a,b)=>a.line_index-b.line_index)};
}

export function recoveryPage(records,{offset=0,limit=16000}={}){
 if(!Number.isSafeInteger(offset)||offset<0||offset>records.length)throw Error('Invalid reader offset');
 const rows=[];let next=offset;
 for(;next<records.length;next++){
  const candidate={rows:[...rows,records[next]],next:next+1<records.length?next+1:null,total:records.length};
  if(Buffer.byteLength(JSON.stringify(candidate))>limit){
   if(!rows.length)throw Error('Individual recovery record exceeds the reader limit; inspect its fields explicitly');
   break;
  }
  rows.push(records[next]);
 }
 return {rows,next:next<records.length?next:null,total:records.length};
}
