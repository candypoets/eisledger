"""Bounded source preparation projection, no classifications or calculations."""
import json
import hashlib
import re
import os
import shutil
from pathlib import Path


def verify_prepared_views(job, prepared):
    """Revalidate the pinned source inventory bytes before local composition/RPCs."""
    job = Path(job).resolve()
    raw = (job / 'document-extraction.json').read_bytes()
    declaration = prepared.get('document_manifest')
    if declaration is None:
        return  # Earlier bundles had no pinned inventory projection.
    if hashlib.sha256(raw).hexdigest() != declaration['evidence']['sha256']:
        raise ValueError('Prepared source manifest bytes changed')


def runtime_capabilities():
    """Runtime transport observations, never public company/identity conclusions.

    Only the orchestrator supplies service availability; an unset endpoint does
    not prove the default service is absent. No lookup or credential is printed.
    """
    state=os.getenv('EISLEDGER_COMPANY_RESEARCH_STATUS','unknown')
    if state not in {'available','unavailable','unknown'}:state='unknown'
    return {'company_research':{
        'cli_available':shutil.which('eisledger-company') is not None,
        'module_entrypoint':'python -m eisledger.company_research_cli',
        'service_state':state,
        'observation_source':'orchestrator configuration' if state!='unknown' else 'not observed',
        'endpoint_explicitly_configured':bool(os.getenv('EISLEDGER_COMPANY_RESEARCH_URL')),
        'meaning':'Transport capability only; unavailable/unknown never means company absent or identity verified.',
        'next_action':'Retain the internal lookup limitation and continue unaffected work; reuse prior observations unless entity, query or capability changed.' if state=='unavailable' else
            'Use the public adapter for a genuinely missing company fact. If its executable is absent, the module entrypoint uses the same adapter; do not alternate transports after an observed service outage.'}}


def _saved_continuation(selected, reference, limit, after):
    """Bounded exact previews and executable continuations, never silent truncation."""
    if type(limit) is not int or not 1 <= limit <= 100 or type(after) is not int or after < 0:
        raise ValueError('Saved continuation requires limit1..100 and nonnegative after')
    base = ['eisledger-odoo', 'inspect', '--saved', reference['path'], '--sha256', reference['sha256']]
    selection = [arg for pointer in selected for arg in ('--field', pointer)]
    result = {'evidence': reference, 'selection_complete': False,
              'semantics': 'Bounded exact saved preview; omissions remain in pinned evidence. No RPC or current-state inference.'}
    if len(selected) == 1 and isinstance(next(iter(selected.values())), str):
        pointer, value = next(iter(selected.items()))
        excerpt = value[after:after + 1000]
        result.update(pointer=pointer, offset_unit='characters', after=after,
                      text=excerpt, character_count=len(value), next_after=after + len(excerpt))
        more = result['next_after'] < len(value)
    else:
        if len(selected) == 1 and isinstance(next(iter(selected.values())), (dict, list)):
            pointer, value = next(iter(selected.items()))
            children = value.items() if isinstance(value, dict) else enumerate(value)
            entries = [(pointer + '/' + str(key).replace('~', '~0').replace('/', '~1'), child) for key, child in children]
        else:
            entries = list(selected.items())
        result.update(offset_unit='entries', after=after, entries=[], entry_count=len(entries), next_after=after)
        for pointer, child in entries[after:after + limit]:
            item = {'pointer': pointer}
            size = len(json.dumps(child, ensure_ascii=False).encode())
            if size <= 1024:
                item['value'] = child
            else:
                item.update(value_omitted=True, value_type=type(child).__name__, serialized_bytes=size,
                            inspect_argv=base + ['--field', pointer])
                if isinstance(child, (dict, list, str)): item['count'] = len(child)
            result['entries'].append(item)
            if len(json.dumps(result, ensure_ascii=False).encode()) > 6000:
                result['entries'].pop()
                if not result['entries']: raise ValueError('Saved field name exceeds display budget')
                break
            result['next_after'] += 1
        more = result['next_after'] < len(entries)
    result['has_more'] = more
    result['next_argv'] = base + selection + ['--limit', str(limit), '--after', str(result['next_after'])] if more else None
    if not more: result['next_after'] = None
    return result


