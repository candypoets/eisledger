import {extractSpans} from './extraction.mjs';
import {hash} from '../mapping/packet.mjs';
import {resolveCashJournal} from './cash_identity.mjs';
const rid=v=>Array.isArray(v)?v[0]:v;

// A currency and a default journal name do not establish bank-account identity.
export async function resolveBankJournal({document,company,companyId,rpc,ask,excludedSpans=[],withLock=async(_key,run)=>run(),accountCurrencyId=rid(company.currency_id),allowCash=false,bankHints=[]}){
 const spans=extractSpans(document).filter(s=>(s.types.includes('identifier')||s.types.includes('phrase'))&&!excludedSpans.some(e=>s.startByte<e.endByte&&s.endByte>e.startByte));
 if(spans.length>250)return {status:'unresolved',reason:'bank_identity_requires_source_segmentation'};
 const answer=await ask('bank_account_source_identity',{candidates:spans,bankHints,priorRelationshipEvidence:document.classification?.bankRelationshipEvidence??null},{
  ...(allowCash?{kind:{type:'choice',instructions:'Does this source record movements on a bank account or in a physical cashbook? A cash-to-bank deposit is two distinct accounts; classify the account whose movements THIS statement lists.',criteria:{bank:'Bank account statement',cash:'Cashbook or cash account statement',NONE:'Account type is not established',AMBIGUOUS:'Conflicting account type'}}}:{}),
  account:{type:'choice',instructions:'Select the exact account number or account identifier explicitly identifying this entire statement. Never select a transaction reference, currency alone, statement number, or an assumed default account.',criteria:{NONE:'Account identity is absent',AMBIGUOUS:'Account identity is ambiguous',...Object.fromEntries(spans.map(s=>[s.id,`${s.text}: ${s.context}`]))}},
  owner:{type:'choice',instructions:'Does the statement name the company as holder, OR does applicable explicit client clarification establish that this account is used for the company bookkeeping? Consider the supplied bank hints and prior reviewed relationship evidence. Sole ownership of the company alone or merely sending the statement is insufficient. Preserve the printed holder identity. An explicitly personal account without a clear company-account relationship or contradictory evidence requires review. Personal spending allocated to the shareholder account does not by itself invalidate an explicit company-account clarification.',criteria:{yes:'Company account relationship established by statement or explicit client clarification',no:'Another holder without applicable clarification, unresolved personal account relationship, or insufficient evidence'}}
 });
 const span=spans.find(s=>s.id===answer.account.choice);
 if(!span||answer.owner.choice!=='yes')return {status:'unresolved',reason:'bank_account_identity_or_holder_missing'};
 const account=span.text;
 if(allowCash&&!['bank','cash'].includes(answer.kind?.choice))return {status:'unresolved',reason:'statement_account_type_unresolved'};
 if(allowCash&&answer.kind.choice==='cash'){
  const result=await resolveCashJournal({account,companyId,currencyId:accountCurrencyId,rpc,withLock});
  return {...result,source:{...span,sourceSha256:document.sourceSha256,textSha256:document.textSha256}};
 }
 return withLock(`bank-configuration:${companyId}`,async()=>{
 const fields=await rpc('res.partner.bank','fields_get',[['acc_number','company_id','partner_id','currency_id']],{attributes:['type','required']});
 if(!fields.acc_number||!fields.company_id||!fields.partner_id||!fields.currency_id)return {status:'unresolved',reason:'bank_identity_schema_unsupported'};
 const banks=await rpc('res.partner.bank','search_read',[[['company_id','in',[false,companyId]],['partner_id','=',rid(company.partner_id)],['acc_number','=',account]]],{fields:['acc_number','partner_id','currency_id'],limit:3});
 if(banks.length>1||banks.some(b=>rid(b.partner_id)!==rid(company.partner_id)))return {status:'unresolved',reason:'bank_identity_candidates_conflict'};
 let bank=banks[0];
 if(!bank){
  // company_id is a readonly relation to the holder in the installed contract.
  const values={partner_id:rid(company.partner_id),acc_number:account,currency_id:accountCurrencyId};
  const id=await rpc('res.partner.bank','create',[values]);
  bank=(await rpc('res.partner.bank','read',[[id],['company_id','partner_id','acc_number','currency_id']]))[0];
  if((bank.company_id&&rid(bank.company_id)!==companyId)||rid(bank.partner_id)!==values.partner_id||bank.acc_number!==account||rid(bank.currency_id)!==values.currency_id)throw Error('Bank identity read-back mismatch');
 }
 if(bank.currency_id&&rid(bank.currency_id)!==accountCurrencyId)return {status:'unresolved',reason:'bank_identity_currency_conflict'};
 let journals=await rpc('account.journal','search_read',[[['company_id','=',companyId],['type','=','bank'],['bank_account_id','=',bank.id]]],{fields:['company_id','name','code','type','currency_id','bank_account_id','default_account_id'],limit:3});
 if(journals.length>1)return {status:'unresolved',reason:'bank_journal_identity_ambiguous'};
 if(!journals.length){
  const all=await rpc('account.journal','search_read',[[['company_id','=',companyId]]],{fields:['code'],limit:1001});
  if(all.length>1000)return {status:'unresolved',reason:'bank_journal_code_namespace_incomplete'};
  let code;
  for(let n=0;n<100;n++){const candidate='J'+hash([account,n]).slice(0,4).toUpperCase();if(!all.some(j=>j.code===candidate)){code=candidate;break;}}
  if(!code)return {status:'unresolved',reason:'bank_journal_code_namespace_exhausted'};
  const id=await rpc('account.journal','create',[{company_id:companyId,name:account,code,type:'bank',bank_account_id:bank.id,currency_id:accountCurrencyId}]);
  journals=await rpc('account.journal','read',[[id],['company_id','name','code','type','currency_id','bank_account_id','default_account_id']]);
  const j=journals[0];
  if(journals.length!==1||rid(j.company_id)!==companyId||j.name!==account||j.code!==code||j.type!=='bank'||rid(j.bank_account_id)!==bank.id||!j.default_account_id)throw Error('Bank journal read-back mismatch');
 }
 const journal=journals[0];
 if(rid(journal.company_id)!==companyId||rid(journal.bank_account_id)!==bank.id||journal.type!=='bank'||!journal.default_account_id)throw Error('Bank journal relationship mismatch');
 if((rid(journal.currency_id)||rid(company.currency_id))!==accountCurrencyId)return {status:'unresolved',reason:'bank_journal_currency_conflict'};
 return {status:'resolved',journal,source:{...span,sourceSha256:document.sourceSha256,textSha256:document.textSha256}};
 });
}
