"""Bounded source preparation projection, no classifications or calculations."""
import json
import hashlib
import re


def saved_projection(workspace,path,pointers,expected_hash=None):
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
    if len(json.dumps(selected,ensure_ascii=False).encode())>8192:
        raise ValueError('Selected fields exceed 8KiB; select precise nested fields')
    return {'evidence':{'path':str(target.relative_to(workspace.resolve())),'sha256':actual},'selected':selected,
        'semantics':'Exact selected saved bytes only; no new native readback, classification or calculation.'}


def account_field_contract(client):
    """Actual native field names, not semantic aliases or accounting guidance."""
    metadata=client.execute_kw('account.account','fields_get',[],{'attributes':['type','string','readonly']})
    base={'id','code','name','account_type','reconcile','currency_id','company_id','company_ids'}
    matching=sorted(name for name in metadata if 'pcn' in name.lower())
    selected=sorted(base & set(metadata))+matching[:20]
    return {'model':'account.account','fields':{name:metadata[name] for name in selected},
        'pcn_fields_present':matching[:20],'pcn_fields_has_more':len(matching)>20,
        'semantics':'Exact current native names/types only. Empty pcn_fields_present means no such account field; do not invent localization aliases. Native annual explicit mapping inputs may still be supported. For other unfamiliar fields use targeted fields metadata before read/write. No values, mapping, treatment or calculation inferred.'}


def prepare_sources(job,snapshot,limit=20,after=0):
    manifest=json.loads((job/'document-extraction.json').read_text())['attachments']
    sources=[];remaining=16000
    for index,source in enumerate(manifest[after:after+limit],after+1):
        texts=[(key,item) for key,item in snapshot['texts'].items() if
               (item['source_path'],item['source_sha256'])==(source['source_path'],source['sha256'])]
        texts.sort(key=lambda row:row[1]['channel']!='embedded')
        channels=[]
        for key,item in texts[:1]:
            lines=[]
            for number,line in enumerate(item['lines'][:40],1):
                value=line[:360]
                used=len(value.encode())
                if used>remaining:break
                remaining-=used;lines.append({'line':number,'text':value,'truncated':value!=line})
            channels.append({'text':key,'channel':item['channel'],'page':item['page'],
                'lines':lines,'line_count':len(item['lines']),'has_more':len(lines)<len(item['lines']),
                'next_first':len(lines)+1,'other_channels':len(texts)-1})
        sources.append({'source_id':index,'source_path':source['source_path'],'sha256':source['sha256'],
            'status':source['status'],'warnings':source.get('warnings',[]),'page_count':source.get('page_count'),
            'text_channels':channels,'visual_review':'Operator reviews originals; text projection is not visual review'})
    value=json.loads((job/'job.json').read_text())
    message=value.get('message',{});body=message.get('text',message.get('body',''))
    return {'current_request':{'message_id':message.get('message_id'),'text':body[:8000],
                'truncated':len(body)>8000,'full_request':'/run/job/job.json'},
            'trusted_preparation_context':value.get('preparation_context'),
            'source_texts':sources,'source_texts_has_more':len(manifest)>after+limit,
            'source_selection':'Exact inspect --source TEXT --first NEXT_FIRST --limit COUNT; add --tokens only for needed token handles. Source hash and warnings retained; other channels/original pages remain available.'}
