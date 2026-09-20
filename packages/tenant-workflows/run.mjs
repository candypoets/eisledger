import {readFileSync, mkdirSync, mkdtempSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {Registry} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {jevEvaluator} from './jev.mjs';
import {tenantRpc} from './accounting_rpc.mjs';
import {appendFileSync} from 'node:fs';

const config = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const registry = new Registry({path: join(config.workspace, 'internal/workflows/registry.sqlite'),
  tenantId: config.identity.tenantId, ledgerId: config.identity.ledgerId, companyId: config.identity.companyId});
try {
  const parent = join(config.workspace, 'internal/jev');
  mkdirSync(parent, {recursive: true, mode: 0o700});
  const out = mkdtempSync(join(parent, 'job-'));
  let evaluator;
  const ask = async (packet, options) => {
    const maxCalls=config.jevLimits?.maxCalls??64,maxTotalReserved=config.jevLimits?.maxSpend??.10;
    if(!Number.isInteger(maxCalls)||maxCalls<1||!Number.isFinite(maxTotalReserved)||maxTotalReserved<=0)throw Error('Invalid trusted Jev job budget');
    evaluator ??= await jevEvaluator({out, maxCalls, maxTotalCalls:maxCalls, maxTotalReserved,
      retryPolicy:{maxRetries:2,baseDelayMs:1000,maxDelayMs:10000,...config.jevLimits?.retryPolicy}});
    return evaluator.ask(packet, options);
  };
  const rpc=config.liveOdoo?tenantRpc({identity:config.identity,audit:{append:event=>appendFileSync(join(out,'odoo.jsonl'),JSON.stringify(event)+'\n',{mode:0o600})}}):null;
  if(rpc){
    const ledger=await rpc('ir.config_parameter','get_param',['database.uuid']);
    if(ledger!==config.identity.ledgerId)throw Error('Odoo ledger incarnation mismatch');
  }
  const result = await runTenantJob({...config, registry, ask, rpc});
  writeFileSync(config.outputPath, JSON.stringify({...result, budget: evaluator?.budget ?? null}) + '\n', {mode: 0o600, flush: true});
} finally { registry.close(); }
