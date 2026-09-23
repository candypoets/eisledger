import {hash} from '../workflow-runtime/registry.mjs';
import {tenantDocuments,stageServices,requireRpc,rid,attachSources} from './accounting_services.mjs';
import {numericInput} from './accounting/workflows/values.mjs';
import {verifyComparativeMove} from './opening_native.mjs';

// This narrow route corrects a source-identified prior-year customer open
// item. Other comparative changes remain explicit internal mapping gaps.
export function comparativeOpenItemSource(text,passage){
 if(!/correct comparative retained earnings and\s+receivables/i.test(passage)||
    !/not 2025 sales/i.test(passage))return null;
 const reference=text.match(/Prior-year open item\s+([A-Z][A-Z0-9-]+)/i)?.[1];
 const partner=text.match(/Customer\s+([^;\n]+);/i)?.[1]?.trim();
 const amount=text.match(/Outstanding at 31 December 2024:\s*EUR\s*([\d,]+\.\d{2})/i)?.[1];
 const net=text.match(/Original invoice:\s*net EUR\s*([\d,]+\.\d{2})/i)?.[1];
 const total=text.match(/total EUR\s*([\d,]+\.\d{2})/i)?.[1];
 if(!reference||!partner||!amount||amount!==net||amount!==total||
    !text.includes(`reference ${reference}`)||!/included in prior-year income/i.test(text)||
    !/no VAT\s+charged/i.test(text))return null;
 return {reference,partner,amountLiteral:amount,amount:numericInput(amount),date:'2024-12-31'};
}

const one=(ctx,rows,reason)=>{if(rows.length!==1)ctx.fail(reason,{owner:'internal_review',count:rows.length});return rows[0];};
const sourceFor=(ctx,id,sha)=>{
 const extraction=ctx.registry.extraction(id);
 if(!extraction||extraction.source_hash!==sha)ctx.fail('comparative_source_unavailable',{owner:'internal_review'});
 return extraction;
};

export async function comparativeOpenItemRequested(ctx){
 requireRpc(ctx);
 const c=ctx.event.content,source=sourceFor(ctx,c.source.extractionId,c.source.sourceHash);
 if(source.document_id!==c.source.documentId||source.text_hash!==c.source.textHash||
    !source.text.includes(c.passage.quote))ctx.fail('comparative_source_mismatch',{owner:'internal_review'});
 await ctx.read({source:'workspace',operation:'verify_original',sourceHash:source.source_hash},
   ()=>ctx.services.archive.verifySource({sourcePath:source.provenance.sourcePath,sourceHash:source.source_hash}));
 const facts=comparativeOpenItemSource(source.text,c.passage.quote);
 if(!facts)ctx.fail('comparative_open_item_inputs_unmapped',{owner:'internal_workflow'});
 const company=ctx.case.data.company?.name;
 const companions=tenantDocuments(ctx.registry).filter(d=>d.id!==source.document_id&&d.text.includes(facts.reference)&&
   d.text.includes(company)&&/2024 only/i.test(d.text)&&/small-business VAT franchise/i.test(d.text)&&
   /charged no VAT/i.test(d.text));
 const companion=one(ctx,companions,'comparative_regime_companion_required');
 await ctx.read({source:'workspace',operation:'verify_original',sourceHash:companion.sourceSha256},
   ()=>ctx.services.archive.verifySource({sourcePath:companion.sourcePath,sourceHash:companion.sourceSha256}));
 const s=stageServices(ctx,'comparative.verify'),companyId=s.companyId;
 const accounts=await s.rpc('account.account','search_read',[[['company_id','=',companyId],['code','in',['401100','141100']],['deprecated','=',false]]],{fields:['code','name','company_id','account_type','deprecated'],limit:4});
 const receivable=one(ctx,accounts.filter(a=>a.code==='401100'&&a.account_type==='asset_receivable'),'comparative_receivable_account_required');
 const retained=one(ctx,accounts.filter(a=>a.code==='141100'&&a.account_type==='equity'),'comparative_retained_account_required');
 const partners=await s.rpc('res.partner','search_read',[[['company_id','=',companyId],['name','ilike',facts.partner]]],{fields:['name','company_id','property_account_receivable_id'],limit:3});
 const partner=one(ctx,partners.filter(p=>p.name.startsWith(facts.partner)&&rid(p.property_account_receivable_id)===receivable.id),'comparative_partner_required');
 const journals=await s.rpc('account.journal','search_read',[[['company_id','=',companyId],['code','=','MISC'],['type','=','general']]],{fields:['code','type','company_id'],limit:2});
 const journal=one(ctx,journals,'comparative_journal_required');
 const banks=await s.rpc('account.bank.statement.line','search_read',[[['company_id','=',companyId],['payment_ref','ilike',facts.reference],['amount','=',facts.amount]]],{fields:['date','payment_ref','amount','company_id','move_id','is_reconciled'],limit:3});
 const bank=one(ctx,banks.filter(b=>b.payment_ref.includes(facts.reference)&&b.date>facts.date),'comparative_payment_required');
 const opening=await s.rpc('account.move','search_read',[[['company_id','=',companyId],['ref','=','Eisledger opening 2024-12-31'],['state','=','posted']]],{fields:['date','state','company_id'],limit:2});
 one(ctx,opening,'comparative_prior_opening_required');
 ctx.enqueue('comparative.open_item_planned',{...facts,source:c.source,passage:c.passage,companion:{documentId:companion.id,sourceHash:companion.sourceSha256,sourcePath:companion.sourcePath},
  actionEventId:ctx.event.parentId??ctx.event.id,partnerId:partner.id,receivableAccountId:receivable.id,retainedAccountId:retained.id,
  journalId:journal.id,bankLineId:bank.id,moveRef:`Eisledger comparative ${facts.reference}:${hash([c.source.sourceHash,companion.sourceSha256]).slice(0,16)}`});
 ctx.finalize();
}

