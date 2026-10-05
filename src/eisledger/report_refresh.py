"""Completion-time native report refresh; Sol owns applicability and readiness.

No amounts or obligations are inferred by the wrapper. Native settlement is
idempotent; supported exports use the existing document/download lane.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .accounting_workbench import MODEL, deliver_settlement
from .workbench_artifacts import private_path, save_private, settlement_brief


def refresh_reports(client, workspace: Path, job_id: str, result: dict) -> tuple[dict, list[dict]]:
    native = client.execute_kw(MODEL, 'settle', [], {'include_current': True})
    export_errors = []
    for report in native.get('reports', []):
        try:
            deliver_settlement(client, {'reports': [report]}, workspace)
        except (OSError, ValueError, RuntimeError) as exc:
            export_errors.append({'model': report['model'], 'record_id': report['record_id'],
                                  'reason': 'native_report_export_failed', 'detail': str(exc)[:1000]})
    native['export_errors'] = export_errors
    # Keep older immutable copies downloadable, but identify which copies were
    # observed in the latest native refresh without deriving financial status.
    from .vault import _write_atomic
    index = private_path(workspace, workspace / 'internal' / 'report-drafts-current.json')
    current = sorted({artifact['sha256'] for report in native.get('reports', [])
                      for artifact in report.get('working_artifacts', [])})
    _write_atomic(index, json.dumps({'artifact_sha256': current}, sort_keys=True).encode())
    index.chmod(0o600)
    payload = json.dumps(native, ensure_ascii=False, sort_keys=True, default=str).encode()
    checksum = hashlib.sha256(payload).hexdigest()
    destination = workspace / 'internal' / job_id / 'automatic-reports' / (checksum + '.json')
    destination = private_path(workspace, destination)
    if destination.exists():
        if json.loads(destination.read_bytes()) != native:
            raise ValueError('Previously retained automatic settlement changed')
        ref = {'path': str(destination.relative_to(workspace.resolve())),
               'sha256': hashlib.sha256(destination.read_bytes()).hexdigest()}
    else:
        ref = save_private(workspace, destination, native)
    issues = []
    for report in native.get('reports', []):
        kind = {'vat': 'tva_periodic', 'annual_vat': 'tva_annual', 'year_end': 'year_end'}[report['kind']]
        scope = report['scope']
        matches = [case for case in result.get('filing_preparations', []) if case.get('kind') == kind
                   and case.get('date_from') == scope['period_start']
                   and case.get('date_to') == scope['period_end']]
        if len(matches) != 1:
            issues.append({'location': ['filing_preparations', kind, scope['period_start'], scope['period_end']],
                'message': 'Automatically refreshed native draft needs one exact scoped assessment. '
                           'Assess applicability, partial work and blockers from retained evidence; '
                           'do not invent completeness or file a nil return.', 'settlement': ref})
        elif matches[0].get('state') == 'prepared' and (
                report.get('blockers') or not report.get('version_id')):
            issues.append({'location': ['filing_preparations', kind, scope['period_start'], scope['period_end']],
                'message': 'Fresh native settlement remains blocked or lacks a filing version; '
                           'retain the draft and honest unresolved readiness.', 'settlement': ref})
        elif matches[0].get('state') == 'prepared':
            declared = {artifact.get('sha256') for artifact in matches[0].get('artifacts', [])}
            if any(artifact['sha256'] not in declared for artifact in report.get('delivered_artifacts', [])):
                issues.append({'location': ['filing_preparations', kind, scope['period_start'], scope['period_end']],
                    'message': 'Prepared assessment must register the freshly exported native artifacts.',
                    'settlement': ref})
    state = 'partial' if export_errors else 'blocked' if native.get('blockers') else 'refreshed'
    return {'state': state, 'settlement': ref,
            **settlement_brief(native), 'export_errors': export_errors}, issues
