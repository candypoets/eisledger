"""Controller boundary tests; no Docker, PostgreSQL or live Odoo connections."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

spec=importlib.util.spec_from_file_location('odoo_test_env',Path(__file__).resolve().parents[1]/'scripts/odoo_test_env.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

@pytest.fixture
def env(tmp_path):
 module.save(tmp_path/'private.json',{'master':'offline-test-only'})
 e=module.Environment.__new__(module.Environment);e.root=tmp_path;e.path=tmp_path/'environment.json';e.name='test-controller'
 module.save(e.path,{'owner':module.OWNER,'root':str(tmp_path),'name':e.name,'tenants':{'tnt_'+'a'*20:{'state':'ready','database':'acct_tnt_'+'a'*20,'workspace':str(tmp_path/'workspace'),'secret':str(tmp_path/'secret.json')}}})
 return e

def test_unowned_container_or_environment_is_rejected(env):
 with pytest.raises(ValueError,match='unowned'):env.owned(SimpleNamespace(attrs={'Config':{'Labels':{module.LABEL:'another-controller'}}}))
 data=json.loads(env.path.read_text());data['root']='/srv/production';module.save(env.path,data)
 with pytest.raises(ValueError,match='ownership'):env.read()

def test_acquisition_consumes_fresh_tenant_and_cannot_recycle_it(env):
 writes=[];env.client=lambda tid:SimpleNamespace(execute_kw=lambda *args:writes.append(args))
 first=env.acquire('first-run','Synthetic Test SARL');assert len(writes)==1
 manifest=json.loads(Path(first['manifest']).read_text());assert manifest['database']=='acct_'+manifest['tenant']
 assert env.read()['tenants'][manifest['tenant']]['state']=='acquired'
 with pytest.raises(ValueError,match='already owns'):env.acquire('first-run','Another name')
 def no_more(_):raise RuntimeError('No new pool tenant available')
 env.fill=no_more
 with pytest.raises(RuntimeError,match='No new pool'):env.acquire('second-run','Another company')
 assert len(writes)==1

def test_failed_drop_preserves_owned_run_and_workspace(env):
 env.client=lambda _:SimpleNamespace(execute_kw=lambda *args:None)
 run=env.acquire('retain-on-failure','Synthetic Test SARL');env.rpc=lambda *args:False
 with pytest.raises(RuntimeError,match='not confirmed'):env.destroy('retain-on-failure')
 assert env.read()['tenants'][run['tenant']]['state']=='acquired'
 assert json.loads(Path(run['manifest']).read_text())['phase']=='ready'

def test_run_never_accepts_a_destroyed_tenant(env):
 env.client=lambda _:SimpleNamespace(execute_kw=lambda *args:None)
 run=env.acquire('used-run','Synthetic Test SARL');data=env.read();data['tenants'][run['tenant']]['state']='destroyed';module.save(env.path,data)
 with pytest.raises(ValueError,match='ownership'):env.run(SimpleNamespace(run='used-run'))

def test_private_manifest_is_atomic_and_private(tmp_path):
 path=tmp_path/'state.json';module.save(path,{'generation':1});module.save(path,{'generation':2})
 assert json.loads(path.read_text())=={'generation':2}
 assert path.stat().st_mode&0o777==0o600
 assert not path.with_suffix('.tmp').exists()

@pytest.mark.parametrize('name',['../another-environment','/srv/production','..',''])
def test_run_names_cannot_escape_owned_directory(env,name):
 with pytest.raises(ValueError,match='Simple run name'):env.run(SimpleNamespace(run=name))
 with pytest.raises(ValueError,match='Simple run name'):env.destroy(name)

def test_template_cannot_be_an_acquired_database(env):
 data=env.read();tid=next(iter(data['tenants']));data['templateTenant']=tid
 data['fingerprint']='build';data['tenants'][tid].update(state='acquired',run='client',templateFingerprint='build')
 module.save(env.path,data)
 with pytest.raises(ValueError,match='unused owned synthetic template'):env.template()

def test_template_must_match_current_build(env):
 data=env.read();tid=next(iter(data['tenants']));data['templateTenant']=tid
 data['fingerprint']='new';data['tenants'][tid].update(state='template',templateFingerprint='old')
 module.save(env.path,data)
 with pytest.raises(ValueError,match='synthetic template'):env.template()

def test_existing_ready_database_is_never_promoted_to_template(env):
 def no_fresh_creation(count):assert count==2;raise RuntimeError('new template required')
 env._fill_slow=no_fresh_creation
 with pytest.raises(RuntimeError,match='new template'):env.template()
 assert next(iter(env.read()['tenants'].values()))['state']=='ready'

def test_concurrent_atomic_publications_never_share_a_temporary_file(tmp_path):
 from concurrent.futures import ThreadPoolExecutor
 path=tmp_path/'doctor.json'
 with ThreadPoolExecutor(max_workers=7) as pool:
  list(pool.map(lambda i:module.save(path,{'generation':i,'payload':'x'*1000}),range(70)))
 assert json.loads(path.read_text())['generation'] in range(70)
 assert path.stat().st_mode&0o777==0o600
 assert list(tmp_path.iterdir())==[path]
