"""Mechanical artifact inspection and result packaging, never accounting arithmetic.

Compare native exported fields with immutable snapshots. This is not source
classification, ledger calculation, expert review, or proof of visual review.
"""
from __future__ import annotations
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import subprocess

from lxml import etree
from pydantic import ValidationError

from .contracts import AgentResult, Blocker, CHECKS, Evidence
from .filing_preparation import verified_bytes


def private_path(workspace, destination):
    root = Path(workspace).resolve()
    path = Path(destination)
    path = path if path.is_absolute() else root / path
    relative = path.relative_to(root)
    Evidence(path=str(relative), sha256='0' * 64)
    if relative.parts[0] != 'internal':
        raise ValueError('Helper output belongs in private internal evidence')
    if any((root.joinpath(*relative.parts[:i])).is_symlink() for i in range(1, len(relative.parts) + 1)):
        raise ValueError('Private helper output cannot use symlinks')
    return path


def save_private(workspace, destination, value):
    path = private_path(workspace, destination)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
    with path.open('xb') as output:
        output.write(payload)
    path.chmod(0o600)
    return {'path': str(path.relative_to(Path(workspace).resolve())),
            'sha256': hashlib.sha256(payload).hexdigest()}


def settlement_brief(value):
    return {'reports': [{k: row[k] for k in ('kind', 'model', 'record_id', 'scope', 'financial_year',
                        'version_id', 'state', 'readiness', 'blockers', 'recomputed') if k in row}
                       | {'artifact_count': len(row.get('delivered_artifacts', []))}
                       | {'working_artifact_count': len(row.get('working_artifacts', []))}
                       for row in value.get('reports', [])],
            'blockers': value.get('blockers', []),
            'export_errors': value.get('export_errors', []),
            'delivery_state': value.get('delivery_state'),
            'native_observation': value.get('native_observation'),
            'open_bank_movements': value.get('open_bank_movements'), 'external_authority': False}


def artifact_bytes(workspace, row):
    path = Path(row['path'])
    root = Path(workspace).resolve()
    relative = str(path.relative_to(root)) if path.is_absolute() else str(path)
    ref = Evidence(path=relative, sha256=row['sha256'])
    return ref, verified_bytes(root, ref)


def same_number(actual, expected):
    """Representation comparison only: no rounding, sums or derived amounts."""
    try:
        a, b = (Decimal(str(x).replace(',', '.')) for x in (actual, expected))
        return a.is_finite() and b.is_finite() and a == b
    except (InvalidOperation, ValueError):
        return False


def compare_fields(actual, expected):
    errors = []
    for form in set(actual) | set(expected):
        found, wanted = actual.get(form, {}), expected.get(form, {})
        for field in set(found) | set(wanted):
            if field not in found or field not in wanted or not same_number(found[field], wanted[field]):
                errors.append({'form': form, 'field': field, 'native': wanted.get(field), 'exported': found.get(field)})
    return errors


