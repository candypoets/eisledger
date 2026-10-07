"""Post-model native report calculation and unchanged artifact delivery.

No amounts or obligations are inferred by the wrapper. Native settlement is
idempotent; supported exports use the existing document/download lane.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .accounting_workbench import MODEL, deliver_settlement_partial
from .workbench_artifacts import private_path, save_private, settlement_brief, artifact_bytes
from .contracts import CHECKS, Preparation


def draft_preparations(native, workspace, evidence):
    """Publish native observations, never assert accounting completeness/review."""
    cases = []
    for report in native.get('reports', []):
        scope = report['scope']
        artifacts = []
        working = report.get('working_artifacts', [])
        for artifact in [*report.get('delivered_artifacts', []), *working]:
            ref, _ = artifact_bytes(workspace, artifact)
            pdf, xml = ref.path.endswith('.pdf'), ref.path.endswith('.xml')
            artifacts.append({**ref.model_dump(), 'role': 'review_pdf' if pdf else 'filing_export' if xml else 'supporting_document',
                'content_type': 'application/pdf' if pdf else 'application/xml' if xml else 'application/json',
                'generator': 'Odoo eisledger.accounting.draft' if artifact in working else 'Odoo ecdf.filing.version',
                'generator_version': 'native-working-draft-v5' if artifact in working else 'immutable-v' + str(report['version_id']),
                'schema_id': 'ecdf-v2' if xml else None,
                'odoo_records': [{'model': report['model'], 'id': report['record_id'], 'payload_sha256': None}]})
        problems = [*report.get('blockers', []),
                    *([report['working_draft']['render_blocker']] if report.get('working_draft', {}).get('render_blocker') else []), *[row for row in native.get('export_errors', [])
                    if (row['model'], row['record_id']) == (report['model'], report['record_id'])]]
        blockers = [{'code': row.get('reason', 'native_report_exception')[:100],
                     'message': json.dumps(row, ensure_ascii=False, default=str)[:2000]} for row in problems]
        cases.append(Preparation.model_validate({
            'kind': {'vat': 'tva_periodic', 'annual_vat': 'tva_annual', 'year_end': 'year_end'}[report['kind']],
            'scope': {'vat': 'periodic_vat', 'annual_vat': 'annual_vat', 'year_end': 'annual_accounts'}[report['kind']],
            'date_from': scope['period_start'], 'date_to': scope['period_end'],
            'period_basis': 'financial_year' if report['kind'] == 'year_end' else 'calendar_year' if report['kind'] == 'annual_vat'
                            else {'monthly': 'calendar_month', 'quarterly': 'calendar_quarter'}.get(scope.get('filing_frequency'), 'unknown'),
            'purpose': 'draft', 'correction_reference': None, 'state': 'needs_input' if blockers else 'preparing',
            'trigger': 'current_draft',
            'assessment': 'Automatically generated native working draft. Posted-ledger figures and native exceptions are delivered unchanged; accounting completeness and filing readiness are not established.',
            'blockers': blockers[:50], 'artifacts': artifacts, 'external_evidence': [],
            'checks': [{'code': code, 'status': 'passed' if code == 'generation_checked' and artifacts and report.get('working_calculation_succeeded') else 'unknown',
                        'evidence': [evidence] if code == 'generation_checked' and artifacts and report.get('working_calculation_succeeded') else []}
                       for code in sorted(CHECKS)]}).model_dump())
    return cases


def refresh_reports(client, workspace: Path, job_id: str, result: dict) -> tuple[dict, list[dict]]:
    workspace = Path(workspace).resolve()
    native = client.execute_kw(MODEL, 'settle', [], {'include_current': True})
    render_retries = []
    for index, report in enumerate(native.get('reports', [])):
        draft = report.get('working_draft', {})
        if draft.get('render_blocker') and not draft.get('pdf_attachment_id'):
            try:
                retried = client.execute_kw(MODEL, 'retry_working_pdf', [],
                    {'tracker_ids': [draft['tracker_id']]})
                if (len(retried) != 1 or any(retried[0].get(k) != report.get(k)
                        for k in ('kind', 'model', 'record_id', 'scope', 'checkpoint_id'))
                        or retried[0].get('working_draft', {}).get('snapshot_sha256') != draft['snapshot_sha256']):
                    raise ValueError('Working rendering retry identity/snapshot mismatch')
                native['reports'][index] = retried[0]
                render_retries.append({'tracker_id': draft['tracker_id'], 'state':
                    'failed' if retried[0]['working_draft'].get('render_blocker') else 'recovered'})
            except (OSError, ValueError, RuntimeError):
                render_retries.append({'tracker_id': draft['tracker_id'], 'state': 'failed'})
    deliver_settlement_partial(client, native, workspace)
    export_errors = native['export_errors']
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
    # Report generation cannot request another model turn. Keep payroll and
    # evidenced external observations; replace routine model-authored financial
    # assessments with the current native drafts and exact exported references.
    retained = [case for case in result.get('filing_preparations', [])
                if case['kind'] == 'payroll' or case.get('external_evidence')]
    from .filing_preparation import case_key, canonical, validated_preparations
    cases = {canonical(case_key(case)): case for case in retained}
    for draft in draft_preparations(native, workspace, ref):
        key = canonical(case_key(draft))
        previous = cases.get(key)
        if previous:
            # An external observation on this same draft must survive refresh,
            # without duplicating a case or retaining model report assessments.
            draft['external_evidence'] = previous.get('external_evidence', [])
            files = {artifact['path']: artifact for artifact in previous['artifacts']}
            for artifact in draft['artifacts']:
                if artifact['path'] in files and files[artifact['path']]['sha256'] != artifact['sha256']:
                    raise ValueError('Conflicting artifact metadata during draft refresh')
                files[artifact['path']] = artifact
            draft['artifacts'] = list(files.values())
        cases[key] = draft
    prepared = {'filing_preparations': list(cases.values())}
    validated_preparations(prepared)
    result['filing_preparations'] = prepared['filing_preparations']
    state = 'partial' if export_errors else 'blocked' if native.get('blockers') else 'refreshed'
    delivery_failures = [{'model': report['model'], 'record_id': report['record_id'],
        'reason': 'native_report_calculation_failed' if report.get('calculation_failed') else 'native_working_pdf_unavailable'} for report in native.get('reports', [])
        if report.get('calculation_failed') or report.get('working_draft', {}).get('render_blocker')]
    delivery_failures.extend({'model': blocker.get('model'), 'reason': blocker['reason']}
        for blocker in native.get('blockers', [])
        if blocker.get('reason') in {'native_report_model_missing', 'native_annual_vat_schema_incomplete'})
    if delivery_failures:
        state = 'partial'
    return {'state': state, 'settlement': ref, 'render_retries': render_retries,
            'delivery_failures': delivery_failures,
            **settlement_brief(native), 'export_errors': export_errors,
            'model_review_requested': False}, []
