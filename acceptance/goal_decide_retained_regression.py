"""Offline packaging replay of retained GrandRoute judgments, never an oracle.

Read-only originals, separate copied temporary workspace, no model or Odoo. The
old full assessments remain hash-selected evidence; no correctness/speed claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import shlex
import shutil
import time

from eisledger.workbench_decisions import prepare, compose
from eisledger.source_identifiers import CATALOG

ROOT=Path(__file__).resolve().parents[1]


def run(route):
    route=Path(route).resolve()
    if not route.is_relative_to(ROOT/'runtime'):raise ValueError('Select retained goal-owned runtime evidence')
    manifest=json.loads((route/'manifest.json').read_text());stage=manifest['stages'][-1]
    job=route/stage['job_directory'];old=route/'workspace'
    identifier=json.loads((job/'job.json').read_text())['id']
    directory=ROOT/'runtime'/('goal-decide-retained-'+secrets.token_hex(8));directory.mkdir(mode=0o700)
    for tree in (job,old):
        if any(p.is_symlink() for p in tree.rglob('*')):raise ValueError('Refuse symlink evidence copy')
    root=directory/'workspace';shutil.copytree(old,root);copied_job=directory/'job';shutil.copytree(job,copied_job)
    # Preserve exact extraction bytes while updating this copy's containment paths.
    catalog=json.loads((copied_job/CATALOG).read_text())
    for item in catalog['texts'].values():
        text_path=Path(item['text_path'])
        base=Path('/run/job/document-extraction') if text_path.is_relative_to('/run/job/document-extraction') else job/'document-extraction'
        item['text_path']=str(copied_job/'document-extraction'/text_path.relative_to(base))
    (copied_job/CATALOG).write_text(json.dumps(catalog))
    internal=Path('internal')/identifier
    original=json.loads((root/internal/'source-decisions-v3.json').read_text())
    decisions=json.loads((root/internal/'result-decisions.json').read_text())
    receipts=sorted({r['path'] for d in original['documents'] for r in d.get('native_receipts',[])})
    started=time.monotonic()
    bundle=prepare(copied_job,root,str(internal/'settlement-final.json'),receipts,'internal/retained-prepared')
    lines=[];quote=shlex.quote
    for d in original['documents']:
        parts=Path(d['archive_path']).parts
        archive='/'.join(parts[1:3])
        lines.append(f'document {d["source_id"]} --archive {archive} --disposition {quote(d["disposition"])} '
            f'--assessment {quote(d["facts"]["assessment"])} --pages '+(','.join(map(str,d['reviewed_pages'])) or 'none'))
    for i,exception in enumerate(original['exceptions'],1):
        owner=exception['owner'].replace(' ','_')
        lines.append(f'exception E{i} --owner {owner} --message {quote(exception["reason"])} --evidence '+quote(str(internal/'source-decisions-v3.json')))
    if bundle['native_blockers']:
        lines.append('native '+','.join(bundle['native_blockers'])+' --owner internal_configuration --message '+quote('Retained native gaps; original reasons/evidence preserved. This packaging replay does not adjudicate old classifications.'))
    for name,scope in bundle['scopes'].items():
        prior=next(c for c in decisions['cases'] if (c['kind'],c['date_from'],c['date_to'])==(scope['kind'],scope['date_from'],scope['date_to']))
        assessment=prior.get('assessment',decisions['case_defaults']['assessment'])
        lines.append(f'scope {name} --state {prior.get("state",decisions["case_defaults"]["state"])} --assessment {quote(assessment)}')
    for name in bundle['outcomes']:
        lines.append(f'outcome {name} --exception E1')
    lines += ['note original '+quote('Full unchanged prior assessment/check decisions retained at '+str(internal/'source-decisions-v3.json')+' and '+str(internal/'result-decisions.json')),
        'review '+quote('Offline packaging replay, no new visual or professional review. Old exact judgments remain selected evidence; omitted new checks unknown.'),
        'status '+decisions['status'],
        'reply --subject '+quote(decisions['reply']['subject'])+' --body '+quote(decisions['reply']['body']['$text'])]
    for label,field in [('action','actions'),('missing','missing_information'),('risk','risks')]:
        lines += [label+' '+quote(value) for value in decisions['summary'][field]]
    payload=('\n'.join(lines)+'\n').encode()
    result=compose(copied_job,root,bundle['bundle']['path'],payload,'internal/retained-finish')
    audit=json.loads((root/result['audit']['path']).read_text())
    original_audit=json.loads((root/internal/'source-audit.json').read_text())
    assert [(d['source_path'],d['sha256'],d['disposition'],d['reviewed_pages']) for d in audit['documents']]==[
        (d['source_path'],d['sha256'],d['disposition'],d['reviewed_pages']) for d in original_audit['documents']]
    original_links=sum(len(d['native_receipts']) for d in original_audit['documents'])
    actual_links=sum(len(d['native_receipts']) for d in audit['documents'])
    assert actual_links>=original_links
    final=json.loads((root/result['handoff']['result_path']).read_text())
    assert len(final['filing_preparations'])==len(bundle['scopes'])
    assert final['reply']['body']==(root/decisions['reply']['body']['$text']).read_text()
    summary={'status':'passed','directory':str(directory),'original_route':str(route),
        'new_text_bytes':len(payload),'old_source_and_result_decision_bytes':sum((root/internal/f).stat().st_size for f in ['source-decisions-v3.json','result-decisions.json']),
        'elapsed_seconds':round(time.monotonic()-started,3),'sources':len(audit['documents']),
        'source_native_links':actual_links,'original_source_native_links':original_links,'affected_scopes':len(bundle['scopes']),
        'native_blockers':len(bundle['native_blockers']),'handoff':result['handoff'],
        'semantics':'Packaging regression only. No new accounting adjudication, ledger work or model speed measured. Full original checks/facts referenced; new omitted checks unknown.'}
    (directory/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('route',type=Path)
    run(parser.parse_args().route)