def xml_fields(content, snapshot=None):
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    root = etree.fromstring(content, parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError('DTD is forbidden')
    fields = {}
    for declaration in root.findall('.//{*}Declaration'):
        form = declaration.attrib['type']
        if form in fields:
            raise ValueError('Duplicate XML form')
        rows = fields[form] = {}
        for node in declaration.findall('{*}FormData/*'):
            if etree.QName(node).localname in {'NumericField', 'Choice'}:
                key = node.attrib['id']
                if (snapshot is not None and etree.QName(node).localname == 'Choice'
                        and key not in snapshot['forms'].get(form, {})):
                    # Native presentation choices (e.g. PCN 2947-2949) are not
                    # financial snapshot cells; exact bytes/native validation
                    # retain them. Do not fabricate their accounting meaning.
                    continue
                if key in rows:
                    raise ValueError('Duplicate XML financial field')
                rows[key] = node.text
    if not fields:
        raise ValueError('Unsupported XML financial-field contract')
    return fields


def xml_comparison(content, snapshot):
    actual = xml_fields(content, snapshot)
    expected = {}
    omitted_zeros = 0
    for form, values in snapshot['forms'].items():
        expected[form] = {}
        for key, value in values.items():
            if key in actual.get(form, {}) or not same_number(value, '0'):
                expected[form][key] = value
            else:
                # The native XML generator intentionally omits optional zero
                # cells. Native validation owns required/presence constraints;
                # the full PDF comparison below still checks every zero cell.
                omitted_zeros += 1
    return compare_fields(actual, expected), omitted_zeros


def pdf_fields(text, kind, snapshot):
    fields = {}
    if kind == 'pdf':
        for form, key, value in re.findall(r'^\s*([A-Z][A-Z0-9_]+)\s+(\d+)\s+(-?\d+(?:\.\d+)?)\s*$', text, re.M):
            rows = fields.setdefault(form, {})
            if key in rows:
                raise ValueError('Duplicate PDF financial field')
            rows[key] = value
        return fields
    form = {'pcn': 'CA_PLANCOMPTA', 'balance': 'CA_BILANABR', 'pnl': 'CA_COMPPABR'}.get(kind)
    if not form or form not in snapshot['forms']:
        raise ValueError('Unsupported native PDF field contract; inspect explicitly')
    pair = kind != 'pcn'
    rows = fields[form] = {}
    pattern = r'^\s*(\d{3,4})\s+.+?\s+(-?\d+\.\d{2})' + (r'\s+(-?\d+\.\d{2})' if pair else '') + r'\s*$'
    for line in text.splitlines():
        match = re.match(pattern, line)
        if not match:
            continue
        key = match[1]
        if key in rows:
            raise ValueError('Duplicate statement financial field')
        rows[key] = match[2]
        if pair:
            # Adjacent current/previous native form IDs, not amount arithmetic.
            rows[str(int(key) + 1)] = match[3]
    return fields


def page_layout(content):
    root = etree.fromstring(content, etree.XMLParser(resolve_entities=False, no_network=True))
    pages, issues = [], []
    for index, page in enumerate(root.findall('.//{*}page'), 1):
        words = page.findall('.//{*}word')
        width, height = float(page.attrib['width']), float(page.attrib['height'])
        bad = not words or any(float(word.attrib['xMin']) < 0 or float(word.attrib['yMin']) < 0
                              or float(word.attrib['xMax']) > width or float(word.attrib['yMax']) > height for word in words)
        pages.append({'page': index, 'word_count': len(words), 'text_within_page': not bad})
        if bad:
            issues.append(index)
    if not pages:
        raise ValueError('No PDF pages inspected')
    return pages, issues


def artifact_check(settlement, workspace, destination):
    root = Path(workspace).resolve()
    folder = private_path(root, destination)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    checked, exceptions = [], []
    for report in settlement.get('reports', []):
        delivered = report.get('delivered_artifacts', [])
        if not delivered:
            exceptions.append({'model': report['model'], 'id': report['record_id'], 'reason': 'no_native_artifacts', 'blockers': report.get('blockers', [])})
            continue
        artifacts = {Path(row['path']).stem: artifact_bytes(root, row) for row in delivered}
        snapshot = json.loads(artifacts['snapshot_json'][1])
        version = report['version_id']
        errors, omitted_zeros = xml_comparison(artifacts['xml'][1], snapshot)
        row = {'version_id': version, 'model': report['model'], 'record_id': report['record_id'], 'scope': report['scope'],
               'artifact_hashes_verified': len(artifacts), 'xml_fields': sum(len(v) for v in snapshot['forms'].values()),
               'xml_field_errors': errors, 'native_optional_zero_cells_omitted': omitted_zeros,
               'xml_presence_constraints': 'owned_by_retained_native_validation',
               'native_validation': json.loads(artifacts['validation_report'][1]), 'pdfs': []}
        for kind, (ref, content) in artifacts.items():
            if not ref.path.endswith('.pdf'):
                continue
            pdf = root / ref.path
            stem = 'v' + str(version) + '-' + kind
            text_path, layout_path = folder / (stem + '.txt'), folder / (stem + '.bbox.html')
            subprocess.run(['pdftotext', '-layout', str(pdf), str(text_path)], check=True, capture_output=True, timeout=60)
            subprocess.run(['pdftotext', '-bbox', str(pdf), str(layout_path)], check=True, capture_output=True, timeout=60)
            text = text_path.read_text()
            pages, flagged = page_layout(layout_path.read_bytes())
            actual = pdf_fields(text, kind, snapshot)
            wanted = snapshot['forms'] if kind == 'pdf' else {next(iter(actual)): snapshot['forms'][next(iter(actual))]}
            field_errors = compare_fields(actual, wanted)
            metadata_errors = []
            for value in (report['artifacts']['xml_sha256'], report['artifacts']['snapshot_sha256']):
                if value not in text:
                    metadata_errors.append('native_hash_not_printed:' + value)
            if kind != 'pdf':
                for key in ('company_name', 'period_start', 'period_end', 'currency'):
                    if str(snapshot.get(key, '')) not in text or not snapshot.get(key):
                        metadata_errors.append('native_identity_or_period_missing:' + key)
            selected = sorted(set([1, len(pages)] + flagged))
            previews = []
            for page in selected:
                target = folder / (stem + '-page-' + str(page))
                subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-singlefile', '-scale-to', '1500', '-png', str(pdf), str(target)],
                               check=True, capture_output=True, timeout=60)
                previews.append({'page': page, 'path': str(target.with_suffix('.png').relative_to(root))})
            row['pdfs'].append({'path': ref.path, 'pages': pages, 'pages_checked': len(pages), 'flagged_pages': flagged, 'financial_fields_compared': sum(len(v) for v in wanted.values()),
                'field_errors': field_errors, 'metadata_errors': metadata_errors,
                'text_path': str(text_path.relative_to(root)), 'layout_path': str(layout_path.relative_to(root)),
                'visual_previews': previews, 'visual_review': 'pending_agent_review'})
        checked.append(row)
    valid = not exceptions and all(not r['xml_field_errors'] and all(not p['field_errors'] and not p['metadata_errors'] and not p['flagged_pages'] for p in r['pdfs']) for r in checked)
    evidence = save_private(root, folder / 'inspection.json', {'schema_version': 1, 'mechanical_checks_passed': valid,
        'reports': checked, 'exceptions': exceptions, 'external_authority': False, 'visual_review_claim': False})
    return {'inspection': evidence, 'mechanical_checks_passed': valid, 'exceptions': exceptions,
            'reports': [{'version_id': row['version_id'], 'xml_field_error_count': len(row['xml_field_errors']),
                'xml_field_errors': row['xml_field_errors'][:10],
                'pdfs': [{'path': pdf['path'], 'pages_checked': len(pdf['pages']),
                         'flagged_pages': pdf['flagged_pages'], 'field_error_count': len(pdf['field_errors']),
                         'field_errors': pdf['field_errors'][:10], 'metadata_errors': pdf['metadata_errors'],
                         'visual_previews': pdf['visual_previews']} for pdf in row['pdfs']]} for row in checked]}


