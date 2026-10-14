"""Metadata-only report for retained matched disposable benchmark campaigns."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from eisledger.codex_usage import rollout_summary, summarize

ITERATIONS = [
 ('1','d1352428251a7c18'),('2','b11ca74fb87b1b6c'),('3','85b56b6b0fb04a72'),
 ('4','126c50f8c60ce242'),('5','d5c3c828b1300cdf'),('6','8fc1e1041427429e'),
 ('7','47179f98b3e30e49'),('8','ec4f739606262eee'),('9','6d2601409d37f88c'),
 ('10','d3411ad3594ca6c5'),('11','4afa6c1f7523ae6a'),('12','2fabb7139de0224e'),
 ('13','3e30b0cb609790ee'),('13-replication','4ad58c4536ae9487'),('14','84b04bad6bf8eee4')]


def read(path):
 return json.loads(path.read_text())


def route(root, campaign, label):
 folder=root/campaign/'candidate'; manifest=read(folder/'manifest.json')
 if manifest.get('status')!='execution_completed' or not (folder/'verification.json').exists():
  return {'label':label,'campaign':str(campaign),'status':manifest.get('status'),'comparison_eligible':False}
 job=folder/manifest.get('active_job_directory','job')
 counters=job/'codex-rollout-usage.json'
 if counters.exists(): native=read(counters)
 else:
  traces=list((job/'benchmark-native-traces').glob('*.jsonl'))
  observed=job/'rollout-observed.jsonl'
  if observed.exists():traces.append(observed)
  native=rollout_summary(traces)
 usage=summarize([job/'codex-events.jsonl'],rollout_counters=native)
 verification=read(folder/'verification.json')
 manual=folder/'manual-evidence-review.json'
 review=read(manual).get('status') if manual.exists() else 'see_durable_optimization_journal'
 elapsed=manifest['elapsed_seconds']
 return {'label':label,'campaign':str(campaign),'frozen_commit':read(root/campaign/'campaign.json').get('candidate'),
  'elapsed_seconds':elapsed,'comparison_eligible':verification['automated_complete'],
  'manual_review':review,'tokens':usage['known_usage'],'thread_count':usage['thread_count'],
  'usage_complete':usage['usage_complete'],'shell_calls':usage['shell_calls'],
  'file_change_calls':usage['file_change_calls'],'image_views':usage.get('image_views'),
  'completed_tool_items':usage['tool_calls'],'model_tool_calls':usage.get('model_tool_calls'),
  'native_rpc_calls':verification['rpc_calls'],'pending_native_calls':len(verification['pending_receipts']),
  'invoices':verification['invoices'],'reconciliations':verification['reconciled_bank'],
  'report_drafts':verification['report_drafts'],'native_artifacts':len(verification['native_artifact_paths']),
  'evidence':{'automated':str(campaign/'candidate/verification.json'),
              'manual':str(campaign/'candidate/manual-evidence-review.json') if manual.exists() else 'product/history/SOL_SPEED_AUDIT.md'}}


def report(root):
 reference=route(root,Path('runtime/goal-matched-9811958b01f5ef80'),'completed-reference')
 runs=[route(root,Path('runtime')/('goal-speed-'+identity),label) for label,identity in ITERATIONS
       if (root/'runtime'/('goal-speed-'+identity)/'candidate/manifest.json').exists()]
 for run in runs:
  if run.get('comparison_eligible'):
   run['speedup_vs_completed_reference']=reference['elapsed_seconds']/run['elapsed_seconds']
   run['threefold_elapsed_target_met']=run['elapsed_seconds']<=reference['elapsed_seconds']/3
 eligible=[r for r in runs if r.get('comparison_eligible') and r.get('manual_review') in {'passed','passed_with_annotation'}]
 best=min(eligible,key=lambda r:r['elapsed_seconds']) if eligible else None
 return {'schema_version':1,'model':'gpt-6.1-sol','reasoning_effort':'medium',
  'measurement':'Native per-thread maxima, summed only across distinct threads. Cached/uncached/output separate. Completed tool items include shell, image and file changes; actual model tool calls separate. Historical omitted file items normalized once.',
  'comparison':'Identical seven PDFs, trusted clock, empty independently seeded Odoo/company/configuration, frozen native addons/images, expected supported outcomes/artifacts and review coverage. Single inbound request, not three correspondence turns.',
  'required':{'invoices':4,'reconciliations':4,'drafts':6,'native_artifacts':30,'original_source_pages':7,'mechanical_pdf_pages':218,'actual_visual_previews':20},
  'exceptions_by_owner':['client: ambiguous fee retained unposted; affected VAT/year/comparatives need input','internal capability: annual developer XSD unavailable','professional review/external history: unverified; draft purpose, no external acts'],
  'reference':reference,'threefold_target_seconds':reference['elapsed_seconds']/3,'runs':runs,
  'best_validated_label':best['label'] if best else None,
  'limitations':'Best sample is not a general elapsed guarantee. Retain slower replications and failed attempts. Automated comparison eligibility still requires manual source/exception/coverage review; journal records early-run reviews.',
  'ineligible_baseline':{'commit':'2b44ab1','elapsed_seconds':1807.409,'reason':'Timed out with no valid completed final result; never counted as a performance baseline win'},
  'no_production_deployment':True}


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);parser.add_argument('--output',type=Path,required=True)
 args=parser.parse_args();value=report(args.root);args.output.write_text(json.dumps(value,indent=2)+'\n')
 print(json.dumps({'completed_runs':sum(r.get('comparison_eligible',False) for r in value['runs']),'best_validated_label':value['best_validated_label']}))

if __name__=='__main__':main()
