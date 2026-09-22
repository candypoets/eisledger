import {dateInput, numericInput} from './values.mjs';
const rid = value => Array.isArray(value) ? value[0] : value;
const gap = reason => ({status: 'needs_review', reason});

export async function verifySourceAllocation({rpc,companyId,moveId,values}) {
  if(!/^jev:(cash|settlement):/.test(values?.ref??'')||!Array.isArray(values.line_ids)||values.line_ids.length<2||
    values.line_ids.some(command=>![0,1].includes(command[0])||!command[2]))return false;
  const [move]=await rpc('account.move','read',[[moveId],['company_id','ref','state']]);
  if(rid(move?.company_id)!==companyId||move.ref!==values.ref||move.state!=='posted')return false;
  const lines=await rpc('account.move.line','search_read',[[['move_id','=',moveId]]],{fields:['company_id','account_id','partner_id','name','debit','credit','tax_ids','parent_state'],limit:values.line_ids.length+1});
  if(lines.length!==values.line_ids.length)return false;
  const used=new Set();
  for(const [command,id,value] of values.line_ids){
    const matches=lines.filter(line=>!used.has(line.id)&&(command!==1||line.id===id)&&rid(line.company_id)===companyId&&line.parent_state==='posted'&&
      rid(line.account_id)===value.account_id&&(rid(line.partner_id)||false)===(value.partner_id||false)&&line.name===value.name&&
      line.debit===value.debit&&line.credit===value.credit&&!line.tax_ids.length);
    if(matches.length!==1)return false;used.add(matches[0].id);
  }
  return true;
}

// Adopt one already-imported source movement into a source-literal POS plan.
// Identity needs the immutable import occurrence as well as native scope and
// exact reference/date/currency/amount. Never match an unrelated same-amount row.
// Only an untouched liquidity/suspense pair can be allocated here; native Odoo
// write validates balance, locks and allowed accounting changes transactionally.
export async function allocateImportedMovement({registry, rpc, companyId, id, plan, sourceHashes, validateOnly = false}) {
  if (!registry?.get("SELECT name FROM sqlite_master WHERE type='table' AND name='bank_occurrences'"))
    return gap('settlement_existing_movement_source_identity_unavailable');
  const fields = ['company_id', 'journal_id', 'date', 'payment_ref', 'amount', 'currency_id',
    'ref', 'eisledger_import_key', 'move_id', 'is_reconciled'];
  const [row] = await rpc('account.bank.statement.line', 'read', [[id], fields]);
  if (!row || rid(row.company_id) !== companyId || rid(row.journal_id) !== plan.journal_id ||
      row.date !== plan.date || row.payment_ref !== plan.payment_ref || row.amount !== plan.amount || !row.eisledger_import_key)
    return gap('settlement_existing_movement_identity_mismatch');
  const [company] = await rpc('res.company', 'read', [[companyId], ['currency_id']]);
  const [journal] = await rpc('account.journal', 'read', [[plan.journal_id],
    ['company_id', 'currency_id', 'default_account_id', 'suspense_account_id']]);
  if (rid(journal?.company_id) !== companyId || rid(row.currency_id) !== rid(company?.currency_id) ||
      (journal.currency_id && rid(journal.currency_id) !== rid(company.currency_id)))
    return gap('settlement_existing_movement_currency_mismatch');
  const identities = registry.all(`SELECT DISTINCT m.facts,o.source_hash FROM bank_occurrences o
    JOIN bank_movements m ON m.id=o.movement_id WHERE m.account=? AND ('jev:bank:' || m.id)=?`,
    String(plan.journal_id), row.eisledger_import_key);
  const proven = identities.some(identity => {
    const facts = JSON.parse(identity.facts);
    return sourceHashes.includes(identity.source_hash) && dateInput(facts.date) === plan.date &&
      facts.reference === plan.payment_ref && numericInput(facts.amount) === plan.amount && facts.currency === company.currency_id[1];
  });
  if (!proven) return gap('settlement_existing_movement_source_identity_mismatch');
  if (row.is_reconciled) return gap('settlement_existing_movement_already_reconciled');
  const lines = await rpc('account.move.line', 'search_read', [[['move_id', '=', rid(row.move_id)]]],
    {fields: ['company_id', 'account_id', 'partner_id', 'parent_state', 'debit', 'credit', 'tax_ids',
      'reconciled', 'matched_debit_ids', 'matched_credit_ids'], limit: 4});
  const liquidity = lines.filter(line => rid(line.account_id) === rid(journal.default_account_id));
  const suspense = lines.filter(line => rid(line.account_id) === rid(journal.suspense_account_id));
  const expectedLiquidity = plan.line_ids[0][2];
  if (lines.length !== 2 || liquidity.length !== 1 || suspense.length !== 1 ||
      lines.some(line => rid(line.company_id) !== companyId || line.parent_state !== 'posted' || line.reconciled ||
        (line.matched_debit_ids?.length ?? 0) || (line.matched_credit_ids?.length ?? 0) || (line.tax_ids?.length ?? 0)) ||
      rid(liquidity[0].account_id) !== expectedLiquidity.account_id ||
      liquidity[0].debit !== expectedLiquidity.debit || liquidity[0].credit !== expectedLiquidity.credit)
    return gap('settlement_existing_movement_allocation_requires_review');
  // Keep both native line identities: Odoo forbids deleting posted items.
  // Update the untouched suspense counterpart and append any source-backed fee.
  // No difference,
  // fee, allocation total or balance is calculated by the agent.
  const values = {ref: plan.ref,
    line_ids: [[1, liquidity[0].id, expectedLiquidity], [1, suspense[0].id, plan.line_ids[1][2]], ...plan.line_ids.slice(2)]};
  // Write the whole native move, so Odoo checks balance around the complete
  // counterpart/fee change. Statement synchronization would inspect an
  // intermediate split. Its amount is unchanged and verified by the caller.
  // check_move_validity remains enabled; no balance guard is disabled.
  const operation = {model: 'account.move', method: 'write', args: [[rid(row.move_id)], values], kwargs: {context: {skip_account_move_synchronization: true}}};
  if (validateOnly) return {status: 'validated', id, values, operation};
  await rpc(operation.model, operation.method, operation.args, operation.kwargs);
  return {status: 'allocated', id};
}