def result_scaffold(settlement, workspace, destination):
    cases = []
    for report in settlement.get('reports', []):
        scope = report['scope']
        annual = report['kind'] == 'year_end'
        annual_vat = report['kind'] == 'annual_vat'
        artifacts = []
        for row in report.get('delivered_artifacts', []):
            ref, payload = artifact_bytes(workspace, row)
            kind = Path(ref.path).stem
            pdf, xml = ref.path.endswith('.pdf'), ref.path.endswith('.xml')
            artifacts.append({**ref.model_dump(), 'role': 'review_pdf' if pdf else 'filing_export' if xml else 'supporting_document',
                'content_type': 'application/pdf' if pdf else 'application/xml' if xml else 'application/json',
                'generator': 'Odoo ecdf.filing.version', 'generator_version': 'immutable-v' + str(report['version_id']),
                'schema_id': 'ecdf-v2' if xml else None,
                'odoo_records': [{'model': report['model'], 'id': report['record_id'], 'payload_sha256': None},
                                 {'model': 'ecdf.filing.version', 'id': report['version_id'], 'payload_sha256': report['artifacts']['snapshot_sha256']}]})
        export_blockers = [{'code': row['reason'], 'message': json.dumps(row)}
                           for row in settlement.get('export_errors', [])
                           if (row['model'], row['record_id']) == (report['model'], report['record_id'])]
        cases.append({'kind': 'year_end' if annual else 'tva_annual' if annual_vat else 'tva_periodic',
            'scope': 'annual_accounts' if annual else 'annual_vat' if annual_vat else 'periodic_vat',
            'date_from': scope['period_start'], 'date_to': scope['period_end'],
            'period_basis': 'financial_year' if annual else 'calendar_year' if annual_vat else {'monthly': 'calendar_month', 'quarterly': 'calendar_quarter', 'annual': 'calendar_year'}.get(scope.get('filing_frequency'), 'unknown'),
            'purpose': 'draft', 'correction_reference': None, 'state': 'preparing', 'trigger': 'client_requested',
            'assessment': 'Native draft artifacts retained; accounting completion, blockers and visual review await operator assessment.',
            'blockers': [{'code': b.get('reason', 'native_blocker')[:100], 'message': json.dumps(b)[:2000]} for b in report.get('blockers', [])] + export_blockers,
            'checks': [{'code': code, 'status': 'unknown', 'evidence': []} for code in sorted(CHECKS)],
            'artifacts': artifacts, 'external_evidence': []})
    value = {'schema_version': 2, 'status': 'bookkeeping_in_progress', 'filing_preparations': cases,
        'reply': {'subject': 'Draft — operator assessment pending', 'body': 'Operator must author the consolidated reply before completing this job.'},
        'summary': {'actions': [], 'missing_information': [], 'odoo_records': [], 'risks': ['Result scaffold only: complete the source audit, checks and client reply before handoff.'],
            'payroll_case_ids': [], 'payroll_client_document_issues': [], 'payroll_review_packages': [], 'odoo_context': {}}}
    AgentResult.model_validate(value)
    return {'scaffold': save_private(workspace, destination, value), 'cases': len(cases), 'artifacts': sum(len(c['artifacts']) for c in cases),
            'readiness': 'unknown_until_operator_assessment'}


