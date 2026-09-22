import {dateInput, numericInput} from './values.mjs';
const rid = value => Array.isArray(value) ? value[0] : value;
const gap = reason => ({status: 'needs_review', reason});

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
  if (validateOnly) return {status: 'validated', id, values};
  await rpc('account.bank.statement.line', 'write', [[id], values]);
  return {status: 'allocated', id};
}