def saved_projection(workspace,path,pointers,expected_hash=None, *, rows=False, limit=20, after=0, columns=None):
    """Exact bounded private JSON fields, no RPC or native-origin inference."""
    from .workbench_artifacts import private_path
    from .odoo_evidence import read_json_file
    from .accounting_workbench import select_fields
    if not pointers:
        raise ValueError('Saved evidence inspection requires exact --field selection')
    target=private_path(workspace,path)
    if not target.is_file() or target.stat().st_size>4*1024*1024:
        raise ValueError('Missing/oversized private saved JSON')
    with target.open('rb') as source:
        content=source.read(4*1024*1024+1)
    if len(content)>4*1024*1024:
        raise ValueError('Oversized private saved JSON')
    actual=hashlib.sha256(content).hexdigest()
    if expected_hash is not None and (not re.fullmatch(r'[0-9a-f]{64}',expected_hash) or actual!=expected_hash):
        raise ValueError('Saved evidence hash differs from selected reference')
    value=read_json_file(target,dict)
    # Detect any change between hashing and structured parse.
    with target.open('rb') as source:
        stable=source.read(4*1024*1024+1)
    if stable!=content:
        raise ValueError('Saved evidence changed during inspection')
    selected=select_fields(value,pointers)
    if rows:
        if len(pointers) != 1: raise ValueError('Saved rows require one exact array --field')
        from .workbench_views import saved_rows
        return saved_rows(selected[pointers[0]], {'path':str(target.relative_to(workspace.resolve())), 'sha256':actual},
                          pointers[0], limit=limit, after=after, columns=columns)
    if len(json.dumps(selected,ensure_ascii=False).encode())>8192:
        return _saved_continuation(selected, {'path':str(target.relative_to(workspace.resolve())), 'sha256':actual}, limit, after)
    return {'evidence':{'path':str(target.relative_to(workspace.resolve())),'sha256':actual},'selected':selected,
        'semantics':'Exact selected saved bytes only; no new native readback, classification or calculation.'}


def account_field_contract(client):
    """Actual native field names, not semantic aliases or accounting guidance."""
    metadata=client.execute_kw('account.account','fields_get',[],{'attributes':['type','string','readonly']})
    base={'id','code','name','account_type','reconcile','currency_id','company_id','company_ids', 'lu_annual_vat_fields', 'lu_vat_purchase_category'}
    matching=sorted(name for name in metadata if 'pcn' in name.lower())
    selected=sorted(base & set(metadata))+matching[:20]
    return {'model':'account.account','fields':{name:metadata[name] for name in selected},
        'pcn_fields_present':matching[:20],'pcn_fields_has_more':len(matching)>20,
        'semantics':'Exact current native names/types only. Empty pcn_fields_present means no such account field; do not invent localization aliases. Native annual explicit mapping inputs may still be supported. For other unfamiliar fields use targeted fields metadata before read/write. No values, mapping, treatment or calculation inferred.'}


def prepare_sources(job,limit=20,after=0):
    job=Path(job).resolve()
    manifest_path=job/'document-extraction.json'
    if manifest_path.is_symlink():raise ValueError('Symlinked trusted extraction manifest forbidden')
    raw_manifest=manifest_path.read_bytes()
    full_manifest=json.loads(raw_manifest)
    manifest=full_manifest['attachments']
    sources=[{'source_id':index,'source_path':source['source_path'],'sha256':source['sha256'],
              'filename':source.get('filename'),'detected_content_type':source.get('detected_content_type'),
              'declared_content_type':source.get('declared_content_type'),
              'status':source['status'],'warnings':source.get('warnings',[]),'page_count':source.get('page_count')}
             for index,source in enumerate(manifest[after:after+limit],after+1)]
    value=json.loads((job/'job.json').read_text())
    message=value.get('message',{});body=message.get('text',message.get('body',''))
    return {'document_manifest':{'evidence':{'path':'/run/job/document-extraction.json',
                'sha256':hashlib.sha256(raw_manifest).hexdigest()},'version':full_manifest.get('version'),
                'attachment_count':len(manifest),'has_more':len(manifest)>after+limit,
                'exact_pointer':'/attachments',
                'meaning':'Trusted current inventory of received originals; not source authenticity or actual review.'},
            'current_request':{'message_id':message.get('message_id'),'text':body[:8000],
                'truncated':len(body)>8000,'full_request':'/run/job/job.json'},
            'trusted_preparation_context':value.get('preparation_context'),
            'runtime_capabilities':runtime_capabilities(),
            'source_inventory':sources,'source_inventory_has_more':len(manifest)>after+limit,
            'source_reading':'Open each original directly (images; rendered PDF pages). Nothing was extracted or OCR\'d.'}
