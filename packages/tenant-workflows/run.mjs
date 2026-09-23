import {createAccountingInterpreter} from './account_interpreter.mjs';
import {spawn} from 'node:child_process';
import {readFileSync, mkdirSync, mkdtempSync, writeFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Registry} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {jevEvaluator} from './jev.mjs';
import {reuseJobContext} from './jev_context_reuse.mjs';
import {tenantRpc} from './accounting_rpc.mjs';
import {appendFileSync} from 'node:fs';

// One lazy initialization promise per job, shared by every concurrent handler.
// Cache failures too: an initialization failure must not create competing budgets.
export function createJobJev({out,limits={},initialize=jevEvaluator}) {
  let initialization, evaluator;
  const ask = async (packet,options) => {
    const maxCalls=limits.maxCalls??64,maxTotalReserved=limits.maxSpend??.10;
    if(!Number.isInteger(maxCalls)||maxCalls<1||!Number.isFinite(maxTotalReserved)||maxTotalReserved<=0)throw Error('Invalid trusted Jev job budget');
    initialization ??= Promise.resolve().then(()=>initialize({out,maxCalls,maxTotalCalls:maxCalls,maxTotalReserved,
      retryPolicy:{maxRetries:2,baseDelayMs:1000,maxDelayMs:10000,...limits.retryPolicy}})).then(value=>(evaluator=value));
    const shared=await initialization;
    return shared.ask(packet,options);
  };
  const context=reuseJobContext(ask,{onReuse:entry=>appendFileSync(join(out,'context-reuse.jsonl'),JSON.stringify(entry)+'\n',{mode:0o600,flush:true})});
  return {ask:context.ask,get budget(){return evaluator?.budget??null;},get contextReuse(){return {...context.stats};}};
}

async function main() {
const config = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const registry = new Registry({path: join(config.workspace, 'internal/workflows/registry.sqlite'),
  tenantId: config.identity.tenantId, ledgerId: config.identity.ledgerId, companyId: config.identity.companyId});
try {
  const parent = join(config.workspace, 'internal/jev');
  mkdirSync(parent, {recursive: true, mode: 0o700});
  const out = mkdtempSync(join(parent, 'job-'));
  const evaluator = createJobJev({out,limits:config.jevLimits});
  const ask = evaluator.ask;
  const rpc=config.liveOdoo?tenantRpc({identity:config.identity,audit:{append:event=>appendFileSync(join(out,'odoo.jsonl'),JSON.stringify(event)+'\n',{mode:0o600})}}):null;
  if(rpc){
    const ledger=await rpc('ir.config_parameter','get_param',['database.uuid']);
    if(ledger!==config.identity.ledgerId)throw Error('Odoo ledger incarnation mismatch');
  }
  const draftReply=async({snapshot,job,workspace})=>{
    const directory=mkdtempSync(join(parent,'correspondence-'));
    const inputPath=join(directory,'provider.json'),outputPath=join(directory,'reply.json');
    writeFileSync(inputPath,JSON.stringify({snapshot,job,workspace,jobPath:config.jobPath,outputPath}),{mode:0o600});
    const environment={...process.env};
    for(const key of ['TYPESAFE_API_KEY','EISLEDGER_TYPESAFE_KEY_FILE','EISLEDGER_ODOO_SECRET'])delete environment[key];
    await new Promise((resolve,reject)=>{
      const child=spawn(process.env.EISLEDGER_PYTHON??'python3',['-m','eisledger.correspondence_provider',inputPath],{env:environment,stdio:['ignore','ignore','pipe']});
      child.stderr.on('data',data=>appendFileSync(join(directory,'stderr.log'),data,{mode:0o600}));
      const timer=setTimeout(()=>{child.kill('SIGTERM');reject(Error('Correspondence provider timeout'));},660000);
      child.on('error',error=>{clearTimeout(timer);reject(error);});
      child.on('exit',code=>{clearTimeout(timer);code===0?resolve():reject(Error('Correspondence provider failed; see private diagnostic log'));});
    });
    return JSON.parse(readFileSync(outputPath,'utf8'));
  };
  const interpretations=rpc?createAccountingInterpreter({out:join(out,'account-interpretation'),maxCalls:config.accountInterpretationLimits?.maxCalls??128,concurrency:config.accountInterpretationLimits?.concurrency??2}):null;
  const result = await runTenantJob({...config, registry, ask, rpc,draftReply,interpretAccount:interpretations?.account,interpretTax:interpretations?.tax});
  writeFileSync(config.outputPath, JSON.stringify({...result, budget: evaluator?.budget ?? null,accountInterpretations:interpretations?.budget??null}) + '\n', {mode: 0o600, flush: true});
} finally { registry.close(); }

}
if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) await main();
