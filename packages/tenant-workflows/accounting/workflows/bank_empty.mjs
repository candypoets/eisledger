import {extractSpans} from './extraction.mjs';
import {dateInput} from './values.mjs';
import {resolveBankJournal} from './bank_identity.mjs';

export function hasCompleteEmptyTable(document){
  const text=document.text??'';
  const table=text.match(/Booking date\s*\|\s*Value date\s*\|\s*Reference\s*\|\s*Signed amount\s*\|\s*Balance\s*\n([\s\S]*?)\n\s*Closing balance:/i);
  return Boolean(table && !table[1].trim() && /\bcomplete statement for this account and period\b/i.test(text));
}

// Mapping only: these are printed source facts, never a synthetic movement.
export async function mapEmptyStatement({document,company,companyId,rpc,ask,withLock,role}) {
  const sourceEmpty=hasCompleteEmptyTable(document);
  if(!sourceEmpty&&!(role.kind?.confidence>=0.9&&role.kind?.probabilities?.no_movements>=0.9))
    return {status:'needs_review',reason:'empty_statement_assertion_uncertain'};
  const spans=extractSpans(document);
  const dates=spans.filter(span=>span.types.includes('date'));
  const currencies=spans.filter(span=>/^[A-Z]{3}$/.test(span.text));
  const choice=(instructions,items)=>({type:'choice',instructions,criteria:{NONE:'Not stated',AMBIGUOUS:'Unclear or contradictory',...Object.fromEntries(items.map(span=>[span.id,`${span.text}: ${span.context}`]))}});
  const answer=await ask('empty_statement_source_period',{}, {
    dateFrom:choice('Select the explicitly stated start of the entire no-movement statement period.',dates),
    dateTo:choice('Select the explicitly stated end of the entire no-movement statement period.',dates),
    currency:choice('Select the printed currency of this statement account.',currencies),
  });
  const facts={};
  for(const key of ['dateFrom','dateTo','currency']){
    const selected=spans.find(span=>span.id===answer[key]?.choice);
    if(!selected)return {status:answer[key]?.choice==='NONE'?'needs_client_input':'needs_review',reason:'empty_statement_period_or_currency_missing'};
    const value=key==='currency'?selected.text:dateInput(selected.text);
    if(!value)return {status:'needs_review',reason:'empty_statement_period_representation'};
    facts[key]={...selected,value,sourceSha256:document.sourceSha256,textSha256:document.textSha256};
  }
  if(facts.dateFrom.value>facts.dateTo.value)return {status:'needs_review',reason:'empty_statement_period_reversed'};
  const native=await rpc('res.currency','search_read',[[['name','=',facts.currency.value]]],{fields:['id','name'],limit:2,context:{active_test:false}});
  if(native.length!==1)return {status:'needs_review',reason:'bank_statement_currency_not_installed'};
  const identity=await resolveBankJournal({document,company,companyId,rpc,ask,withLock,accountCurrencyId:native[0].id,excludedSpans:[],allowCash:true});
  if(identity.status!=='resolved')return identity;
  return {status:'mapped',company,journal:identity.journal,rows:[],bankIdentity:identity,
    emptyStatement:{facts,assertion:sourceEmpty?{...role.kind,basis:'complete_empty_transaction_table'}:role.kind}};
}
