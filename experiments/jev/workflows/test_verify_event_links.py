import pytest
from verify_event_links import verify_reconciled_outcomes

@pytest.mark.parametrize('paid,linked,bank_reference,expected',[(True,True,'INV',0),(False,True,'INV',1),(True,False,'INV',0),(True,False,'OTHER',1)])
def test_shared_payment_recovery_requires_native_paid_state_and_verified_link(paid,linked,bank_reference,expected):
    native={'journalItems':[{'id':1,'move_id':[10,'invoice'],'matched_debit_ids':[7],'matched_credit_ids':[]},{'id':2,'move_id':[20,'bank'],'matched_debit_ids':[],'matched_credit_ids':[7]}], 'bank':[{'id':3,'move_id':[20,'bank'],'payment_ref':bank_reference}], 'invoices':[{'id':10,'ref':'INV','state':'posted','payment_state':'paid' if paid else 'partial','amount_residual':0 if paid else 1}]}
    event=lambda id,content:{'id':id,'kind':'invoice.reconciled','bucket':'finalized','tags':{'run_id':'run'},'content':content}
    recovered=event('recovery',{'moveId':10,'status':'already_reconciled'})
    applied=event('matching',{'moveId':10,'applied':[{'bankLineId':3,'reconciliation':{'item_ids':[1]}}]})
    result=verify_reconciled_outcomes([recovered]+([applied] if linked else []),'run',native)
    assert len(result['unverifiedOutcomes'])==expected
