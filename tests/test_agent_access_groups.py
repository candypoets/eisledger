"""Exercise bootstrap policy without an Odoo instance or credentials."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest


@pytest.mark.parametrize('existing', [False, True])
def test_agent_receives_stock_full_accounting_group_without_replacing_admin_groups(monkeypatch, existing):
    monkeypatch.setitem(sys.modules, 'odoo', SimpleNamespace(Command=SimpleNamespace(set=lambda ids: ('set', ids))))
    path=Path(__file__).resolve().parents[1]/'odoo_addons/eisledger_agent_access/hooks.py'
    spec=importlib.util.spec_from_file_location('access_hooks_test',path)
    hooks=importlib.util.module_from_spec(spec);spec.loader.exec_module(hooks)
    class Groups:
        def __init__(self, ids): self.ids=ids
        def __or__(self, other): return Groups(sorted(set(self.ids+other.ids)))
    captured=[]
    class Users:
        def with_context(self, **kwargs): return self
        def search(self, *args, **kwargs): return self if existing else None
        def write(self, values): captured.append(values)
        def create(self, values): captured.append(values)
    users=Users()
    class Env:
        company=SimpleNamespace(id=7)
        def ref(self, key):
            return {'base.user_admin':SimpleNamespace(groups_id=Groups([10,20])),
                    'account.group_account_user':Groups([30])}[key]
        def __getitem__(self, key):
            assert key=='res.users'
            return users
    monkeypatch.setattr(hooks,'_configuration',lambda env:{'username':'test','password':'synthetic',
        'company':{'email':'test@example.invalid'}})
    hooks.configure_agent_user(Env())
    assert len(captured)==1
    assert captured[0]['groups_id']==[('set',[10,20,30])]
    assert captured[0]['company_ids']==[('set',[7])]
    assert captured[0]['company_id']==7
