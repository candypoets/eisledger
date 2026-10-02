"""Explicit Sol recovery/idempotency probe on a completed disposable GrandRoute run.

Resend one unchanged, already source-verified invoice. Lose the helper's native
read/association receipt response, then observe Sol status/resume. This does not
pretend to inject a new-invoice posting failure; that has a separate native probe.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from goal_parallel_workloads import stage_job, execute_stage, save
from goal_workload_observer import freeze_stage_evidence
from jev_specialist_smoke import sol_comparison

ROOT = Path(__file__).resolve().parents[1]


def verify(folder, stage):
    directory = folder / stage['job_directory']
    events = [json.loads(line) for line in (directory / 'codex-account-events.jsonl').read_text().splitlines()]
    commands = [e['item'] for e in events if e.get('type') == 'item.completed' and e.get('item', {}).get('type') == 'command_execution']
    status_verified = resume_completed = False
    for item in commands:
        for line in item.get('aggregated_output', '').splitlines():
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if not isinstance(value, dict):
                continue
            recovery = value.get('native_recovery', {})
            if 'eisledger-jev status ' in item['command']:
                status_verified |= recovery.get('state') == 'verified' and recovery.get('mutation_replayed') is False
            if 'eisledger-jev resume ' in item['command']:
                resume_completed |= value.get('state') == 'completed'
    before = json.loads((folder / 'job-02/after.json').read_text())
    after = json.loads((directory / 'after.json').read_text())
    usage = json.loads((directory / 'codex-rollout-usage.json').read_text())
    audit = json.loads((folder / 'workspace/internal' / stage['job_id'] / 'source-audit.json').read_text())
    checks = {
        'fault_triggered': (folder / 'workspace/internal/jev-specialists/fault-once.json').exists(),
        'sol_status_verified_without_replay': status_verified, 'sol_resume_completed': resume_completed,
        'same_native_invoice_ids': {m['id'] for m in before['moves']} == {m['id'] for m in after['moves']},
        'zero_sol_image_views': usage['image_views'] == 0,
        'delegated_audit_without_personal_page_claim': bool(audit['documents']) and all(
            not d['reviewed_pages'] and not d['unreviewed_pages'] and d.get('specialist_review') for d in audit['documents']),
    }
    if not all(checks.values()):
        raise AssertionError(checks)
    return checks


def run(campaign, timeout):
    campaign = campaign.resolve()
    if campaign.parent != ROOT / 'runtime' or not campaign.name.startswith('jev-invoices-'):
        raise ValueError('Use only this worktree\'s disposable invoice campaign')
    folder = campaign / 'grandroute/hybrid'
    manifest = json.loads((folder / 'manifest.json').read_text())
    if len(manifest['stages']) != 2 or any(s['status'] != 'execution_completed' for s in manifest['stages']):
        raise ValueError('Finish the original isolated invoice jobs before this sequential resend')
    if (folder / 'workspace/internal/jev-specialists/fault-once.json').exists():
        raise ValueError('This campaign has already used its fault probe')
    meta = json.loads((Path(manifest['state']) / 'manifest.json').read_text())
    if meta['purpose'] != 'fresh disposable goal tests':
        raise ValueError('Disposable test database required')
    fixture = json.loads((campaign / 'fixture.json').read_text())
    mail = json.loads(json.dumps(fixture['mails'][1]))
    mail['attachments'] = [a for a in mail['attachments'] if a['filename'] == '05_Facture_Achat_BMW_AutoStock.pdf']
    if len(mail['attachments']) != 1:
        raise ValueError('Exactly one original BMW purchase required')
    mail['subject'] = 'TEST / SIMULATION: unchanged invoice resend and recovery'
    mail['text'] = ('TEST / SIMULATION only. The attached BMW purchase ASL-2026-1187 is an unchanged '
                    'resend of a source already recorded and verified in this tenant ledger. Process it '
                    'through the available specialist CLI. Accept existing source-bound native evidence; '
                    'do not create another invoice or repeat verified accounting/source checks. The test '
                    'environment deliberately loses one helper native receipt response; follow documented '
                    'status/resume recovery if encountered. Complete the attributed source audit and a '
                    'draft reply acknowledging the resend. No other bookkeeping, reporting, email or '
                    'external operation is requested.')
    mail['body_sha256'] = hashlib.sha256(mail['text'].encode()).hexdigest()
    save(campaign / 'resend-fixture.json', mail)
    manifest['fault_recovery_probe'] = True
    save(folder / 'manifest.json', manifest)
    clock = json.loads((campaign / 'campaign.json').read_text())['clock']
    job, job_id, message_id = stage_job(folder, fixture, mail, 2, manifest, clock)
    stage = execute_stage(folder, meta, manifest, job, job_id, message_id, timeout)
    freeze_stage_evidence(folder, stage)
    save(campaign / 'resend-probe.json', {
        'kind': 'unchanged_original_receipt_response_loss', 'stage': stage,
        'checks': verify(folder, stage),
        'new_invoice_post_failure': False,
        'semantics': 'Receipt-response loss on an unchanged original resend; separate from new-invoice posting failure.'})
    save(campaign / 'sol-comparison.json', sol_comparison(campaign))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.add_argument('campaign', type=Path)
    parser.add_argument('--timeout', type=int, default=900)
    args = parser.parse_args()
    run(args.campaign, args.timeout)
