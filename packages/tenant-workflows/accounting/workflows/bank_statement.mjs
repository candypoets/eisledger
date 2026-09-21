import {extractSpans} from './extraction.mjs';
import {numericInput} from './values.mjs';
import {hash} from '../mapping/packet.mjs';

export async function createSourceStatement({document,rpc,ask,save,companyId,journalId,withLock=async(_key,run)=>run()}){
 const bytes=Buffer.from(document.text);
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
 return withLock(`bank-statement:${values.name}`,async()=>{
 const existing=await rpc('account.bank.statement','search_read',[[['name','=',values.name]]],{fields:['name','balance_start','balance_end_real'],limit:2});
 if(existing.length>1)throw Error('Ambiguous source statement identity');
 const id=existing[0]?.id??await rpc('account.bank.statement','create',[values]);
 const row=(await rpc('account.bank.statement','read',[[id],['name','balance_start','balance_end_real']]))[0];
 if(row.name!==values.name||row.balance_start!==opening||row.balance_end_real!==closing)throw Error('Statement input read-back mismatch');
 const result={status:'created',id,facts,values};save('statement-source-inputs.json',result);return result;
 });
}

export async function verifySourceStatement({statement,rpc,save}){
 if(statement.status!=='created')return statement;
 const row=(await rpc('account.bank.statement','read',[[statement.id],['balance_start','balance_end','balance_end_real','is_complete','is_valid','journal_id']]))[0];
 const matches=row.balance_start===statement.values.balance_start&&row.balance_end===statement.values.balance_end_real&&row.balance_end_real===statement.values.balance_end_real;
 const result={...statement,status:matches?'native_statement_balances_match':'needs_review',readback:row,
  limitations:['Matching statement balances do not verify the ledger opening entry or counterpart allocation.']};
 save('statement-native-verification.json',result);return result;
}

