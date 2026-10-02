"""Compact operator-selected empty-ledger intake; no classification or mutations.

Sol owns every judgment. This lane only proves current native emptiness, retains
source projections, and composes the ordinary audit/result contracts. Any native
unknown, existing work or changed evidence returns to the ordinary workbench.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from uuid import uuid4

from .accounting_workbench import MODEL
from .filing_preparation import verified_bytes
from .contracts import ALLOWED_STATUSES, AgentResult, Evidence
from .odoo_receipts import CURRENT, summaries
from .source_identifiers import load_catalog, select
from .workbench_audit import (_preview_review, _selected_facts, audit_template,
                              source_audit, template_plan)
from .workbench_artifacts import private_path, result_check, result_compose, result_scaffold
from .workbench_inspect import prepare_sources
from .workbench_help import INTAKE_ARCHIVE_POLICY

MODELS = ('account.move', 'account.bank.statement.line', 'lu.vat.declaration',
          'lu.annual.accounts', 'lu.annual.vat.declaration')

CONTRACT = {
    'archive_policy': INTAKE_ARCHIVE_POLICY,
    'selection': 'Sol selects this lane only when no supported ledger/configuration mutation is justified; otherwise use inspect/apply/settle.',
    'no_supported_mutation': 'Explicit nonempty evidence-backed reason; not a helper classification.',
    'audit': {
        'documents': 'Exact $source identifier and $source_excerpt fact selections copy only this document’s hash-bound text; full selections remain in operator evidence. Every current source exactly once: source_id, archive_path in archive/, disposition, facts.assessment and established facts, reviewed_pages. Optional unreadable_pages/native_receipts. No inferred year, visual review, relevance or passing checks.',
        'checks': 'Explicit operator checks; include request/body review and unresolved uncertainty. No automatic passed checks.',
        'exceptions': 'Explicit exceptions with owner and reason; internal capability/configuration gaps remain internal, not invented client questions.',
        'scope_assessment': 'Explicit source/request relevance and why no supported ledger/report work is available.',
        'review_limits': 'Explicit actual visual/text/body review coverage and limits; use exact source inspection for truncated projections.',
    },
    'result': 'Explicit status, reply {subject,body}, summary {actions,missing_information,odoo_records,risks,payroll_case_ids,payroll_client_document_issues,payroll_review_packages,odoo_context}, cases:[]. No ledger/report/employee records may be invented.',
    'status_values': sorted(ALLOWED_STATUSES),
    'summary_types': {'actions': 'string[]', 'missing_information': 'string[]', 'odoo_records': '[] in this lane',
                      'risks': 'string[]', 'payroll_case_ids': '[] in this lane',
                      'payroll_client_document_issues': '[] in this lane', 'payroll_review_packages': '[] in this lane',
                      'odoo_context': 'Strict empty object {}; runtime attaches native context after handoff. Never copy context command fields here.'},
    'prior_work': 'Retained prior audits are evidence-backed context, not new classifications. Inspect exact fields via private path/hash when truncated; acknowledge previous documents/answers and do not request another copy merely because absent from this email.',
    'fallback': 'Existing ledger/bank/report, unknown native count, changed company/source/message or unreviewed failed RPC requires ordinary workbench; this helper never posts or settles.',
}


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _atomic(workspace, destination, value=None, writer=None):
    """Publish complete private bytes exclusively; never truncate earlier evidence."""
    path = private_path(workspace, destination)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_name('.intake-' + uuid4().hex + '.json')
    try:
        if writer is not None:
            writer(str(temporary))
        else:
            payload = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        # Existing helpers use exclusive files. Sync them before publication too.
        with temporary.open('rb') as stream:
            os.fsync(stream.fileno())
        os.link(temporary, path)  # exclusive final publication, including races
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return {'path': str(path.relative_to(Path(workspace).resolve())), 'sha256': _hash(path)}
    finally:
        temporary.unlink(missing_ok=True)


def _load(workspace, selection):
    expected = None
    if isinstance(selection, dict):
        if set(selection) != {'path', 'sha256'}:
            raise ValueError('Select a private evidence path and SHA-256')
        expected = selection['sha256']
        selection = selection['path']
    path = private_path(workspace, selection)
    if not path.is_file() or path.stat().st_size > 25 * 1024 * 1024:
        raise ValueError('Missing or oversized intake evidence')
    if expected is not None and _hash(path) != expected:
        raise ValueError('Intake evidence SHA-256 changed')
    return json.loads(path.read_bytes()), path


def _identity(job, workspace):
    """Validate retained bytes, not just attachment metadata or visible excerpts."""
    job = Path(job).resolve()
    manifest = json.loads((job / 'document-extraction.json').read_text())
    for row in manifest['attachments']:
        verified_bytes(Path(workspace).resolve(), Evidence(path=row['source_path'], sha256=row['sha256']))
    # Catalog validates every full extracted channel, including truncated text.
    catalog_path = job / 'source-text.json'
    catalog = load_catalog(job, Path(workspace).resolve()) if catalog_path.exists() else None
    message = json.loads((job / 'job.json').read_text())
    return {'job_path': str(job), 'message_id': message['message'].get('message_id'),
            'job_sha256': _hash(job / 'job.json'),
            'manifest_sha256': _hash(job / 'document-extraction.json'),
            'catalog_sha256': _hash(catalog_path) if catalog_path.exists() else None}, catalog


def _native(client):
    try:
        projection = client.execute_kw(MODEL, 'inspect', [{'limit': 5}], {})
    except Exception as exc:
        return {'eligible': False, 'company': None, 'counts': {}, 'blockers': [
            {'owner': 'internal', 'reason': 'Native inspection unavailable; ordinary workbench required',
             'error_type': type(exc).__name__}]}, {}
    company = projection.get('company') if isinstance(projection, dict) else None
    reasons = []
    counts = {}
    if not isinstance(company, dict) or type(company.get('id')) is not int or company['id'] <= 0:
        return {'eligible': False, 'company': company, 'counts': counts,
                'blockers': [{'owner': 'internal', 'reason': 'Native company identity unavailable'}]}, projection
    for model in MODELS:
        try:
            count = client.execute_kw(model, 'search_count', [[['company_id', '=', company['id']]]],
                                      {'context': {'active_test': False}})
            if type(count) is not int or count < 0:
                raise ValueError('Invalid native count')
            counts[model] = count
            if count:
                reasons.append({'owner': 'internal', 'model': model, 'reason': 'Existing native work requires ordinary workbench', 'count': count})
        except Exception as exc:
            counts[model] = None
            reasons.append({'owner': 'internal', 'model': model,
                            'reason': 'Native emptiness unknown; inspect capability/configuration via ordinary workbench',
                            'error_type': type(exc).__name__})
    # Inspect itself must not contradict counts (including bounded projections).
    for name in ('open_moves', 'open_bank_movements'):
        if projection.get(name):
            reasons.append({'owner': 'internal', 'reason': 'Native projection contains existing work', 'field': name})
    if any(projection.get('has_more', {}).values()):
        reasons.append({'owner': 'internal', 'reason': 'Native projection is truncated; ordinary workbench required'})
    settlement = projection.get('settlement', {})
    if settlement.get('reports') or settlement.get('drafts') or settlement.get('drafts_has_more'):
        reasons.append({'owner': 'internal', 'reason': 'Existing native report scope requires ordinary workbench'})
    if settlement.get('has_more'):
        reasons.append({'owner': 'internal', 'reason': 'Native operation history truncated; exact status inspection required'})
    for operation in settlement.get('operations', []):
        if operation.get('state') != 'verified':
            reasons.append({'owner': 'internal', 'reason': 'Native operation requires recovery/readback before empty intake',
                            'key': operation.get('key'), 'state': operation.get('state')})
    return {'eligible': not reasons, 'company': deepcopy(company), 'counts': counts, 'blockers': reasons}, projection


def _receipt_feedback(job, workspace):
    """Own open command is pending only if a dispatched RPC is still uncertain.

    The ordinary result-only check excludes a current zero-RPC command. Intake
    also reads Odoo before checking: all of its dispatches must have succeeded.
    Previous commands and any current uncertain dispatch remain reviewable.
    """
    try:
        current = CURRENT.get()
        pending = []
        for row in summaries(job, workspace):
            own_complete = (current is not None and row['id'] == current.id
                            and row['rpc_started'] == row['rpc_succeeded']
                            and not row['blocked_pre_dispatch'])
            if (row['failed_or_uncertain'] and not row['ledger_rpc_proven_not_called']
                    and row['review'] is None and not own_complete):
                pending.append(row['id'])
    except (OSError, ValueError, KeyError, TypeError):
        return ['Odoo call receipts are unreadable; inspect private job evidence, do not replay accounting.']
    if not pending:
        return []
    return ['Unreviewed failed/uncertain Odoo calls: ' + ', '.join(pending[:40])
            + (f' (and {len(pending) - 40} more)' if len(pending) > 40 else '')]


def _projection_brief(projection):
    if not isinstance(projection, dict):
        return {}
    brief = {key: deepcopy(projection[key]) for key in (
        'company', 'open_moves', 'open_bank_movements', 'likely_matches', 'has_more') if key in projection}
    settlement = projection.get('settlement', {})
    brief['settlement'] = {key: deepcopy(settlement[key]) for key in (
        'operations', 'has_more', 'next_after', 'drafts_has_more') if key in settlement}
    drafts = settlement.get('drafts', [])
    brief['settlement']['drafts'] = [{key: deepcopy(row[key]) for key in (
        'id', 'model', 'record_id', 'fingerprint', 'scope', 'financial_year',
        'version_id', 'state', 'readiness', 'recomputed') if key in row} for row in drafts[:5]]
    brief['settlement']['draft_projection_has_more'] = len(drafts) > 5 or bool(settlement.get('drafts_has_more'))
    return brief


def _fallback(proof, issues=(), projection=None):
    return {'eligible': False, 'valid': False, 'fallback': 'ordinary_workbench',
            'native': proof, 'projection': _projection_brief(projection),
            'issues': list(issues), 'output_written': False,
            'external_authority': False}


def _prior_work(workspace, message_id):
    """Bounded local audit index; absent/unreadable history never means no history."""
    root = Path(workspace).resolve()
    internal = root / 'internal'
    if internal.is_symlink():
        return {'audits': [], 'has_more': True, 'unreadable': [
            {'path': 'internal', 'reason': 'Symlink history forbidden; prior audit coverage unknown'}]}, []
    if not internal.exists():
        return {'audits': [], 'has_more': False, 'unreadable': [], 'search': 'internal JSON audit shapes'}, []
    def modified(path):
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return 0  # The later read retains a precise unknown-history marker.
    paths = sorted(internal.rglob('*.json'), key=modified, reverse=True)
    rows, refs, unreadable = [], [], []
    budget, scanned_bytes = 8000, 0
    has_more = len(paths) > 256
    def bounded(value, size, pointer):
        if len(json.dumps(value, ensure_ascii=False).encode()) <= size:
            return deepcopy(value)
        return {'truncated': True, 'exact_pointer': pointer}
    for path in paths[:256]:
        if len(rows) >= 5 or scanned_bytes >= 8 * 1024 * 1024:
            has_more = True
            break
        name = str(path.relative_to(root))
        try:
            path = private_path(root, path)
            if path.stat().st_size > 4 * 1024 * 1024:
                unreadable.append({'path': name, 'reason': 'Private JSON exceeds audit-index limit; inspect exact evidence if relevant'})
                continue
            raw = path.read_bytes()
            scanned_bytes += len(raw)
            value = json.loads(raw)
        except (OSError, ValueError, TypeError):
            unreadable.append({'path': name, 'reason': 'Private JSON unreadable; history coverage unknown'})
            continue
        required = {'source_message_id', 'documents', 'checks', 'exceptions', 'scope_assessment', 'review_limits'}
        if not isinstance(value, dict) or not required <= set(value) or value.get('accounting_calculations') != 'Odoo only':
            continue
        if value['source_message_id'] == message_id:
            continue
        try:
            if not isinstance(value['documents'], list):
                raise ValueError('Invalid prior source inventory')
            documents, source_refs = [], []
            for index, doc in enumerate(value['documents']):
                if not isinstance(doc.get('facts'), dict):
                    raise ValueError('Invalid prior facts')
                source_ref = {'path': doc['archive_path'], 'sha256': doc['sha256']}
                verified_bytes(root, Evidence(**source_ref))
                source_refs.append(source_ref)
                if index < 6:
                    documents.append({**{key: deepcopy(doc[key]) for key in (
                        'source_id', 'source_path', 'sha256', 'archive_path', 'disposition')},
                        'assessment': bounded(doc['facts'].get('assessment'), 800, '/documents/' + str(index) + '/facts/assessment'),
                        'fact_fields': list(doc['facts'])[:20]})
            ref = {'path': name, 'sha256': hashlib.sha256(raw).hexdigest()}
            row = {'evidence': ref, 'source_message_id': value['source_message_id'], 'documents': documents,
                   'documents_has_more': len(value['documents']) > 6,
                   'exceptions': bounded(value['exceptions'], 1200, '/exceptions'),
                   'scope_assessment': bounded(value['scope_assessment'], 1000, '/scope_assessment')}
        except (OSError, ValueError, KeyError, TypeError):
            unreadable.append({'path': name, 'reason': 'Prior audit/source archive verification failed; retain exact exception'})
            continue
        size = len(json.dumps(row, ensure_ascii=False).encode())
        if size > budget:
            has_more = True
            break
        budget -= size
        rows.append(row)
        refs.append(ref)
        refs.extend(source_refs)
    return {'audits': rows, 'has_more': has_more, 'unreadable': unreadable[:10],
            'unreadable_has_more': len(unreadable) > 10,
            'search': 'Recent validated internal JSON audit shapes, at most 256 files/8 MiB; exact fields remain inspectable'}, refs


def prepare(client, job, workspace, destination):
    """Prepare a new job-private directory, returning a bounded editable contract."""
    job, root = Path(job).resolve(), Path(workspace).resolve()
    identity, catalog = _identity(job, root)
    proof, projection = _native(client)
    issues = _receipt_feedback(job, root)
    sources = prepare_sources(job, catalog or {'texts': {}})
    prior_work, prior_refs = _prior_work(root, identity['message_id'])
    if catalog is None and json.loads((job / 'document-extraction.json').read_text())['attachments']:
        proof['eligible'] = False
        proof['blockers'].append({'owner': 'internal', 'reason': 'Source catalog unavailable; exact source-channel inspection required'})
    if not proof['eligible'] or issues:
        return {**_fallback(proof, issues, projection), 'sources': sources, 'prior_work': prior_work}
    directory = private_path(root, Path(destination) / 'bundle.json').parent
    # A fresh directory guarantees per-job outputs cannot overwrite previous jobs.
    directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory.mkdir(mode=0o700)
    template = audit_template(job, root) if catalog is not None else {
        'schema_version': 1, 'source_message_id': identity['message_id'], 'source_inventory': [],
        'receipt_evidence': [], 'plan': {'documents': [], 'checks': {}, 'exceptions': [],
                                       'scope_assessment': {}, 'review_limits': {}},
        'semantics': 'No attachments or extracted catalog exist; Sol supplies all request judgments.'}
    template_ref = _atomic(root, directory / 'audit-template.json', template)
    scaffold_ref = _atomic(root, directory / 'result-scaffold.json',
                           writer=lambda path: result_scaffold({'reports': []}, root, path))
    editable = {'no_supported_mutation': None,
                'audit': {'documents': [{
                    'source_id': row['source_id'], 'archive_path': None, 'disposition': None,
                    'facts': {'assessment': None}, 'reviewed_pages': None,
                    'unreadable_pages': [], 'native_receipts': [],
                } for row in template['plan']['documents']],
                          'checks': None, 'exceptions': None,
                          'scope_assessment': None, 'review_limits': None},
                'result': {'status': None, 'reply': {'subject': None, 'body': None},
                           'summary': {'actions': None, 'missing_information': None, 'odoo_records': [],
                                       'risks': None, 'payroll_case_ids': [],
                                       'payroll_client_document_issues': [], 'payroll_review_packages': [],
                                       'odoo_context': {}}, 'cases': []}}
    decisions_ref = _atomic(root, directory / 'decisions.json', editable)
    bundle_ref = _atomic(root, directory / 'bundle.json', {
        'schema_version': 1, 'identity': identity, 'native': proof, 'projection': projection,
        'prior_work': prior_work, 'prior_evidence': prior_refs,
        'sources': sources, 'source_manifest': json.loads((job / 'document-extraction.json').read_text()),
        'request_message': json.loads((job / 'job.json').read_text())['message'],
        'catalog': catalog, 'audit_template': template_ref, 'result_scaffold': scaffold_ref,
        'decisions_template': decisions_ref, 'contract': CONTRACT,
    })
    return {'eligible': True, 'bundle': bundle_ref, 'decisions_template': decisions_ref,
            'native': proof, 'sources': sources, 'prior_work': prior_work, 'contract': CONTRACT,
            'external_authority': False}


def _fact_source_values(value, source, catalog):
    """Copy exact identifier selectors only from this declared document's bytes."""
    if isinstance(value, dict):
        if '$source' in value:
            if set(value) != {'$source'}:
                raise ValueError('A $source reference cannot contain other keys')
            spec = value['$source']
            # Existing selector validates token/line/column/delimiter boundaries.
            copied = select(catalog or {'texts': {}}, spec)
            text = spec.split(':', 1)[0] if isinstance(spec, str) else spec['text']
            selected = catalog['texts'][text]
            if (selected['source_path'], selected['source_sha256']) != (source['source_path'], source['sha256']):
                raise ValueError('Fact $source selector belongs to a different retained document')
            return copied
        return {key: _fact_source_values(child, source, catalog) for key, child in value.items()}
    if isinstance(value, list):
        return [_fact_source_values(child, source, catalog) for child in value]
    return value


