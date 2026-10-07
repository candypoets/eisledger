"""Native prerequisite observation/freshness, not an application accounting check."""
import re
from .accounting_workbench import MODEL


def validate_observation(value):
    if (not isinstance(value, dict) or value.get('schema_version') != 1
            or value.get('state') not in {'checked', 'issues'}
            or not re.fullmatch('[0-9a-f]{64}', value.get('fingerprint', ''))
            or not isinstance(value.get('issues'), list) or not isinstance(value.get('providers'), list)
            or value.get('mutations') is not False or value.get('reports_generated') is not False):
        raise ValueError('Native prerequisite contract unavailable; retain an internal capability exception')
    for row in value['issues']:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ('key', 'code', 'capability', 'message')):
            raise ValueError('Native prerequisite issue lacks its actual identity and explanation')
    if len({row['key'] for row in value['issues']}) != len(value['issues']):
        raise ValueError('Duplicate native prerequisite identity')
    return value


def observe(client):
    return validate_observation(client.execute_kw(MODEL, 'completion_check', [], {}))


def validate_current(client, workspace, bundle_name):
    from .workbench_decisions import _load
    bundle, _ = _load(workspace, bundle_name)
    ref = bundle.get('native_prerequisites')
    if ref is None:
        # Legacy explicit report flows retain their established local contract.
        return True
    observation, _ = _load(workspace, ref['path'], ref['sha256'])
    validate_observation(observation)
    response = client.execute_kw(MODEL, 'completion_validate', [observation['fingerprint']], {})
    if response.get('current') is False:
        return False
    if response.get('current') is not True or response.get('fingerprint') != observation['fingerprint']:
        raise ValueError('Invalid native prerequisite freshness response')
    return True
