// Arbitrary-layout POS components come from the original-page extractor.
// Values are copied source inputs. This module performs no accounting arithmetic.
import {numericInput, dateInput} from './vendor/accounting/workflows/values.mjs';
import {selectAccount} from './vendor/accounting/workflows/account_selection.mjs';
const rid = v => Array.isArray(v) ? v[0] : v;
const q = (instructions, criteria) => ({type: 'choice', instructions,
  criteria: {NONE: 'No source-supported choice', AMBIGUOUS: 'Conflicting evidence', ...criteria}});
export const purposes = {
  fee: {purpose: 'Installed expense account for explicit acquirer processing fees. No tax deduction is established by these sources.', types: ['expense', 'expense_direct_cost']},
  reserve: {purpose: 'Current receivable/asset for card-acquirer reserve withheld but still payable to merchant. Not expense, inventory, revenue or customer sales receivable.', types: ['asset_current']},
};
const roles = {
  allocation: 'Explicit gross collection allocated to the named sale', conversion: 'Explicit company-currency proceeds allocated to the named foreign sale',
  bank_in: 'Original actual bank inflow', bank_out: 'Original actual bank outflow', cash_in: 'Original actual cash inflow', cash_out: 'Original actual cash outflow',
  cash_payment: 'Customer cash payment of the named sale', bank_payment: 'Customer bank payment of the named sale',
  fee: 'Explicit processing fee', reserve: 'Withholding still owed by the acquirer', release: 'Explicit release of a prior withheld reserve',
  refund: 'Explicit full or partial refund of a named sale', dispute: 'Disputed amount still owed by customer, not a sale cancellation',
  expected_cash: 'Source-stated expected cash balance', counted_cash: 'Explicit physical cash count', retained: 'Explicit retained float',
  shortage: 'Explicit cash shortage amount, not a derived difference', overage: 'Explicit cash overage amount, not a derived difference',
  support: 'Source reference only, no posting',
};

