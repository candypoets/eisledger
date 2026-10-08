import {createAccountingRecovery} from './accounting_recovery.mjs';
import {createInvoiceStructureInterpreter} from './invoice_structure.mjs';
import {createInvoiceSettlementInterpreter} from './invoice_settlement_interpreter.mjs';
import {createDocumentInterpreter} from './document_interpreter.mjs';
import {createPaymentInterpreter} from './payment_interpreter.mjs';
import {createBankRelationshipInterpreter} from './bank_relationship_interpreter.mjs';
import {createInvoiceInterpreter} from './invoice_interpreter.mjs';
import {createAccountingInterpreter} from './account_interpreter.mjs';
import {createInvoiceTaxInterpreter} from './invoice_tax_interpreter.mjs';
import {createMailInterpreter} from './mail_interpreter.mjs';
import {createCompanyHintInterpreter} from './company_hint_interpreter.mjs';
import {createCompanyResearch} from './company_research_client.mjs';
import {spawn} from 'node:child_process';
import {readFileSync, mkdirSync, mkdtempSync, writeFileSync, existsSync, symlinkSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Registry} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {jevEvaluator} from './jev.mjs';
import {reuseJobContext,projectDecisionFacts} from './jev_context_reuse.mjs';
import {tenantRpc} from './accounting_rpc.mjs';
import {appendFileSync} from 'node:fs';

// One lazy initialization promise per job, shared by every concurrent handler.
// Cache failures too: an initialization failure must not create competing budgets.
export function createJobJev({out,limits={},initialize=jevEvaluator,cacheDirectory=null,compactSourceFacts=false}) {
  let initialization, evaluator;
  const ask = async (packet,options) => {
    const maxCalls=limits.maxCalls??64,maxTotalReserved=limits.maxSpend??.10;
    if(!Number.isInteger(maxCalls)||maxCalls<1||!Number.isFinite(maxTotalReserved)||maxTotalReserved<=0)throw Error('Invalid trusted Jev job budget');
    initialization ??= Promise.resolve().then(()=>initialize({out,maxCalls,maxTotalCalls:maxCalls,maxTotalReserved,
      retryPolicy:{maxRetries:2,baseDelayMs:1000,maxDelayMs:10000,...limits.retryPolicy}})).then(value=>(evaluator=value));
    const shared=await initialization;
    const invoiceDecision=/^invoice\.(account\.|tax\.selection\.)/.test(options?.node??'');
    return shared.ask(compactSourceFacts&&invoiceDecision?{...packet,state:projectDecisionFacts(packet.state)}:packet,options);
  };
  const context=reuseJobContext(ask,{cacheDirectory,onReuse:entry=>appendFileSync(join(out,'context-reuse.jsonl'),JSON.stringify(entry)+'\n',{mode:0o600,flush:true})});
  return {ask:context.ask,get budget(){return evaluator?.budget??null;},get contextReuse(){return {...context.stats};}};
}

export function retainedJobSourceCount(registry,incomingCount){
 // Follow-up mail can resume the entire retained batch without attachments.
 // Size the existing bounded policy from retained sources as well as intake.
 return Math.max(incomingCount,registry.get('SELECT COUNT(DISTINCT document_id) AS count FROM extractions')?.count??0);
}
export function jobLimitsForSources(sourceCount, overrides={}) {
  if(!Number.isSafeInteger(sourceCount)||sourceCount<0)throw Error('Invalid document source count');
  return {maxCalls:Math.min(3000,Math.max(300,sourceCount*60)),
    maxSpend:Math.min(10,Math.max(1,sourceCount*.15)),
    retryPolicy:{maxRetries:3},...overrides};
}

