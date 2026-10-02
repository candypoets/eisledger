"""Retain explicit Sol judgments and source/native evidence without bookkeeping math.

Mechanical provenance, exact archiving and evidence composition only. Source
facts, dispositions, accounting treatment, review coverage and blocker owners are
operator decisions. This is not another accountant or a ledger authority.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import private_path, save_private
from .workbench_receipts import native_receipts


def _specialist_review(root, job, source, selection):
    """Attribute actual delegated image inspection, never personal/expert review."""
    if os.getenv('EISLEDGER_SPECIALIST_TOOLS') != '1':
        raise ValueError('Delegated specialist review requires the trusted tool profile')
    if not isinstance(selection, dict) or set(selection) != {'path', 'sha256'}:
        raise ValueError('Specialist review needs its exact saved result path/hash')
    path = private_path(root, selection['path'])
    if not path.is_file() or path.stat().st_size > 25 * 1024 * 1024:
        raise ValueError('Missing/oversized specialist result evidence')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != selection['sha256']:
        raise ValueError('Specialist result evidence changed')
    request = json.loads((path.parent / 'request.json').read_text())
    selected = [d for d in request['documents'] if d['sourceSha256'] == source['sha256']]
    if len(selected) != 1 or request['tool'] not in {'document', 'invoice', 'pos'}:
        raise ValueError('Specialist review is not bound to this invoice/POS original')
    document = selected[0]
    images = list(dict.fromkeys([*source.get('page_images', []), *source.get('deferred_image_paths', [])]))
    if source.get('page_count') != len(images) or len(document['extraction']['images']) != len(images):
        raise ValueError('Specialist review needs exact original page coverage')
    expected = []
    for image in images:
        image_path = Path(image).resolve(strict=True)
        if not image_path.is_relative_to(job):
            raise ValueError('Specialist page is outside this private job')
        expected.append(hashlib.sha256(image_path.read_bytes()).hexdigest())
    if [i['sha256'] for i in document['extraction']['images']] != expected:
        raise ValueError('Delegated page hashes differ from trusted original images')
    result = json.loads(raw)
    pages, models = set(), set()
    for item in result.get('items', []):
        if item.get('source') != document['sourcePath']:
            continue
        extraction = item.get('extraction')
        if not extraction or not extraction.get('complete') or extraction.get('issues') or not extraction.get('structureModel'):
            continue
        for page in extraction['pages']:
            if type(page) is not int or not 1 <= page <= len(expected):
                raise ValueError('Delegated review cites an unavailable original page')
            pages.add(page)
        models.add(extraction['structureModel'])
    if not pages:
        raise ValueError('No completed specialist original-page inspection was retained')
    sent = set()
    for invocation in (path.parent / 'extraction').glob('attempt-*/input.json'):
        value = json.loads(invocation.read_text())
        if value.get('model') in models:
            sent.update(p['sha256'] for p in value.get('pages', []))
    if any(expected[page - 1] not in sent for page in pages):
        raise ValueError('Delegated review lacks an actual image invocation')
    return {'evidence': selection, 'reviewer': 'delegated model', 'models': sorted(models),
            'reviewed_pages': sorted(pages), 'personal_operator_review': False, 'expert_review': False}


def _archive(root, name, source_path, checksum):
    reference=Evidence(path=name,sha256=checksum)
    path=root/ reference.path
    if PurePosixPath(reference.path).parts[0]!='archive':
        raise ValueError('Operator selects a canonical archive path')
    current=root
    for part in PurePosixPath(reference.path).parts:
        current=current/part
        if current.is_symlink():
            raise ValueError('Symlink archive forbidden')
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.exists():
        verified_bytes(root,reference)
        return {'path':reference.path,'sha256':checksum,'reused':True}
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    hasher=hashlib.sha256()
    with source_path.open('rb') as original,os.fdopen(fd,'wb') as stream:
        for block in iter(lambda:original.read(1024*1024),b''):
            hasher.update(block);stream.write(block)
        stream.flush();os.fsync(stream.fileno())
    if hasher.hexdigest()!=checksum:
        raise ValueError('Source changed while archiving; retain exact exception before continuing')
    verified_bytes(root,reference)
    return {'path':reference.path,'sha256':checksum,'reused':False}


def source_audit(plan, job, workspace, destination, operator_plan=None, previous=None):
    """Commit a complete new-input audit checkpoint from explicit operator data.

    New destination per checkpoint preserves old judgments/failed approaches.
    Selected verified receipt keys provide their original native readbacks; no
    automatic readiness or review attribution and no raw event-history import.
    """
    required={'documents','checks','exceptions','scope_assessment','review_limits'}
    root=Path(workspace).resolve();job=Path(job).resolve()
    if previous is not None:
        plan=_updated_plan(plan,private_path(root,previous),job,root)
    if not isinstance(plan,dict) or set(plan)!=required:
        raise ValueError('Audit needs documents,checks,exceptions,scope_assessment,review_limits')
    if not isinstance(plan['documents'],list) or not isinstance(plan['checks'],dict) or not isinstance(plan['exceptions'],list):
        raise ValueError('Supply explicit document array, operator check object and exceptions array')
    if not isinstance(plan['scope_assessment'],dict) or not isinstance(plan['review_limits'],dict):
        raise ValueError('Supply explicit scope and actual review-limit objects')
    selection_ref=None
    if operator_plan is not None:
        path=private_path(root,operator_plan)
        raw=path.read_bytes()
        selection_ref={'path':str(path.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest()}
    manifest=json.loads((job/'document-extraction.json').read_text())['attachments']
    required_doc={'source_id','archive_path','disposition','facts','reviewed_pages','unreadable_pages','native_receipts'}
    seen=set();prepared=[];receipt_cache={};catalog_cache={}
    # Validate every source/evidence/selection before archiving any bytes.
    for decision in plan['documents']:
        if not isinstance(decision,dict) or not required_doc <= set(decision) or set(decision)-required_doc-{'specialist_review'}:
            raise ValueError('Document needs source_id,archive_path,disposition,facts,reviewed_pages,unreadable_pages,native_receipts')
        sid=decision['source_id']
        if type(sid) is not int or not 1<=sid<=len(manifest) or sid in seen:
            raise ValueError('One explicit disposition per actual current source ID')
        seen.add(sid);source=manifest[sid-1]
        if not isinstance(decision['disposition'],str) or not decision['disposition'] or not isinstance(decision['facts'],dict):
            raise ValueError('Operator supplies exact disposition and all established source facts')
        source_ref=Evidence(path=source['source_path'],sha256=source['sha256'])
        verified_bytes(root,source_ref)
        archive=Evidence(path=decision['archive_path'],sha256=source['sha256'])
        if PurePosixPath(archive.path).parts[0]!='archive':
            raise ValueError('Select a canonical archive category/native fiscal folder from evidence; no year inferred')
        pages=source.get('page_count')
        reviewed,unreadable=(decision[name] for name in ('reviewed_pages','unreadable_pages'))
        for selected in (reviewed,unreadable):
            if (not isinstance(selected,list) or any(type(i) is not int or i<=0 or type(pages) is int and i>pages for i in selected)
                    or len(selected)!=len(set(selected))):
                raise ValueError('Review coverage uses distinct actual page numbers')
        if set(reviewed)&set(unreadable):
            raise ValueError('A page cannot be claimed reviewed and unreadable')
        delegated = _specialist_review(root, job, source, decision['specialist_review']) if 'specialist_review' in decision else None
        if delegated and set(delegated['reviewed_pages']) & set(unreadable):
            raise ValueError('An unreadable page requires operator investigation, not delegated complete review')
        selected_receipts=decision['native_receipts']
        if not isinstance(selected_receipts,list) or len(selected_receipts)>100:
            raise ValueError('Select bounded exact verified receipt keys, not event history')
        receipts=[]
        for selection in selected_receipts:
            if not isinstance(selection,dict) or set(selection)!={'path','key'}:
                raise ValueError('Native receipt selection needs private path and exact operation key')
            name=selection['path'];path=private_path(root,name)
            if not path.is_file() or path.stat().st_size>25*1024*1024:
                raise ValueError('Missing/oversized selected native receipt')
            if name not in receipt_cache:
                raw=path.read_bytes();value=json.loads(raw)
                value={'receipts':native_receipts(value)}
                receipt_cache[name]=(value,hashlib.sha256(raw).hexdigest())
            value,sha=receipt_cache[name]
            selected=[r for r in value['receipts'] if r['key']==selection['key']]
            if len(selected)!=1 or selected[0]['state']!='verified':
                raise ValueError('Selected source receipt absent, ambiguous or blocked; retain it as an exception')
            native=selected[0]
            if not any(s['sha256']==source['sha256'] for s in native['sources']):
                raise ValueError('Native receipt is not bound to this retained source')
            receipts.append({'evidence':{'path':name,'sha256':sha},'key':native['key'],
                'request_sha256':native['request_sha256'],'sources':deepcopy(native['sources']),
                'readback_records':[{'model':row['model'],'ids':[r['id'] for r in row['records']]} for row in native['readbacks']],
                'native_readback_detail':'Exact selected key in the retained hash-bound receipt file; no repeated event/line payload'})
        decision=deepcopy(decision)
        decision['facts']=_selected_facts(decision['facts'],job,root,source,receipts,receipt_cache,catalog_cache)
        prepared.append((source,decision,root/source_ref.path,receipts,pages,delegated))
    if seen!=set(range(1,len(manifest)+1)):
        raise ValueError('Every current input needs an explicit disposition; no incomplete audit checkpoint')
    review_limits=deepcopy(plan['review_limits'])
    if 'preview_review' in review_limits:
        if not isinstance(review_limits['preview_review'],dict):
            raise ValueError('Preview review is an explicit coverage/findings object')
        if 'inspection' in review_limits['preview_review']:
            review_limits['preview_review']=_preview_review(root,review_limits['preview_review'])
    message=json.loads((job/'job.json').read_text()) if (job/'job.json').exists() else {}
    documents=[]
    for source,decision,source_path,receipts,pages,delegated in prepared:
        archived=_archive(root,decision['archive_path'],source_path,source['sha256'])
        documents.append({'source_id':decision['source_id'],'source_path':source['source_path'],
            'sha256':source['sha256'],'archive_path':archived['path'],'manifest_status':source.get('status'),
            'warnings':deepcopy(source.get('warnings',[])),'page_count':pages,
            'disposition':decision['disposition'],'facts':deepcopy(decision['facts']),
            'reviewed_pages':decision['reviewed_pages'],'unreadable_pages':decision['unreadable_pages'],
            'unreviewed_pages':[i for i in range(1,pages+1) if i not in decision['reviewed_pages'] and i not in decision['unreadable_pages'] and (not delegated or i not in delegated['reviewed_pages'])] if type(pages) is int else None,
            'coverage_owner':'operator and attributed delegated model' if delegated else 'operator; explicit actual coverage, not extraction success',
            **({'specialist_review': delegated} if delegated else {}),
            'native_receipts':receipts})
    result={'schema_version':1,'source_message_id':message.get('message',{}).get('message_id'),
            'clock':message.get('preparation_context'),'documents':documents,
            'operator_selection':selection_ref,
            **{k:deepcopy(plan[k]) for k in required-{'documents'}},
            'accounting_calculations':'Odoo only','external_authority':False}
    result['review_limits']=review_limits
    reference=save_private(root,destination,result)
    return {'audit':reference,'documents':len(documents),'source_native_receipts':sum(len(d['native_receipts']) for d in documents),
            'unreviewed_or_unknown_source_coverage':[d['source_id'] for d in documents if d['unreviewed_pages'] is None or d['unreviewed_pages'] or d['unreadable_pages']],
            'judgment_owner':'Sol; no automatic readiness or classification'}


def audit_template(job, workspace, receipt_paths=()):
    """Mechanical current-intake inventory; no assessed facts, archive or review."""
    from .source_identifiers import load_catalog
    job=Path(job);root=Path(workspace).resolve()
    manifest=json.loads((job/'document-extraction.json').read_text())['attachments']
    message=json.loads((job/'job.json').read_text())
    if len(receipt_paths)>100:raise ValueError('Select at most 100 native receipt files')
    catalog=load_catalog(job,root);texts={}
    for text_id,item in catalog['texts'].items():
        if item['lines']:texts.setdefault((item['source_path'],item['source_sha256']),[]).append((text_id,item))
    sources=[{'path':s['source_path'],'sha256':s['sha256']} for s in manifest]
    by_hash={s['sha256']:[] for s in manifest};evidence=[]
    for name in receipt_paths:
        path=private_path(root,name)
        if not path.is_file() or path.stat().st_size>25*1024*1024:raise ValueError('Missing/oversized selected native receipt')
        raw=path.read_bytes();evidence.append({'path':str(path.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest()})
        for receipt in native_receipts(json.loads(raw)):
            if receipt['state']!='verified':raise ValueError('Template selects verified receipts only; retain blocked operations as explicit exceptions')
            linked={s['sha256'] for s in receipt['sources']} & set(by_hash)
            if not linked:raise ValueError('Selected native receipt belongs to no current source; no template created')
            selection={'path':str(path.relative_to(root)),'key':receipt['key']}
            for checksum in linked:
                if selection not in by_hash[checksum]:by_hash[checksum].append(selection)
    documents=[]
    for sid,source in enumerate(manifest,1):
        verified_bytes(root,Evidence(path=source['source_path'],sha256=source['sha256']))
        selected=texts.get((source['source_path'],source['sha256']),[])
        # One channel is a bounded starting selection, never all-source coverage.
        selected.sort(key=lambda x:(x[1]['channel']!='embedded',x[1]['page'] or 0))
        facts={}
        if selected:
            text_id,item=selected[0]
            facts['retained_source_text']={'$source_excerpt':{'text':text_id,'first':1,'count':min(40,len(item['lines']))}}
        documents.append({'source_id':sid,'archive_path':None,'disposition':'needs_review','facts':facts,
            'reviewed_pages':[],'unreadable_pages':[],'native_receipts':deepcopy(by_hash[source['sha256']])})
    return {'schema_version':1,'source_message_id':message.get('message',{}).get('message_id'),
        'source_inventory':sources,'receipt_evidence':evidence,
        'plan':{'documents':documents,'checks':{},'exceptions':[], 'scope_assessment':{},'review_limits':{}},
        'semantics':'Unassessed source text and selected verified receipt links only; Sol supplies every disposition, treatment, actual visual review and owner judgment.'}


def template_plan(decisions, template, job, workspace):
    """Fill mechanical inventory with explicit decisions, refusing stale inputs."""
    root=Path(workspace).resolve();job=Path(job);path=private_path(root,template)
    if not path.is_file() or path.stat().st_size>25*1024*1024:raise ValueError('Missing/oversized audit template')
    raw=path.read_bytes();value=json.loads(raw)
    message=json.loads((job/'job.json').read_text());manifest=json.loads((job/'document-extraction.json').read_text())['attachments']
    inventory=[{'path':s['source_path'],'sha256':s['sha256']} for s in manifest]
    if (value.get('schema_version')!=1 or value.get('source_message_id')!=message.get('message',{}).get('message_id')
            or value.get('source_inventory')!=inventory):raise ValueError('Audit template belongs to different intake/source bytes')
    for ref in value['receipt_evidence']:verified_bytes(root,Evidence(**ref))
    required={'documents','checks','exceptions','scope_assessment','review_limits'}
    if not isinstance(decisions,dict) or set(decisions)!=required:raise ValueError('Template decisions explicitly supply every top-level audit judgment')
    base=deepcopy(value['plan']);docs={d['source_id']:d for d in base['documents']};seen=set()
    if not isinstance(decisions['documents'],list):raise ValueError('Template decisions need explicit source-keyed documents')
    for patch in decisions['documents']:
        if (not isinstance(patch,dict) or not {'source_id','archive_path','disposition','reviewed_pages','facts'}<=set(patch)
                or type(patch['source_id']) is not int or patch['source_id'] not in docs or patch['source_id'] in seen
                or set(patch)-set(docs[patch['source_id']])-{'specialist_review'} or not isinstance(patch['facts'],dict)
                or not isinstance(patch['facts'].get('assessment'),str) or not patch['facts']['assessment'].strip()):
            raise ValueError('Every source needs explicit archive/disposition/actual pages/facts.assessment; template makes no judgments')
        sid=patch['source_id'];seen.add(sid);facts={**docs[sid]['facts'],**deepcopy(patch['facts'])}
        docs[sid].update(deepcopy(patch));docs[sid]['facts']=facts
    if seen!=set(docs):raise ValueError('Every template source requires its own explicit operator decision')
    for key in required-{'documents'}:base[key]=deepcopy(decisions[key])
    base['documents']=list(docs.values())
    if not isinstance(base['checks'],dict):raise ValueError('Template checks are an explicit operator object')
    base['checks']['source_inventory_template']={'path':str(path.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest()}
    return base


def _selected_facts(value,job,root,source,receipts,cache,catalog_cache):
    """Copy explicitly selected existing facts, never establish their treatment."""
    if isinstance(value,dict) and set(value)=={'$specialist_facts'}:
        selection=value['$specialist_facts']
        delegated=_specialist_review(root,job,source,selection)
        path=private_path(root,selection['path'])
        request=json.loads((path.parent/'request.json').read_text())
        document=next(d for d in request['documents'] if d['sourceSha256']==source['sha256'])
        result=json.loads(path.read_text())
        items=[{k:deepcopy(item[k]) for k in ('reference','state','record_id','confidence','needs_attention','reason','extraction','assessment','routing','routing_attention') if k in item}
               for item in result.get('items',[]) if item.get('source')==document['sourcePath']]
        return {'source_evidence':{'path':source['source_path'],'sha256':source['sha256']},
                'specialist_review':delegated,'items':items,
                'interpretation':'Retained delegated extraction/classification; verified native receipt checks are reused, not personally repeated'}
    if isinstance(value,dict) and '$source_excerpt' in value:
        spec=value['$source_excerpt']
        if (set(value)!={'$source_excerpt'} or not isinstance(spec,dict) or set(spec)!={'text','first','count'}
                or not isinstance(spec['text'],str) or type(spec['first']) is not int or type(spec['count']) is not int
                or spec['first']<1 or not 1<=spec['count']<=100):
            raise ValueError('Source excerpt selects exact text,first,count; 1..100 lines')
        from .source_identifiers import load_catalog,describe
        if 'snapshot' not in catalog_cache:catalog_cache['snapshot']=load_catalog(job,root)
        snapshot=catalog_cache['snapshot'];item=snapshot['texts'].get(spec['text'])
        if item is None or (item['source_path'],item['source_sha256'])!=(source['source_path'],source['sha256']):
            raise ValueError('Fact excerpt must belong to this retained document')
        if spec['first']+spec['count']-1>len(item['lines']):
            raise ValueError('Exact fact excerpt lies outside actual retained text')
        return {'source_evidence':{'path':source['source_path'],'sha256':source['sha256']},
            'extraction_sha256':item['text_sha256'],'channel':item['channel'],'page':item['page'],
            **describe(snapshot,spec['text'],spec['first'],spec['count'],tokens=False),
            'interpretation':'Source text selected by Sol; not source authentication, visual review or automatic accounting classification'}
    if isinstance(value,dict) and '$native_fields' in value:
        spec=value['$native_fields']
        if (set(value)!={'$native_fields'} or not isinstance(spec,dict) or set(spec)!={'key','model','fields'}
                or not isinstance(spec['fields'],list) or not 1<=len(spec['fields'])<=50
                or any(not isinstance(f,str) or not f for f in spec['fields'])):
            raise ValueError('Native facts select exact linked key,model,fields')
        selected=[r for r in receipts if r['key']==spec['key']]
        if len(selected)!=1:
            raise ValueError('Native fact key must be one verified source-linked receipt selection')
        ref=selected[0]['evidence'];native=next(r for r in cache[ref['path']][0]['receipts'] if r['key']==spec['key'])
        readbacks=[r for r in native['readbacks'] if r['model']==spec['model']]
        if not readbacks or any(any(f not in row for f in spec['fields']) for block in readbacks for row in block['records']):
            raise ValueError('Selected native fact fields absent from exact verified readbacks')
        return {'evidence':deepcopy(ref),'key':spec['key'],'model':spec['model'],
            'records':[{'id':row['id'],**{f:deepcopy(row[f]) for f in spec['fields']}} for block in readbacks for row in block['records']],
            'interpretation':'Selected verified native readback; Sol establishes source comparison and treatment'}
    if isinstance(value,dict):return {k:_selected_facts(v,job,root,source,receipts,cache,catalog_cache) for k,v in value.items()}
    if isinstance(value,list):return [_selected_facts(v,job,root,source,receipts,cache,catalog_cache) for v in value]
    return value


def _updated_plan(updates,previous,job,root):
    """Reuse unchanged current-job facts; explicit deltas never clear exceptions silently."""
    allowed={'documents','checks','exceptions','scope_assessment','review_limits'}
    if not isinstance(updates,dict) or set(updates)-allowed:
        raise ValueError('Audit update selects documents/checks/exceptions/scope_assessment/review_limits only')
    if not previous.is_file() or previous.stat().st_size>25*1024*1024:
        raise ValueError('Missing/oversized previous audit checkpoint')
    raw=previous.read_bytes();old=json.loads(raw)
    message=json.loads((job/'job.json').read_text()) if (job/'job.json').exists() else {}
    if old['source_message_id']!=message.get('message',{}).get('message_id'):
        raise ValueError('Previous audit belongs to different intake; inspect prior facts, create this new source inventory separately')
    manifest=json.loads((job/'document-extraction.json').read_text())['attachments']
    if len(old['documents'])!=len(manifest):
        raise ValueError('Current source inventory changed; no stale fact reuse')
    base={k:deepcopy(old[k]) for k in allowed-{'documents'}};docs={}
    prior_review=base['review_limits'].get('preview_review',{})
    if isinstance(prior_review,dict) and prior_review.get('inspection_evidence'):
        verified_bytes(root,Evidence(**prior_review['inspection_evidence']))
    for doc in old['documents']:
        source=manifest[doc['source_id']-1]
        if (doc['source_path'],doc['sha256'])!=(source['source_path'],source['sha256']):
            raise ValueError('Previous facts do not bind current source bytes')
        for receipt in doc['native_receipts']:
            verified_bytes(root,Evidence(**receipt['evidence']))
        docs[doc['source_id']]={k:deepcopy(doc[k]) for k in
            ('source_id','archive_path','disposition','facts','reviewed_pages','unreadable_pages')}
        docs[doc['source_id']]['native_receipts']=[{'path':r['evidence']['path'],'key':r['key']} for r in doc['native_receipts']]
    changes=updates.get('documents',[])
    if not isinstance(changes,list):
        raise ValueError('Audit document updates are explicit source-keyed objects')
    seen=set()
    for change in changes:
        if (not isinstance(change,dict) or 'source_id' not in change or type(change['source_id']) is not int
                or change['source_id'] not in docs or change['source_id'] in seen or set(change)-set(docs[change['source_id']])):
            raise ValueError('Update only exact current source IDs and known document decision fields')
        sid=change['source_id'];seen.add(sid)
        patch=deepcopy(change)
        if 'facts' in patch:
            if not isinstance(patch['facts'],dict):raise ValueError('Updated facts are explicit fields; null means known unresolved')
            patch['facts']={**docs[sid]['facts'],**patch['facts']}
        docs[sid].update(patch)
    for name in allowed-{'documents'}:
        if name not in updates:continue
        value=updates[name]
        base[name]={**base[name],**deepcopy(value)} if isinstance(base[name],dict) and isinstance(value,dict) else deepcopy(value)
    base['documents']=list(docs.values())
    # Durable lineage is an operator check, not accounting readiness.
    base['checks']['previous_checkpoint']={'path':str(previous.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest()}
    return base


def _preview_review(root, selection):
    """Expand an explicit operator view acknowledgment, never infer a review."""
    required={'inspection','findings'}
    allowed=required|{'all_supplied_previews','reviewed_preview_paths','exceptions'}
    if not isinstance(selection,dict) or not required<=set(selection) or set(selection)-allowed:
        raise ValueError('Preview review needs inspection,explicit findings and actual selected preview coverage')
    if not isinstance(selection['findings'],str) or not selection['findings']:
        raise ValueError('Operator supplies actual visual findings')
    path=private_path(root,selection['inspection']);raw=path.read_bytes();inspection=json.loads(raw)
    previews={p['path']:p for report in inspection['reports'] for pdf in report['pdfs'] for p in pdf['visual_previews']}
    if 'all_supplied_previews' in selection:
        if selection['all_supplied_previews'] is not True or 'reviewed_preview_paths' in selection:
            raise ValueError('Explicit all_supplied_previews=true acknowledges actual views, not automatic review')
        selected=set(previews)
    else:
        selected=selection.get('reviewed_preview_paths')
        if not isinstance(selected,list) or any(not isinstance(p,str) for p in selected) or len(selected)!=len(set(selected)):
            raise ValueError('Select distinct actual reviewed preview paths')
        selected=set(selected)
    if not selected<=set(previews):
        raise ValueError('Claimed preview is absent from selected inspection')
    reviews=[]
    for report in inspection['reports']:
        for pdf in report['pdfs']:
            actual=sorted(p['page'] for p in pdf['visual_previews'] if p['path'] in selected)
            for p in pdf['visual_previews']:
                if p['path'] in selected:
                    private_path(root,p['path']).read_bytes()  # Missing/symlink view evidence is not retained coverage.
            pages=[p['page'] for p in pdf['pages']]
            reviews.append({'path':pdf['path'],'version_id':report['version_id'],'scope':deepcopy(report['scope']),
                'reviewed_pages':actual,'unreviewed_pages':[p for p in pages if p not in actual],
                'field_errors':deepcopy(pdf['field_errors']),'metadata_errors':deepcopy(pdf['metadata_errors']),
                'flagged_pages':deepcopy(pdf['flagged_pages']),'finding':selection['findings']})
    return {'inspection_evidence':{'path':selection['inspection'],'sha256':hashlib.sha256(raw).hexdigest()},
        'mechanical_checks_passed':inspection['mechanical_checks_passed'],
        'reviews':reviews,'operator_exceptions':deepcopy(selection.get('exceptions',[])),
        'coverage_owner':'explicit Sol acknowledgment of actual views; no expert/external review inference'}


def facts_projection(workspace,path,limit=20,after=0,fields=None):
    """Bounded working facts or exact full-file JSON Pointers, never event replay."""
    from .accounting_workbench import select_fields
    if type(limit) is not int or not 1<=limit<=100 or type(after) is not int or after<0:
        raise ValueError('Use limit 1..100 and nonnegative after')
    path=private_path(workspace,path)
    if not path.is_file() or path.stat().st_size>25*1024*1024:
        raise ValueError('Missing/oversized source-audit checkpoint')
    raw=path.read_bytes();value=json.loads(raw)
    reference={'path':str(path.relative_to(Path(workspace).resolve())),'sha256':hashlib.sha256(raw).hexdigest()}
    if fields:
        return {'audit':reference,'selected':select_fields(value,fields)}
    def brief(child):
        if isinstance(child,str) and len(child)>360:
            return {'excerpt':child[:360],'truncated':True}
        if isinstance(child,(list,dict)):
            return {'type':type(child).__name__,'count':len(child),'exact_detail':'Select --field from the original audit JSON'}
        return child
    docs=value['documents'];rows=[]
    for index,doc in enumerate(docs[after:after+limit],after):
        items=list(doc['facts'].items())
        rows.append({k:doc[k] for k in ('source_id','source_path','sha256','archive_path','disposition','page_count','reviewed_pages','unreadable_pages','unreviewed_pages')}|
            {'json_pointer':'/documents/'+str(index),'facts':{key:brief(child) for key,child in items[:24]},
             'facts_truncated':len(items)>24,'warnings':doc['warnings'][:12],'warnings_truncated':len(doc['warnings'])>12,
             'native_receipt_keys':[r['key'] for r in doc['native_receipts']]})
    def exception_brief(row):
        if not isinstance(row,dict):return brief(row)
        return {key:([brief(v) for v in child[:12]] if isinstance(child,list) else brief(child)) for key,child in row.items()}
    return {'audit':reference,'documents':rows,'has_more':len(docs)>after+limit,'next_after':after+len(rows),
            'exception_count':len(value['exceptions']),'exceptions': [exception_brief(v) for v in value['exceptions'][:limit]],
            'exceptions_truncated':len(value['exceptions'])>limit,
            'detail':'Exact --field /documents/INDEX/facts/FIELD or /exceptions/INDEX selects full preserved facts/owner/blocker; no source reread.'}
