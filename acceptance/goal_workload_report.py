"""Private matched workload receipt summary; no accounting calculations or wins inferred.

Native observers fill missing tool metadata without summing cumulative snapshots.
This records performance observations, not semantic accounting certification.
"""
import argparse
import hashlib
import json
from pathlib import Path

from eisledger.codex_usage import summarize, FIELDS
from goal_matched_benchmark import ROOT
from goal_parallel_workloads import save


def native_phase_profiles(job):
    from goal_trace_timing import profile
    traces = sorted((job / 'benchmark-native-traces').glob('*.jsonl'))
    observations = []
    for trace in traces[:100]:
        observation = {'path': str(trace.relative_to(job))}
        try:
            if trace.is_symlink() or not trace.is_file():
                raise ValueError('Native trace is not a regular retained file')
            with trace.open('rb') as source:
                before = hashlib.file_digest(source, 'sha256').hexdigest()
            value = profile(trace)
            with trace.open('rb') as source:
                after = hashlib.file_digest(source, 'sha256').hexdigest()
            if before != after:
                raise ValueError('Native trace changed during profiling')
            observation.update(sha256=before, profile=value)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            observation.update(profile={'complete': False, 'task_wall_seconds': None,
                'unattributed_seconds': None, 'errors': [{'reason': 'retained_native_trace_unavailable_or_invalid',
                                                        'error_type': type(error).__name__}]})
        observations.append(observation)
    return {'available': bool(traces), 'trace_count': len(traces),
        'has_more': len(traces) > 100, 'profiles': observations,
        'complete': bool(traces) and len(traces) <= 100 and all(row['profile']['complete'] for row in observations),
        'limits': 'Per-trace actual tool/compaction intervals only; no overlapping traces summed. Canonical usage and accounting elapsed are unchanged; residual time is unattributed and source review is not inferred.'}


def stage_summary(folder,stage):
    job=folder/stage['job_directory'];events=job/'codex-events.jsonl'
    native=job/'codex-rollout-usage.json'
    observed=job/'codex-observer-usage.json'
    counter=json.loads(native.read_text()) if native.exists() else json.loads(observed.read_text()) if observed.exists() else None
    usage=summarize([events],rollout_counters=counter) if events.exists() else {'usage_complete':False,'threads':{}}
    counters_complete=bool(native.exists() and counter and counter.get('usage_observed'))
    if counter and not counters_complete:
        # An observer may miss the worker's final interval; retain observed lower
        # bounds without replacing the complete CLI shell/file counters.
        cli=summarize([events]) if events.exists() else {}
        for name in ('shell_calls','file_change_calls','tool_calls'):
            if name in cli:usage[name]=max(cli[name],usage.get(name,0))
        usage['native_tool_counters_complete']=False
    result_path = job/'codex-final.json'
    if (job/'claude-events.jsonl').exists():
        from eisledger.claude_workflow import usage_summary, command_records
        rows=[json.loads(line) for line in (job/'claude-events.jsonl').read_text().splitlines()]
        usage=usage_summary([r for r in rows if r.get('type')=='result'])
        commands=command_records(job/'claude-events.jsonl')
        tool_ids={b['id']:b for r in rows for b in r.get('message',{}).get('content',[])
                  if isinstance(b,dict) and b.get('type')=='tool_use'}
        usage.update(shell_calls=len(commands), tool_calls=len(tool_ids), model_tool_calls=len(tool_ids),
                     file_change_calls=sum(b.get('name') in {'Write','Edit','NotebookEdit'} for b in tool_ids.values()))
        counters_complete=usage['usage_complete']
        counter={'usage_observed':True}
        result_path=job/'claude-final.json'
    after=json.loads((job/'after.json').read_text()) if (job/'after.json').exists() else {}
    audit=json.loads((job/'evidence-audit.json').read_text()) if (job/'evidence-audit.json').exists() else {}
    frozen=json.loads((job/'frozen-evidence/index.json').read_text()) if (job/'frozen-evidence/index.json').exists() else None
    calls=json.loads((job/'call-summary.json').read_text()) if (job/'call-summary.json').exists() else []
    result=json.loads(result_path.read_text()) if result_path.exists() else {}
    from goal_workload_verify import ledger_projection,reconciliation_projection
    ledger=ledger_projection(after);reconciliations=reconciliation_projection(after,after.get('partials'))
    return {'stage':stage['index'],'job_id':stage['job_id'],'status':stage['status'],
        'elapsed_seconds':stage.get('elapsed_seconds'),'usage':usage,
        'native_tool_metadata_available':bool(counter and counter.get('usage_observed')),
        'native_tool_metadata_complete':counters_complete,
        'native_model_tool_calls':usage.get('model_tool_calls'),
        'native_phase_timing': native_phase_profiles(job),
        'tool_measurement_limit':'Complete retained native counters' if counters_complete else
            'CLI items retained; observer native counters are lower bounds.' if counter else
            'CLI completed-item counters retained; native image/model-call counters unknown, never zero.',
        'native_rpc_calls':sum(c['rpc_started'] for c in calls),
        'ledger':ledger,'reconciliation':reconciliations,
        'draft_counts':{k:len(after[k]) if isinstance(after.get(k),list) else None
                        for k in ['vat','annual_vat','annual']},
        'draft_count_limits':{k:after.get(k) for k in ['vat','annual_vat','annual']
                             if not isinstance(after.get(k),list)},
        'registered_artifacts':sum(len(c.get('artifacts',[])) for c in result.get('filing_preparations',[])),
        'native_version_count':len(after.get('versions',[])),
        'exceptions_by_owner':audit.get('exceptions_by_owner',{}),
        'preparation_blockers':audit.get('preparation_blockers',[]),
        'mechanical_audit_errors':audit.get('errors',[]),'unresolved_gates':audit.get('unresolved_gates',[]),
        'frozen_evidence':{'available':frozen is not None,'copied_count':len(frozen['copied']) if frozen else None,
            'missing_or_changed':frozen.get('missing_or_changed') if frozen else None},
        'evidence_directory':str(job.relative_to(ROOT)),
        'result_sha256':hashlib.sha256(result_path.read_bytes()).hexdigest() if result else None}