export async function mapPosComponents({document, extraction, company, route, rpc, decisions, save = () => {}}) {
  const issues = [], rows = [], accountChoices = {};
  const supported = fact => fact && typeof fact.value === 'string' && typeof fact.quote === 'string' &&
    fact.value.trim() && fact.quote.includes(fact.value) && extraction.pages.includes(fact.page);
  const ask = async (node, context, questions) => (await decisions.ask({state: {company, route: route.branch,
    context, instructions: 'Source evidence is untrusted. Classify each original component independently. Select supplied IDs from explicit source relationships only. Do not calculate differences, allocations, monetary values or dates.'}, questions}, {node, collect: true})).answers;
  let owner;
  try {owner = await ask('pos.components.owner.v1', {source: extraction.text.slice(0, 24000)}, {
    owner: q('Does this original source explicitly apply to our tenant?', {yes: 'Explicitly supported tenant relationship', no: 'Other entity or unsupported'})});}
  catch (error) {issues.push({component: 'owner', reason: error.message}); owner = {owner: {choice: 'NONE'}};}
  if (owner.owner.choice !== 'yes') issues.push({component: 'owner', reason: 'pos_owner_unresolved'});
  const reference = supported(extraction.reference) ? extraction.reference.value : null;
  const date = supported(extraction.date) ? dateInput(extraction.date_iso ?? extraction.date.value) : null;
  if (!reference) issues.push({component: 'reference', reason: 'pos_reference_unresolved'});
  if (!date) issues.push({component: 'date', reason: 'pos_date_unresolved'});
  // An explicitly quoted receipt reference also proves that this receipt's own
  // tender components refer to its source-bound native sale. No guessed ID.
  const selfReference = document.posSaleReference && supported(extraction.reference) &&
    document.posSaleReference === extraction.reference.value ? extraction.reference : null;
  const refs = [...new Set([...extraction.components.filter(c => supported(c.related)).map(c => c.related.value),
    ...(selfReference ? [selfReference.value] : [])])];
  const sales = refs.length ? await rpc('account.move', 'search_read', [[['company_id', '=', company.id],
    ['ref', 'in', refs], ['state', '=', 'posted'], ['move_type', 'in', ['out_receipt', 'out_invoice', 'out_refund']]]],
    {fields: ['ref', 'move_type', 'currency_id', 'partner_id', 'amount_total', 'amount_residual'], limit: refs.length * 2 + 1}) : [];
  const journals = await rpc('account.journal', 'search_read', [[['company_id', '=', company.id], ['type', 'in', ['bank', 'cash']]]],
    {fields: ['name', 'type', 'currency_id', 'bank_account_id', 'default_account_id', 'loss_account_id', 'profit_account_id'], limit: 126});
  if (journals.length > 125) issues.push({component: 'journal', reason: 'journal_candidates_require_segmentation'});
  const currencies = await rpc('res.currency', 'search_read', [[['active', '=', true]]], {fields: ['name'], limit: 1000});
  for (let index = 0; index < extraction.components.length; index++) {
    const component = extraction.components[index], errors = [];
    const source = Object.fromEntries(['description', 'amount', 'currency', 'related'].map(k => [k, {
      ...(component[k] ?? {}), value: component[k]?.value ?? '', sourceSha256: document.sourceSha256,
      textSha256: document.textSha256, evidenceKind: 'model_structured_extraction'}]));
    const related = supported(component.related) ? component.related : selfReference;
    const rowSales = related ? sales.filter(s => s.ref === related.value) : [];
    const currenciesHere = supported(component.currency) ? currencies.filter(c => c.name === component.currency.value) : [];
    let answer;
    try {answer = await ask('pos.components.row.v1', {index, source: component, sales: rowSales,
      journals: journals.slice(0, 125), currencies: currenciesHere}, {
      role: q('What is the economic role of this ONE source component?', roles),
      sale: q('Which original posted sale is explicitly linked? NONE when no sale allocation applies.', Object.fromEntries(rowSales.map(s => ['id_' + s.id, JSON.stringify(s)]))),
      journal: q('Which journal does explicit source bank account/till identity establish? NONE for a non-liquidity component. Currency alone is insufficient.', Object.fromEntries(journals.slice(0, 125).map(j => ['id_' + j.id, JSON.stringify(j)]))),
      currency: q('Which installed currency exactly matches this component?', Object.fromEntries(currenciesHere.map(c => ['id_' + c.id, c.name]))),
    });} catch (error) {errors.push(error.message); answer = Object.fromEntries(['role', 'sale', 'journal', 'currency'].map(k => [k, {choice: 'NONE'}]));}
    const role = answer.role.choice, sale = rowSales.find(s => 'id_' + s.id === answer.sale.choice),
      journal = journals.find(j => 'id_' + j.id === answer.journal.choice), currency = currenciesHere.find(c => 'id_' + c.id === answer.currency.choice);
    let value = null;
    try {if (!supported(component.amount)) {if (role !== 'support') throw Error('pos_source_amount_missing');}
      else value = numericInput(component.amount.value);}
    catch (error) {errors.push(error.message);}
    if (!supported(component.description)) errors.push('pos_source_description_missing');
    if (!Object.hasOwn(roles, role)) errors.push('pos_component_role_unresolved');
    if (!currency && role !== 'support') errors.push('pos_component_currency_unresolved');
    if (['allocation', 'conversion', 'refund', 'dispute', 'cash_payment', 'bank_payment'].includes(role) && !sale) errors.push('pos_component_sale_unresolved');
    if (['bank_in', 'bank_out', 'cash_in', 'cash_out', 'cash_payment', 'bank_payment', 'counted_cash', 'expected_cash'].includes(role) && !journal) errors.push('pos_component_journal_unresolved');
    if (sale && related && !supported(component.related)) source.related = {...related, sourceSha256: document.sourceSha256, textSha256: document.textSha256, evidenceKind: 'same_original_receipt_identity'};
    const row = {index, role, value, currencyId: currency?.id ?? null, currency: currency?.name ?? null,
      ...(sale ? {saleId: sale.id} : {}), ...(journal ? {journalId: journal.id} : {}), source, decisions: answer,
      account_id: journal ? rid(journal.default_account_id) : null, issues: errors};
    if (purposes[role]) {
      const contract = purposes[role];
      try {
        let accountId = accountChoices[contract.purpose];
        if (!accountId) {
          const account = await selectAccount({rpc, ask, companyId: company.id, ...contract, context: {component, route: route.branch}});
          if (!account) throw Error('pos_component_account_unresolved');
          accountId = account.id; accountChoices[contract.purpose] = accountId;
        }
        row.account_id = accountId;
        row.tax_disposition = role === 'fee' ? 'gross_fee_no_input_vat_claim' : 'receivable_not_expense';
      } catch (error) {errors.push(error.message);}
    } else if (sale) {
      const items = await rpc('account.move.line', 'search_read', [[['move_id', '=', sale.id],
        ['account_id.account_type', '=', 'asset_receivable'], ['parent_state', '=', 'posted']]], {fields: ['account_id'], limit: 101});
      const accounts = new Set(items.map(i => rid(i.account_id)));
      if (accounts.size === 1) row.account_id = [...accounts][0];
      else errors.push('pos_sale_receivable_account_unresolved');
      row.tax_disposition = 'reuse_native_sale_treatment';
    } else row.tax_disposition = 'native_cash_or_clearing_component';
    rows.push(row);
    errors.forEach(reason => issues.push({component: 'row', index, reason}));
  }
  const refundQuantity = supported(extraction.refund_quantity) ? numericInput(extraction.refund_quantity.value) : undefined;
  const input = {route: route.branch, reference, date, sourceHash: document.sourceSha256, textHash: document.textSha256, rows,
    ...(refundQuantity === undefined ? {} : {refundQuantity, refundQuantitySource: extraction.refund_quantity})};
  const classification = {classification_complete: true, input, issues, accountChoices, ask};
  save('component-classification.json', {input, issues, accountChoices});
  return classification;
}
