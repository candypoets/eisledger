"""No Docker/network: exercise the real scheduler and durable evidence writes."""
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'acceptance'))
from year_scenarios import suite
import parallel_stress
import proactive_vault


@pytest.mark.parametrize('ambiguous', [False, True])
def test_seven_workers_share_preflight_and_keep_eight_stages_sequential(tmp_path, monkeypatch, ambiguous):
    names=list(suite.NAMES)
    barrier=threading.Barrier(7,timeout=10)
    preflights=[]; sent={n:[] for n in names}; delivered={}; jobs={}
    lock=threading.Lock()
    tenants={n:{'id':'tnt_'+f'{i:020x}','database':'acct_tnt_'+f'{i:020x}'} for i,n in enumerate(names)}
    for n in names:
        d=tmp_path/n;d.mkdir()
        (d/'private-expectations.json').write_text(json.dumps({'invoices':{},'bank':[]}))
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE','1')
    monkeypatch.setattr(suite,'capability_snapshot',lambda tenant:{'test':True})
    monkeypatch.setattr(suite,'verify_pack',lambda p:{'scenario':p.name,'company':p.name,'files':{},
        'stages':[{'key':str(i),'text':'facts','files':[]} for i in range(8)]})
    def provision(sender,company):return tenants[company]
    monkeypatch.setattr(parallel_stress,'provision',provision)
    def http(path,payload=None):
        if path=='/v1/mock-mail/inbound':
            key=payload['message_id']; n=next(n for n in names if key.startswith('<year-'+n+'-'))
            stage=int(key.rsplit('-',1)[1].split('@')[0])
            if key in delivered:return {'created':False,'job':delivered[key]}
            if stage==0:barrier.wait()
            with lock:
                assert sent[n]==list(range(stage))
                sent[n].append(stage)
            if ambiguous and n==names[0] and stage==2:raise TimeoutError('ambiguous intake')
            j={'id':f'job_{n}_{stage}','tenant_id':tenants[n]['id'],'status':'succeeded'}
            delivered[key]=j;jobs[j['id']]=j
            return {'created':True,'job':j}
        if path.endswith('/outbox'):
            tenant=path.split('/')[3]
            return [{'job_id':j['id'],'external_message_id':'<reply-'+j['id']+'>'}
                    for j in list(jobs.values()) if j['tenant_id']==tenant]
        raise AssertionError(path)
    monkeypatch.setattr(suite,'integrations',lambda:(lambda:preflights.append(1) or {'agent_image':'test'},http))
    monkeypatch.setattr(suite,'ledger_snapshot',lambda tenant:{'moves':[],'bank':[],'payslips':[]})
    monkeypatch.setattr(proactive_vault,'inspect_vault',lambda tenant:{'downloads':[],'cases':[]})
    class Observer:
        def __init__(self,*args):
            self.stop=threading.Event();self.thread=threading.Thread(target=lambda:None)
            self.errors=set();self.max_running=7
        @property
        def seen(self):return set(jobs)
    monkeypatch.setattr(parallel_stress,'Observer',Observer)
    monkeypatch.setattr(parallel_stress,'rows',lambda *args:[])
    report=suite.execute(tmp_path,names,56,7)
    assert preflights==[1]
    for n in names:
        assert sent[n]==list(range(3 if ambiguous and n==names[0] else 8))
    assert len(jobs)==(50 if ambiguous else 56)
    assert report['job_budget']==56 and report['concurrency']==7
    assert report['status']==('failed_requires_inspection' if ambiguous else 'generation_gate_failed')
    saved=json.loads(next(tmp_path.glob('execution-*/report.json')).read_text())
    assert saved==report
    assert report['active_jobs']==[]


def test_bad_concurrency_never_reaches_preflight(tmp_path,monkeypatch):
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE','1')
    for n in (0,8):
        with pytest.raises(ValueError,match='concurrency'):
            suite.execute(tmp_path,list(suite.NAMES),56,n)


def test_failed_capability_never_submits_paid_job(tmp_path,monkeypatch):
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE','1')
    monkeypatch.setattr(suite,'verify_pack',lambda p:{'company':'Test'})
    monkeypatch.setattr(suite,'integrations',lambda:(lambda:{'agent_image':'test'},
        lambda *a,**k:pytest.fail('Paid intake after failed capability preflight')))
    monkeypatch.setattr(parallel_stress,'provision',lambda *a:{'id':'tnt_'+'a'*20,'database':'acct_tnt_'+'a'*20})
    monkeypatch.setattr(suite,'capability_snapshot',lambda t:{'account.bank.statement:create':False})
    monkeypatch.setattr(parallel_stress,'rows',lambda *a:[])
    class Observer:
        def __init__(self,*a):
            self.stop=threading.Event();self.thread=threading.Thread(target=lambda:None)
            self.errors=set();self.max_running=0;self.seen=set()
    monkeypatch.setattr(parallel_stress,'Observer',Observer)
    r=suite.execute(tmp_path,['consulting'],8)
    assert r['status']=='failed_requires_inspection'
    assert r['scenarios']['consulting']['status']=='capability_preflight_failed'
    assert r['scenarios']['consulting']['tenant_id']=='tnt_'+'a'*20
    assert r['scenarios']['consulting']['steps']==[]
