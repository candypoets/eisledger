"""Retain operator judgments once; assemble existing audit/result contracts.

No RPC, classification, calculation, inferred ownership, readiness or review.
All scopes come from the selected native settlement, all sources from this job.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex

from .contracts import CHECKS, Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import private_path, save_private, result_scaffold, result_compose
from .workbench_audit import audit_template, template_plan, source_audit
from .workbench_commands import _Parser, _positive, MAX_INPUT_BYTES, WorkCommandError
from .workbench_help import INTAKE_ARCHIVE_POLICY
from .workbench_receipts import native_receipts


OWNERS = ('client', 'professional_review', 'internal_configuration', 'internal_capability', 'internal_helper')


def _load(root, name, checksum=None):
    path = private_path(root, name)
    if not path.is_file() or path.stat().st_size > 25 * 1024 * 1024:
        raise ValueError('Missing/oversized private decision evidence')
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if checksum is not None and sha != checksum:
        raise ValueError('Decision evidence checksum changed')
    return json.loads(raw), {'path': str(path.relative_to(root)), 'sha256': sha}


def prepare(job, workspace, settlement, receipts, destination, *, previous=None, previous_sha256=None, prerequisites=None):
    root = Path(workspace).resolve(); job = Path(job)
    from .workbench_completion import _identity, snapshot
    original_identity, original_receipts = _identity(job), snapshot(job, root)
    # Only explicitly selected files, no recursive event-history scan.
    if settlement is None:
        # Accounting-only handoff: the runtime owns report calculation/delivery
        # after the model exits. This is not a synthetic native success receipt.
        native = {'reports': [], 'blockers': [], 'mode': 'automatic_reporting'}
        settlement_ref = save_private(root, str(destination) + '-accounting.json', native)
    else:
        native, settlement_ref = _load(root, settlement)
    template = audit_template(job, root, receipts, retain_unverified=True)
    from .workbench_completion_view import source_checkpoint, build, brief
    prior, prior_ref = source_checkpoint(job, root, template, previous, previous_sha256)
    folder = private_path(root, destination)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    prerequisite_ref = None
    if prerequisites is not None:
        from .workbench_prerequisites import validate_observation
        validate_observation(prerequisites)
        prerequisite_ref = save_private(root, folder / 'native-prerequisites.json', prerequisites)
    template_ref = save_private(root, folder / 'inventory.json', template)
    scaffold_info = result_scaffold(native, root, folder / 'scaffold.json')
    scaffold, _ = _load(root, scaffold_info['scaffold']['path'])
    verified = []
    for evidence in template['receipt_evidence']:
        data, _ = _load(root, evidence['path'], evidence['sha256'])
        for receipt in native_receipts(data):
            if receipt['state'] == 'verified':
                # Retain unchanged verified native receipts, not synthetic successes.
                if any(r['key'] == receipt['key'] for r in verified):
                    old = next(r for r in verified if r['key'] == receipt['key'])
                    if {k:v for k,v in old.items() if k != 'reused'} != {k:v for k,v in receipt.items() if k != 'reused'}: raise ValueError('Conflicting observations for a selected native key')
                else: verified.append(receipt)
    verified_ref = save_private(root, folder / 'verified-receipts.json', {'receipts': verified}) if verified else None
    scopes = {}; blockers = {}; by_blocker = {}
    for i, case in enumerate(scaffold['filing_preparations'], 1):
        names = []
        for blocker in case['blockers']:
            signature = json.dumps(blocker, sort_keys=True)
            if signature not in by_blocker:
                name = 'N' + str(len(blockers) + 1); by_blocker[signature] = name
                blockers[name] = deepcopy(blocker)
            if by_blocker[signature] not in names: names.append(by_blocker[signature])
        # Native reason codes can repeat for different mapping/account gaps.
        # Unique mechanical handles retain each original message/reason in the
        # bundle and selected full settlement, never hide a distinct blocker.
        groups = {}
        for name in names: groups.setdefault(blockers[name]['code'], []).append(name)
        case['blockers'] = []
        for code, members in groups.items():
            if len(members) == 1:
                message = blockers[members[0]]['message']
            else:
                message = json.dumps({'native_gap_handles':members,
                    'full_native_evidence':settlement_ref,
                    'distinct_gap_count':len(members),
                    'exact_details':'Selected bundle/native_blockers and original native settlement; every gap retained and explicitly owned.'},ensure_ascii=False)
            case['blockers'].append({'code':code,'message':message})
        scopes['S' + str(i)] = {k: deepcopy(case[k]) for k in ('kind', 'date_from', 'date_to', 'scope')}
        scopes['S' + str(i)]['native_blockers'] = names
    for issue in (prerequisites or {}).get('issues', []):
        name = 'N' + str(len(blockers) + 1)
        blockers[name] = {**deepcopy(issue), 'evidence': prerequisite_ref}
    outcomes = {'O' + str(i): row for i, row in enumerate([*template.get('unverified_receipts', []), *template.get('source_coverage_issues', [])], 1)}
    scoped_scaffold = save_private(root, folder / 'scaffold-scoped.json', scaffold)
    bundle = {'schema_version': 1, 'template': template_ref, 'scaffold': scoped_scaffold,
              'settlement': settlement_ref, 'verified_receipts': verified_ref, 'scopes': scopes,
              'native_blockers': blockers, 'outcomes': outcomes}
    bundle['native_prerequisites'] = prerequisite_ref
    bundle['reporting_mode'] = 'automatic' if settlement is None else 'explicit'
    view, view_ref = build(job, root, folder, native, bundle, template, prior, prior_ref)
    if (view['identity'] != original_identity or view['receipt_index'] != original_receipts
            or _identity(job) != original_identity or snapshot(job, root) != original_receipts):
        raise ValueError('Current-job intake or registered native work changed during completion preparation; prepare a fresh bundle')
    bundle['completion_view'] = view_ref
    reference = save_private(root, folder / 'bundle.json', bundle)
    argv = ['eisledger-odoo', 'decide', reference['path'], '-', '--output', str(folder.relative_to(root)) + '-finish']
    if prior_ref:
        argv += ['--previous', prior_ref['path'], '--previous-sha256', prior_ref['sha256']]
    from .workbench_help import TOPICS
    shapes = {key: TOPICS['decide']['request'][key] for key in ('scope', 'exception', 'native', 'outcome', 'check', 'prose', 'syntax')}
    if settlement is None:
        for key in ('scope', 'check'): shapes.pop(key)
        if not blockers: shapes.pop('native')
    if view['remaining']['source_ids']:
        shapes['document'] = TOPICS['decide']['request']['document']
        shapes['archive_categories'] = TOPICS['decide']['request']['archive_categories']
    return {'bundle': reference,
        'documents': [{'id': d['source_id'], 'path': template['source_inventory'][d['source_id'] - 1]['path'],
                       'verified_keys': [r['key'] for r in d['native_receipts']]} for d in template['plan']['documents']],
        'scopes': scopes, 'native_blockers': {key:{'code':value['code'],
            'detail':value['message'][:320], 'truncated':len(value['message'])>320,
            'exact_pointer':'/native_blockers/'+key, **{field: value[field] for field in ('model', 'ids', 'field', 'year', 'form', 'suggested_owner', 'capability') if field in value}} for key,value in blockers.items()},
        'native_prerequisites': ({'evidence': prerequisite_ref, 'providers': prerequisites['providers'], 'state': prerequisites['state']} if prerequisites is not None else None),
        'outcomes': {k: {'key': v['receipt']['key'], 'state': v['receipt']['state'], 'evidence': v['evidence'], **{name: v[name] for name in ('kind', 'model', 'id', 'group', 'review') if name in v}} for k, v in outcomes.items()},
        'view': brief(view, view_ref), 'command_shapes': shapes,
        'status_values': TOPICS['result']['decisions_contract']['status_values'],
        'compose_argv': argv,
        'help_argv': ['eisledger-odoo', 'workbench-help', 'decide'],
        'semantics': 'Sol supplies each source/scope judgment, actual coverage and exception ownership. Unknown checks stay unknown; all native blockers retained. Native prerequisites are observed separately; no application accounting calculation or report generation.'}


def _names(value):
    names = value.split(',')
    if not names or len(names) != len(set(names)) or any(not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', n) for n in names):
        raise WorkCommandError('Select distinct comma-separated handles')
    return names


def _pages(value):
    return [] if value == 'none' else [_positive(i) for i in value.split(',')]


def _parser(kind):
    p = _Parser(prog=kind, add_help=False, allow_abbrev=False)
    if kind in {'document', 'scope', 'exception', 'native', 'outcome', 'check', 'note', 'condition'}: p.add_argument('key')
    if kind == 'document':
        p.add_argument('--archive', required=True, help='CATEGORY/NATIVE_YEAR[/PERIOD], helper preserves original basename')
        p.add_argument('--disposition', required=True)
        p.add_argument('--assessment', required=True)
        p.add_argument('--pages', required=True, type=_pages)
        p.add_argument('--unreadable', type=_pages, default=[])
        p.add_argument('--fact', nargs=2, action='append', default=[])
    elif kind == 'condition':
        p.add_argument('--state', required=True, choices=('printed', 'supported', 'unknown', 'conflicting'))
        p.add_argument('--reason', required=True)
        p.add_argument('--scope', required=True, help='Exact entity, treatment and effective period; no implied global eligibility')
        p.add_argument('--evidence', action='append', default=[])
    elif kind == 'scope':
        p.add_argument('--state', required=True, choices=('preparing', 'needs_input', 'prepared', 'unsupported', 'not_applicable'))
        assessment = p.add_mutually_exclusive_group(required=True)
        assessment.add_argument('--assessment')
        assessment.add_argument('--assessment-exception', help='Reuse a recorded exception reason')
        p.add_argument('--blocker', action='append', default=[])
        p.add_argument('--purpose', choices=('original', 'draft', 'correction'), default='draft')
        p.add_argument('--correction-reference')
        p.add_argument('--trigger', choices=('closed_period', 'client_requested', 'payroll_due', 'historical_check', 'current_draft'))
    elif kind in {'exception', 'native'}:
        p.add_argument('--owner', required=kind == 'exception', choices=OWNERS)
        p.add_argument('--message', required=kind == 'exception')
        if kind == 'native': p.add_argument('--exception', help='Reuse recorded owner and reason; separate from owner/message')
        if kind == 'exception':
            p.add_argument('--source', type=_positive, action='append', default=[])
            p.add_argument('--evidence', action='append', default=[])
    elif kind == 'outcome': p.add_argument('--exception', required=True)
    elif kind == 'check':
        p.add_argument('code', choices=sorted(CHECKS))
        p.add_argument('status', choices=('passed', 'blocked', 'unknown'))
        p.add_argument('--evidence', action='append', default=[])
        p.add_argument('--artifact', action='append', default=[])
    elif kind == 'note': p.add_argument('text')
    elif kind == 'review': p.add_argument('text')
    elif kind == 'status': p.add_argument('value')
    elif kind == 'reply':
        p.add_argument('--subject', required=True); p.add_argument('--body', required=True)
        p.add_argument('--language', choices=('en', 'fr', 'de', 'lb'))
    elif kind in {'action', 'missing', 'risk'}:
        p.add_argument('text', nargs='?')
        p.add_argument('--exception', help='Reuse the exact recorded reason in this explicitly selected summary list')
    elif kind == 'payroll-case': p.add_argument('id', type=_positive)
    elif kind == 'payroll-issue':
        p.add_argument('case', type=_positive); p.add_argument('id', type=_positive)
    elif kind == 'preview':
        p.add_argument('--inspection', required=True); p.add_argument('--findings', required=True)
        p.add_argument('--path', action='append', default=[])
    else: raise WorkCommandError('Use document/scope/exception/native/outcome/check/note/review/status/reply/action/missing/risk/preview/payroll-case/payroll-issue')
    return p


def compile_decisions(text, bundle, template, previous=None, *, complete=True):
    """Explicit records or pinned deltas; neither semantic defaults nor LLM repair."""
    result = deepcopy(previous) if previous else {'documents': {}, 'scopes': {}, 'exceptions': {},
        'native': {}, 'outcomes': {}, 'checks': {}, 'notes': {}, 'review': None, 'status': None,
        'reply': None, 'actions': [], 'missing': [], 'risks': [], 'payroll_cases': [], 'payroll_issues': []}
    result.setdefault('conditions', {})
    seen = set()
    for line_no, line in enumerate(text.splitlines(), 1):
        try:
            tokens = shlex.split(line, comments=True)
            if not tokens: continue
            kind = tokens.pop(0)
            if not complete and kind == 'review':
                # Early review records source limits; it cannot satisfy final review.
                kind, tokens = 'note', ['source_review_limits', *tokens]
            if not complete and kind not in {'document', 'exception', 'note', 'action', 'missing', 'risk', 'condition'}:
                raise WorkCommandError('Early records accept document/exception/note/review/action/missing/risk; review records source limits only')
            parser = _parser(kind)
            # Do not let argparse silently choose a repeated singleton value.
            repeatable = {o for a in parser._actions if a.__class__.__name__ == '_AppendAction' for o in a.option_strings}
            flags = [t.split('=', 1)[0] for t in tokens if t.startswith('--')]
            if any(flags.count(f) > 1 and f not in repeatable for f in flags): raise WorkCommandError('Repeated singleton flag')
            a = parser.parse_args(tokens); item = vars(a)
            key = item.pop('key', None)
            if kind in {'action', 'missing', 'risk', 'payroll-case', 'payroll-issue'}:
                target = {'action': 'actions', 'missing': 'missing', 'risk': 'risks', 'payroll-case': 'payroll_cases', 'payroll-issue': 'payroll_issues'}[kind]
                if kind in {'action', 'missing', 'risk'}:
                    if bool(item['text']) == bool(item['exception']):
                        raise WorkCommandError('Supply text or --exception, exactly one')
                    value = {'exception': item['exception']} if item['exception'] else item['text']
                else:
                    value = item['id'] if kind == 'payroll-case' else {'case_id': item['case'], 'issue_id': item['id']}
                if value not in result[target]: result[target].append(value)
                continue
            if kind in {'review', 'status', 'reply', 'preview'}:
                identity = (kind, '')
                if identity in seen: raise WorkCommandError('Repeated decision; use a pinned delta')
                seen.add(identity)
                result[kind] = item.get('text', item.get('value', item))
                continue
            names = _names(key)
            for name in names:
                identity = (kind, name, item.get('code'))
                if identity in seen: raise WorkCommandError('Repeated decision; use a pinned delta')
                seen.add(identity)
                if kind == 'document':
                    sid = _positive(name)
                    if sid > len(template['source_inventory']): raise WorkCommandError('Unknown current source ID')
                    archive = item['archive']
                    if not re.fullmatch(r'[a-z_]+/(?:[0-9]{4}|undated)(?:/[0-9]{4}-[0-9]{2})?', archive):
                        raise WorkCommandError('Archive uses explicit CATEGORY/NATIVE_YEAR[/PERIOD]; unknown year uses undated')
                    if archive.split('/')[0] not in INTAKE_ARCHIVE_POLICY['categories']:
                        raise WorkCommandError('Select a canonical archive category: ' + ', '.join(INTAKE_ARCHIVE_POLICY['categories']))
                    from .workbench_provenance import archive_path
                    selected_path = archive_path(sid, template['source_inventory'][sid - 1]['path'], archive)
                    facts = {'assessment': item['assessment']}
                    for field, handle in item['fact']:
                        if field in facts: raise WorkCommandError('Duplicate fact field')
                        facts[field] = {'$source_field': handle}
                    result['documents'][name] = {'source_id': sid, 'archive_path': selected_path,
                        'disposition': item['disposition'], 'facts': facts, 'reviewed_pages': item['pages'], 'unreadable_pages': item['unreadable']}
                elif kind in {'scope', 'check'}:
                    if name not in bundle['scopes']: raise WorkCommandError('Unknown native scope handle')
                    if kind == 'scope': result['scopes'][name] = deepcopy(item)
                    else: result['checks'].setdefault(name, {})[item['code']] = {k: deepcopy(v) for k, v in item.items() if k != 'code'}
                elif kind == 'native':
                    if name not in bundle['native_blockers']: raise WorkCommandError('Unknown native blocker handle')
                    if item.get('exception'):
                        if item.get('owner') or item.get('message'): raise WorkCommandError('Native --exception is separate from owner/message')
                        item = {'exception': item['exception']}
                    else:
                        if not item['owner'] or not item['message']: raise WorkCommandError('Native blocker needs owner/message or --exception')
                        item = {'owner': item['owner'], 'message': item['message']}
                    result['native'][name] = deepcopy(item)
                elif kind == 'outcome':
                    if name not in bundle['outcomes']: raise WorkCommandError('Unknown retained outcome handle')
                    result['outcomes'][name] = item['exception']
                elif kind == 'exception':
                    if any(s > len(template['source_inventory']) for s in item['source']): raise WorkCommandError('Unknown exception source')
                    result['exceptions'][name] = deepcopy(item)
                elif kind == 'condition':
                    if not item['reason'].strip() or not item['scope'].strip():
                        raise WorkCommandError('Condition requires its precise reason and effective scope')
                    if item['state'] in {'supported', 'printed', 'conflicting'} and not item['evidence']:
                        raise WorkCommandError('Condition state requires retained evidence paths')
                    result['conditions'][name] = deepcopy(item)
                elif kind == 'note': result['notes'][name] = item['text']
        except (ValueError, WorkCommandError) as error:
            raise WorkCommandError(f'Line {line_no} ({line.split()[0] if line.split() else "empty"}): {str(error)[:512]}') from None
    references = [v['exception'] for key in ('actions', 'missing', 'risks') for v in result[key] if isinstance(v, dict)]
    references += [v['exception'] for v in result['native'].values() if 'exception' in v]
    references += [v['assessment_exception'] for v in result['scopes'].values() if v.get('assessment_exception')]
    if any(key not in result['exceptions'] for key in references):
        raise WorkCommandError('Unknown recorded exception reference')
    if not complete:
        return result
    for name, required in (('documents', {str(i) for i in range(1, len(template['source_inventory']) + 1)}),
                           ('scopes', set(bundle['scopes'])), ('native', set(bundle['native_blockers'])), ('outcomes', set(bundle['outcomes']))):
        if set(result[name]) != required: raise WorkCommandError('Explicit decisions missing for ' + name + ': ' + ','.join(sorted(required - set(result[name]))))
    if not result['review'] or not result['status'] or not result['reply']: raise WorkCommandError('Supply review limits, status and authored reply')
    for exception in result['outcomes'].values():
        if exception not in result['exceptions']: raise WorkCommandError('Every blocked outcome needs an explicit owner-tagged exception')
    return result


def precheck(workspace, bundle_name, payload, *, previous=None, previous_sha256=None):
    """Local decision validation only: no files, no native calls, no output directory."""
    root = Path(workspace).resolve()
    try:
        if not isinstance(payload, bytes) or len(payload) > MAX_INPUT_BYTES or b'\0' in payload:
            raise WorkCommandError('Bounded UTF8 decision commands required (maximum 4MiB, no NUL)')
        bundle, _ = _load(root, bundle_name)
        template, _ = _load(root, bundle['template']['path'], bundle['template']['sha256'])
        old = None
        if previous:
            if not previous_sha256: raise WorkCommandError('Pinned delta requires --previous-sha256')
            checkpoint, _ = _load(root, previous, previous_sha256)
            old = checkpoint['decisions']
        compile_decisions(payload.decode('utf-8'), bundle, template, old)
    except WorkCommandError:
        raise
    except (ValueError, KeyError, TypeError, UnicodeError) as error:
        raise WorkCommandError(str(error)[:768]) from None


def compose(job, workspace, bundle_name, payload, destination, *, previous=None, previous_sha256=None):
    root = Path(workspace).resolve(); folder = private_path(root, destination)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    if not isinstance(payload, bytes) or len(payload) > MAX_INPUT_BYTES or b'\0' in payload:
        raise WorkCommandError('Bounded UTF8 decision commands required (maximum 4MiB, no NUL)')
    commands = folder / 'commands.txt'
    with commands.open('xb') as output:
        output.write(payload); output.flush()
        import os
        os.fsync(output.fileno())
    commands.chmod(0o600)
    phase = 'local_validation'
    try:
        bundle, bundle_ref = _load(root, bundle_name)
        for name in ('template', 'scaffold', 'settlement', 'verified_receipts', 'native_prerequisites'):
            if bundle.get(name): verified_bytes(root, Evidence(**bundle[name]))
        if bundle.get('completion_view'):
            from .workbench_completion_view import validate
            validate(job, root, bundle['completion_view'])
        template, _ = _load(root, bundle['template']['path'], bundle['template']['sha256'])
        scaffold, _ = _load(root, bundle['scaffold']['path'], bundle['scaffold']['sha256'])
        old = None; old_ref = None
        if previous:
            if not previous_sha256: raise WorkCommandError('Pinned delta requires --previous-sha256')
            checkpoint, old_ref = _load(root, previous, previous_sha256)
            if checkpoint.get('mode') == 'source_decisions':
                from .workbench_decision_record import validate_checkpoint
                validate_checkpoint(checkpoint, template, job, root)
            elif checkpoint.get('bundle') != bundle_ref:
                raise WorkCommandError('Previous decision belongs to a different source/settlement bundle')
            old = checkpoint['decisions']
        decisions = compile_decisions(payload.decode('utf-8'), bundle, template, old)
        command_ref = {'path': str(commands.relative_to(root)), 'sha256': hashlib.sha256(payload).hexdigest()}
        checkpoint = save_private(root, folder / 'decisions.json', {'bundle': bundle_ref, 'commands': command_ref,
            'previous': old_ref, 'decisions': decisions})
        # One full decision record, hash-bound references in both audit and result.
        exceptions = []
        catalog = {}
        for key, value in decisions['exceptions'].items():
            catalog[key] = {'code': key, 'message': value['message']}
            exceptions.append({'code': key, 'owner': value['owner'], 'source_ids': value['source'],
                'reason': value['message'], 'evidence': [_exception_evidence(root,p) for p in value['evidence']]})
        for key, value in decisions['native'].items():
            if 'exception' in value: value = decisions['exceptions'][value['exception']]
            blocker = bundle['native_blockers'][key]
            exceptions.append({'code': key, 'owner': value['owner'], 'reason': value['message'],
                'native_blocker': blocker, 'evidence': blocker.get('evidence') or bundle['settlement']})
        for key, exception in decisions['outcomes'].items():
            exceptions.append({'code': key, 'exception': exception, 'owner': decisions['exceptions'][exception]['owner'],
                'native_outcome': bundle['outcomes'][key]})
        audit_decisions = {'documents': list(decisions['documents'].values()),
            'checks': {'operator_decisions': checkpoint}, 'exceptions': exceptions,
            'scope_assessment': {'operator_decisions': checkpoint, 'scopes': list(bundle['scopes'])},
            'review_limits': {'operator_decisions': checkpoint, 'limits': decisions['review']}}
        if decisions.get('preview'):
            preview = decisions['preview']; audit_decisions['review_limits']['preview_review'] = {
                'inspection': preview['inspection'], 'findings': preview['findings'], 'reviewed_preview_paths': preview['path']}
        audit_plan = template_plan(audit_decisions, bundle['template']['path'], job, root)
        result_decisions = {'status': decisions['status'], 'reply': {'subject': decisions['reply']['subject'],
            'body': {'$text': decisions['reply']['body']}, 'language': decisions['reply'].get('language')}, 'blocker_catalog': catalog,
            'summary': {'actions': _summary_reasons(decisions, 'actions') + ['Source audit: ' + str((folder / 'audit.json').relative_to(root)) + '; operator decisions: ' + checkpoint['path']],
                'missing_information': _summary_reasons(decisions, 'missing'), 'risks': _summary_reasons(decisions, 'risks'),
                'odoo_records': {'$draft_refs': True, '$readback_refs': [bundle['verified_receipts']['path']] if bundle['verified_receipts'] else []},
                'payroll_case_ids': decisions['payroll_cases'], 'payroll_client_document_issues': decisions['payroll_issues'],
                'payroll_review_packages': [], 'odoo_context': {}}, 'cases': []}
        for key, identity in bundle['scopes'].items():
            chosen = decisions['scopes'][key]; checks = {}
            for code, check in decisions['checks'].get(key, {}).items():
                checks[code] = {'status': check['status'], 'evidence':
                    [{'$evidence': p} for p in check['evidence']] + ([{'$case_artifacts': check['artifact']}] if check['artifact'] else [])}
                if check['status'] == 'passed' and not checks[code]['evidence']: raise WorkCommandError('Passed check requires explicitly selected evidence')
            blockers = deepcopy(next(c['blockers'] for c in scaffold['filing_preparations']
                if (c['kind'], c['date_from'], c['date_to']) == (identity['kind'], identity['date_from'], identity['date_to'])))
            blockers += chosen['blocker']
            case = {k: identity[k] for k in ('kind', 'date_from', 'date_to')}
            assessment = decisions['exceptions'][chosen['assessment_exception']]['message'] if chosen.get('assessment_exception') else chosen['assessment']
            case.update(state=chosen['state'], assessment=assessment, blockers=blockers,
                        checks=checks, purpose=chosen['purpose'], correction_reference=chosen['correction_reference'])
            if chosen['trigger']: case['trigger'] = chosen['trigger']
            result_decisions['cases'].append(case)
        save_private(root, folder / 'audit-plan.json', audit_plan)
        save_private(root, folder / 'result-decisions.json', result_decisions)
        # Existing full native/artifact/schema validation before copying originals.
        checked = result_compose(scaffold, result_decisions, root, folder / 'result.json')
        if not checked.get('valid'): raise WorkCommandError('Result validation failed: ' + str(checked.get('issues'))[:512])
        phase = 'source_audit'
        audit = source_audit(audit_plan, job, root, folder / 'audit.json', operator_plan=checkpoint['path'])
        from .draft_annotations import record as record_draft_annotations
        record_draft_annotations(job, root, folder, decisions, template)
        return {**checked, 'audit': audit['audit'], 'decisions': checkpoint,
            'provenance': provenance_view(decisions, checkpoint),
            'next_action': 'Handoff validated. Finish the response; compose again only after changed inputs or a precise validation issue.',
            'sources': audit['documents'], 'scopes': len(bundle['scopes']),
            'exception_counts': {owner: sum(1 for e in exceptions if e['owner'] == owner) for owner in OWNERS},
            'unreviewed_source_ids': audit['unreviewed_or_unknown_source_coverage']}
    except Exception as error:
        save_private(root, folder / 'failure.json', {'phase': phase, 'ledger_dispatch': 'not_called', 'retried': False})
        if isinstance(error, (ValueError, KeyError, TypeError, UnicodeError)):
            raise WorkCommandError(str(error)[:768]) from None
        raise


def provenance_view(decisions, checkpoint):
    """One public pointer into the existing, pinned operator-note contract."""
    present = bool(decisions.get('notes', {}).get('field_sources'))
    result = {'state': 'retained' if present else 'not_recorded', 'evidence': checkpoint,
              'exact_pointer': '/decisions/notes/field_sources' if present else None}
    if present:
        result['inspect_argv'] = ['eisledger-odoo', 'inspect', '--saved', checkpoint['path'],
                                  '--sha256', checkpoint['sha256'], '--field', result['exact_pointer']]
    return result


def _summary_reasons(decisions, kind):
    return [decisions['exceptions'][value['exception']]['message'] if isinstance(value, dict) else value
            for value in decisions[kind]]


def _exception_evidence(root, name):
    reference=Evidence(path=name,sha256='0'*64)
    path=root/reference.path
    # verified_bytes checks canonical containment/symlinks before opening bytes.
    current=root
    for part in PurePosixPath(reference.path).parts:
        current=current/part
        if current.is_symlink():raise WorkCommandError('Symlink exception evidence forbidden')
    if not path.is_file() or path.stat().st_size>25*1024*1024:
        raise WorkCommandError('Missing/oversized exception evidence')
    reference=Evidence(path=name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    verified_bytes(root,reference)
    return reference.model_dump()
