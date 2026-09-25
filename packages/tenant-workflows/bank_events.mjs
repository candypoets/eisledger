import {requireCurrencyRates,CURRENCY_RATE_DEPENDENCIES} from './currency_rates.mjs';
import {bankContextCatalog} from './bank_context_events.mjs';
import {dateInput} from './accounting/workflows/values.mjs';
import {verifySourceStatement} from './accounting/workflows/bank_statement.mjs';
import {bankMapping, bankImport} from './accounting/workflows/bank_rows.mjs';
import {stageServices, sourceDocument, readCompany, clean} from './accounting_services.mjs';

export const BANK_DEPENDENCIES = ['document.archived', 'document.classified',...CURRENCY_RATE_DEPENDENCIES];

async function received(ctx) {
  const document = sourceDocument(ctx);
  const services = stageServices(ctx, 'bank.map');
  const mapped = await bankMapping({...services, document});
  if (mapped.status !== 'mapped') {
    if(mapped.reason==='bank_account_identity_or_holder_missing')ctx.park(mapped.reason,{owner:'client',request:'Please clarify which company the bank account on this statement is used for, and whether it includes personal transactions.'});
    if (mapped.status === 'needs_client_input') ctx.park(mapped.reason ?? 'bank_mapping_inputs_missing', {output: clean(mapped)});
    ctx.fail(mapped.reason ?? 'bank_mapping_unsupported', {output: clean(mapped)});
  }
  ctx.enqueue('bank_statement.mapped', {documentId: document.id, sourceHash: document.sourceSha256,
    journalId: mapped.journal.id, rows: mapped.rows,...(mapped.emptyStatement?{emptyStatement:mapped.emptyStatement}:{})}, {dependencies: BANK_DEPENDENCIES});
  ctx.finalize();
}

async function mapped(ctx) {
  const document = sourceDocument(ctx);
  const services = stageServices(ctx, 'bank.import');
  const company = await readCompany(services, ['name', 'currency_id', 'partner_id']);
  await requireCurrencyRates(ctx, ctx.event.content.rows.map(({source})=>({currency:source.currency.value,date_from:dateInput(source.date.value)})),company);
  const result = await bankImport({...services, document, company,
    journal: {id: ctx.event.content.journalId}, rows: ctx.event.content.rows,emptyStatement:ctx.event.content.emptyStatement,
    registry: ctx.registry, manageRowCases: false, importOnly: true,
    rowConcurrency: ctx.services.concurrency ?? 32,
    ...(ctx.services.rowAdmission ? {runBankRow: (_index, run) => ctx.services.rowAdmission(run)} : {})});
  const records = result.rows.filter(row => row.id).map(row => ({model: 'account.bank.statement.line', id: row.id, state: row.status}));
  // Bank import owns source recording only. It never chooses invoices, applies
  // bank rules, or reconciles. Counterparty matching belongs to consumer events.
  ctx.enqueue('bank_statement.imported', {documentId: document.id, sourceHash: document.sourceSha256,
    journalId: ctx.event.content.journalId, sourceRows: ctx.event.content.rows,...(ctx.event.content.emptyStatement?{emptyStatement:ctx.event.content.emptyStatement}:{}),
    records, statement: result.statement, rows: result.rows, limitations: result.limitations}, {dependencies: BANK_DEPENDENCIES});
  if (records.length) ctx.enqueue('payments.updated', {documentId: document.id, statement: ctx.event.id,
    rows: records.map(record => record.id), records});
  ctx.finalize();
}

async function imported(ctx) {
  let {records, statement, rows, ...provenance} = ctx.event.content;
  const services = stageServices(ctx, 'bank.verify');
  if (!statement?.id && statement?.status === 'needs_client_input') {
    // A later extraction can supply missing opening/closing literals. Reuse
    // durable movement identities and attach the existing rows to the newly
    // evidenced statement; never derive balances or re-import payments.
    const document = sourceDocument(ctx);
    const company = await readCompany(services, ['name', 'currency_id', 'partner_id']);
    const refreshed = await bankImport({...services, document, company,
      journal: {id: provenance.journalId}, rows: provenance.sourceRows,emptyStatement:provenance.emptyStatement,
      registry: ctx.registry, manageRowCases: false, importOnly: true,
      rowConcurrency: ctx.services.concurrency ?? 32});
    statement = refreshed.statement;
    rows = refreshed.rows;
    records = rows.filter(row => row.id).map(row => ({model: 'account.bank.statement.line', id: row.id, state: row.status}));
  } else if (statement?.id) {
    statement = await verifySourceStatement({...services, statement: {...statement, status: 'created'}});
  }
  const completed = rows.every(row => row.status === 'imported_source_verified');
  if (!completed) ctx.fail('bank_rows_require_review', {records, rows, statement});
  if (statement?.status !== 'native_statement_balances_match') {
    if (statement?.status === 'needs_client_input') ctx.park(statement.reason ?? 'bank_statement_source_missing', {records, statement});
    ctx.fail(statement?.reason ?? 'bank_statement_verification_failed', {records, statement});
  }
  ctx.enqueue('bank_statement.completed', {...provenance, records, statement, status: 'source_verified'}, {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:[...records.map(r=>({model:r.model,id:r.id})),{model:'account.bank.statement',id:statement.id}]}});
  ctx.finalize();
}

export const bankCatalog = {
  ...bankContextCatalog,
  'bank_statement.received': {version: '6', handler: received, description: 'Map source statement columns or explicit no-movement periods and bank identity.'},
  'bank_statement.mapped': {version: '4', handler: mapped, description: 'Import and read back source rows or an empty source header without reconciliation.'},
  'bank_statement.imported': {version: '2', handler: imported, description: 'Verify recorded row and statement outcomes.'},
  'bank_statement.completed': {terminal: true, description: 'Verified bank source import and native statement evidence.'},
  'payments.updated': {terminal: true, description: 'A verified batch of imported payment lines is available for consumers.'},
};