def result_check(path, workspace):
    path = private_path(workspace, path)
    payload = path.read_bytes()
    try:
        result = AgentResult.model_validate_json(payload)
        if (result.reply.subject == 'Draft — operator assessment pending'
                or result.reply.body == 'Operator must author the consolidated reply before completing this job.'
                or any(c.assessment == 'Native draft artifacts retained; accounting completion, blockers and visual review await operator assessment.'
                       for c in result.filing_preparations)
                or 'Result scaffold only: complete the source audit, checks and client reply before handoff.' in result.summary.risks):
            raise ValueError('Unfinished result scaffold: supply operator assessments, source audit summary and consolidated reply before handoff')
        for case in result.filing_preparations:
            for ref in case.artifacts + [ref for check in case.checks for ref in check.evidence] + [ref for item in case.external_evidence for ref in item.evidence]:
                verified_bytes(Path(workspace), ref)
    except (ValidationError, ValueError, OSError) as exc:
        return {'valid': False, 'issues': str(exc)[:8000]}
    return {'valid': True, 'handoff': {'schema_version': 1, 'result_path': str(path.relative_to(Path(workspace).resolve())),
                                     'sha256': hashlib.sha256(payload).hexdigest()},
            'source_and_native_runtime_checks': 'still_required_by_runtime'}


def decisions_template(scaffold):
    """Small editable judgment file; defaults remain unknown/incomplete."""
    return {'status':scaffold['status'],'reply':deepcopy(scaffold['reply']),
        'summary':{**deepcopy(scaffold['summary']),'odoo_records':{'$draft_refs':True}},
        'case_defaults':{'state':'preparing','purpose':'draft',
            'assessment':'Native draft artifacts retained; accounting completion, blockers and visual review await operator assessment.',
            'check_evidence':[], 'checks':{code:'unknown' for code in sorted(CHECKS)}},
        'cases':[{'kind':case['kind'],'date_from':case['date_from'],'date_to':case['date_to'],
                  'blockers':deepcopy(case['blockers'])} for case in scaffold['filing_preparations']]}


