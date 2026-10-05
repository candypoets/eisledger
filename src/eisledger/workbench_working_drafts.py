"""Verify retained provisional draft files; no RPC or financial arithmetic."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import artifact_bytes, private_path, save_private


def working_draft_check(settlement_path, workspace, destination, *, company=None, currency=None, report_indices=None):
    root = Path(workspace).resolve()
    path = private_path(root, settlement_path)
    if path.stat().st_size > 25 * 1024 * 1024: raise ValueError('Oversized settlement evidence')
    raw = path.read_bytes()
    if len(raw) > 25 * 1024 * 1024: raise ValueError('Oversized settlement evidence')
    reference = Evidence(path=str(path.relative_to(root)), sha256=hashlib.sha256(raw).hexdigest())
    verified_bytes(root, reference)
    settlement = json.loads(raw)
    if not isinstance(settlement, dict) or not isinstance(settlement.get('reports'), list):
        raise ValueError('Select a retained settlement with reports')
    folder = private_path(root, destination)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    reports = []
    if report_indices is not None and (not isinstance(report_indices, list)
            or any(type(i) is not int or not 0 <= i < len(settlement['reports']) for i in report_indices)
            or len(set(report_indices)) != len(report_indices)):
        raise ValueError('Select distinct actual native report indices')
    for native_index, native in enumerate(settlement['reports']):
        if report_indices is not None and native_index not in report_indices: continue
        row = {k: native.get(k) for k in ('kind', 'model', 'record_id', 'scope')}
        row['native_report_index'] = native_index
        row.update(issues=[], files=[], visual_review='unassessed', filing_ready=False)
        row['native_blockers'] = native.get('blockers', [])
        row['export_errors'] = [e for e in settlement.get('export_errors', [])
                                if (e.get('model'), e.get('record_id')) == (native.get('model'), native.get('record_id'))]
        try:
            artifacts = native.get('working_artifacts', [])
            metadata = native.get('working_draft', {})
            snapshots = [a for a in artifacts if Path(a['path']).suffix == '.json']
            pdfs = [a for a in artifacts if Path(a['path']).suffix == '.pdf']
            if len(snapshots) != 1 or len(pdfs) != 1 or len(artifacts) != 2:
                raise ValueError('Working draft requires one exact snapshot JSON and one PDF')
            for artifact in artifacts:
                if (artifact.get('provisional') is not True or artifact.get('odoo_model') != native['model']
                        or artifact.get('odoo_id') != native['record_id']):
                    raise ValueError('Working artifact native identity/provisional marker differs')
            snapshot_ref, content = artifact_bytes(root, snapshots[0])
            if snapshot_ref.sha256 != metadata.get('snapshot_sha256'):
                raise ValueError('Snapshot hash differs from selected native draft metadata')
            snapshot = json.loads(content)
            if snapshot.get('kind') != native['kind'] or snapshot.get('scope') != native['scope']:
                raise ValueError('Working snapshot kind/scope differs from settlement')
            if snapshot.get('filing_ready') is not False:
                raise ValueError('Working snapshot must explicitly remain provisional')
            if not isinstance(snapshot.get('rows'), list) or len(snapshot['rows']) != metadata.get('row_count'):
                raise ValueError('Working snapshot row inventory differs from native draft metadata')
            for field in ('company', 'currency', 'basis', 'as_of', 'coverage', 'completeness'):
                if not isinstance(snapshot.get(field), str) or not snapshot[field]:
                    raise ValueError('Working snapshot metadata missing: ' + field)
            if company is not None and snapshot['company'] != company:
                raise ValueError('Working snapshot company differs from explicit selection')
            if currency is not None and snapshot['currency'] != currency:
                raise ValueError('Working snapshot currency differs from explicit selection')
            row['snapshot'] = {k: snapshot[k] for k in ('company', 'currency', 'kind', 'scope', 'basis', 'as_of', 'coverage', 'completeness', 'filing_ready')}
            row['snapshot']['row_count'] = len(snapshot['rows'])
            row['identity_checks'] = {'company': 'passed' if company is not None else 'unassessed',
                                      'currency': 'passed' if currency is not None else 'unassessed'}
            row['files'].append(snapshot_ref.model_dump())
            pdf_ref, pdf = artifact_bytes(root, pdfs[0])
            if pdf_ref.sha256 != metadata.get('pdf_sha256'):
                raise ValueError('PDF hash differs from selected native draft metadata')
            row['files'].append(pdf_ref.model_dump())
            if not pdf.startswith(b'%PDF-'): raise ValueError('Working PDF header invalid')
            parsed = subprocess.run(['pdfinfo', '-'], input=pdf, capture_output=True, timeout=20, check=True)
            pages = re.search(rb'^Pages:\s+(\d+)\s*$', parsed.stdout, re.MULTILINE)
            if not pages or int(pages[1]) < 1: raise ValueError('Working PDF page inventory unavailable')
            row['pdf_pages'] = int(pages[1])
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
            row['issues'].append({'reason': 'working_draft_inspection_gap', 'detail': str(error)[:512]})
        row['mechanical_checks_passed'] = not row['issues'] and not row['export_errors']
        reports.append(row)
    verified_bytes(root, reference)
    export_errors = settlement.get('export_errors', [])
    passed = bool(reports) and not export_errors and all(r['mechanical_checks_passed'] for r in reports)
    evidence = save_private(root, folder / 'inspection.json', {'schema_version': 1, 'mode': 'provisional_working_drafts',
        'settlement': reference.model_dump(), 'mechanical_checks_passed': passed, 'reports': reports, 'export_errors': export_errors,
        'visual_review': 'unassessed', 'filing_ready': False, 'external_authority': False})
    brief = [{k: r[k] for k in ('kind', 'model', 'record_id', 'scope', 'mechanical_checks_passed')}
             | {'snapshot': r.get('snapshot'), 'pdf_pages': r.get('pdf_pages'),
                'issue_count': len(r['issues']), 'issues': r['issues'][:3],
                'native_blocker_count': len(r['native_blockers']), 'export_error_count': len(r['export_errors']),
                'exact_pointer': '/reports/' + str(index)} for index, r in enumerate(reports[:20])]
    return {'inspection': evidence, 'mechanical_checks_passed': passed, 'reports': brief,
            'report_count': len(reports), 'has_more': len(reports) > 20, 'next_after': 20 if len(reports) > 20 else None,
            'export_error_count': len(export_errors),
            'visual_review': 'unassessed', 'filing_ready': False,
            'semantics': 'Retained file hashes, native snapshot identity/row inventory and PDF parsing only. No financial-cell, source treatment, layout, freshness, visual review or statutory readiness inferred.'}
