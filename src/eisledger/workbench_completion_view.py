"""Join pinned native facts and local checks; operator decisions stay explicit."""
import json

from .contracts import CHECKS, Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import artifact_bytes, save_private
from .workbench_working_drafts import working_draft_check

MAX_VIEW_BYTES = 12 * 1024


def source_checkpoint(job, root, template, previous, checksum):
    if bool(previous) != bool(checksum):
        raise ValueError('Source checkpoint requires --previous and --previous-sha256 together')
    if previous is None: return None, None
    from .workbench_decisions import _load
    from .workbench_decision_record import validate_checkpoint
    checkpoint, ref = _load(root, previous, checksum)
    validate_checkpoint(checkpoint, template, job, root)
    return checkpoint['decisions'], ref


def build(job, root, folder, native, bundle, template, prior, prior_ref):
    from .workbench_completion import _identity, snapshot
    selected = [i for i, r in enumerate(native['reports'])
                if r.get('working_draft') or r.get('working_artifacts') or not r.get('version_id')]
    inspection_ref = None; checked = {}; evidence = []
    if selected:
        result = working_draft_check(bundle['settlement']['path'], root, folder / 'working-inspection', report_indices=selected)
        inspection_ref = result['inspection']
        inspection = json.loads(verified_bytes(root, Evidence(**inspection_ref)))
        checked = {r['native_report_index']: (i, r) for i, r in enumerate(inspection['reports'])}
        evidence.append(inspection_ref)
    reports = []
    for i, (handle, scope) in enumerate(bundle['scopes'].items()):
        report = native['reports'][i]
        row = {'handle': handle, 'kind': scope['kind'], 'date_from': scope['date_from'], 'date_to': scope['date_to'],
            'model': report['model'], 'record_id': report['record_id'],
            'native_state': report.get('state'), 'native_readiness': report.get('readiness'),
            'native_calculation_succeeded': report.get('working_calculation_succeeded'),
            'version_id': report.get('version_id'), 'native_blockers': scope['native_blockers'],
            'native_pointer': '/reports/' + str(i), 'filing_readiness': 'operator_unassessed',
            'visual_review': 'unassessed', 'source_treatment': 'operator_unassessed', 'files': []}
        if i in checked:
            index, check = checked[i]
            row['working_copy'] = {key: check.get(key) for key in
                ('mechanical_checks_passed', 'snapshot', 'identity_checks', 'pdf_pages', 'issues', 'export_errors')}
            row['working_copy']['inspection_pointer'] = '/reports/' + str(index)
            evidence.extend(check['files'])
            row['files'] = check['files']
        else:
            row['working_copy'] = None
        delivered = []
        for artifact in report.get('delivered_artifacts', []):
            ref, _ = artifact_bytes(root, artifact)
            delivered.append(ref.model_dump()); evidence.append(ref.model_dump())
        if delivered:
            row['filing_package'] = {'hashes_verified': True, 'files': delivered,
                'content_inspection': 'unassessed',
                'inspection_argv': ['eisledger-odoo', 'artifact-check', bundle['settlement']['path'],
                                    '--output', str(folder.relative_to(root)) + '-package-inspection']}
        else: row['filing_package'] = None
        reports.append(row)
    prior = prior or {'documents': {}, 'exceptions': {}}
    recorded = sorted(int(key) for key in prior['documents'])
    remaining_sources = [i for i in range(1, len(template['source_inventory']) + 1) if i not in recorded]
    refs = {ref['path']: ref for ref in evidence}
    if any(refs[ref['path']] != ref for ref in evidence): raise ValueError('Conflicting completion evidence hashes')
    view = {'schema_version': 1, 'identity': _identity(job), 'settlement': bundle['settlement'],
        'native_prerequisites': bundle.get('native_prerequisites'),
        'reporting_mode': bundle.get('reporting_mode', 'explicit'),
        'receipt_index': snapshot(job, root), 'artifact_inspection': inspection_ref,
        'source_decisions': prior_ref, 'recorded_source_ids': recorded,
        'coverage_scope': 'Source decisions and submitted native operations only. Unsubmitted source items are not detected; account for each meaningful item and its supported operations in the source assessment. A valid handoff is not accounting completeness.',
        'recorded_exceptions': prior['exceptions'], 'recorded_conditions': prior.get('conditions', {}), 'reports': reports,
        'remaining': {'source_ids': remaining_sources, 'scope_handles': list(bundle['scopes']),
            'native_disposition_handles': list(bundle['native_blockers']), 'outcome_handles': list(bundle['outcomes']),
            'required': (['blocked-outcome exception ownership', 'source review coverage', 'status and authored reply']
                         if bundle.get('reporting_mode') == 'automatic' else
                         ['scope assessments', 'native/blocked-outcome exception ownership', 'actual review coverage', 'status and authored reply']),
            'check_codes': [] if bundle.get('reporting_mode') == 'automatic' else sorted(CHECKS), 'check_defaults': 'unknown'},
        'delivery_errors': native.get('export_errors', []), 'native_global_blockers': native.get('blockers', []),
        'evidence_refs': list(refs.values()), 'freshness': 'Pinned settlement observation; new registered work requires a fresh bundle. Independent native changes are not monitored by this local view.',
        'semantics': 'Native calculation/delivery facts and local file checks only. No source review, obligation, completeness, ownership or filing-readiness judgment.'}
    # Detect changed evidence during the local inspection, too. This does not
    # claim transaction isolation over independent native writes.
    verified_bytes(root, Evidence(**bundle['settlement']))
    for ref in view['evidence_refs']:
        verified_bytes(root, Evidence(**ref))
    reference = save_private(root, folder / 'completion-view.json', view)
    return view, reference