def _audit_preflight(plan, job, root, catalog):
    """Validate local audit selections without archiving or dispatching to Odoo.

    Reuse the source-audit fact/preview resolvers. Only mechanical inventory,
    path, page and type checks live here; source_audit remains the committing
    evidence writer and repeats its checks against current bytes afterward.
    """
    if not isinstance(plan['review_limits'], dict):
        raise ValueError('Explicit actual review-limit object required')
    manifest = json.loads((job / 'document-extraction.json').read_text())['attachments']
    catalog_cache = {}
    for decision in plan['documents']:
        source = manifest[decision['source_id'] - 1]
        disposition = decision['disposition']
        if not isinstance(disposition, str) or not disposition.strip():
            raise ValueError('Explicit source disposition required')
        if decision['native_receipts'] != []:
            raise ValueError('Native receipt selections require ordinary workbench; empty-intake has no ledger records')
        archive = Evidence(path=decision['archive_path'], sha256=source['sha256'])
        if PurePosixPath(archive.path).parts[0] != 'archive':
            raise ValueError('Select a canonical archive category/native fiscal folder from evidence')
        path = root / archive.path
        for parent in [path, *path.parents]:
            if parent == root:
                break
            if parent.is_symlink():
                raise ValueError('Symlink archive forbidden')
            if parent != path and parent.exists() and not parent.is_dir():
                raise ValueError('Archive parent is not a directory')
        if path.exists():
            verified_bytes(root, archive)
        pages = source.get('page_count')
        reviewed, unreadable = decision['reviewed_pages'], decision['unreadable_pages']
        for selected in (reviewed, unreadable):
            if (not isinstance(selected, list) or any(type(page) is not int or page <= 0
                    or type(pages) is int and page > pages for page in selected)
                    or len(selected) != len(set(selected))):
                raise ValueError('Review coverage uses distinct actual page numbers')
        if set(reviewed) & set(unreadable):
            raise ValueError('A page cannot be claimed reviewed and unreadable')
        decision['facts'] = _fact_source_values(decision['facts'], source, catalog)
        _selected_facts(decision['facts'], job, root, source, [], {}, catalog_cache)
    preview = plan['review_limits'].get('preview_review')
    if preview is not None:
        if not isinstance(preview, dict):
            raise ValueError('Preview review is an explicit coverage/findings object')
        if 'inspection' in preview:
            _preview_review(root, preview)


