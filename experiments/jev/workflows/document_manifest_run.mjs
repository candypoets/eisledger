import {readFileSync, mkdirSync, mkdtempSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {Registry} from '../../../packages/workflow-runtime/index.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {runManifestIntake} from './document_manifest.mjs';

// The argument is a trusted local runner configuration, never client content.
if (process.argv.length !== 3) throw Error('Usage: document_manifest_run.mjs TRUSTED_CONFIG.json');
const config = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const workspace = resolve(config.workspace);
const internal = join(workspace, 'internal');
mkdirSync(join(internal, 'jev'), {recursive: true, mode: 0o700});
const audit = mkdtempSync(join(internal, 'jev/manifest-'));
const registry = new Registry({path: join(internal, 'workflows/registry.sqlite'),
  tenantId: config.identity?.tenantId, ledgerId: config.identity?.ledgerId, companyId: config.identity?.companyId});
try {
  const evaluator = await jevEvaluator({out: audit, maxCalls: config.maxCalls ?? 32,
    maxTotalCalls: config.maxCalls ?? 32, maxTotalReserved: config.maxReserved ?? .05});
  const results = await runManifestIntake({registry, jobPath: resolve(config.jobPath), workspace,
    company: config.company, ask: (packet, options) => evaluator.ask(packet, options)});
  const result = {results, budget: evaluator.budget};
  writeFileSync(join(audit, 'result.json'), JSON.stringify(result, null, 2) + '\n', {mode: 0o600, flag: 'wx'});
  console.log(JSON.stringify({audit, cases: results.map(result => ({caseId: result.case.id, nodes: result.nodes}))}, null, 2));
  if (results.some(result => result.nodes.some(node => node.status === 'failed'))) process.exitCode = 1;
} finally { registry.close(); }
