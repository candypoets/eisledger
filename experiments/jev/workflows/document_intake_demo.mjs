import {mkdtempSync, mkdirSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {Registry, upsertEvent, runEventLoop} from '../../../packages/workflow-runtime/index.mjs';
import {registerDocument, digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
import {eventCatalog} from '../../../packages/tenant-workflows/event_catalog.mjs';
import {currentCase} from '../../../packages/tenant-workflows/correspondence.mjs';

// Synthetic evidence only. --live enables one bounded paid Jev call, never Odoo
// or email delivery. The output directory must be new.
const args = process.argv.slice(2);
if (args.some(arg => !['--live', '--out'].includes(arg) && args[args.indexOf(arg) - 1] !== '--out'))
  throw Error('Usage: document_intake_demo.mjs [--live] [--out NEW_DIRECTORY]');
const supplied = args.includes('--out') ? args[args.indexOf('--out') + 1] : null;
if (args.includes('--out') && (!supplied || supplied.startsWith('--'))) throw Error('--out requires a new directory');
const output = supplied ? resolve(supplied) : mkdtempSync(join(tmpdir(), 'jev-document-demo-'));
if (supplied) mkdirSync(output, {mode: 0o700});
const tenantId = 'synthetic-document-demo';
const workspace = join(output, 'tenants', tenantId, 'workspace');
mkdirSync(join(workspace, 'inbox/message'), {recursive: true, mode: 0o700});
const text = 'SYNTHETIC BANK STATEMENT\nAccount holder: Example SARL\nAccount: LU001234567890\nStatement period: September 2026\nDate,Reference,Amount,Currency\n2026-09-01,Customer invoice INV-001,100.00,EUR\n';
const sourcePath = 'inbox/message/statement.csv';
writeFileSync(join(workspace, sourcePath), text, {mode: 0o600});
const registry = new Registry({path: join(workspace, 'internal/workflows/registry.sqlite'),
  tenantId, ledgerId: 'synthetic-no-odoo', companyId: 1});
try {
  let ask, evaluator;
  if (args.includes('--live')) {
    const audit = join(workspace, 'internal/jev');
    mkdirSync(audit, {recursive: true, mode: 0o700});
    const {jevEvaluator} = await import('../branching/jev.mjs');
    evaluator = await jevEvaluator({out: audit, maxCalls: 1, maxTotalCalls: 1, maxTotalReserved: .01});
    ask = (request, options) => evaluator.ask(request, options);
  } else {
    ask = async request => {
      const selected = {kind:'bank_statement',companyRole:'account_holder',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',category: 'bank_statements', scope: 'tenant', completeness: 'single'};
      return {answers: Object.fromEntries(Object.entries(request.questions).map(([name, question]) => [name, {
        choice: selected[name], confidence: .99,
        probabilities: Object.fromEntries(Object.keys(question.criteria).map(key => [key, key === selected[name] ? 1 : 0])),
      }]))};
    };
  }
  const caseId = registerDocument(registry, {messageId: '<synthetic-intake@example.invalid>',
    sourcePath, sourceHash: digest(text), text, company: {name: 'Example SARL'}, engine: 'synthetic-text-fixture-v1'});
  await registry.withJob(async () => {
    const actor = 'synthetic-demo';
    const extraction = registry.evidence(caseId).find(e => e.role === 'document');
    upsertEvent(registry, {id: `${caseId}:${extraction?.id ?? 'none'}`, kind: 'document.received', caseId,
      content: {documentId: caseId.slice('document:'.length), extractionId: extraction?.id ?? null}},
      {actor, catalog: eventCatalog});
    await runEventLoop(registry, eventCatalog, {actor,
      services: {ask, archive: documentArchive(workspace), workspace, rpc: null, admitAccounting: false}});
  });
  const projected = currentCase(registry, caseId);
  const summary = {output, tenantId, mode: args.includes('--live') ? 'live-jev-synthetic-source' : 'fake-judge',
    caseId, nodes: projected.nodes.map(({id, status, reason, output}) => ({id, status, reason, output})),
    budget: evaluator?.budget ?? null};
  writeFileSync(join(output, 'result.json'), JSON.stringify(summary, null, 2) + '\n', {mode: 0o600});
  console.log(JSON.stringify(summary, null, 2));
  if (summary.nodes.some(node => node.status === 'failed')) process.exitCode = 1;
} finally { registry.close(); }
