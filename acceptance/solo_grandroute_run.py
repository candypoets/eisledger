"""Prefix or full solo GrandRoute against a retained run, in a fresh ledger.

Explicit --run enables dedicated native integration provisioning. No existing
database is cloned, no deployment/email/external act occurs, and no prior model
decisions are given to the new operator. Worker inputs/code remain frozen.
"""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import time

import docker

from goal_matched_benchmark import ROOT, freeze
from goal_parallel_workloads import checked_sources, route_run, save, route_usage
from goal_workload_verify import ledger_projection, reconciliation_projection


def read(path):
    return json.loads(Path(path).read_text())


def tree_hashes(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob('*')) if path.is_file() and '__pycache__' not in path.parts}


def measure(folder, stage_limit=None):
    manifest = read(folder / 'manifest.json')
    stages = manifest['stages'][:stage_limit]
    usage = route_usage(folder, stages)
    last = folder / stages[-1]['job_directory'] if stages else None
    native = read(last / 'after.json') if last and (last / 'after.json').exists() else {}
    audit = read(last / 'evidence-audit.json') if last and (last / 'evidence-audit.json').exists() else {}
    return {'status': 'execution_completed' if stages and all(stage['status'] == 'execution_completed' for stage in stages) else 'failed_incomplete',
        'processing_elapsed_seconds': round(sum(stage.get('elapsed_seconds', 0) for stage in stages), 3),
        'usage': usage, 'stages': [{key: stage.get(key) for key in
            ['index', 'status', 'elapsed_seconds', 'exit_code', 'job_directory']} for stage in stages],
        'ledger': ledger_projection(native), 'reconciliation': reconciliation_projection(native, native.get('partials')),
        'bank_rows': len(native.get('bank', [])), 'native_versions': len(native.get('versions', [])),
        'draft_counts': {key: len(native[key]) if isinstance(native.get(key), list) else None
                         for key in ['vat', 'annual', 'annual_vat']},
        'mechanical_errors': audit.get('errors'), 'unresolved_gates': audit.get('unresolved_gates'),
        'quality_certified': False, 'speedup_claim': None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.add_argument('--reference-campaign', type=Path, required=True)
    parser.add_argument('--reference-route', choices=['reference', 'candidate'], default='candidate')
    parser.add_argument('--timeout-seconds', type=int, default=5400)
    parser.add_argument('--allow-native-addon-change', action='store_true', help='Explicit diagnostic with current addons; comparison is not an isolated interface speed claim')
    parser.add_argument('--max-stages', type=int, help='Stop after this admitted prefix; later emails are never dispatched')
    args = parser.parse_args()
    if not 60 <= args.timeout_seconds <= 7200:
        parser.error('Timeout must be 60..7200 seconds')
    reference = args.reference_campaign.resolve()
    folder = reference / 'grandroute' / args.reference_route
    prior = read(folder / 'manifest.json')
    prior_campaign = read(reference / 'campaign.json')
    if prior['status'] != 'execution_completed' or not prior['stages']:
        raise ValueError('Retained reference must have completed every admitted stage')
    fixture = read(reference / 'sources/grandroute.json')
    if fixture['scenario'] != 'grandroute' or fixture['simulation_mode'] is not True:
        raise ValueError('Explicit GrandRoute simulation fixture required')
    unhashed = {key: value for key, value in fixture.items() if key != 'fixture_sha256'}
    digest = hashlib.sha256(json.dumps(unhashed, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if digest != fixture['fixture_sha256'] or digest != prior['fixture_sha256']:
        raise ValueError('Retained fixture hash mismatch')
    selected_count = args.max_stages or len(fixture['mails'])
    if selected_count > len(prior['stages']):
        raise ValueError('Retained reference must cover every selected stage')
    if args.max_stages is not None and not 1 <= args.max_stages <= len(fixture['mails']):
        parser.error('Stage prefix must be within the retained fixture')
    for mail in fixture['mails']:
        checked_sources(mail)
    campaign = ROOT / 'runtime' / ('solo-grandroute-' + secrets.token_hex(8))
    campaign.mkdir(parents=True, mode=0o700)
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    freeze(commit, campaign / 'candidate-source')
    addons = Path(prior['addon_root']) / 'odoo_addons'
    old_addons = tree_hashes(addons)
    new_addons = tree_hashes(campaign / 'candidate-source/odoo_addons')
    addons_identical = old_addons == new_addons
    if not addons_identical and not args.allow_native_addon_change:
        raise ValueError('Native addons differ from the retained reference; use a new matched reference')
    client = docker.from_env()
    try:
        image = client.images.get(prior['agent_image']).id
    finally:
        client.close()
    if image != prior['agent_image'] or prior['model'] != 'gpt-6.1-sol' or prior['reasoning_effort'] != 'medium':
        raise ValueError('Retained image/model/profile must match the intended solo run')
    baseline = measure(folder, args.max_stages)
    save(campaign / 'sources/grandroute.json', fixture)
    selected_fixture = {**fixture, 'mails': fixture['mails'][:args.max_stages]}
    save(campaign / 'reference-measurement.json', baseline)
    report = {'schema_version': 1, 'status': 'running', 'candidate': commit,
        'reference': prior_campaign[args.reference_route], 'reference_campaign': str(reference),
        'reference_route': args.reference_route, 'agent_image': image, 'clock': prior_campaign['clock'],
        'model': prior['model'], 'reasoning_effort': prior['reasoning_effort'],
        'source_fixture_hashes': {'grandroute': digest}, 'workers': 1,
        'native_addons_identical': addons_identical,
        'native_addon_changes': sorted(key for key in set(old_addons) | set(new_addons) if old_addons.get(key) != new_addons.get(key)), 'timeout_seconds': args.timeout_seconds,
        'reference_files': {str(path.relative_to(reference)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [reference / 'campaign.json', reference / 'sources/grandroute.json',
                         folder / 'manifest.json', folder / 'before.json']},
        'stage_attachment_counts': [len(mail['attachments']) for mail in selected_fixture['mails']],
        'unique_documents': len({item['sha256'] for mail in selected_fixture['mails'] for item in mail['attachments']}),
        'admission_scope': 'selected prefix' if args.max_stages else 'full workload',
        'selected_stage_count': len(selected_fixture['mails']), 'full_fixture_stage_count': len(fixture['mails']),
        'boundary': 'Dedicated fresh disposable native Odoo, real solo Sol, no deployment or external actions',
        'comparison_limit': 'One new run versus a retained historical run; shared load and stochastic variation remain. Equivalent supported work requires source/native semantic review.' + (' Native addons changed; this is an end-to-end diagnostic, not an isolated interface comparison.' if not addons_identical else ''),
        'equivalent_work_verified': False, 'started_at': time.time()}
    save(campaign / 'campaign.json', report)
    print(json.dumps({'campaign': str(campaign), 'state': 'admitted',
        'stage_count': len(selected_fixture['mails']), 'unique_documents': report['unique_documents']}), flush=True)
    try:
        route_run(campaign, selected_fixture, 'candidate', campaign / 'candidate-source', campaign / 'candidate-source',
                  image, prior_campaign['clock'], args.timeout_seconds,
                  {'grandroute': read(folder / 'before.json')}, effort=prior['reasoning_effort'])
        starting_match = campaign / 'grandroute/candidate/starting-state-match.json'
        if starting_match.exists():
            save(starting_match, {**read(starting_match), 'same_native_addons': addons_identical})
        candidate = measure(campaign / 'grandroute/candidate')
        from solo_first_email_assertions import assess
        assertions = assess(campaign)
        save(campaign / 'first-document-assertions.json', assertions)
        save(campaign / 'comparison.json', {'reference': baseline, 'candidate': candidate,
            'equivalent_work_verified': False, 'speedup_claim': None,
            'limits': report['comparison_limit']})
        report['status'] = 'execution_finished_audit_required'
        report['first_document_assertions_passed'] = assertions['assertions_passed']
    except Exception as error:
        report.update(status='controller_failed', error_type=type(error).__name__,
            recovery='Inspect retained private native/worker evidence; do not replay uncertain mutations.')
        import traceback
        from eisledger.odoo import sanitized_bootstrap_diagnostic
        _, diagnostic = sanitized_bootstrap_diagnostic(traceback.format_exc().encode())
        save(campaign / 'controller-error.json', {'type': type(error).__name__, 'diagnostic': diagnostic})
    finally:
        report['finished_at'] = time.time()
        save(campaign / 'campaign.json', report)
    print(json.dumps({'campaign': str(campaign), 'status': report['status']}), flush=True)
    if report['status'] == 'controller_failed':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
