"""Read-only native telemetry observer for disposable accounting workers.

Older reference runtimes delete private native sessions at completion. Observe
only metadata while they run; no prompts, outputs, auth, accounting or RPC writes.
Never restart a worker to repair a missing observation.
"""
import argparse
import inspect
import json
import hashlib
from pathlib import Path
import time

import docker
from eisledger.codex_usage import rollout_summary
from goal_matched_benchmark import ROOT
from goal_parallel_workloads import save


def freeze_stage_evidence(folder,stage):
    """Freeze only bytes matching the completed stage's observed manifest.

    Lost/changed old files stay failed; never reconstruct an original from claims.
    This is outside the writable worker mount and changes no accounting inputs.
    """
    job=folder/stage['job_directory'];index=job/'frozen-evidence/index.json'
    if index.exists():return
    hashes=job/'evidence-hashes.json'
    if not hashes.exists():return
    copied,missing=[],[]
    for relative,digest in json.loads(hashes.read_text()).items():
        source=folder/'workspace'/relative
        if not source.is_file() or source.is_symlink():
            missing.append({'path':relative,'sha256':digest,'reason':'missing_or_symlink'});continue
        raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:
            missing.append({'path':relative,'sha256':digest,'reason':'changed_since_stage_completion'});continue
        target=job/'frozen-evidence'/relative
        target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        target.write_bytes(raw);target.chmod(0o600)
        copied.append({'path':relative,'sha256':digest})
    save(index,{'copied':copied,'missing_or_changed':missing,
                'frozen_at':time.time(),'worker_inputs_changed':False})


def freeze_completed(campaign):
    campaign=campaign.resolve()
    if not campaign.is_relative_to(ROOT/'runtime'):raise ValueError('Only goal-owned campaign')
    while True:
        report=json.loads((campaign/'campaign.json').read_text())
        for path in campaign.glob('*/*/manifest.json'):
            manifest=json.loads(path.read_text())
            for stage in manifest['stages']:
                if stage['status']!='running':freeze_stage_evidence(path.parent,stage)
        if report['status']!='running':break
        time.sleep(5)


def observe(campaign):
    campaign=campaign.resolve()
    if not campaign.is_relative_to(ROOT/'runtime'):
        raise ValueError('Only goal-owned campaign telemetry permitted')
    script='import json\nfrom pathlib import Path\nFIELDS=("input_tokens","cached_input_tokens","output_tokens")\n'+inspect.getsource(rollout_summary)
    script+='\npaths=[p for d in Path("/tmp").glob("eisledger-codex-*") for p in (d/"sessions").rglob("*.jsonl")]\nprint(json.dumps(rollout_summary(paths)))\n'
    client=docker.from_env()
    while True:
        report=json.loads((campaign/'campaign.json').read_text())
        active=0
        for path in campaign.glob('*/*/manifest.json'):
            manifest=json.loads(path.read_text())
            for stage in manifest['stages']:
                if stage['status']!='running':continue
                active+=1
                container=client.containers.get(stage['container']);container.reload()
                if (container.status!='running' or
                    container.labels.get('com.eisledger.job')!=stage['job_id'] or
                    container.labels.get('com.eisledger.role')!='agent-job' or
                    not container.labels.get('eisledger.goal.disposable')):continue
                response=container.exec_run(['python','-c',script])
                if response.exit_code!=0:continue
                value=json.loads(response.output)
                if value['usage_observed']:
                    save(path.parent/stage['job_directory']/'codex-observer-usage.json',
                         value|{'observed_at':time.time(),'source':'read-only native session metadata observer',
                                'completion_source':'workflow and CLI, not this observation'})
        if report['status']!='running' and not active:break
        time.sleep(10)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign',type=Path)
    parser.add_argument('--freeze-completed',action='store_true')
    args=parser.parse_args()
    (freeze_completed if args.freeze_completed else observe)(args.campaign)