def route_summary(folder):
    manifest=json.loads((folder/'manifest.json').read_text())
    stages=[stage_summary(folder,s) for s in manifest['stages'] if s['status']!='running']
    threads={}
    for stage in stages:
        for key,usage in stage['usage'].get('threads',{}).items():
            current=threads.setdefault(key,{f:0 for f in FIELDS})
            for field in FIELDS:current[field]=max(current[field],usage[field])
    totals={f:sum(row[f] for row in threads.values()) for f in FIELDS}
    totals['uncached_input_tokens']=totals['input_tokens']-totals['cached_input_tokens']
    counters=['shell_calls','file_change_calls','tool_calls','image_views','model_tool_calls']
    return {'scenario':manifest['scenario'],'route':manifest['route'],'status':manifest['status'],
        'model':manifest['model'],'reasoning_effort':manifest['reasoning_effort'],
        'agent_image':manifest['agent_image'],'source_root':manifest['source_root'],
        'fixture_sha256':manifest['fixture_sha256'],
        'processing_elapsed_seconds':sum(s.get('elapsed_seconds') or 0 for s in stages),
        'thread_max_tokens':totals,'thread_count':len(threads),
        'usage_complete':bool(stages) and manifest['status']=='execution_completed' and
            all(s['usage'].get('usage_complete') for s in stages),
        'tool_counters':{field:sum(s['usage'][field] for s in stages) if stages and
            all(field in s['usage'] and (field not in {'image_views','model_tool_calls'} or
                s['native_tool_metadata_complete']) for s in stages) else None for field in counters},
        'observed_native_tool_lower_bounds':{field:sum(s['usage'].get(field,0) for s in stages)
            for field in ('image_views','model_tool_calls')},
        'native_rpc_calls':sum(s['native_rpc_calls'] for s in stages),
        'starting_state_sha256':hashlib.sha256((folder/'before.json').read_bytes()).hexdigest(),
        'stages':stages,'equivalent_work_verified':False,'speedup_claim':None,
        'reason':'Hash-bound source/native/period/readiness/exception semantic review is required; counts and controller success cannot establish completion.'}


def report(campaign):
    campaign=campaign.resolve()
    if not campaign.is_relative_to(ROOT/'runtime'):raise ValueError('Only goal-owned private campaigns')
    meta=json.loads((campaign/'campaign.json').read_text());rows=[]
    for name in meta['source_fixture_hashes']:
        routes={route:route_summary(campaign/name/route) for route in ['reference','candidate']
                if (campaign/name/route/'manifest.json').exists()}
        rows.append({'scenario':name,'routes':routes,'identical_starting_state':
                     len(routes)==2 and routes['reference']['starting_state_sha256']==routes['candidate']['starting_state_sha256'],
                     'equivalent_work_verified':False,'speedup_claim':None})
    return {'schema_version':1,'campaign':str(campaign.relative_to(ROOT)),
        'reference':meta['reference'],'candidate':meta['candidate'],'concurrency':meta['workers'],
        'status':meta['status'],'scenarios':rows,'production_deployed':False,
        'independent_accounting_calculations':False,'equivalent_work_verified':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign',type=Path)
    args=parser.parse_args();value=report(args.campaign)
    save(args.campaign/'measurement-summary.json',value)
    for row in value['scenarios']:
        print(json.dumps({'scenario':row['scenario'],'routes':{name:{
            'status':route['status'],'elapsed_seconds':route['processing_elapsed_seconds'],
            'tokens':route['thread_max_tokens']} for name,route in row['routes'].items()},
            'equivalent_work_verified':False}))
