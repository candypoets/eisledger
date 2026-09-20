// Shared native ledger reconciliation; no residuals or balancing amounts computed here.
const rid=v=>Array.isArray(v)?v[0]:v;
export async function reconcileItems({rpc,companyId,itemIds}){
 if(itemIds.length<2||new Set(itemIds).size!==itemIds.length||itemIds.some(id=>!Number.isInteger(id)))throw Error('Distinct supplied ledger item IDs required');
 const fields=['company_id','move_id','account_id','partner_id','currency_id','parent_state','reconciled','amount_residual','amount_residual_currency','full_reconcile_id','matched_debit_ids','matched_credit_ids'];
 const before=await rpc('account.move.line','read',[itemIds,fields]);
 if(before.length!==itemIds.length||before.some(l=>!itemIds.includes(l.id)||rid(l.company_id)!==companyId||l.parent_state!=='posted')||new Set(before.map(l=>rid(l.account_id))).size!==1||new Set(before.map(l=>rid(l.currency_id))).size!==1||new Set(before.map(l=>rid(l.partner_id)||false)).size!==1)throw Error('Reconciliation relationships mismatch');
 const account=(await rpc('account.account','read',[[rid(before[0].account_id)],['company_id','reconcile']]))[0];
 if(rid(account.company_id)!==companyId||!account.reconcile)throw Error('Account is not reconcilable in this company');
 if(before.every(l=>l.reconciled&&l.amount_residual===0&&l.amount_residual_currency===0&&l.full_reconcile_id)&&new Set(before.map(l=>rid(l.full_reconcile_id))).size===1)return {status:'existing_full_reconciliation',before,after:before,mutationPerformed:false};
 if(before.some(l=>l.reconciled))throw Error('Already reconciled item requires reconciliation review');
 await rpc('account.move.line','reconcile',[itemIds]);
 const after=await rpc('account.move.line','read',[itemIds,fields]);
 if(after.length!==itemIds.length||after.some(l=>!itemIds.includes(l.id)||rid(l.company_id)!==companyId||rid(l.account_id)!==rid(before[0].account_id)||l.parent_state!=='posted'))throw Error('Reconciliation read-back identity mismatch');
 const complete=after.every(l=>l.reconciled&&l.amount_residual===0&&l.amount_residual_currency===0&&l.full_reconcile_id)&&new Set(after.map(l=>rid(l.full_reconcile_id))).size===1;
 return {status:complete?'fully_reconciled_native':'partially_reconciled_native',before,after,mutationPerformed:true};
}

