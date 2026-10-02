"""Source admission/serialization guards: no Docker, paid model or Odoo."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ACCEPTANCE=Path(__file__).resolve().parents[1]/'acceptance'
sys.path.insert(0,str(ACCEPTANCE))
from goal_parallel_workloads import checked_sources, stage_job


def source_mail(tmp_path):
    raw=tmp_path/'raw.eml';raw.write_bytes(b'Historical test transport\r\n')
    content=b'issued source bytes'
    return {'text':'Source message','body_sha256':hashlib.sha256(b'Source message').hexdigest(),
        'subject':'Accounting','source_job':'source_job','source_message_id':'<original@example.invalid>',
        'received_at':'2026-09-30T12:00:00Z','retained_replay_raw_path':str(raw),
        'retained_replay_raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
        'attachments':[{'filename':'invoice.pdf','sha256':hashlib.sha256(content).hexdigest(),
            'size':len(content),'content_type':'application/pdf','content_base64':base64.b64encode(content).decode()}]}


def test_source_drift_and_path_escape_fail_before_admission(tmp_path):
    mail=source_mail(tmp_path)
    assert len(checked_sources(mail))==1
    mail['text']='changed'
    with pytest.raises(ValueError,match='body changed'):checked_sources(mail)
    mail=source_mail(tmp_path);mail['attachments'][0]['filename']='../invoice.pdf'
    with pytest.raises(ValueError,match='basename'):checked_sources(mail)
    mail=source_mail(tmp_path);mail['attachments'][0]['content_base64']=base64.b64encode(b'changed').decode()
    with pytest.raises(ValueError,match='attachment changed'):checked_sources(mail)


def test_one_stage_only_raw_and_prior_state_preserved(tmp_path,monkeypatch):
    monkeypatch.setattr('goal_parallel_workloads.os.chown',lambda *a:None)
    folder=tmp_path/'route';(folder/'workspace/inbox').mkdir(parents=True)
    mail=source_mail(tmp_path)
    manifest={'tenant_id':'tnt_01234567890123456789','database':'acct_tnt_01234567890123456789','stages':[]}
    fixture={'legal_name':None,'simulation_mode':False}
    job,_,_=stage_job(folder,fixture,mail,0,manifest,{'current_date':'2026-10-02'})
    saved=json.loads((job/'job.json').read_text())
    assert saved['message']['body']==mail['text']
    assert saved['tenant']['legal_name'] is None and saved['tenant']['simulation_mode'] is False
    assert saved['previous_preparations']==[]
    assert (folder/'workspace'/saved['message']['raw_path']).is_file()
    source=folder/'workspace'/saved['message']['attachments'][0]['stored_path']
    original=source.read_bytes()
    case={'kind':'tva_periodic','scope':'company','date_from':'2026-04-01','date_to':'2026-06-30',
          'purpose':'draft','correction_reference':None,'state':'needs_client_input'}
    (job/'result.json').write_text(json.dumps({'filing_preparations':[case]}))
    manifest['stages']=[{'job_directory':job.name,'message_id':saved['message']['message_id']}]
    next_job,_,_=stage_job(folder,fixture,mail,1,manifest,{'current_date':'2026-10-02'})
    later=json.loads((next_job/'job.json').read_text())
    assert later['previous_preparations']==[case]
    assert later['message']['in_reply_to']==saved['message']['message_id']
    assert source.read_bytes()==original
    assert len(list((folder/'workspace/inbox/sources').rglob('invoice.pdf')))==1
    with pytest.raises(FileExistsError):stage_job(folder,fixture,mail,1,manifest,{})
