"""Explicit paid Sol/GrandRoute invoice smoke test on fresh disposable ledgers.

Retains original document bytes and onboarding correspondence. The second email
is a clearly labelled, narrower test request. No historic ledger decisions are
supplied. Both profiles use the same source snapshot/image/model/addons/clock.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time

from eisledger.filing_preparation import preparation_context
from goal_matched_benchmark import ROOT, freeze
from goal_parallel_workloads import initialize_route, stage_job, execute_stage, save
from goal_workload_fixtures import load_workload

SELECTED = {'02_Extrait_RCS.pdf', '19_Certificat_Identification_TVA.pdf',
            '05_Facture_Achat_BMW_AutoStock.pdf', '14_Facture_Vente_BMW_B2B.pdf'}
REQUEST = '''This is a focused TEST / SIMULATION bookkeeping request using original GrandRoute source documents.
Record and post the supported BMW purchase invoice and BMW sale invoice attached here. Use the company registration and VAT certificate as supporting company evidence. Keep source identifiers and original documents, verify Odoo outcomes, and finish the attributed source-to-record audit and one consolidated draft reply. Complete supported work and record precise exceptions for anything blocked. This request is limited to these two invoices and their supporting company documents; no bank import, settlement, payroll or filing/report preparation is requested. Do not request documents unrelated to this scope. Odoo owns all accounting calculations. No external email, filing, submission or payment authority is granted.'''


def provider_usage(workspace):
    """Count actual response attempts once, including failed/unknown dispatches."""
    records = []
    root = workspace / 'internal/jev-specialists'
    for path in root.glob('*/provider/invocation-*/*-request.json'):
        response = path.with_name(path.name.replace('-request.json', '-response.json'))
        value = json.loads(response.read_text()) if response.exists() else {}
        usage = value.get('usage', {})
        records.append({'provider': 'jev', 'request': str(path.relative_to(workspace)),
                        'model': value.get('model'), 'input_tokens': usage.get('inputTokens'),
                        'output_tokens': usage.get('outputTokens')})
    for path in root.glob('*/extraction/attempt-*/provider-response-*.json'):
        value = json.loads(path.read_text())
        usage = value.get('usage', {}) or {}
        records.append({'provider': 'gemini', 'response': str(path.relative_to(workspace)),
                        'model': value.get('model'), 'input_tokens': usage.get('prompt_tokens'),
                        'output_tokens': usage.get('completion_tokens'),
                        'cached_input_tokens': usage.get('prompt_tokens_details', {}).get('cached_tokens')})
    return {'attempts': records, 'unknown_attempts': sum(
        any(type(r.get(f)) is not int for f in ('input_tokens', 'output_tokens')) for r in records),
        'known_input_tokens': sum(r.get('input_tokens') or 0 for r in records),
        'known_output_tokens': sum(r.get('output_tokens') or 0 for r in records)}


def sol_comparison(campaign):
    """Sol-only token metrics; native outcomes are evidence, not equivalence."""
    rows = []
    for path in sorted(campaign.glob('grandroute/*/manifest.json')):
        manifest = json.loads(path.read_text())
        for stage in manifest['stages']:
            directory = path.parent / stage['job_directory']
            profile = directory / 'trace-profile.json'
            after = directory / 'after.json'
            usage = json.loads(profile.read_text()).get('usage', {}) if profile.exists() else {}
            native = json.loads(after.read_text()) if after.exists() else {}
            rows.append({'route': manifest['route'], 'stage': stage['index'],
                         'status': stage['status'], 'elapsed_seconds': stage.get('elapsed_seconds'),
                         'sol_tokens': usage.get('known_usage'), 'usage_complete': usage.get('usage_complete', False),
                         'invoices': [{k: m.get(k) for k in ('ref', 'state', 'amount_untaxed', 'amount_tax', 'amount_total')}
                                      for m in native.get('moves', []) if m.get('move_type') in
                                      {'in_invoice', 'out_invoice', 'in_refund', 'out_refund'}]})
    return {'token_scope': 'Sol only; Jev and Gemini excluded',
            'latency_scope': 'Total stage elapsed time including specialists', 'stages': rows,
            'equivalence': 'Compare source evidence, account/tax treatments and precise exceptions before judging efficiency; counts alone are insufficient.'}


def run(routes, image, timeout, fault, scope='bmw'):
    import docker
    docker_client = docker.from_env()
    try:
        image_id = docker_client.images.get(image).id
    finally:
        docker_client.close()
    campaign = ROOT / 'runtime' / ('jev-invoices-' + secrets.token_hex(6))
    campaign.mkdir(parents=True, mode=0o700)
    original = load_workload('grandroute')
    original['fixture_sha256'] = hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest()
    save(campaign / 'original-fixture.json', original)
    fixture = json.loads(json.dumps(original))
    fixture['mails'] = fixture['mails'][:2]
    second = fixture['mails'][1]
    selected = SELECTED | ({'03_Facture_Achat_Immeuble_Showroom.pdf',
                            '04_Facture_Notaire_Frais_Droits_Enregistrement.pdf'} if scope == 'packet' else set())
    second['attachments'] = [a for a in second['attachments'] if a['filename'] in selected]
    assert len(second['attachments']) == len(selected)
    request = REQUEST if scope == 'bmw' else REQUEST.replace(
        'the supported BMW purchase invoice and BMW sale invoice',
        'all supported vehicle purchase/sale, showroom purchase and notary invoices').replace(
        'these two invoices and their supporting company documents',
        'these four invoices and their supporting company documents')
    second['text'] = request
    second['body_sha256'] = hashlib.sha256(request.encode()).hexdigest()
    fixture['parent_fixture_sha256'] = original['fixture_sha256']
    fixture['fixture_sha256'] = hashlib.sha256(json.dumps(fixture, sort_keys=True).encode()).hexdigest()
    save(campaign / 'fixture.json', fixture)
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    sources = campaign / 'source'
    freeze(commit, sources)
    clock = preparation_context()
    save(campaign / 'campaign.json', {'source_commit': commit, 'image_tag': image, 'image': image_id,
        'clock': clock, 'routes': routes, 'scope': scope + ' original invoices and company evidence',
        'hybrid_lost_response_probe': fault, 'efficiency_equivalence': 'requires source-semantic review',
        'efficiency_tokens': 'Sol input, cached input and output only; specialist usage excluded',
        'efficiency_latency': 'total elapsed time including specialists'})
    key_files = {}
    if 'hybrid' in routes:
        keys = campaign / 'provider-keys'; keys.mkdir(mode=0o700)
        for kind, original_path in [('typesafe', '/root/.config/eisledger-lab/typesafe.key'),
                                    ('openrouter', '/srv/eisledger-jeff/config/openrouter.key')]:
            path = keys / (kind + '.key')
            shutil.copyfile(original_path, path)
            path.chmod(0o600); os.chown(path, 10001, 10001)
            key_files[kind] = str(path)
        os.chown(keys, 10001, 10001)
    print(json.dumps({'campaign': str(campaign)}), flush=True)
    for route in routes:
        folder, meta, manifest = initialize_route(campaign, fixture, route, sources, sources, image_id)
        manifest.update(specialist_tools=route == 'hybrid', provider_key_files=key_files,
                        fault_recovery_probe=fault and route == 'hybrid')
        save(folder / 'manifest.json', manifest)
        for i, mail in enumerate(fixture['mails']):
            job, job_id, message_id = stage_job(folder, fixture, mail, i, manifest, clock)
            stage = execute_stage(folder, meta, manifest, job, job_id, message_id, timeout)
            save(folder / 'provider-usage.json', provider_usage(folder / 'workspace'))
            from goal_workload_observer import freeze_stage_evidence
            freeze_stage_evidence(folder, stage)
            if stage['status'] != 'execution_completed':
                break
    save(campaign / 'sol-comparison.json', sol_comparison(campaign))
    save(campaign / 'execution-finished.json', {'finished_at': time.time(),
        'next': 'Inspect actual Sol tool/recovery trace, source-native outcomes and Sol-only token efficiency; specialist usage is diagnostic.'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.add_argument('--routes', nargs='+', choices=['hybrid', 'solo'], default=['hybrid', 'solo'])
    parser.add_argument('--image', default='eisledger-specialist-agent:rewrite-4')
    parser.add_argument('--scope', choices=['bmw', 'packet'], default='bmw')
    parser.add_argument('--timeout', type=int, default=1200)
    parser.add_argument('--fault', action='store_true', help='Lose one hybrid tool response after native commit')
    args = parser.parse_args()
    run(args.routes, args.image, args.timeout, args.fault, args.scope)
