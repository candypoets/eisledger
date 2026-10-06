"""Bounded, verified prior observations; never current accounting decisions.

Original, archive, audit and authored-plan bytes stay outside the working set.
Hash equality identifies prior evidence only; it never proves visual review,
current relevance, treatment, native state or readiness.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import private_path


def _questions(authored):
    """Normalize authored questions, retaining pointers to their exact source cells."""
    if not isinstance(authored, dict):
        return None
    decisions = authored.get('decisions')
    if isinstance(decisions, dict):
        info = decisions.get('missing')
        pointer = '/decisions/missing'
        exceptions = decisions.get('exceptions', {})
        if not isinstance(info, list) or not isinstance(exceptions, dict):
            return None
        values, references = [], []
        for index, item in enumerate(info):
            target = pointer + '/' + str(index)
            if isinstance(item, str):
                values.append(item)
            elif isinstance(item, dict) and set(item) == {'exception'} and isinstance(item['exception'], str):
                key = item['exception']
                exception = exceptions.get(key)
                if not isinstance(exception, dict) or not isinstance(exception.get('message'), str):
                    return None
                values.append(exception['message'])
                target = '/decisions/exceptions/' + key.replace('~', '~0').replace('/', '~1') + '/message'
            else:
                return None
            references.append(target)
        return pointer, values, references
    result = authored.get('result')
    summary = result.get('summary') if isinstance(result, dict) else None
    info = summary.get('missing_information') if isinstance(summary, dict) else None
    if isinstance(info, list) and all(isinstance(item, str) for item in info):
        pointer = '/result/summary/missing_information'
        return pointer, info, [pointer + '/' + str(i) for i in range(len(info))]
    return None


def prior_work(workspace, message_id, current_sources=(), *, max_files=256,
               max_scan_bytes=8 * 1024 * 1024, max_audits=5,
               max_documents=6, max_bytes=8000, max_evidence_bytes=32 * 1024 * 1024):
    """Return (compact prior projection, verified evidence references), no RPC.

    Current sources are trusted inventory rows, not source judgments. Matches
    prioritize inspection context without copying prior decisions into this job.
    All retained references must be reverified before later composition.
    """
    limits = (max_files, max_scan_bytes, max_audits, max_documents, max_bytes, max_evidence_bytes)
    if any(type(n) is not int or n < 1 for n in limits):
        raise ValueError('Positive bounded history limits required')
    if max_bytes < 1024:
        raise ValueError('History projection needs at least 1024 bytes for explicit unknown/lineage markers')
    root = Path(workspace).resolve()
    internal = root / 'internal'
    semantics = ('Prior operator observations only. Equal source hashes do not establish '
                 'current relevance, treatment, readiness or fresh visual review. '
                 'Read the current request and assess changes; source images remain available.')
    projection = {'audits': [], 'has_more': False, 'unreadable': [],
                  'unreadable_has_more': False, 'semantics': semantics,
                  'search': 'Recent validated internal JSON audit shapes; exact hash-bound fields remain inspectable'}
    if internal.is_symlink():
        projection.update(has_more=True, unreadable=[{'path': 'internal',
            'reason': 'Symlink history forbidden; prior audit coverage unknown'}])
        return projection, []
    if not internal.exists():
        return projection, []
    matches = {}
    for index, source in enumerate(current_sources, 1):
        if not isinstance(source, dict) or not isinstance(source.get('sha256'), str):
            raise ValueError('Current history matching needs trusted source inventory rows')
        matches.setdefault(source['sha256'], []).append({
            'source_id': source.get('source_id', index),
            'source_path': source.get('source_path', source.get('stored_path'))})

    def modified(path):
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return 0

    def bounded(value, size, pointer):
        if len(json.dumps(value, ensure_ascii=False).encode()) <= size:
            return deepcopy(value)
        return {'truncated': True, 'exact_pointer': pointer}

    evidence_bytes, verified = 0, {}

    def verify(ref):
        nonlocal evidence_bytes
        reference = Evidence(**ref)
        key = (reference.path, reference.sha256)
        if key in verified:
            return deepcopy(verified[key])
        size = (root / reference.path).stat().st_size
        if size > max_evidence_bytes - evidence_bytes:
            raise ValueError('Prior evidence byte limit; coverage unknown')
        verified_bytes(root, reference)
        evidence_bytes += size
        verified[key] = {'path': reference.path, 'sha256': reference.sha256}
        return deepcopy(verified[key])

    paths = sorted(internal.rglob('*.json'), key=modified, reverse=True)
    projection['has_more'] = len(paths) > max_files
    refs, scanned_bytes = [], 0
    required = {'source_message_id', 'documents', 'checks', 'exceptions', 'scope_assessment', 'review_limits'}
    for path in paths[:max_files]:
        if len(projection['audits']) >= max_audits or scanned_bytes >= max_scan_bytes:
            projection['has_more'] = True
            break
        name = str(path.relative_to(root))
        try:
            path = private_path(root, path)
            size = path.stat().st_size
            if size > 4 * 1024 * 1024:
                raise ValueError('Private JSON exceeds audit-index limit')
            if size > max_scan_bytes - scanned_bytes:
                projection['has_more'] = True
                break
            raw = path.read_bytes()
            scanned_bytes += len(raw)
            value = json.loads(raw)
        except (OSError, ValueError, TypeError):
            projection['unreadable'].append({'path': name, 'reason': 'Private JSON unreadable or oversized; history coverage unknown'})
            continue
        if not isinstance(value, dict):
            continue
        if not required <= set(value) or value.get('accounting_calculations') != 'Odoo only':
            if ({'reviewed_sources', 'message_id', 'native_verification'} <= set(value)
                    or {'source_message_id', 'documents', 'accounting_calculations'} <= set(value)):
                projection['unreadable'].append({'path': name,
                    'reason': 'Prior audit layout unsupported or incomplete; exact evidence inspection required, history coverage unknown'})
            continue
        if value['source_message_id'] == message_id:
            continue
        try:
            if (not isinstance(value['documents'], list) or not isinstance(value['checks'], dict)
                    or not isinstance(value['exceptions'], list) or not isinstance(value['scope_assessment'], dict)
                    or not isinstance(value['review_limits'], dict)):
                raise ValueError('Invalid prior audit shape')
            ref = {'path': name, 'sha256': hashlib.sha256(raw).hexdigest()}
            # Recheck after parsing; an overwrite during projection cannot be admitted.
            verify(ref)
            plan = value.get('operator_selection')
            if plan is not None:
                private_path(root, plan['path'])
            plan_ref = verify(plan) if plan is not None else None
            prior_questions = {'evidence': plan_ref, 'exact_pointer': None,
                               'status': 'unknown', 'value': None,
                               'meaning': 'Earlier operator-selected requests only; no current answered state inferred'}
            if plan_ref:
                plan_path = private_path(root, plan_ref['path'])
                if plan_path.stat().st_size <= 1024 * 1024:
                    plan_bytes = plan_path.read_bytes()
                    if hashlib.sha256(plan_bytes).hexdigest() != plan_ref['sha256']:
                        raise ValueError('Operator plan changed while selecting prior questions')
                    try:
                        authored = json.loads(plan_bytes)
                    except (ValueError, UnicodeError):
                        authored = None
                    selected = _questions(authored)
                    if selected is not None:
                        question_pointer, info, pointers = selected
                        prior_questions.update(status='retained', exact_pointer=question_pointer,
                            value=bounded(info, 1200, question_pointer),
                            value_pointers=pointers if len(json.dumps(pointers)) <= 1200 else None,
                            inspect_argv=['eisledger-odoo', 'inspect', '--saved', plan_ref['path'],
                                          '--sha256', plan_ref['sha256'], '--field', question_pointer])
                else:
                    prior_questions['status'] = 'unknown: operator plan exceeds question-selection parse limit'
            source_refs, documents, ids = [], [], set()
            ordered = sorted(enumerate(value['documents']),
                             key=lambda pair: pair[1].get('sha256') not in matches)
            for index, doc in ordered:
                if (not isinstance(doc, dict) or not isinstance(doc.get('facts'), dict)
                        or type(doc.get('source_id')) is not int or doc['source_id'] < 1
                        or doc['source_id'] in ids or not isinstance(doc.get('disposition'), str)):
                    raise ValueError('Invalid prior source facts/identity')
                ids.add(doc['source_id'])
                original_ref = verify({'path': doc['source_path'], 'sha256': doc['sha256']})
                archive_ref = verify({'path': doc['archive_path'], 'sha256': doc['sha256']}) if doc.get('archive_path') else None
                source_refs.extend([original_ref] + ([archive_ref] if archive_ref else []))
                pages = doc.get('page_count')
                coverage = {}
                for field in ('reviewed_pages', 'unreadable_pages', 'unreviewed_pages'):
                    selected = doc.get(field)
                    if selected is not None and (not isinstance(selected, list)
                            or any(type(p) is not int or p < 1 or type(pages) is int and p > pages for p in selected)
                            or len(selected) != len(set(selected))):
                        raise ValueError('Invalid prior page coverage')
                    coverage[field] = bounded(selected, 250, '/documents/' + str(index) + '/' + field)
                claimed = [set(doc.get(field) or []) for field in
                           ('reviewed_pages', 'unreadable_pages', 'unreviewed_pages')]
                if any(claimed[a] & claimed[b] for a, b in ((0, 1), (0, 2), (1, 2))):
                    raise ValueError('Conflicting prior page coverage')
                if len(documents) < max_documents:
                    pointer = '/documents/' + str(index)
                    facts = {key: bounded(item, 180, pointer + '/facts/' + key.replace('~', '~0').replace('/', '~1'))
                             for key, item in doc['facts'].items() if key != 'retained_source_text'}
                    documents.append({**{key: deepcopy(doc[key]) for key in (
                        'source_id', 'source_path', 'sha256', 'archive_path', 'disposition')},
                        'current_source_matches': deepcopy(matches.get(doc['sha256'], [])),
                        'original_evidence': original_ref, 'archive_evidence': archive_ref,
                        'assessment': bounded(doc['facts'].get('assessment'), 800, pointer + '/facts/assessment'),
                        'fact_fields': list(doc['facts'])[:20], 'fact_fields_has_more': len(doc['facts']) > 20,
                        'facts': bounded(facts, 900, pointer + '/facts'),
                        'page_count': pages, 'prior_operator_coverage': coverage,
                        'exact_fields': {'document': pointer, 'facts': pointer + '/facts'},
                        'visual_review_reused': False})
            row = {'evidence': ref, 'source_message_id': value['source_message_id'],
                   'operator_selection': plan_ref,
                   'operator_selection_status': 'verified bytes' if plan_ref else 'not retained; no authored-plan proof',
                   'prior_missing_information': prior_questions,
                   'documents': documents, 'documents_has_more': len(value['documents']) > max_documents,
                   'exceptions': bounded(value['exceptions'], 1200, '/exceptions'),
                   'scope_assessment': bounded(value['scope_assessment'], 1000, '/scope_assessment'),
                   'exact_fields': {'checks': '/checks', 'exceptions': '/exceptions',
                                    'scope_assessment': '/scope_assessment', 'review_limits': '/review_limits'}}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            projection['unreadable'].append({'path': name,
                'reason': 'Prior audit/original/archive/operator-plan verification failed; prior evidence unknown',
                'evidence_limit_reached': 'byte limit' in str(error)})
            if 'byte limit' in str(error):
                projection['has_more'] = True
                break
            continue
        # Keep references and exact pointers when observations exceed the working
        # set. Do not discard an entire valid audit merely because it has many
        # facts; do not suggest omitted documents were absent.
        def projected_size():
            candidate = {**projection, 'audits': projection['audits'] + [row],
                         'unreadable': projection['unreadable'][:10]}
            return len(json.dumps(candidate, ensure_ascii=False).encode())
        while row['documents'] and projected_size() > max_bytes:
            row['documents'].pop()
            row['documents_has_more'] = True
        if projected_size() > max_bytes:
            projection['has_more'] = True
            break
        projection['audits'].append(row)
        refs.extend([ref] + ([plan_ref] if plan_ref else []) + source_refs)
    projection['unreadable_has_more'] = len(projection['unreadable']) > 10
    projection['unreadable'] = projection['unreadable'][:10]
    # Later unreadable files must not inflate an already-admitted projection.
    while len(json.dumps(projection, ensure_ascii=False).encode()) > max_bytes:
        if projection['audits']:
            row = projection['audits'][-1]
            if row['documents']:
                row['documents'].pop()
                row['documents_has_more'] = True
            else:
                projection['audits'].pop()
                projection['has_more'] = True
        elif projection['unreadable']:
            projection['unreadable'].pop()
            projection['unreadable_has_more'] = True
        else:
            break
    refs = list({(ref['path'], ref['sha256']): ref for ref in refs}.values())
    return projection, refs
