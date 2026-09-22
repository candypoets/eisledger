import {hash} from '../mapping/packet.mjs';
const rid = value => Array.isArray(value) ? value[0] : value;

// Cashbook imports and POS allocations share one source-identified cash journal.
export async function resolveCashJournal({account, companyId, currencyId, rpc, withLock = async (_key, run) => run()}) {
  return withLock(`cash-configuration:${companyId}`, async () => {
    const fields = ['company_id', 'name', 'type', 'currency_id', 'default_account_id'];
    let journals = await rpc('account.journal', 'search_read', [[['company_id', '=', companyId], ['type', '=', 'cash'], ['name', '=', account]]], {fields, limit: 3});
    if (journals.length > 1) return {status: 'unresolved', reason: 'cash_journal_ambiguous'};
    if (!journals.length) {
      const existing = await rpc('account.journal', 'search_read', [[['company_id', '=', companyId]]], {fields: ['code'], limit: 1001});
      if (existing.length > 1000) return {status: 'unresolved', reason: 'cash_journal_namespace_incomplete'};
      let code;
      for (let n = 0; n < 100; n++) {
        const candidate = 'C' + hash([account, n]).slice(0, 4).toUpperCase();
        if (!existing.some(j => j.code === candidate)) {code = candidate; break;}
      }
      if (!code) return {status: 'unresolved', reason: 'cash_journal_namespace_exhausted'};
      const id = await rpc('account.journal', 'create', [{company_id: companyId, name: account, code, type: 'cash', currency_id: currencyId}]);
      journals = await rpc('account.journal', 'read', [[id], fields]);
    }
    const journal = journals[0];
    if (journals.length !== 1 || rid(journal.company_id) !== companyId || journal.type !== 'cash' || journal.name !== account ||
        !journal.default_account_id || (journal.currency_id && rid(journal.currency_id) !== currencyId)) throw Error('Cash journal read-back mismatch');
    return {status: 'resolved', journal};
  });
}
