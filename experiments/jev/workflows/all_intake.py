"""External Jev lab orchestration. No acceptance runner, jobs, mail or deployment.

Only stage-local inputs are released. This is document routing coverage, not a
claim that all full-year accounting operations have been implemented or accepted.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from scenarios import PACK, SCENARIOS, release_stage

ROOT = Path(__file__).resolve().parents[3]
LAB = ROOT / 'experiments/jev'
MANIFEST = LAB / 'runs/branching-write-tenant.json'
PYTHON = '/root/code/eisledger/.venv/bin/python'


def main():
    out = Path(sys.argv[1]).resolve()
    prior = Path(sys.argv[2]).resolve()
    limits = json.loads(Path(sys.argv[3]).read_text())
    out.mkdir(mode=0o700)
    summary = {'scope': 'stage-isolated actual-Jev document routing, not full-year accounting acceptance', 'stages': []}
    for scenario in SCENARIOS:
        run = out / scenario
        run.mkdir()
        manifest = json.loads((PACK / scenario / 'manifest.json').read_text())
        if MANIFEST.exists():
            previous = json.loads(MANIFEST.read_text())
            if previous.get('phase') != 'deleted':
                raise ValueError('Existing lab tenant must be reconciled/cleaned before provisioning')
            MANIFEST.rename(run / 'previous-deleted-lifecycle.json')
        subprocess.run([PYTHON, str(LAB / 'branching/disposable_tenant.py'), 'create', manifest['company']], check=True, cwd=ROOT)
        previous_stage = None
        try:
            for index in range(len(manifest['stages'])):
                stage = release_stage(scenario, index)
                for document in stage['documents']:
                    path = Path(document['path'])
                    if path.suffix.lower() == '.pdf':
                        extracted = subprocess.run(['pdftotext', '-layout', str(path), '-'], capture_output=True, check=True).stdout.decode()
                        document['extraction'] = 'embedded PDF text; no new OCR engine available on host'
                    else:
                        extracted = path.read_text()
                        document['extraction'] = 'original textual source'
                    document['text'] = extracted
                    document['textSha256'] = hashlib.sha256(extracted.encode()).hexdigest()
                input_path = run / f'stage-{index}-inputs.json'
                input_path.write_text(json.dumps(stage, indent=2) + '\n')
                stage_out = run / f'stage-{index}'
                config = {'manifest': str(MANIFEST), 'stage': str(input_path), 'priorReport': str(prior),
                          'out': str(stage_out), 'previousStage': str(previous_stage) if previous_stage else None,
                          'maxTotalCalls': limits['maxTotalCalls'], 'maxTotalReserved': limits['maxTotalReserved']}
                config_path = run / f'stage-{index}-config.json'
                config_path.write_text(json.dumps(config, indent=2) + '\n')
                subprocess.run(['node', str(LAB / 'workflows/intake_live.mjs'), str(config_path)], check=True, cwd=ROOT)
                prior = previous_stage = stage_out / 'report.json'
                report = json.loads(prior.read_text())
                summary['stages'].append({'scenario': scenario, 'index': index, 'report': str(prior), 'status': report['result']['status']})
                summary['latestBudgetReport'] = str(prior)
                (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
                if report.get('failure') or report['budget']['stopped']:
                    raise RuntimeError('Stopped on model/dispatch/context failure; evidence retained')
        finally:
            subprocess.run([PYTHON, str(LAB / 'branching/disposable_tenant.py'), 'cleanup'], check=True, cwd=ROOT)
            (run / 'tenant-lifecycle-final.json').write_bytes(MANIFEST.read_bytes())


if __name__ == '__main__':
    main()
