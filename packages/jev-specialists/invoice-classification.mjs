// Complete per-line assessment. Uncertainty is data; it does not erase siblings.
import {selectInvoicePartner, invoiceTenantIdentity} from './vendor/invoice_jev_assessment.mjs';
import {chooseInvoiceAccount} from './vendor/invoice_account_hierarchy.mjs';
import {chooseInvoiceTax} from './vendor/invoice_tax_selection.mjs';
import {invoiceAccountContext} from './vendor/invoice_account_context.mjs';

export async function classifyInvoice(input, decisions) {
  const issues = [], lines = [];
  const direction = input.transaction.direction;
  let partner;
  try {partner = await selectInvoicePartner(input, decisions);}
  catch (error) {partner = {status: 'unresolved', reason: error.reason ?? error.message};}
  if (partner.status !== 'selected') issues.push({component: 'counterparty', reason: partner.reason});
  const tenantIdentity = invoiceTenantIdentity(input);
  if (tenantIdentity && input.company.vat && input.company.vat.replace(/\s/g, '') !== tenantIdentity.vat)
    issues.push({component: 'company_relationship', reason: 'tenant_vat_conflict'});
  for (const line of input.lines.filter(l => !l.discount)) {
    const decisionStart = decisions.history?.length ?? 0;
    const row = {line_index: line.line_index, decision: 'unresolved', account_id: null, tax_id: null,
      tax_disposition: 'unresolved', evidence: [line.description?.source, line.printed_amount?.source].filter(Boolean)};
    try {
      const context = invoiceAccountContext(input, line);
      const accountInput = {accounts: input.accounts, direction,
        description: line.description?.value, sourcePart: context.sourcePart,
        invoiceEvidence: context.invoiceEvidence, company: input.company,
        clientRequest: input.clientRequest, groupLabels: input.groupLabels};
      row.account = input.work ? await input.work.account(accountInput, line) : await chooseInvoiceAccount(accountInput, decisions);
      if (row.account.status !== 'selected') throw Error(row.account.reason ?? 'account_unresolved');
      row.account_id = row.account.account_id;
    } catch (error) {
      row.reason = error.reason ?? error.message;
      issues.push({component: 'account', line_index: line.line_index, reason: row.reason});
    }
    try {
      if (input.taxContext?.taxBaseKind === 'special_basis') throw Error('tax_base_requires_native_representation');
      const account = input.accounts.find(a => a.id === row.account_id) ?? null;
      const taxInput = {...input, direction, line, account,
        accountDefaultTaxIds: account?.tax_ids ?? [], companyDefaultTaxId: (direction === 'purchase' ? input.company.account_purchase_tax_id : input.company.account_sale_tax_id)?.[0]};
      row.tax = input.work ? await input.work.tax(taxInput, line) : await chooseInvoiceTax(taxInput, decisions);
      if (row.tax.status !== 'selected') throw Error(row.tax.reason ?? 'tax_unresolved');
      row.tax_id = row.tax.tax_id; row.tax_disposition = row.tax.tax_disposition ?? 'native';
      if (row.account_id !== null) row.decision = 'selected';
    } catch (error) {
      const reason = error.reason ?? error.message;
      row.reason ??= reason;
      issues.push({component: 'tax', line_index: line.line_index, reason});
    }
    const scores = decisions.history?.slice(decisionStart) ?? [];
    row.confidence = scores.length ? Math.min(...scores.map(s => s.minimum ?? 0)) : null;
    row.needs_attention = row.decision !== 'selected' || (input.work ?
      row.account?.needs_attention || row.tax?.needs_attention : scores.some(s => s.attention));
    row.account_confidence = row.account?.confidence ?? null;
    row.tax_confidence = row.tax?.confidence ?? null;
    row.reviewed_components = ['account', 'tax'].filter(component => row[component]?.review?.reviewer === 'sol');
    row.attention = scores.filter(s => s.attention && !(row.account?.review && s.node.startsWith('invoice.account.')) &&
      !(row.tax?.review && s.node.startsWith('invoice.tax.'))).map(s => ({node: s.node, decisions: s.decisions}));
    lines.push(row);
  }
  const chargeLines = [...lines];
  const uniform = chargeLines.length && chargeLines.every(l => l.decision === 'selected') &&
    new Set(chargeLines.map(l => `${l.tax_disposition}:${l.tax_id}`)).size === 1;
  const discountAccount = direction === 'purchase' ? input.accounts.find(a =>
    a.code === '609900' && /unallocated\s+RDR/i.test(a.name)) : null;
  for (const discount of input.lines.filter(l => l.discount)) {
    const reason = !discountAccount ? 'discount_account_missing' : !uniform ? 'discount_tax_allocation_unresolved' : null;
    lines.push({line_index: discount.line_index, decision: reason ? 'unresolved' : 'selected',
      account_id: discountAccount?.id ?? null, tax_id: uniform ? chargeLines[0].tax_id : null,
      tax_disposition: uniform ? chargeLines[0].tax_disposition : 'unresolved',
      discount_scope: 'invoice_level', evidence: [discount.description?.source, discount.printed_amount?.source].filter(Boolean), reason});
    if (reason) issues.push({component: 'discount', line_index: discount.line_index, reason});
  }
  return {classification_complete: true, fully_resolved: !issues.length,
    companyRelationship: {status: issues.some(i => i.component === 'company_relationship') ? 'conflicting' : 'supported'},
    tenantIdentity, partner: {...partner, choice: partner.choice ?? null}, lines: lines.sort((a,b) => a.line_index-b.line_index),
    issues, method: 'complete_jev_classification'};
}
