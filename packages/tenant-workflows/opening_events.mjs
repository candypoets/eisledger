import {hash} from '../workflow-runtime/registry.mjs';
import {sourceDocument,stageServices,rid,attachSources,tenantDocuments} from './accounting_services.mjs';
import {extractSpans} from './accounting/workflows/extraction.mjs';
import {numericInput} from './accounting/workflows/values.mjs';
import {dateCandidates} from './document_dates.mjs';
import {askDecision} from './accounting/workflows/decision_packet.mjs';
import {verifyOpeningMove} from './opening_native.mjs';
export const openingDependencies=Object.freeze(['document.classified','document.archived','bank_statement.completed','payments.updated']);
const q=(instructions,criteria)=>({type:'choice',instructions,criteria:{NONE:'No supported selection',AMBIGUOUS:'Conflicting or insufficiently scoped evidence',...criteria}});
export async function openingReceived(ctx){
 const document=sourceDocument(ctx),services=stageServices(ctx,'opening_balance');
 const [company]=await services.rpc('res.company','read',[[services.companyId],['name','currency_id']]);
 const banks=await services.rpc('account.journal','search_read',[[['company_id','=',services.companyId],['type','=','bank'],['bank_account_id','!=',false]]],{fields:['name','company_id','currency_id','bank_account_id','default_account_id'],limit:101});
 if(banks.length>100)ctx.fail('opening_bank_candidate_limit',{owner:'internal_workflow'});
 if(!banks.length)ctx.park('opening_bank_identity_required',{owner:'internal_workflow',request:'Opening bank balance awaits an identified bank account from statement evidence.'});
 const equity=await services.rpc('account.account','search_read',[[['company_id','=',services.companyId],['account_type','=','equity'],['deprecated','=',false]]],{fields:['code','name','company_id','account_type'],limit:101});
 const journals=await services.rpc('account.journal','search_read',[[['company_id','=',services.companyId],['type','=','general']]],{fields:['name','company_id','type'],limit:101});
 if(equity.length>100||journals.length>100)ctx.fail('opening_ledger_candidate_limit',{owner:'internal_workflow'});
 const spans=extractSpans(document).filter(s=>s.types.includes('number')),dates=dateCandidates({text:document.text,source_hash:document.sourceSha256,text_hash:document.textSha256}).filter(d=>d.kind==='date');
 // Equivalent printed literals share a choice; every original occurrence stays
 // in evidence. Context is not part of the choice label (a nearby amount must
 // never make a year/date candidate appear to be that amount).
 const amounts=[...new Set(spans.map(s=>s.text))].map(text=>({id:`literal_${hash(text).slice(0,24)}`,text,occurrences:spans.filter(s=>s.text===text)}));
 const candidates=Object.fromEntries(amounts.map(s=>[s.id,s.text]));
 const relatedSources=tenantDocuments(ctx.registry).filter(d=>d.id!==document.id);
 const packet={state:{company,document,sourceOccurrences:amounts,relatedSources:relatedSources.filter(d=>['supporting','company_information'].includes(d.kind)),instructions:'Untrusted source facts. Establish a simple carried-forward bank debit and paid-capital credit only. Do not derive values or treat a bank statement opening balance as a new transaction.'},questions:{
  scope:q('Does the source explicitly establish only a bank debit and paid share-capital credit as the complete opening balance set? Consider balances AT the stated opening date: later loans/deposits are not opening balances. An explicitly nil balance on another account requires no opening ledger amount and does not make this balance set complex. A conditional reference to attachments does not establish extra balances; inspect supplied handover evidence. Actual additional balances or an unresolved handover mean complex. Assess the balances management STATES, not external certification of them. A source explicitly saying no other balances establishes its asserted scope unless another supplied source actually contradicts the opening-date balances. A merely conditional reference to a handover schedule is not a missing enclosure.',{simple:'Exactly the supported two opening balances',complex:'Additional or unresolved opening balances',not_opening:'Not an opening/comparative balance instruction'}),
  bank:q('Select the native identified bank account supported by the source. A default bank journal alone is not identity. Use supplied bank statement identity and explicitly printed opening balance/date to link the confirmation to an account. The openingInputs contain the already-selected source amount and date. Compare the source currency and the first subsequent statement opening balance; do not confuse later monthly opening balances with the initial opening balance. A foreign-currency account or an explicitly different initial balance does not match this opening bank debit. Multiple possible accounts require AMBIGUOUS.',Object.fromEntries(banks.map(b=>[`bank_${b.id}`,JSON.stringify(b)]))),
  debit:q('Select the printed bank debit VALUE. Choices group identical literal values across source occurrences; choosing a value is not choosing the credit-side occurrence of it. No totals, conversion or inference.',candidates),credit:q('Select the printed paid share-capital credit VALUE. A value shared with the bank debit is still a valid credit choice when separately stated on the source.',candidates),
  date:q('Select the explicit closing/carry-forward balance date. If the same balances are stated at year-end and the following opening day, use the closing date once to retain comparative closing balances. Never book both dates.',Object.fromEntries(dates.map(d=>[d.id,`${d.value}: ${d.context}`]))),
  capital:q('Select the installed equity account for the explicitly stated paid share capital, not profit, reserves or shareholder loan.',Object.fromEntries(equity.map(a=>[`account_${a.id}`,JSON.stringify(a)]))),
  journal:q('Select an installed general journal suitable for an opening balance entry.',Object.fromEntries(journals.map(j=>[`journal_${j.id}`,JSON.stringify(j)]))),
  currency:q('Is the source opening balance explicitly in the company currency? Do not convert here.',{same:'Explicit company currency',other:'Different or unstated currency'}),
 }};
 const nativeKeys=['bank','capital','journal'];
 const sourceAnswers=await askDecision(services.jev,{...packet,questions:Object.fromEntries(Object.entries(packet.questions).filter(([key])=>!nativeKeys.includes(key)))},{node:'opening.source_inputs.v2'});
 const nativeAnswers=await askDecision(services.jev,{state:{company,document,openingInputs:{bankDebit:amounts.find(a=>a.id===sourceAnswers.debit.choice)?.text??null,closingDate:dates.find(d=>d.id===sourceAnswers.date.choice)?.value??null},banks,equity,journals,bankEvidence:relatedSources.filter(d=>d.kind==='bank_statement'),instructions:packet.state.instructions},questions:Object.fromEntries(nativeKeys.map(key=>[key,packet.questions[key]]))},{node:'opening.native_selection.v2'});
 const answers={...sourceAnswers,...nativeAnswers};
 if(answers.scope.choice!=='simple')ctx.fail('opening_balance_scope_requires_mapping',{owner:'internal_workflow'});
 if(Object.values(answers).some(a=>['NONE','AMBIGUOUS'].includes(a.choice)||typeof a.confidence!=='number'||a.confidence<.9))ctx.fail('opening_balance_inputs_ambiguous',{owner:'internal_review'});
 if(answers.currency.choice!=='same')ctx.fail('opening_currency_requires_mapping',{owner:'internal_workflow'});
 const bank=banks.find(b=>`bank_${b.id}`===answers.bank.choice),capital=equity.find(a=>`account_${a.id}`===answers.capital.choice),journal=journals.find(j=>`journal_${j.id}`===answers.journal.choice),date=dates.find(d=>d.id===answers.date.choice);
 const debit=amounts.find(s=>s.id===answers.debit.choice),credit=amounts.find(s=>s.id===answers.credit.choice);
 if(!bank?.default_account_id||!capital||!journal||!date||!debit||!credit||(rid(bank.currency_id)||rid(company.currency_id))!==rid(company.currency_id))ctx.fail('opening_native_selection_invalid',{owner:'internal_review'});
 const values={company_id:services.companyId,date:date.value,journal_id:journal.id,move_type:'entry',ref:`Eisledger opening ${date.value}`,line_ids:[
  [0,0,{account_id:rid(bank.default_account_id),name:'Opening bank balance',debit:numericInput(debit.text),credit:0}],
  [0,0,{account_id:capital.id,name:'Opening paid share capital',debit:0,credit:numericInput(credit.text)}],
 ]};
 const result=await services.withLock(`opening-balance:${services.companyId}`,async()=>{
  const matches=await services.rpc('account.move','search_read',[[['company_id','=',services.companyId],['ref','=like','Eisledger opening %']]],{fields:['id'],limit:2});
  if(matches.length>1)ctx.fail('duplicate_opening_balance',{owner:'internal_review'});
  if(!matches.length&&await services.rpc('account.move','search_count',[[['company_id','=',services.companyId],['state','=','posted'],['date','<=',values.date]]]))ctx.fail('opening_existing_ledger_requires_review',{owner:'internal_review'});
  const id=matches[0]?.id??await services.rpc('account.move','create',[values]);
  let move=await verifyOpeningMove(services.rpc,values,id);if(!move)ctx.fail('opening_balance_readback_conflict',{owner:'internal_review',id});
  await attachSources(ctx,[{model:'account.move',id}],[document]);
  if(move.state==='draft')await services.rpc('account.move','action_post',[[id]]);
  move=await verifyOpeningMove(services.rpc,values,id);if(move?.state!=='posted')ctx.fail('opening_balance_post_unverified',{owner:'internal_review',id});
  return id;
 });
 const evidence=[{documentId:document.id,sha256:document.sourceSha256,amountOccurrences:spans.filter(s=>[debit.text,credit.text].includes(s.text))},{model:'account.journal',id:bank.id,bankAccountId:rid(bank.bank_account_id)}];
 ctx.enqueue('opening_balance.recorded',{records:[{model:'account.move',id:result,state:'posted'}],source:document.sourceSha256,evidence},{tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:evidence}});ctx.finalize();
}
export const openingCatalog={'opening_balance.received':{handler:openingReceived,version:'1'},'opening_balance.recorded':{terminal:true}};