def compose(client, job, workspace, bundle, decisions, destination):
    """Revalidate emptiness and compose explicit Sol judgments into normal evidence."""
    job, root = Path(job).resolve(), Path(workspace).resolve()
    saved, bundle_path = _load(root, bundle)
    if saved.get('schema_version') != 1 or saved.get('native', {}).get('eligible') is not True:
        raise ValueError('Select a verified eligible intake bundle')
    identity, catalog = _identity(job, root)
    if identity != saved['identity']:
        raise ValueError('Job/source/message identity changed; prepare new evidence via ordinary workbench')
    for reference in saved.get('prior_evidence', []):
        verified_bytes(root, Evidence(**reference))
    selected, selected_path = _load(root, decisions)
    if set(selected) != {'no_supported_mutation', 'audit', 'result'}:
        raise ValueError('Intake decisions need no_supported_mutation, audit and result')
    if not isinstance(selected['no_supported_mutation'], str) or not selected['no_supported_mutation'].strip():
        raise ValueError('Sol must explain why no supported mutation is available')
    result = deepcopy(selected['result'])
    if not isinstance(result, dict) or set(result) != {'status', 'reply', 'summary', 'cases'} or result['cases'] != []:
        raise ValueError('Supply explicit empty-scope result judgments; other work uses ordinary workbench')
    if not isinstance(result['summary'], dict) or result['summary'].get('odoo_records') != [] or any(
            result['summary'].get(name) for name in ('payroll_case_ids', 'payroll_client_document_issues', 'payroll_review_packages')):
        raise ValueError('Native or payroll record claims require ordinary workbench/readback')
    audit_decisions = selected['audit']
    if not isinstance(audit_decisions, dict) or not isinstance(audit_decisions.get('scope_assessment'), dict):
        raise ValueError('Explicit scope assessment object required')
    exceptions = audit_decisions.get('exceptions')
    if not isinstance(exceptions, list) or any(not isinstance(e, dict) or not isinstance(e.get('owner'), str)
            or not e['owner'].strip() or not isinstance(e.get('reason'), str) or not e['reason'].strip() for e in exceptions):
        raise ValueError('Every exception needs an explicit owner and precise reason')
    _, template_path = _load(root, saved['audit_template'])
    scaffold, _ = _load(root, saved['result_scaffold'])
    AgentResult.model_validate({**deepcopy(scaffold), 'status': result['status'],
                                'reply': result['reply'], 'summary': result['summary']})
    if (result['reply']['subject'] == scaffold['reply']['subject']
            or result['reply']['body'] == scaffold['reply']['body']
            or any(risk in result['summary']['risks'] for risk in scaffold['summary']['risks'])):
        raise ValueError('Unfinished result scaffold: supply actual operator reply and summary')
    plan = template_plan(audit_decisions, template_path, job, root)
    _audit_preflight(plan, job, root, catalog)
    plan['checks']['intake_native_proof'] = {
        'evidence': {'path': str(bundle_path.relative_to(root)), 'sha256': _hash(bundle_path)},
        'meaning': 'Read-only emptiness/configuration proof; not an accounting or source-review check',
    }
    plan['scope_assessment']['operator_no_supported_mutation'] = selected['no_supported_mutation']
    final = private_path(root, destination)
    audit_path = final.with_name(final.stem + '-source-audit.json')
    if final.exists() or audit_path.exists():
        raise FileExistsError('Use new job-private result/audit destinations')
    for parent in final.parents:
        if parent == root:
            break
        if parent.exists() and not parent.is_dir():
            raise ValueError('Private result parent is not a directory')
    # All local decisions/schema/source/path checks precede native dispatch. A
    # correctable local mistake must not manufacture an uncertain RPC receipt.
    proof, projection = _native(client)
    issues = _receipt_feedback(job, root)
    if not proof['eligible'] or proof['company'] != saved['native']['company'] or issues:
        if proof['company'] != saved['native']['company']:
            issues = [*issues, 'Native company configuration changed; ordinary workbench required']
        return _fallback(proof, issues, projection)
    audit = _atomic(root, audit_path, writer=lambda path: source_audit(
        plan, job, root, path, operator_plan=selected_path))
    # Durable reference only: attaching evidence never changes operator checks.
    actions = result['summary'].get('actions')
    if not isinstance(actions, list):
        raise ValueError('Explicit result actions array required')
    actions.append('Source audit retained: ' + audit['path'] + ' (SHA-256 ' + audit['sha256'] + ')')
    def write_result(path):
        outcome = result_compose(scaffold, result, root, path)
        if not outcome.get('valid'):
            raise ValueError('Result validation failed: ' + str(outcome.get('issues', 'unknown')))
    _atomic(root, final, writer=write_result)
    issues = _receipt_feedback(job, root)
    if issues:
        return {**_fallback(proof, issues, projection), 'audit': audit, 'output_written': True}
    return {**result_check(final, root), 'audit': audit, 'eligible': True,
            'external_authority': False}
