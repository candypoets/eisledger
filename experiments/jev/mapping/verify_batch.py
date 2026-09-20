"""Offline only: load the committed pure validator, never create an Odoo client."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
repo = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('lab_odoo_batch', repo / 'src/eisledger/odoo_batch.py')
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)
# Extract only the committed pure _validate_call function, avoiding CLI imports/configuration.
tree = ast.parse((repo / 'src/eisledger/odoo_cli.py').read_text())
function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_validate_call')
namespace = {'Any': object}
exec(compile(ast.Module(body=[function], type_ignores=[]), '<committed-pure-validator>', 'exec'), namespace)
results = []
for file in Path(sys.argv[1]).glob('*.rpc-plan.json'):
    plan = json.loads(file.read_text())
    normalized = batch.validate_plan(plan, namespace['_validate_call'])
    # Resolve against explicitly synthetic result shapes to test references, not ORM behavior.
    returns = {}
    for i, step in enumerate(normalized, 1):
        args = batch._resolve(step['args'], returns)
        kwargs = batch._resolve(step['kwargs'], returns)
        namespace['_validate_call'](step['method'], args, kwargs)
        if step['method'] == 'record_and_apply':
            returns[step['id']] = {'model': args[1], 'ids': [9000+i], 'evidence_ids': args[0], 'operation': 'create' if len(args)==3 else 'write'}
        elif step['method'] in ('ingest_document','create'):
            returns[step['id']] = 9000+i
        elif step['method'] == 'ensure_period_cases':
            returns[step['id']] = {'cases':[{'case_id':9000+i}], 'run_id':9900, 'issues':[]}
        else:
            returns[step['id']] = True
        if step['method'] == 'ingest_document':
            payload = args[0]
            assert payload['archive_path'].startswith('archive/')
            assert len(payload['source_sha256']) == 64
    results.append({'file':file.name,'steps':len(normalized),'batch_envelope_valid':True,'symbolic_reference_shapes_valid':True,'orm_execution_validated':False})
print(json.dumps({'validation':'committed pure batch validator and CLI call validator; no RPC execution','results':results},indent=2))
