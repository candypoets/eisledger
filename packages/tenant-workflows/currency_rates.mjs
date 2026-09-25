import {currencyRequirementBatches} from './accounting/workflows/currency_requirements.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
import {getEvent} from '../workflow-runtime/index.mjs';

export const CURRENCY_RATE_DEPENDENCIES = Object.freeze(['currency_rates.updated']);
const MODEL = 'eisledger.currency.rates';

// Coverage is established by the native evidence service, never by a nonempty
// rate search (Odoo otherwise permits stale/fallback rates). No FX arithmetic.
export async function requireCurrencyRates(ctx, requested, company) {
  company ??= (await ctx.services.rpc('res.company','read',[[ctx.registry.identity.companyId],['currency_id']]))[0];
  const foreign = requested.filter(r => r.currency !== company.currency_id[1]);
  if (!foreign.length) return {status:'covered',evidence:[]};
  if(company.currency_id[1]!=='EUR')ctx.fail('currency_rate_non_eur_base_not_supported',{owner:'internal_workflow'});
  if (!ctx.event.dependencies.includes('currency_rates.updated'))
    ctx.fail('currency_rate_subscription_missing',{owner:'internal_workflow'});
  const proofs=[];
  for(const requestedRates of currencyRequirementBatches(foreign)){
  const proof = await ctx.read({model:MODEL,method:'inspect_coverage',requested:requestedRates},()=>ctx.services.rpc(MODEL,'inspect_coverage',[ctx.registry.identity.companyId,requestedRates]));
  if (proof.status === 'covered' && proof.company_id === ctx.registry.identity.companyId) {proofs.push(proof);continue;}
  const requestId=`currency-rates:${hash({companyId:ctx.registry.identity.companyId,requested:requestedRates})}`;
  const existing=getEvent(ctx.registry,requestId);
  if(existing?.bucket==='finalized')ctx.fail('currency_rate_coverage_drift',{owner:'internal_review',proof,acquisitionEventId:requestId});
  ctx.enqueue('currency_rates.requested',{requested:requestedRates},{id:requestId,durable:true,
    dependencies:['email.received','currency_rates.retry_requested','currency_rates.updated'],
    tags:existing?.tags??{run_id:ctx.services.runId??ctx.event.tags.run_id}});
  ctx.park('currency_rates_required',{owner:'internal_workflow',requested:requestedRates,acquisitionEventId:requestId});
  }
  return {status:'covered',company_id:ctx.registry.identity.companyId,evidence:proofs.flatMap(p=>p.evidence??[])};
}

export async function currencyRatesRequested(ctx) {
  const companyId=ctx.registry.identity.companyId;
  const requested=ctx.event.content.requested;
  // Native acquire is transactionally idempotent. Status re-verifies actual
  // rates, source hashes and applicable dates after an externally committed RPC.
  const args=[companyId,requested,ctx.event.id];
  const attempts=ctx.registry.get("SELECT count(*) AS n FROM event_attempts WHERE event_id=?",ctx.event.id).n;
  const retry=(reason,diagnostic)=>{
    if(attempts>=3)ctx.fail('currency_acquisition_retry_exhausted',{owner:'internal_workflow',reason,diagnostic});
    ctx.park(reason,{owner:'internal_workflow',diagnostic});
  };
  let result;
  try {
    result=await (ctx.services.withLock??((_key,run)=>run()))(`currency-rates:${companyId}`,async()=>{
      const prior=await ctx.read({model:MODEL,method:'acquisition_status',args},()=>ctx.services.rpc(MODEL,'acquisition_status',args));
      return prior.status==='not_found'?ctx.services.rpc(MODEL,'acquire',args):prior;
    });
  } catch(error) {
    // A transport failure can occur after commit. Leave the same request key
    // replayable; a later email or explicit retry notification rechecks receipt.
    retry('currency_acquisition_retry_required',{error:String(error.message)});
  }
  if(result.status==='retryable')retry(result.reason,result);
  if(result.status!=='covered'||result.company_id!==companyId)
    ctx.fail(result.reason??'currency_rate_coverage_unavailable',{owner:'internal_review',diagnostic:result});
  const verified=await ctx.services.rpc(MODEL,'inspect_coverage',[companyId,requested]);
  if(verified.status!=='covered'||verified.company_id!==companyId)
    ctx.fail('currency_rate_readback_failed',{owner:'internal_review',diagnostic:verified});
  ctx.enqueue('currency_rates.updated',{requested,companyId,acquisitionId:result.acquisition_id,
    snapshotId:result.snapshot_id,sha256:result.sha256,evidence:verified.evidence},
    {tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,
      unblocked_by:[{model:'eisledger.currency.acquisition',id:result.acquisition_id,sha256:result.sha256}]}});
  ctx.finalize();
}
export const currencyRatesCatalog={
  'currency_rates.requested':{handler:currencyRatesRequested,version:'2'},
  'currency_rates.updated':{terminal:true},
  'currency_rates.retry_requested':{terminal:true},
};