def brief(view, reference):
    remaining = view['remaining']
    value = {'evidence': reference, 'native_evidence': view['settlement'], 'report_count': len(view['reports']), 'reports': [],
        'native_prerequisites': view.get('native_prerequisites'),
        'reporting_mode': view.get('reporting_mode', 'explicit'),
        'source_decisions': view['source_decisions'], 'recorded_source_count': len(view['recorded_source_ids']),
        'coverage_scope': view['coverage_scope'],
        'recorded_exception_keys': list(view['recorded_exceptions'])[:20],
        'recorded_conditions': {key: value['state'] for key, value in list(view.get('recorded_conditions', {}).items())[:20]},
        'condition_count': len(view.get('recorded_conditions', {})), 'condition_pointer': '/recorded_conditions',
        'exception_count': len(view['recorded_exceptions']), 'exception_pointer': '/recorded_exceptions',
        'exact_pointers': {'missing_sources': '/remaining/source_ids', 'recorded_sources': '/recorded_source_ids',
                           'delivery_errors': '/delivery_errors', 'native_global_blockers': '/native_global_blockers',
                           'check_codes': '/remaining/check_codes'},
        'remaining': {key: len(remaining[key]) for key in ('source_ids', 'scope_handles', 'native_disposition_handles', 'outcome_handles')},
        'required': remaining['required'], 'check_defaults': 'unknown', 'visual_review': 'unassessed',
        'artifact_inspection': view['artifact_inspection'], 'delivery_error_count': len(view['delivery_errors']),
        'native_global_blocker_count': len(view['native_global_blockers']), 'has_more': bool(view['reports']), 'next_after': 0,
        'exact_report_pointer': '/reports', 'freshness': view['freshness']}
    def page(value):
        value['continuation_argv'] = (['eisledger-odoo', 'inspect', '--saved', reference['path'], '--sha256', reference['sha256'],
            '--field', '/reports', '--rows', '--limit', '20', '--after', str(len(value['reports']))] if value['has_more'] else None)
        return value

    value = page(value)
    if len(json.dumps(value, ensure_ascii=False).encode()) > MAX_VIEW_BYTES:
        # Long operator-authored keys remain in exact private evidence.
        value['recorded_exception_keys'] = []
    if len(json.dumps(value, ensure_ascii=False).encode()) > MAX_VIEW_BYTES:
        raise ValueError('Completion view metadata exceeds bounded output; inspect the retained private view')
    for i, row in enumerate(view['reports'][:20]):
        candidate = {**value, 'reports': value['reports'] + [row],
                     'has_more': i + 1 < len(view['reports']), 'next_after': i + 1 if i + 1 < len(view['reports']) else None}
        candidate = page(candidate)
        if len(json.dumps(candidate, ensure_ascii=False).encode()) > MAX_VIEW_BYTES: break
        value = candidate
    return value


def validate(job, root, view_ref):
    from .workbench_completion import _identity, snapshot
    view = json.loads(verified_bytes(root, Evidence(**view_ref)))
    if view['identity'] != _identity(job) or view['receipt_index'] != snapshot(job, root):
        raise ValueError('Completion view is stale after changed intake or registered native work; prepare a fresh bundle')
    for ref in view['evidence_refs']:
        verified_bytes(root, Evidence(**ref))
    if view.get('source_decisions'):
        verified_bytes(root, Evidence(**view['source_decisions']))
