import sqlite3
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from campaign_resume import resume_campaign


def fixture(tmp_path):
    root=tmp_path/'lab';campaign=root/'campaigns/prior';campaign.mkdir(parents=True)
    pack=tmp_path/'fixtures';pack.mkdir()
    (campaign/'baseline.json').write_text(json.dumps({'fixturePack':str(pack)}))
    manifests={}
    for scenario in ['one','two']:
        run=root/'runs'/scenario;run.mkdir(parents=True)
        manifest={'root':str(root),'run':scenario,'tenant':scenario,'database':'db_'+scenario,'workspace':str(run/'workspace'),'companyId':1}
        workspace=Path(manifest['workspace'])/'internal/workflows';workspace.mkdir(parents=True)
        with sqlite3.connect(workspace/'registry.sqlite') as db:db.execute('CREATE TABLE domain_events (bucket TEXT,claim TEXT,id TEXT,timestamp TEXT,kind TEXT,content TEXT,dependencies TEXT,tags TEXT,case_id TEXT)')
        manifests[scenario]=manifest
        (run/'tenant.json').write_text(json.dumps(manifest))
        stages=[]
        for n in range(1,5):
            out=run/f'email-{n:02d}-fixture';out.mkdir()
            (out/'result.json').write_text(json.dumps({'snapshot':{'events':[]}}))
            (out/'native-complete.json').write_text(json.dumps({'tenant':scenario,'rows':[1,2]}))
            stages.append({'email':n,'out':str(out),'exitCode':0,'engineComplete':True,'reply':True,'failedHandlers':[], 'recordFailures':False,'vault':{'missingOriginals':0,'correspondenceAvailable':True}})
        (campaign/(scenario+'.json')).write_text(json.dumps({'scenario':scenario,'manifest':manifest,'stages':stages}))
    capture=lambda manifest:{'tenant':manifest['tenant'],'rows':[1,2]}
    return campaign,root,['one','two'],pack,capture


def test_resume_round_five_reuses_the_validated_accounts_and_prior_history(tmp_path):
    args=fixture(tmp_path)
    start,retained=resume_campaign(*args,start_email=5)
    assert start==5
    assert {k:v['manifest']['run'] for k,v in retained.items()}=={'one':'one','two':'two'}
    assert all(len(v['stages'])==4 for v in retained.values())
    assert resume_campaign(*args)[0]==5


@pytest.mark.parametrize('problem',['failed','gap','future','native_drift','manifest','wrong_round','pack','active','failed_event','event_drift'])
def test_resume_rejects_unverified_or_contaminated_checkpoints(tmp_path,problem):
    args=list(fixture(tmp_path));campaign,root,_,_,_=args
    path=campaign/'one.json';data=json.loads(path.read_text());start=5
    if problem=='failed':data['stages'][2]['recordFailures']=True
    if problem=='gap':data['stages'].pop(1)
    if problem=='future':(root/'runs/one/email-05-partial').mkdir()
    if problem=='native_drift':args[4]=lambda manifest:{'tenant':manifest['tenant'],'rows':[1,2,3]}
    if problem=='manifest':data['manifest']['database']='another_database'
    if problem=='wrong_round':start=6
    if problem=='pack':args[3]=tmp_path/'other-pack'
    if problem in ['active','failed_event','event_drift']:
        with sqlite3.connect(Path(data['manifest']['workspace'])/'internal/workflows/registry.sqlite') as db:
            db.execute('INSERT INTO domain_events (bucket,claim) VALUES (?,NULL)', ['ready' if problem=='active' else 'failed'])
    if problem=='event_drift':
        with sqlite3.connect(Path(data['manifest']['workspace'])/'internal/workflows/registry.sqlite') as db:
            db.execute("INSERT INTO domain_events (bucket,claim,id,timestamp,kind,content,dependencies,tags) VALUES ('finalized',NULL,'new','today','test','{}','[]','{}')")
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):resume_campaign(*args,start_email=start)
