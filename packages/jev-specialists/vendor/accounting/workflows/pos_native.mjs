import {hash} from '../mapping/packet.mjs';
export const rid=v=>Array.isArray(v)?v[0]:v;
export const signed=(value,negative=false)=>Number((negative?'-':'')+String(value).replace(/^[-+]/,'')); // debit/credit representation only
export class PosGap extends Error{constructor(reason){super(reason);this.name='PosGap';}}
const must=(condition,reason)=>{if(!condition)throw new PosGap(reason);};
export function nativePos({rpc,companyId,save}){
 const search=(model,domain,fields,limit=100)=>rpc(model,'search_read',[[['company_id','=',companyId],...domain]],{fields,limit});
 async function journal(id,type){const j=(await rpc('account.journal','read',[[id],['company_id','name','type','currency_id','default_account_id','loss_account_id','profit_account_id']]))[0];must(j&&rid(j.company_id)===companyId&&(!type||j.type===type)&&j.default_account_id,'journal_relationship');return j;}
 async function account(id,{reconcile=false}={}){const a=(await rpc('account.account','read',[[id],['company_id','name','account_type','deprecated','reconcile']]))[0];must(a&&rid(a.company_id)===companyId&&!a.deprecated&&(!reconcile||a.reconcile),'account_relationship');return a;}
 async function sale(id){const s=(await rpc('account.move','read',[[id],['company_id','ref','move_type','state','currency_id','partner_id','journal_id','amount_total','amount_residual','reversed_entry_id']]))[0];must(s&&rid(s.company_id)===companyId&&s.state==='posted'&&['out_invoice','out_receipt','out_refund'].includes(s.move_type),'sale_relationship');return s;}
 async function items(moveId){return search('account.move.line',[['move_id','=',moveId]],['name','company_id','move_id','account_id','partner_id','currency_id','amount_currency','debit','credit','balance','reconciled','amount_residual','amount_residual_currency','full_reconcile_id','matched_debit_ids','matched_credit_ids','parent_state','tax_ids']);}
 async function receivable(id){const s=await sale(id),lines=await search('account.move.line',[['move_id','=',id],['account_id.account_type','=','asset_receivable']],['name','company_id','move_id','account_id','partner_id','currency_id','amount_currency','debit','credit','amount_residual','reconciled']);must(lines.length===1&&rid(lines[0].partner_id)===rid(s.partner_id),'receivable_requires_decomposition');return {sale:s,item:lines[0]};}
 async function reconcile(ids,{partial=false,mixedCurrency=false}={}){
  must(ids.length>1&&new Set(ids).size===ids.length,'reconciliation_ids');
  const fields=['company_id','account_id','partner_id','currency_id','parent_state','amount_residual','amount_residual_currency','reconciled','full_reconcile_id','matched_debit_ids','matched_credit_ids'];
  const before=await rpc('account.move.line','read',[ids,fields]);
  must(before.length===ids.length&&before.every(l=>rid(l.company_id)===companyId&&l.parent_state==='posted')&&new Set(before.map(l=>rid(l.account_id))).size===1&&new Set(before.map(l=>rid(l.partner_id)||false)).size===1&&(mixedCurrency||new Set(before.map(l=>rid(l.currency_id))).size===1),'reconciliation_relationship');
  await account(rid(before[0].account_id),{reconcile:true});
  if(before.every(l=>l.reconciled&&l.amount_residual===0&&l.amount_residual_currency===0&&l.full_reconcile_id)&&new Set(before.map(l=>rid(l.full_reconcile_id))).size===1)return {status:'existing_full',items:before};
  const open=before.filter(l=>!l.reconciled); // previously applied split components are not reapplied
  if(open.length>=2)await rpc('account.move.line','reconcile',[open.map(l=>l.id)]);
  const after=await rpc('account.move.line','read',[ids,fields]);
  const full=after.every(l=>l.reconciled&&l.amount_residual===0&&l.amount_residual_currency===0&&l.full_reconcile_id)&&new Set(after.map(l=>rid(l.full_reconcile_id))).size===1;
  const linked=after.every(l=>l.matched_debit_ids.length||l.matched_credit_ids.length);
  must(full||(partial&&linked),'native_reconciliation_incomplete');return {status:full?'full':'partial',items:after};
 }
 async function statement({key,journalId,date,reference,amount,lines,foreignCurrencyId,foreignAmount}){
  const j=await journal(journalId);must(['bank','cash'].includes(j.type),'statement_journal_type');
  must(lines.length>=2&&lines.every(l=>Number.isFinite(l.debit)&&Number.isFinite(l.credit)&&l.debit>=0&&l.credit>=0&&!(l.debit&&l.credit)),'source_line_shape');
  for(const l of lines){await account(l.account_id);if(l.partner_id){const p=(await rpc('res.partner','read',[[l.partner_id],['company_id']]))[0];must(p&&(!p.company_id||rid(p.company_id)===companyId),'partner_relationship');}}
  const provenance='jev:pos:'+hash([key]).slice(0,32);
  const found=await search('account.bank.statement.line',[['journal_id','=',j.id],['date','=',date],['payment_ref','=',reference]],['ref','amount','move_id'],3);
  must(found.length<=1&&(!found.length||(found[0].ref===provenance&&found[0].amount===amount)),'possible_duplicate_statement');
  const values={journal_id:j.id,date,payment_ref:reference,amount,ref:provenance,line_ids:lines.map(l=>[0,0,{...l,tax_ids:[[6,0,[]]]}]),...(foreignCurrencyId?{foreign_currency_id:foreignCurrencyId,amount_currency:foreignAmount}:{})};
  save('plan-'+hash(key).slice(0,16)+'.json',{values,arithmetic:'Native Odoo only'});
  const id=found[0]?.id??await rpc('account.bank.statement.line','create',[values]);
  const row=(await rpc('account.bank.statement.line','read',[[id],['company_id','journal_id','date','payment_ref','amount','ref','move_id','is_reconciled','foreign_currency_id','amount_currency']]))[0];
  must(rid(row.company_id)===companyId&&rid(row.journal_id)===j.id&&row.amount===amount&&row.ref===provenance&&row.date===date&&row.payment_ref===reference,'statement_readback');
  if(foreignCurrencyId)must(rid(row.foreign_currency_id)===foreignCurrencyId&&row.amount_currency===foreignAmount,'statement_foreign_readback');
  const actual=await items(rid(row.move_id));
  must(actual.length===lines.length&&lines.every(l=>actual.filter(a=>rid(a.account_id)===l.account_id&&(rid(a.partner_id)||false)===(l.partner_id||false)&&a.name===l.name&&a.debit===l.debit&&a.credit===l.credit&&a.parent_state==='posted'&&a.tax_ids.length===0&&(!l.currency_id||(rid(a.currency_id)===l.currency_id&&a.amount_currency===l.amount_currency))).length===1),'statement_split_readback');
  return {id,row,lines:actual,created:!found.length};
 }
 async function reverse({saleId,date,reference,key,quantity,expectedAmount}){
  const s=await sale(saleId);must(['out_receipt','out_invoice'].includes(s.move_type),'refund_original_sale');
  const partial=expectedAmount!==undefined&&expectedAmount!==s.amount_total;
  if(partial){must(Number.isFinite(quantity)&&quantity>0,'partial_refund_requires_line_quantities');const originalLines=await search('account.move.line',[['move_id','=',saleId],['display_type','=','product']],['quantity'],3);must(originalLines.length===1&&quantity<=originalLines[0].quantity,'refund_line_selection_required');}
  const marker='jev:refund:'+hash(key).slice(0,32);
  const allReversals=await search('account.move',[['reversed_entry_id','=',saleId],['state','!=','cancel']],['ref'],101);must(allReversals.length<101&&allReversals.every(r=>r.ref?.includes(marker)),'existing_other_refund_requires_review');
  let matches=await search('account.move',[['reversed_entry_id','=',saleId],['ref','ilike',marker]],['state','move_type','reversed_entry_id','amount_total','amount_residual'],3);
  must(matches.length<=1,'duplicate_refund');
  if(!matches.length){
   const schema=await rpc('account.move.reversal','fields_get',[['move_ids','new_move_ids','date','reason','journal_id']],{attributes:['type','relation']});must(schema.move_ids?.relation==='account.move'&&schema.new_move_ids?.relation==='account.move','reversal_contract_missing');
   const wizard=await rpc('account.move.reversal','create',[{move_ids:[[6,0,[saleId]]],date,reason:marker+' '+reference,journal_id:rid(s.journal_id)}],{context:{active_model:'account.move',active_ids:[saleId]}});
   await rpc('account.move.reversal','reverse_moves',[[wizard]]);
   const w=(await rpc('account.move.reversal','read',[[wizard],['new_move_ids']]))[0];must(w.new_move_ids.length===1,'reversal_result_shape');
   const id=w.new_move_ids[0];if(partial){const lines=await search('account.move.line',[['move_id','=',id],['display_type','=','product']],['quantity'],3);must(lines.length===1,'refund_line_selection_required');await rpc('account.move.line','write',[[lines[0].id],{quantity}]);}await rpc('account.move','write',[[id],{ref:marker}]);matches=await rpc('account.move','read',[[id],['state','move_type','reversed_entry_id','amount_total','amount_residual']]);
  }
  const r=matches[0];must(r.move_type==='out_refund'&&rid(r.reversed_entry_id)===saleId&&r.amount_total===(expectedAmount??s.amount_total),'native_reversal_verification');
  if(r.state==='draft')await rpc('account.move','action_post',[[r.id]]);return receivable(r.id);
 }
 async function cashBalance(journalId,date){const j=await journal(journalId,'cash');const rows=await rpc('account.move.line','read_group',[[['company_id','=',companyId],['account_id','=',rid(j.default_account_id)],['parent_state','=','posted'],['date','<=',date]],['balance:sum'],[]]);return rows[0]?.balance??0;}
 return {search,journal,account,sale,items,receivable,reconcile,statement,reverse,cashBalance};
}

