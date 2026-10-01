import hashlib
import pytest
from eisledger.jev_helpers import reconcile_items


def selection(tmp_path):
    p=tmp_path/'source.txt';p.write_text('Evidence explicitly connects selected native journal items.')
    return {'key':'source:reconcile-v1','sources':[{'reference':'source.txt','sha256':hashlib.sha256(p.read_bytes()).hexdigest()}],
            'item_ids':[7,8],'require_full':True}


class Client:
    def __init__(self):
        self.calls=[]
        self.lines=[{'id':i,'company_id':[1,'Tenant'],'parent_state':'posted','account_id':[23,'Receivable'],
                     'partner_id':[14,'Source party'],'currency_id':[2,'EUR'],'reconciled':False,
                     'amount_residual':12.5 if i==7 else -12.5,'amount_residual_currency':12.5 if i==7 else -12.5,
                     'full_reconcile_id':False} for i in (7,8)]
    def execute_kw(self,model,method,args,kwargs):
        self.calls.append((model,method,args,kwargs))
        if method=='status': return {'operations':[]}
        if model=='res.company': return [{'id':1}]
        if model=='account.account': return [{'id':23,'company_id':[1,'Tenant'],'reconcile':True}]
        if model=='account.move.line': return self.lines
        if method=='apply':
            return {'receipts':[{'state':'blocked','reason':'Native result did not satisfy expected full settlement'}]}
        raise AssertionError((model,method))


def test_invalid_selection_or_changed_source_fails_before_any_rpc(tmp_path):
    s=selection(tmp_path);c=Client();s['item_ids']=[7,7]
    with pytest.raises(ValueError): reconcile_items(c,s,tmp_path)
    assert not c.calls
    s=selection(tmp_path);(tmp_path/'source.txt').write_text('changed')
    with pytest.raises(ValueError,match='mismatch'): reconcile_items(c,s,tmp_path)
    assert not c.calls


def test_unproven_helper_relationship_is_internal_gap_without_mutation(tmp_path):
    s=selection(tmp_path);c=Client();c.lines[1]['currency_id']=[99,'Foreign currency']
    result=reconcile_items(c,s,tmp_path)
    assert result['owner']=='internal' and result['generic_native_api_available']
    assert result['native_capability']=='not_assessed'
    assert not any(call[1]=='apply' for call in c.calls)


def test_native_failure_is_retained_without_retry_or_claiming_settlement(tmp_path):
    s=selection(tmp_path);c=Client()
    result=reconcile_items(c,s,tmp_path)
    assert result['status']=='blocked_native'
    applied=[call for call in c.calls if call[1]=='apply']
    assert len(applied)==1
    op=applied[0][2][0][0]
    assert op['sources']==s['sources'] and op['steps'][0]['method']=='reconcile'
    assert op['verify'][0]['expected']['amount_residual']==0
    assert 'workbench_selection_sha256' in op['steps'][0]['kwargs']['context']
