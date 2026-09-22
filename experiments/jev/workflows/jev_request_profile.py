"""Read-only Jev request accounting. Counts are dispatches, not billed costs.

Exact repeated packets are candidates for investigation, not authorization to
cache decisions across changed ledger state, evidence, tenants or attempts.
"""
import collections
import hashlib
import json
import sqlite3
from pathlib import Path


def packet_key(packet):
    return hashlib.sha256(json.dumps(packet,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def profile(directory, registry_path=None):
    handler_map=collections.defaultdict(set)
    if registry_path:
        with sqlite3.connect(f'file:{Path(registry_path).resolve()}?mode=ro',uri=True) as db:
            for payload,kind in db.execute("SELECT e.payload,d.kind FROM events e JOIN domain_events d ON d.id=json_extract(e.payload,'$.eventId') WHERE e.type='decision_requested'"):
                event=json.loads(payload)
                handler_map[(event.get('options',{}).get('node'),packet_key(event['packet']))].add(kind)
    nodes={}; packets=collections.Counter(); total=0
    for path in sorted(Path(directory).glob('*-request.json')):
        request=json.loads(path.read_text());node=request['node'];key=packet_key(request['packet']);attempt=request.get('attempt',0)
        row=nodes.setdefault(node,{'dispatches':0,'initialDecisions':0,'retries':0,'requestBytes':0,'inputTokens':0,'reservedEstimate':0,'errors':collections.Counter(),'handlers':set()})
        row['dispatches']+=1;row['initialDecisions']+=attempt==0;row['retries']+=attempt>0
        row['requestBytes']+=len(json.dumps(request['packet'],ensure_ascii=False,separators=(',',':')).encode())
        row['reservedEstimate']+=request.get('estimate',0)
        row['handlers'].update(handler_map.get((node,key),set()))
        if attempt==0:packets[(node,key)]+=1
        response=path.with_name(path.name.replace('-request.json','-response.json'))
        error=path.with_name(path.name.replace('-request.json','-error.json'))
        if response.exists():row['inputTokens']+=json.loads(response.read_text()).get('usage',{}).get('inputTokens',0)
        if error.exists():
            diagnostic=json.loads(error.read_text());row['errors'][str(diagnostic.get('statusCode') or diagnostic.get('errorName'))]+=1
        total+=1
    repeats=collections.Counter()
    for (node,key),count in packets.items():repeats[node]+=max(0,count-1)
    for node,row in nodes.items():
        row['handlers']=sorted(row['handlers']);row['errors']=dict(row['errors']);row['identicalInitialRepeats']=repeats[node]
    reuse_path=Path(directory)/'context-reuse.jsonl'
    reuse=collections.Counter(json.loads(line)['node'] for line in reuse_path.read_text().splitlines()) if reuse_path.exists() else collections.Counter()
    return {'contextReuseHits':sum(reuse.values()),'contextReuseByNode':dict(reuse),'dispatches':total,'initialDecisions':sum(r['initialDecisions'] for r in nodes.values()),'retries':sum(r['retries'] for r in nodes.values()),'identicalInitialRepeats':sum(repeats.values()),'nodes':dict(sorted(nodes.items(),key=lambda item:-item[1]['dispatches'])),'costCaveat':'Reserved estimates are not billed spend. Repeated packets do not prove a decision is safe to cache.'}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('directory',type=Path);parser.add_argument('--registry',type=Path);parser.add_argument('--out',type=Path)
    args=parser.parse_args();result=profile(args.directory,args.registry)
    if args.out:args.out.write_text(json.dumps(result,indent=2)+'\n')
    else:print(json.dumps(result,indent=2))