export async function comparativeOpenItemPlanned(ctx){
 requireRpc(ctx);
 const c=ctx.event.content,companyId=ctx.registry.identity.companyId;
 const source=sourceFor(ctx,c.source.extractionId,c.source.sourceHash);
 const facts=comparativeOpenItemSource(source.text,c.passage?.quote??'');
 if(!facts||facts.reference!==c.reference||facts.amountLiteral!==c.amountLiteral||facts.amount!==c.amount||facts.date!==c.date)
   ctx.fail('comparative_plan_source_mismatch',{owner:'internal_review'});
 const companion=tenantDocuments(ctx.registry).find(d=>d.id===c.companion.documentId&&d.sourceSha256===c.companion.sourceHash);
 if(!companion||!companion.text.includes(c.reference)||!/charged no VAT/i.test(companion.text))ctx.fail('comparative_plan_regime_unavailable',{owner:'internal_review'});
 const s=stageServices(ctx,'comparative.record');
 const [partner]=await s.rpc('res.partner','read',[[c.partnerId],['name','company_id','property_account_receivable_id']]);
 const accounts=await s.rpc('account.account','read',[[c.receivableAccountId,c.retainedAccountId],['code','account_type','company_id','deprecated']]);
 const [journal]=await s.rpc('account.journal','read',[[c.journalId],['code','type','company_id']]);
 const [bank]=await s.rpc('account.bank.statement.line','read',[[c.bankLineId],['date','payment_ref','amount','company_id','move_id','is_reconciled']]);
 if(!partner?.name.startsWith(c.partner)||rid(partner.company_id)!==companyId||rid(partner.property_account_receivable_id)!==c.receivableAccountId||
    accounts.length!==2||!accounts.some(a=>a.id===c.receivableAccountId&&a.code==='401100'&&a.account_type==='asset_receivable'&&!a.deprecated&&rid(a.company_id)===companyId)||
    !accounts.some(a=>a.id===c.retainedAccountId&&a.code==='141100'&&a.account_type==='equity'&&!a.deprecated&&rid(a.company_id)===companyId)||
    journal?.code!=='MISC'||journal.type!=='general'||rid(journal.company_id)!==companyId||
    !bank||rid(bank.company_id)!==companyId||bank.amount!==c.amount||!bank.payment_ref.includes(c.reference)||bank.date<=c.date)
   ctx.fail('comparative_plan_native_mismatch',{owner:'internal_review'});
 const values={company_id:companyId,date:c.date,journal_id:c.journalId,move_type:'entry',ref:c.moveRef,line_ids:[
  [0,0,{account_id:c.receivableAccountId,partner_id:c.partnerId,name:`Prior-year open item ${c.reference}`,debit:c.amount,credit:0}],
  [0,0,{account_id:c.retainedAccountId,name:`Prior-year result ${c.reference}`,debit:0,credit:c.amount}],
 ]};
 const result=await s.withLock(`comparative:${companyId}:${c.reference}`,async()=>{
  const matches=await s.rpc('account.move','search_read',[[['company_id','=',companyId],['ref','=',c.moveRef]]],{fields:['id'],limit:2});
  if(matches.length>1)ctx.fail('comparative_duplicate_move',{owner:'internal_review'});
  const id=matches[0]?.id??await s.rpc('account.move','create',[values]);
  let move=await verifyComparativeMove(s.rpc,values,id);
  if(!move)ctx.fail('comparative_move_readback_mismatch',{owner:'internal_review'});
  await attachSources(ctx,[{model:'account.move',id}],[{sourcePath:source.provenance.sourcePath,sourceSha256:source.source_hash},companion]);
  if(move.state==='draft')await s.rpc('account.move','action_post',[[id]]);
  move=await verifyComparativeMove(s.rpc,values,id);
  if(move?.state!=='posted')ctx.fail('comparative_move_post_unverified',{owner:'internal_review'});
  const items=await s.rpc('account.move.line','search_read',[[['move_id','=',id],['account_id','=',c.receivableAccountId]]],{fields:['company_id','account_id','partner_id','debit','credit','matched_debit_ids','matched_credit_ids'],limit:2});
  const item=one(ctx,items,'comparative_receivable_line_unverified');
  if(rid(item.company_id)!==companyId||rid(item.partner_id)!==c.partnerId||item.debit!==c.amount||item.credit!==0)
    ctx.fail('comparative_receivable_line_mismatch',{owner:'internal_review'});
  if(!bank.is_reconciled)await s.rpc('account.bank.statement.line','eisledger_reconcile_selected',[[c.bankLineId],item.id]);
  const [after]=await s.rpc('account.bank.statement.line','read',[[c.bankLineId],['company_id','is_reconciled','move_id']]);
  const links=await s.rpc('account.partial.reconcile','search_read',[[['company_id','=',companyId],'|','&',['debit_move_id','=',item.id],['credit_move_id.move_id','=',rid(after?.move_id)],'&',['credit_move_id','=',item.id],['debit_move_id.move_id','=',rid(after?.move_id)]]],{fields:['debit_move_id','credit_move_id'],limit:2});
  if(!after?.is_reconciled||rid(after.company_id)!==companyId||links.length!==1)
    ctx.fail('comparative_payment_link_unverified',{owner:'internal_review'});
  return {moveId:id,receivableLineId:item.id,partialId:links[0].id};
 });
 ctx.enqueue('comparative.open_item_completed',{reference:c.reference,sourceHash:c.source.sourceHash,amountLiteral:c.amountLiteral,
  date:c.date,records:[{model:'account.move',id:result.moveId,state:'posted'},{model:'account.bank.statement.line',id:c.bankLineId,state:'reconciled'}],
  moveId:result.moveId,receivableLineId:result.receivableLineId,bankLineId:c.bankLineId,partialReconcileId:result.partialId},
  {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:c.actionEventId,
   unblocked_by:[{document_id:c.source.documentId,sha256:c.source.sourceHash},{document_id:c.companion.documentId,sha256:c.companion.sourceHash},{model:'account.bank.statement.line',id:c.bankLineId}]}});
 ctx.finalize();
}

export const comparativeCatalog={
 'comparative.open_item_requested':{handler:comparativeOpenItemRequested,version:'1'},
 'comparative.open_item_planned':{handler:comparativeOpenItemPlanned,version:'1'},
 'comparative.open_item_completed':{terminal:true},
};
