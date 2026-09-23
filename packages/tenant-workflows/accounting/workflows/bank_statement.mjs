import {extractSpans} from './extraction.mjs';
import {numericInput} from './values.mjs';
import {hash} from '../mapping/packet.mjs';
import {dateInput} from './values.mjs';
import {hasCompleteEmptyTable} from './bank_empty.mjs';
const rid=value=>Array.isArray(value)?value[0]:value;

export async function createSourceStatement({document,rpc,ask,save,companyId,journalId,emptyStatement,withLock=async(_key,run)=>run()}){
 const bytes=Buffer.from(document.text);
 if(emptyStatement){
  const modelConfirmed=emptyStatement.assertion?.confidence>=0.9&&emptyStatement.assertion.probabilities?.no_movements>=0.9;
  const sourceConfirmed=emptyStatement.assertion?.basis==='complete_empty_transaction_table'&&hasCompleteEmptyTable(document);
  if(emptyStatement.assertion?.choice!=='no_movements'||!(modelConfirmed||sourceConfirmed))throw Error('Empty statement assertion not verified');
  for(const key of ['dateFrom','dateTo','currency']){
   const fact=emptyStatement.facts?.[key];
   if(!fact||fact.sourceSha256!==document.sourceSha256||fact.textSha256!==document.textSha256||bytes.subarray(fact.startByte,fact.endByte).toString()!==fact.text||fact.value!==(key==='currency'?fact.text:dateInput(fact.text)))throw Error('Empty statement source provenance mismatch');
  }
  if(emptyStatement.facts.dateFrom.value>emptyStatement.facts.dateTo.value)throw Error('Empty statement source period reversed');
  const [journal]=await rpc('account.journal','read',[[journalId],['company_id','currency_id']]);
  const [company]=await rpc('res.company','read',[[companyId],['currency_id']]);
  if(rid(journal?.company_id)!==companyId||(journal.currency_id||company?.currency_id)?.[1]!==emptyStatement.facts.currency.value)throw Error('Empty statement journal currency mismatch');
 }
 const spans=extractSpans(document).filter(s=>s.types.includes('number'));
 for(const match of document.text.matchAll(/(?<![\p{L}\p{N}.])[+-]\d+(?:\.\d+)?(?![\p{L}\p{N}.])/gu)){
  const startByte=Buffer.byteLength(document.text.slice(0,match.index)),endByte=startByte+Buffer.byteLength(match[0]);
  spans.push({id:'s_'+hash([document.textSha256,startByte,endByte]).slice(0,24),doc:document.id,text:match[0],startByte,endByte,context:document.text.slice(Math.max(0,match.index-32),match.index+match[0].length+32)});
 }
 const complete=spans.filter(s=>{
  const before=bytes.subarray(0,s.startByte).toString(),after=bytes.subarray(s.endByte).toString();
  return !/[-+−(]\s*$/.test(before)&&!/^\s*\)/.test(after)&&!/\d,$/.test(before)&&!/^,\d/.test(after);
 });
 if(complete.length>250)return {status:'unresolved',reason:'statement_balance_candidates_require_segmentation'};
 const criteria={NONE:'Source balance is absent',AMBIGUOUS:'Source balance is ambiguous',...Object.fromEntries(complete.map(s=>[s.id,`${s.text}: ${s.context}`]))};
 const answers=await ask('bank_statement_source_balances',{}, {
  opening:{type:'choice',instructions:'Select the explicitly stated opening balance for this entire statement, preserving its original sign. Do not derive it from movements.',criteria},
  closing:{type:'choice',instructions:'Select the explicitly stated closing balance for this entire statement, preserving its original sign. Do not derive it from movements.',criteria}
 });
 if(['opening','closing'].some(key=>answers[key].choice==='AMBIGUOUS'))return {status:'needs_review',reason:'statement_source_balances_ambiguous'};
 if(['opening','closing'].some(key=>answers[key].choice==='NONE'))return {status:'needs_client_input',reason:'statement_source_balances_missing'};
 const facts={};
 for(const key of ['opening','closing']){
  const s=complete.find(s=>s.id===answers[key].choice);
  if(!s)return {status:'unresolved',reason:'statement_source_balances_missing_or_ambiguous'};
  facts[key]={...s,sourceSha256:document.sourceSha256,textSha256:document.textSha256};
 }
 let opening,closing;
 try{opening=numericInput(facts.opening.text);closing=numericInput(facts.closing.text);}catch{return {status:'unresolved',reason:'statement_balance_representation'};}
 const values={name:'source:'+hash([companyId,journalId,document.sourceSha256]).slice(0,24),balance_start:opening,balance_end_real:closing};
 if(emptyStatement)Object.assign(values,{eisledger_empty_source_hash:document.sourceSha256,eisledger_empty_journal_id:journalId,
  eisledger_empty_date_from:emptyStatement.facts.dateFrom.value,eisledger_empty_date_to:emptyStatement.facts.dateTo.value});
 const fields=Object.keys(values);
 return withLock(`bank-statement:${values.name}`,async()=>{
 const existing=await rpc('account.bank.statement','search_read',[[['name','=',values.name]]],{fields,limit:2});
 if(existing.length>1)throw Error('Ambiguous source statement identity');
 const id=existing[0]?.id??await rpc('account.bank.statement','create',[values]);
 const row=(await rpc('account.bank.statement','read',[[id],fields]))[0];
 if(!row||Object.entries(values).some(([key,value])=>(key==='eisledger_empty_journal_id'?rid(row[key]):row[key])!==value))throw Error('Statement input read-back mismatch');
 const result={status:'created',id,facts,values,...(emptyStatement?{emptyStatement,companyId,journalId}:{})};save('statement-source-inputs.json',result);return result;
 });
}

export async function verifySourceStatement({statement,rpc,save}){
 if(statement.status!=='created')return statement;
 const row=(await rpc('account.bank.statement','read',[[statement.id],['balance_start','balance_end','balance_end_real','is_complete','is_valid','journal_id',...(statement.emptyStatement?['company_id','date','line_ids',...Object.keys(statement.values).filter(key=>key.startsWith('eisledger_'))]:[])]]))[0];
 const emptyMatches=!statement.emptyStatement||(rid(row.company_id)===statement.companyId&&rid(row.journal_id)===statement.journalId&&row.date===statement.emptyStatement.facts.dateTo.value&&Array.isArray(row.line_ids)&&row.line_ids.length===0&&Object.entries(statement.values).filter(([key])=>key.startsWith('eisledger_')).every(([key,value])=>(key==='eisledger_empty_journal_id'?rid(row[key]):row[key])===value));
 const matches=emptyMatches&&row.balance_start===statement.values.balance_start&&row.balance_end===statement.values.balance_end_real&&row.balance_end_real===statement.values.balance_end_real;
 const result={...statement,status:matches?'native_statement_balances_match':'needs_review',readback:row,
  limitations:['Matching statement balances do not verify the ledger opening entry or counterpart allocation.']};
 save('statement-native-verification.json',result);return result;
}