async function main() {
const config = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const registry = new Registry({path: join(config.workspace, 'internal/workflows/registry.sqlite'),
  tenantId: config.identity.tenantId, ledgerId: config.identity.ledgerId, companyId: config.identity.companyId});
try {
  const parent = join(config.workspace, 'internal/jev');
  mkdirSync(parent, {recursive: true, mode: 0o700});
  const out = mkdtempSync(join(parent, 'job-'));
  // Session history belongs to this job, not the shared authenticated profile.
  // Link only authentication; never expose another tenant's Codex sessions.
  const sessionPath=join(dirname(config.jobPath),'final-session.json');
  const codexHome=join(dirname(config.jobPath),'final-codex');
  mkdirSync(codexHome,{recursive:true,mode:0o700});
  const auth=join(process.env.CODEX_HOME??join(process.env.HOME,'.codex'),'auth.json');
  if(existsSync(auth)&&!existsSync(join(codexHome,'auth.json')))symlinkSync(auth,join(codexHome,'auth.json'));
  const sourceCount=JSON.parse(readFileSync(join(dirname(config.jobPath),'document-extraction.json'),'utf8')).attachments.length;
  const limits=jobLimitsForSources(retainedJobSourceCount(registry,sourceCount),config.jevLimits);
  const evaluator = createJobJev({out,limits,compactSourceFacts:!!config.operatorPlan,
   cacheDirectory:config.operatorPlan?join(config.workspace,'internal/workflows/pure-context-cache'):null});
  const ask = evaluator.ask;
  const rpc=config.liveOdoo?tenantRpc({identity:config.identity,audit:{append:event=>appendFileSync(join(out,'odoo.jsonl'),JSON.stringify(event)+'\n',{mode:0o600})}}):null;
  if(rpc){
    const ledger=await rpc('ir.config_parameter','get_param',['database.uuid']);
    if(ledger!==config.identity.ledgerId)throw Error('Odoo ledger incarnation mismatch');
  }
  const draftReply=async({snapshot,job,workspace})=>{
    if(config.operatorReply)return {...config.operatorReply,addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};
    const directory=mkdtempSync(join(parent,'correspondence-'));
    const inputPath=join(directory,'provider.json'),outputPath=join(directory,'reply.json');
    const session=existsSync(sessionPath)?JSON.parse(readFileSync(sessionPath,'utf8')):null;
    writeFileSync(inputPath,JSON.stringify({snapshot,job,workspace,jobPath:config.jobPath,outputPath,session}),{mode:0o600});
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
  const recoverAccounting=rpc&&!config.operatorPlan?createAccountingRecovery({out:join(out,'accounting-recovery'),sessionPath,codexHome}):null;
  const interpretations=rpc?createAccountingInterpreter({out:join(out,'account-interpretation'),maxCalls:config.accountInterpretationLimits?.maxCalls??128,concurrency:config.accountInterpretationLimits?.concurrency??2}):null;
  const interpretInvoiceTaxes=rpc?createInvoiceTaxInterpreter({out:join(out,'invoice-tax-interpretation')}):null;
  const interpretDocument=createDocumentInterpreter({out:join(out,'document-interpretation')});
  const interpretInvoiceSettlement=createInvoiceSettlementInterpreter({out:join(out,'invoice-settlement-interpretation')});
  const interpretPayment=createPaymentInterpreter({out:join(out,'payment-interpretation')});
  const interpretInvoiceStructure=createInvoiceStructureInterpreter({out:join(out,'invoice-structure')});
  const interpretInvoice=createInvoiceInterpreter({out:join(out,'invoice-interpretation')});
  const interpretMail=config.operatorPlan?async()=>({goal:config.operatorPlan.goal??null,company_identity:null,hints:config.operatorPlan.hints??[]}):createMailInterpreter({out:join(out,'mail-interpretation')});
  const resolveBankRelationship=createBankRelationshipInterpreter({out:join(out,'bank-relationship-interpretation')});
  const resolveCompanyHint=createCompanyHintInterpreter({out:join(out,'company-hint-interpretation')});
  const companyResearch=createCompanyResearch();
  const result = await runTenantJob({...config, registry, ask, rpc,draftReply,recoverAccounting,interpretMail,interpretInvoiceStructure,interpretInvoice,resolveCompanyHint,resolveBankRelationship,interpretInvoiceSettlement,interpretPayment,interpretDocument,companyResearch,interpretAccount:interpretations?.account,interpretTax:interpretations?.tax,interpretInvoiceTaxes});
  writeFileSync(config.outputPath, JSON.stringify({...result, budget: evaluator?.budget ?? null,accountInterpretations:interpretations?.budget??null}) + '\n', {mode: 0o600, flush: true});
} finally { registry.close(); }

}
if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)) await main();