def result_compose(scaffold, decisions, workspace, destination):
    """Apply explicit operator judgments to mechanical metadata without retyping it."""
    if set(decisions) - {'status', 'reply', 'summary', 'cases', 'case_defaults', 'blocker_catalog'} or not {'status', 'reply', 'summary', 'cases'} <= set(decisions):
        raise ValueError('Decisions need status, reply, summary, cases and optional explicit case_defaults/blocker_catalog')
    catalog=decisions.get('blocker_catalog',{})
    if not isinstance(catalog,dict) or len(catalog)>100 or any(not isinstance(k,str) or not 1<=len(k)<=100 for k in catalog):
        raise ValueError('Blocker catalog selects up to 100 explicit named code/message objects')
    catalog={key:Blocker.model_validate(value).model_dump() for key,value in catalog.items()}
    def selected_blockers(value):
        if not isinstance(value,list) or len(value)>50:
            raise ValueError('Scope blockers select up to 50 explicit catalog names or code/message objects')
        result=[]
        for item in value:
            if isinstance(item,str):
                if item not in catalog:
                    raise ValueError('Unknown explicitly selected blocker: '+item)
                item=deepcopy(catalog[item])
            else:
                item=Blocker.model_validate(item).model_dump()
            if any(row['code']==item['code'] for row in result):
                raise ValueError('Duplicate scope blocker code: '+item['code'])
            result.append(item)
        return result
    allowed = {'state', 'purpose', 'correction_reference', 'trigger', 'assessment', 'blockers', 'checks', 'external_evidence','check_evidence'}
    defaults = decisions.get('case_defaults',{})
    if not isinstance(defaults,dict) or set(defaults) - allowed:
        raise ValueError('Shared operator decisions cannot override native scopes/artifacts')
    def evidence_refs(value, artifacts):
        if isinstance(value,dict):
            if '$case_artifacts' in value:
                if set(value)!={'$case_artifacts'} or not isinstance(value['$case_artifacts'],list) or not value['$case_artifacts']:
                    raise ValueError('Case artifact handle selects explicit native artifact basename stems')
                selected=[]
                for stem in value['$case_artifacts']:
                    matches=[ref for ref in artifacts if Path(ref['path']).stem==stem]
                    if len(matches)!=1:
                        raise ValueError('Selected case artifact absent or ambiguous: '+str(stem))
                    ref=Evidence(path=matches[0]['path'],sha256=matches[0]['sha256'])
                    verified_bytes(Path(workspace),ref)
                    selected.append(ref.model_dump())
                return selected
            if '$evidence' in value:
                if set(value)!={'$evidence'}:
                    raise ValueError('Evidence handle contains only $evidence tenant-relative path')
                ref=Evidence(path=value['$evidence'],sha256='0'*64)
                root=Path(workspace).resolve();path=root
                for part in Path(ref.path).parts:
                    path=path/part
                    if path.is_symlink():
                        raise ValueError('Symlink evidence forbidden')
                if not path.is_file() or path.stat().st_size>25*1024*1024:
                    raise ValueError('Missing/oversized operator evidence')
                content=path.read_bytes()
                ref=Evidence(path=ref.path,sha256=hashlib.sha256(content).hexdigest())
                verified_bytes(root,ref)
                return ref.model_dump()
            return {k:evidence_refs(v,artifacts) for k,v in value.items()}
        if isinstance(value,list):
            output=[]
            for v in value:
                expanded=evidence_refs(v,artifacts)
                if isinstance(v,dict) and '$case_artifacts' in v:
                    output.extend(expanded)
                else:output.append(expanded)
            return output
        return value
    index = {(c['kind'], c['date_from'], c['date_to']): c for c in scaffold['filing_preparations']}
    def checks_map(value, baseline, shared=None):
        if shared is not None and not isinstance(shared,list):
            raise ValueError('Shared check evidence is an explicit selected evidence array')
        if isinstance(value,list):
            return value
        if not isinstance(value,dict) or set(value)-CHECKS:
            raise ValueError('Check map uses only the seven documented check codes')
        merged={check['code']:deepcopy(check) for check in baseline}
        for code, judgment in value.items():
            short=isinstance(judgment,str)
            if short:judgment={'status':judgment}
            if not isinstance(judgment,dict) or set(judgment)-{'status','evidence'}:
                raise ValueError('Check decision supplies status/evidence only')
            if shared is not None and 'evidence' not in judgment:judgment={**judgment,'evidence':deepcopy(shared)}
            merged[code]={**merged.get(code,{'code':code,'status':'unknown','evidence':[]}),**judgment}
            if short and judgment['status']=='passed' and not merged[code]['evidence']:
                raise ValueError('Short passed check needs explicit selected shared or existing evidence')
        return list(merged.values())
    seen = set()
    for decision in decisions['cases']:
        identity = (decision['kind'], decision['date_from'], decision['date_to'])
        if identity not in index or identity in seen:
            raise ValueError('Each exact native scope needs one operator assessment')
        patch = {**defaults, **{k:v for k,v in decision.items() if k not in {'kind','date_from','date_to','check_overrides'}}}
        if set(patch) - allowed or not {'state','assessment','blockers','checks'} <= set(patch):
            raise ValueError('Case needs state, assessment, blockers, checks; artifact/native scope overrides forbidden')
        shared=patch.pop('check_evidence',None)
        patch['blockers']=selected_blockers(patch['blockers'])
        patch['checks']=checks_map(patch['checks'],index[identity]['checks'],shared)
        if 'check_overrides' in decision:
            patch['checks']=checks_map(decision['check_overrides'],patch['checks'],shared)
        index[identity].update(evidence_refs(patch,index[identity]['artifacts']))
        seen.add(identity)
    if seen != set(index):
        raise ValueError('Operator assessment missing for a native scope')
    scaffold['status'], scaffold['reply'] = decisions['status'], decisions['reply']
    scaffold['reply']=deepcopy(scaffold['reply'])
    if not isinstance(scaffold['reply'],dict):
        raise ValueError('Reply supplies explicit subject/body object')
    body=scaffold['reply'].get('body')
    if isinstance(body,dict):
        if set(body)!={'$text'} or not isinstance(body['$text'],str):
            raise ValueError('Reply text handle contains only $text private authored UTF8 file path')
        path=private_path(workspace,body['$text'])
        if not path.is_file() or path.stat().st_size>64*1024:
            raise ValueError('Missing/oversized private reply text')
        content=path.read_bytes()
        if not content or len(content)>64*1024:
            raise ValueError('Empty/oversized private reply text')
        scaffold['reply']['body']=content.decode('utf-8')
    scaffold['summary'] = deepcopy(decisions['summary'])
    refs=scaffold['summary'].get('odoo_records')
    if isinstance(refs,dict):
        if set(refs)-{'$draft_refs','$readback_refs'} or '$draft_refs' in refs and refs['$draft_refs'] is not True:
            raise ValueError('Native reference handle selects $draft_refs=true and/or explicit $readback_refs file paths')
        records={}
        if refs.get('$draft_refs'):
            for case in scaffold['filing_preparations']:
                for artifact in case['artifacts']:
                    for ref in artifact['odoo_records']:
                        records[(ref['model'],ref['id'])]={'model':ref['model'],'reference':str(ref['id']),
                            'action':'Native artifact-backed draft/version reference retained'}
        paths=refs.get('$readback_refs',[])
        if not isinstance(paths,list) or len(paths)>100:
            raise ValueError('Readback references select at most 100 explicit receipt files')
        for name in paths:
            path=private_path(workspace,name)
            if not path.is_file() or path.stat().st_size>25*1024*1024:
                raise ValueError('Missing/oversized selected native receipt')
            receipt=json.loads(path.read_bytes())
            from .workbench_receipts import native_receipts
            for operation in native_receipts(receipt):
                if operation['state']!='verified':
                    raise ValueError('Blocked operations cannot populate verified native references')
                for readback in operation['readbacks']:
                    for row in readback['records']:
                        records.setdefault((readback['model'],row['id']),
                            {'model':readback['model'],'reference':row.get('ref') or row.get('payment_ref') or str(row['id']),
                             'action':'Native readback retained in '+name+' (ID '+str(row['id'])+')'})
        scaffold['summary']['odoo_records']=list(records.values())
    AgentResult.model_validate(scaffold)
    receipt = save_private(workspace, destination, scaffold)
    checked = result_check(Path(workspace).resolve() / receipt['path'], workspace)
    return checked
