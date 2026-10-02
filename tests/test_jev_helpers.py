import hashlib
import pytest
from eisledger.jev_helpers import reconcile_items, match_bank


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


class BankClient(Client):
    def __init__(self):
        super().__init__()
        self.bank={'id':1,'company_id':[1,'Tenant'],'move_id':[9,'Native bank'],'journal_id':[6,'Bank'],
            'partner_id':[14,'Source party'],'payment_ref':'Exact source ref','date':'2026-08-22','amount':100,'is_reconciled':False}
        self.journal={'id':6,'company_id':[1,'Tenant'],'default_account_id':[30,'Liquidity'],'suspense_account_id':[31,'Suspense']}
        base=self.lines[0]
        self.invoice={**base,'id':7,'move_id':[8,'Invoice'],'balance':234,'debit':234,'credit':0,'amount_currency':234}
        self.counterpart={**base,'id':10,'move_id':[9,'Bank'],'account_id':[31,'Suspense'],'balance':-100,'debit':0,'credit':100,'amount_currency':-100}
        self.liquidity={**base,'id':11,'move_id':[9,'Bank'],'account_id':[30,'Liquidity'],'balance':100,'debit':100,'credit':0,'amount_currency':100}
    def execute_kw(self,model,method,args,kwargs):
        self.calls.append((model,method,args,kwargs))
        if method=='status':return {'operations':[]}
        if model=='res.company':return [{'id':1}]
        if model=='account.bank.statement.line':return [self.bank]
        if model=='account.journal':return [self.journal]
        if model=='account.account':return [{'id':23,'company_id':[1,'Tenant'],'reconcile':True}]
        if model=='account.move.line':return [self.invoice] if method=='read' else [self.counterpart,self.liquidity]
        if method=='apply':return {'receipts':[{'state':'blocked','reason':'Synthetic native mismatch'}]}
        raise AssertionError((model,method))


def bank_selection(tmp_path):
    chosen=selection(tmp_path)
    chosen.update(bank_id=1,counterpart_id=10,item_ids=[7],account_id=23,partner_id=14,require_full=False)
    return chosen


@pytest.mark.parametrize('shape',['currency','liquidity','partner'])
def test_bank_shape_mismatch_never_becomes_client_or_native_capability_gap(tmp_path,shape):
    c=BankClient();s=bank_selection(tmp_path)
    if shape=='currency':c.invoice['currency_id']=[99,'Foreign currency']
    if shape=='liquidity':s['counterpart_id']=11
    if shape=='partner':c.invoice['partner_id']=[19,'Unrelated party']
    result=match_bank(c,s,tmp_path)
    assert result['owner']=='internal' and result['native_capability']=='not_assessed'
    assert result['generic_native_api_available'] and not result['mutation_performed']
    assert not any(call[1]=='apply' for call in c.calls)


def test_partial_bank_execution_requires_native_links_and_unchanged_original_amounts(tmp_path):
    c=BankClient();s=bank_selection(tmp_path)
    result=match_bank(c,s,tmp_path)
    assert result['status']=='blocked_native'
    calls=[call for call in c.calls if call[1]=='apply'];assert len(calls)==1
    op=calls[0][2][0][0]
    link=[check for check in op['verify'] if check['model']=='account.partial.reconcile'][0]
    assert link['ids']==[{'$ref':'links','path':[0,'id']}]
    assert 'amount_residual' not in op['verify'][0]['expected']  # Partial outcome, no invented zero.
    unchanged=[check for check in op['verify'] if check['ids']==[10]][0]['expected']
    assert unchanged['balance']==c.counterpart['balance'] and unchanged['amount_currency']==c.counterpart['amount_currency']


@pytest.mark.parametrize('fault',['shape','source','duplicate_key','duplicate_bank','duplicate_counterpart'])
def test_bank_batch_checks_every_local_selection_before_first_rpc(tmp_path,fault):
    from copy import deepcopy
    from eisledger.jev_helpers import match_banks
    first=bank_selection(tmp_path);second=deepcopy(first)
    second.update(key='source:second',bank_id=2,counterpart_id=20,item_ids=[8])
    if fault=='shape':second['require_full']='false'
    if fault=='source':second['sources'][0]['sha256']='0'*64
    if fault=='duplicate_key':second['key']=first['key']
    if fault=='duplicate_bank':second['bank_id']=first['bank_id']
    if fault=='duplicate_counterpart':second['counterpart_id']=first['counterpart_id']
    client=BankClient()
    with pytest.raises(ValueError):match_banks(client,{'matches':[first,second]},tmp_path)
    assert client.calls==[]


def test_bank_batch_preserves_supported_outcomes_and_never_retries_known_blockers(tmp_path,monkeypatch):
    from copy import deepcopy
    from eisledger import jev_helpers
    first=bank_selection(tmp_path);second=deepcopy(first)
    second.update(key='source:second',bank_id=2,counterpart_id=20,item_ids=[8])
    calls=[]
    def execute(client,selected,workspace):
        calls.append(selected['key'])
        if selected['key']==first['key']:
            return {'owner':'internal','reason':'bank_helper_selected_relationship_or_currency_mismatch',
                    'native_capability':'not_assessed','mutation_performed':False}
        return {'status':'fully_reconciled_native','receipts':[{'key':selected['key'],'state':'verified',
                'request_sha256':'a'*64,'sources':selected['sources'],'readbacks':[{'model':'account.move.line','records':[{'id':8,'amount_residual':0}]}]}]}
    monkeypatch.setattr(jev_helpers,'match_bank',execute)
    result=jev_helpers.match_banks(object(),{'matches':[first,second]},tmp_path)
    assert calls==[first['key'],second['key']]
    assert result['items'][0]['outcome']['owner']=='internal'
    assert result['receipts'][0]['readbacks'][0]['records'][0]['amount_residual']==0
    assert result['items'][1]['outcome']['status']=='fully_reconciled_native'


def test_bank_batch_stops_uncertain_dispatch_and_keeps_prior_checkpoint(tmp_path,monkeypatch):
    from copy import deepcopy
    import json
    from eisledger import jev_helpers
    from eisledger.workbench_artifacts import save_private
    first=bank_selection(tmp_path);second=deepcopy(first);third=deepcopy(first)
    second.update(key='source:second',bank_id=2,counterpart_id=20,item_ids=[8])
    third.update(key='source:third',bank_id=3,counterpart_id=30,item_ids=[9])
    calls=[]
    native={'status':'fully_reconciled_native','receipts':[{'key':first['key'],'state':'verified',
            'request_sha256':'a'*64,'sources':first['sources'],'readbacks':[{'model':'account.partial.reconcile','records':[{'id':42}]}]}]}
    def execute(client,selected,workspace):
        calls.append(selected['key'])
        if selected['key']==second['key']:raise TimeoutError('Uncertain native transport')
        return native
    monkeypatch.setattr(jev_helpers,'match_bank',execute)
    checkpoints=[]
    def checkpoint(index,item):
        ref=save_private(tmp_path,f'internal/match-{index}.json',item);checkpoints.append(ref);return ref
    with pytest.raises(TimeoutError):jev_helpers.match_banks(object(),{'matches':[first,second,third]},tmp_path,checkpoint)
    assert calls==[first['key'],second['key']] and len(checkpoints)==1
    saved=tmp_path/checkpoints[0]['path']
    assert hashlib.sha256(saved.read_bytes()).hexdigest()==checkpoints[0]['sha256']
    assert json.loads(saved.read_text())['outcome']==native
    assert not (tmp_path/'internal/match-2.json').exists()
