"""Fresh matched mock invoice preparation; explicit --run launches real models.

Same six original PDFs/native catalog/model/reasoning, independent source caches
and Codex sessions for skill, previous CLI and Sol alone. No live Odoo calls.
Gold checks run on host only and never enter the agent image/workspace.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import secrets
from types import SimpleNamespace

import jev_fast_iteration as fast
from jev_invoice_precision import audit


def prepare_packet(campaign, route, repeat, catalog):
    folder = fast.prepare_case(campaign, 'grandroute', catalog)
    job_path = folder / 'job/job.json'
    job = json.loads(job_path.read_text())
    selected = [a for a in job['message']['attachments'] if a['filename'][:2] in ('05', '07', '09', '10', '12', '14')]
    if len(selected) != 6: raise ValueError('Expected six distinct original fixture invoices')
    for attachment in job['message']['attachments']:
        if attachment not in selected: (folder / 'workspace' / attachment['stored_path']).unlink()
    job['message']['attachments'] = selected
    fast.save(job_path, job)
    selected_hashes = {a['sha256'] for a in selected}
    provenance = [a for a in json.loads((folder / 'sources.json').read_text()) if a['attachment_sha256'] in selected_hashes]
    fast.save(folder / 'sources.json', provenance)
    destination = campaign / f'{route}-{repeat}'
    folder.rename(destination)
    return destination


def summarize(campaign):
    rows = []
    for folder in sorted(campaign.iterdir()):
        if not folder.is_dir() or not (folder / 'job/round-1-report.json').exists(): continue
        report = json.loads((folder / 'job/round-1-report.json').read_text())
        precision = audit(folder)
        fast.save(folder / 'precision.json', precision)
        route, repeat = folder.name.rsplit('-', 1)
        rows.append({'route': route, 'repeat': int(repeat), 'elapsed_seconds': report['elapsed_seconds'],
            'exit_code': report['exit_code'], 'usage_complete': report['sol_usage']['usage_complete'],
            'sol_tokens': report['sol_usage']['known_usage'], 'tool_output_bytes': report['tool_output_bytes'],
            'initial_image_count': report.get('initial_image_count'),
            'image_views': report['sol_usage'].get('image_views'), 'specialist_commands': report['specialist_commands'],
            'precision_errors': precision['error_count'], 'states': dict(Counter(c['state'] for c in precision['checks'])),
            'precision': str((folder / 'precision.json').relative_to(campaign)),
            'source_fingerprints_unchanged': json.loads((folder / 'job/round-1-source-check.json').read_text())['unchanged_during_run']})
    value = {'token_scope': 'Sol only; Jev/Gemini excluded; specialist latency included',
        'boundary': 'Read-only mocked Odoo; preparation only, no native calculation or posting',
        'runs': rows, 'limits': ['Small stochastic sample; compare precision and unresolved work alongside efficiency.',
            'Fresh specialist caches per route; extraction/classification variability remains a confounder.',
            'Sol-alone draft JSON is the preparation output; specialists retain equivalent output in code.',
            'Audit covers bounded source literals, native selections and missing payment event, not full accounting correctness.']}
    fast.save(campaign / 'comparison.json', value)
    return value


def run(args):
    import docker
    client = docker.from_env()
    try: args.image = client.images.get(args.image).id
    finally: client.close()
    campaign = fast.ROOT / 'runtime' / ('jev-fast-' + secrets.token_hex(6))
    campaign.mkdir(mode=0o700)
    catalog = json.loads(args.catalog.read_text())
    for model, names in {'account.account': ['company_id', 'deprecated'], 'account.tax': ['company_id', 'active'],
                         'account.payment.term': ['active']}.items():
        if not catalog['models'][model]['rows'] or any(set(names) - set(row) for row in catalog['models'][model]['rows']):
            raise ValueError('Incomplete mock domain context for ' + model + '; use corrected retained catalog')
    tasks = [(route, repeat) for repeat in range(1, args.repeats + 1)
             for route in (args.routes if repeat % 2 else list(reversed(args.routes)))]
    inputs = []
    for route, repeat in tasks:
        folder = prepare_packet(campaign, route, repeat, catalog)
        inputs.append({'route': route, 'repeat': repeat,
            'source_hashes': [a['sha256'] for a in json.loads((folder / 'job/job.json').read_text())['message']['attachments']]})
    fast.save(campaign / 'matched-manifest.json', {'image': args.image, 'model': 'gpt-6.1-sol',
        'reasoning': 'medium', 'inputs': inputs, 'cold_caches': True, 'fault_injected': args.fault,
        'audit_source_sha256': hashlib.sha256(Path(__file__).with_name('jev_invoice_precision.py').read_bytes()).hexdigest(),
        'harness_source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    print(json.dumps({'campaign': str(campaign), 'tasks': tasks}), flush=True)
    for route, repeat in tasks:
        fast.run(SimpleNamespace(reuse=campaign, cases=[f'{route}-{repeat}'], image=args.image,
            skill_mode=route == 'skill', solo=route == 'solo', fault=args.fault, timeout=args.timeout))
        precision = audit(campaign / f'{route}-{repeat}')
        print(json.dumps({'route': route, 'repeat': repeat, 'precision_errors': precision['error_count'],
            'states': dict(Counter(row['state'] for row in precision['checks']))}), flush=True)
        summarize(campaign)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.add_argument('--catalog', type=Path, default=fast.ROOT / 'runtime/jev-fast-03da5ff744da/grandroute/catalog.json')
    parser.add_argument('--image', default='eisledger-specialist-agent:continuation-2')
    parser.add_argument('--routes', nargs='+', choices=['skill', 'cli', 'solo'], default=['skill', 'cli', 'solo'])
    parser.add_argument('--repeats', type=int, choices=range(1, 4), default=1)
    parser.add_argument('--timeout', type=int, default=600)
    parser.add_argument('--fault', action='store_true')
    run(parser.parse_args())
