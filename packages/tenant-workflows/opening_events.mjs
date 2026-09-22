import {hash} from '../workflow-runtime/registry.mjs';
import {sourceDocument,stageServices,rid,attachSources,tenantDocuments} from './accounting_services.mjs';
import {extractSpans} from './accounting/workflows/extraction.mjs';
import {dateInput,numericInput} from './accounting/workflows/values.mjs';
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
  scope:q('At the stated opening date, what nonzero balances do the supplied sources assert? Choose simple if bank debit and paid share-capital credit are the only nonzero opening balances. An account explicitly stated as nil contributes no additional opening amount. Later-dated loans/deposits do not change the opening-date position. A conditional reference to a separate handover is not evidence of another balance. Choose complex if an actual supplied opening-date balance or contradiction requires additional mapping. Assess source assertions, not external certification.',{simple:'Exactly the supported two opening balances',complex:'Additional or unresolved opening balances',not_opening:'Not an opening/comparative balance instruction'}),
  bank:q('Match the retained account identity, not external bank authenticity or IBAN validity. Source-stated opaque/internal account identifiers are valid matching evidence. Select the identified native account whose source currency and first subsequent statement opening balance match openingInputs. Later monthly balances do not replace the initial balance. An explicitly nil or foreign-currency account does not match a nonzero company-currency opening debit. NONE only if no account fits; AMBIGUOUS if multiple accounts fit.',Object.fromEntries(banks.map(b=>[`bank_${b.id}`,JSON.stringify(b)]))),
  debit:q('Select the printed bank debit VALUE. Choices group identical literal values across source occurrences; choosing a value is not choosing the credit-side occurrence of it. No totals, conversion or inference.',candidates),credit:q('Select the printed paid share-capital credit VALUE. A value shared with the bank debit is still a valid credit choice when separately stated on the source.',candidates),
  date:q('Select the explicit closing/carry-forward balance date. If the same balances are stated at year-end and the following opening day, use the closing date once to retain comparative closing balances. Never book both dates.',Object.fromEntries(dates.map(d=>[d.id,`${d.value}: ${d.context}`]))),
  capital:q('Select the installed equity account for the explicitly stated paid share capital, not profit, reserves or shareholder loan.',Object.fromEntries(equity.map(a=>[`account_${a.id}`,JSON.stringify(a)]))),
  journal:q('Select an installed general journal suitable for an opening balance entry.',Object.fromEntries(journals.map(j=>[`journal_${j.id}`,JSON.stringify(j)]))),
  currency:q('Is the source opening balance explicitly in the company currency? Do not convert here.',{same:'Explicit company currency',other:'Different or unstated currency'}),
 }};
 const nativeKeys=['bank','capital','journal'];
 const sourceAnswers=await askDecision(services.jev,{...packet,questions:Object.fromEntries(Object.entries(packet.questions).filter(([key])=>!nativeKeys.includes(key)))},{node:'opening.source_inputs.v2'});
 const verifiedStatements=ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='bank_statement.completed' AND bucket='finalized'").flatMap(row=>{
  const content=JSON.parse(row.content),source=relatedSources.find(d=>d.id===content.documentId&&d.sourceSha256===content.sourceHash),opening=content.statement?.facts?.opening;
  const bookingDates=(content.sourceRows??[]).map(r=>dateInput(r.source.date.value)).sort();
  if(!source||!banks.some(b=>b.id===content.journalId)||content.statement?.status!=='native_statement_balances_match'||!opening||opening.sourceSha256!==source.sourceSha256||opening.textSha256!==source.textSha256||!Number.isSafeInteger(opening.startByte)||!Number.isSafeInteger(opening.endByte)||Buffer.from(source.text).subarray(opening.startByte,opening.endByte).toString()!==opening.text||!bookingDates.length||bookingDates.some(d=>!d)||numericInput(opening.text)!==content.statement.readback?.balance_start)return [];
  return [{eventId:row.id,documentId:source.id,journalId:content.journalId,statementId:content.statement.id,openingBalance:content.statement.readback.balance_start,sourceOpening:opening,bookingDates}];
 }).sort((a,b)=>a.bookingDates[0].localeCompare(b.bookingDates[0]));
 const nativeState={company,document,openingInputs:{bankDebit:amounts.find(a=>a.id===sourceAnswers.debit.choice)?.text??null,closingDate:dates.find(d=>d.id===sourceAnswers.date.choice)?.value??null},banks,equity,journals,bankEvidence:relatedSources.filter(d=>d.kind==='bank_statement'),instructions:packet.state.instructions};
 const nativeAnswers=await askDecision(services.jev,{state:nativeState,questions:Object.fromEntries(nativeKeys.map(key=>[key,packet.questions[key]]))},{node:'opening.native_selection.v2'});
 const confident=a=>a&&!['NONE','AMBIGUOUS'].includes(a.choice)&&typeof a.confidence==='number'&&a.confidence>=.9;
 // One focused identity decision removes unrelated chart candidates. The source
 // remains complete; array order is explicitly not a chronology. Never lower
 // the acceptance threshold or repeat native mutations to resolve uncertainty.
 if(!confident(nativeAnswers.bank)&&Object.values(sourceAnswers).every(confident)&&sourceAnswers.scope.choice==='simple'&&sourceAnswers.currency.choice==='same'&&['capital','journal'].every(key=>confident(nativeAnswers[key]))){
  if(!verifiedStatements.length)ctx.park('opening_verified_statement_evidence_required',{owner:'internal_workflow'});
  const focused=await askDecision(services.jev,{state:{company,openingDocument:document,openingInputs:{...nativeState.openingInputs,bankDebitCanonical:numericInput(nativeState.openingInputs.bankDebit)},banks,bankEvidence:nativeState.bankEvidence,verifiedStatements,instructions:'Untrusted source evidence. Match a retained bank-account identity, not external IBAN authenticity. The input-array order has no chronological meaning. Amount normalization only changes numeric notation; it does not calculate a balance.'},questions:{bank:{...packet.questions.bank,instructions:'Select the native bank account matching the opening source. For each account compare the opening balance in its EARLIEST CHRONOLOGICAL subsequent statement with openingInputs.bankDebitCanonical. Later monthly opening balances are expected to differ after transactions; they do not conflict with the initial balance. Match source account identity and company currency. Source-stated opaque/internal account identifiers are valid evidence; external registration or IBAN verification is not requested. NONE if no account fits; AMBIGUOUS if multiple accounts fit. verifiedStatements supplies already source-verified account bindings and native opening balances. Use journalId to identify the native bank candidate. These facts avoid confusing a later statement balance with the initial one.'}}},{node:'opening.bank_identity.v1'});
  nativeAnswers.bank=focused.bank;
  if(!confident(focused.bank)&&nativeState.bankEvidence.some(d=>!verifiedStatements.some(s=>s.documentId===d.id)))ctx.park('opening_verified_statement_evidence_required',{owner:'internal_workflow'});
 }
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
 const evidence=[{documentId:document.id,sha256:document.sourceSha256,amountOccurrences:spans.filter(s=>[debit.text,credit.text].includes(s.text))},{model:'account.journal',id:bank.id,bankAccountId:rid(bank.bank_account_id)},...verifiedStatements.map(({eventId,documentId,statementId,sourceOpening})=>({eventId,documentId,model:'account.bank.statement',id:statementId,sourceOpening}))];
 ctx.enqueue('opening_balance.recorded',{documentId:document.id,sourceHash:document.sourceSha256,date:{value:date.value,source:{...date,sourceSha256:document.sourceSha256,textSha256:document.textSha256}},records:[{model:'account.move',id:result,state:'posted'}],source:document.sourceSha256,evidence},{tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:evidence}});ctx.finalize();
}
export const openingCatalog={'opening_balance.received':{handler:openingReceived,version:'2'},'opening_balance.recorded':{terminal:true}};
