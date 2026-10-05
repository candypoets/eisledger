"""Compact CLI workflow: manifest selection, ready-to-answer questions and batches.

Sol supplies source/choice identifiers and reasons, never an invoice or plan.
This interface prepares only; original specialist execution remains available.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path

from . import jev_specialists as specialist


def current_sources(workspace, job, source_ids=()):
    """Source IDs are original byte hashes; occurrence paths remain in the manifest."""
    workspace = Path(workspace).resolve()
    manifest = json.loads((Path(job) / 'document-extraction.json').read_text())
    rows = manifest['attachments']
    available = {row['sha256'] for row in rows}
    if len(set(source_ids)) != len(source_ids) or set(source_ids) - available:
        raise ValueError('Select distinct source IDs from this job manifest')
    selected = [row for row in rows if not source_ids or row['sha256'] in source_ids]
    references = [str(specialist.local(workspace, row['source_path']).relative_to(workspace)) for row in selected]
    # Revalidate originals against the existing trusted extraction manifest.
    documents = specialist.source_documents(workspace, Path(job), references)
    return documents


def prepare_current(client, workspace, job, *, source_ids=(), workers=4, runner=None):
    documents = current_sources(workspace, job, source_ids)
    if not documents: raise ValueError('Current job has no original sources')
    job_value = json.loads((Path(job) / 'job.json').read_text())
    identity = {'tenant': job_value['tenant'], 'job': job_value.get('id'),
                'request': job_value['message']['body'], 'preparation_context': job_value.get('preparation_context'),
                'sources': sorted((d['sourceSha256'], d['sourcePath']) for d in documents), 'workers': workers}
    key = 'packet-' + specialist.digest(identity)[:32]
    try:
        specialist.execute(client, Path(workspace), Path(job), 'document',
            [d['sourcePath'] for d in documents], prepare_only=True, workers=workers, key=key, runner=runner)
    except Exception as error:
        folder = specialist.work_folder(Path(workspace).resolve(), key)
        if not (folder / 'state.json').exists(): raise
        state = json.loads((folder / 'state.json').read_text())['state']
        if state == 'completed': raise
        return {'work_id': key, 'state': state,
                'reason': str(error), 'next': 'eisledger-jev recover ' + key,
                'semantics': 'Retain this work ID; no new key or blind execution replay.'}
    return questions(workspace, key)


def questions(workspace, key, *, offset=0, limit=8, question_id=None, query=None, quotation=None):
    """Local retained facts, deduplicated context/quotes, bounded native choices."""
    if not 0 <= offset or not 1 <= limit <= 12:
        raise ValueError('Question offset must be nonnegative and limit 1..12')
    folder = specialist.work_folder(Path(workspace).resolve(), key)
    state = json.loads((folder / 'state.json').read_text())['state']
    if state != 'completed':
        return {'work_id': key, 'state': state, 'next': 'eisledger-jev recover ' + key}
    request = json.loads((folder / 'request.json').read_text())
    result = json.loads((folder / 'result.json').read_text())
    sources = {d['sourcePath']: d for d in request['documents']}
    all_questions = [b for b in specialist.blockers(result) if b['state'] == 'needs_attention']
    if question_id:
        selected = [b for b in all_questions if b['id'] == question_id]
        if len(selected) != 1: raise ValueError('Select an active retained question ID')
    else:
        if query or quotation: raise ValueError('A query or quotation needs one question ID')
        selected = all_questions[offset:offset + limit]
    contexts, quotes, packets = {}, {}, []
    for blocker in selected:
        packet = specialist.options(Path(workspace).resolve(), key, blocker['id'], query, quotation)
        if quotation:
            return {'work_id': key, 'question_id': blocker['id'], 'source_id': sources[blocker['source']]['id'],
                    'quotation_id': quotation, 'text': packet['text']}
        evidence = dict(packet.pop('evidence'))
        line = evidence.pop('line', None)
        context_id = 'ctx-' + hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()[:16]
        contexts[context_id] = evidence
        quotes.update(packet.pop('quotations'))
        packet.pop('next', None); packet.pop('confidence_semantics', None)
        packets.append({**packet, 'source_id': sources[blocker['source']]['id'], 'context': context_id,
                        **({'line': line} if line is not None else {})})
    items = []
    for item in result.get('items', []):
        document = sources[item['source']]
        items.append({'source_id': document['id'], 'filename': Path(document['sourcePath']).name,
                      **{k: item[k] for k in ('reference', 'state', 'reason') if k in item},
                      'confidence': specialist.provider_score(item.get('confidence'))})
    counts = dict(Counter(item['state'] for item in items))
    if question_id:
        source_id = sources[selected[0]['source']]['id']
        items = [item for item in items if item['source_id'] == source_id]
    evidence = specialist.brief(result, folder, Path(workspace).resolve())['specialist_review']
    return {'work_id': key, 'state': result['state'], 'execution_state': state, 'prepare_only': request['prepare_only'],
            'response_scope': 'question' if question_id else 'packet', 'counts': counts, 'items': items,
            'questions': packets, 'contexts': contexts, 'quotations': quotes,
            'question_page': {'pending': len(all_questions), 'returned': len(selected),
                              'next_offset': offset + limit if not question_id and offset + limit < len(all_questions) else None},
            'pending_client_questions': [{k: b[k] for k in ('id', 'reference', 'question', 'reason') if k in b}
                                         for b in specialist.blockers(result) if b['state'] == 'pending'],
            'evidence': evidence, 'confidence_semantics': 'Original provider scores, uncalibrated; Sol review is separately attributed.',
            'next': 'Answer supported questions together with resolve. Narrow questions --question ID --query TEXT only when needed. Preserve unsupported gaps.'}


def resolve_current(client, workspace, key, answers, *, runner=None):
    outcome = specialist.resolve_decisions(client, Path(workspace), key, answers, runner=runner)
    if outcome['state'] == 'needs_recovery':
        return {'work_id': key, **outcome}
    return questions(workspace, key)


def recover_current(client, workspace, key, *, runner=None):
    outcome = specialist.status(client, Path(workspace), key, resume=True, runner=runner)
    folder = specialist.work_folder(Path(workspace).resolve(), key)
    if json.loads((folder / 'state.json').read_text())['state'] == 'completed':
        return questions(workspace, key)
    return {'work_id': key, **outcome}


def cli_answers(selections, deferrals):
    """Each repeatable flag is ID CHOICE REASON, or ID CLIENT_QUESTION."""
    return ([{'id': i, 'choice': choice, 'because': reason} for i, choice, reason in selections] +
            [{'id': i, 'owner': 'client', 'because': reason} for i, reason in deferrals])


def install_skill(code_home, asset_root):
    """Make the repository-owned skill discoverable inside this tenant agent only."""
    source = Path(asset_root) / 'skills/jev-document-treatment'
    if not (source / 'SKILL.md').is_file(): raise ValueError('Jev skill missing from agent assets')
    target = Path(code_home) / 'skills/jev-document-treatment'
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() and target.resolve() == source.resolve(): return target
    if target.exists() or target.is_symlink(): raise ValueError('Existing Jev skill differs; preserve it')
    target.symlink_to(source.resolve(), target_is_directory=True)
    return target
