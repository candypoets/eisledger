"""Bounded public directions for existing native workbench operations.

This prepares metadata only. It neither writes command files nor invokes native
queries, compilation, accounting operations, classifications or calculations.
The caller supplies the already validated current source-manifest reference.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from .workbench_artifacts import private_path
from .workbench_help import TOPICS


MAX_CONTRACT_BYTES = 4096


def native_work_contract(workspace, destination, *, source_manifest):
    """Return exact argv and a deliberately non-dispatchable recipe skeleton.

    ``destination`` is a validated job-private internal directory. Every offered
    command-file path must still be unused; the existing CLI performs atomic
    retention/no-overwrite checks when Sol actually authors/executes a command.
    ``source_manifest`` is current prepared document_manifest.evidence, not a
    source authenticity, review or accounting-treatment assertion.
    """
    if (not isinstance(source_manifest, dict)
            or set(source_manifest) != {'path', 'sha256'}
            or source_manifest['path'] != '/run/job/document-extraction.json'
            or not isinstance(source_manifest['sha256'], str)
            or not re.fullmatch('[0-9a-f]{64}', source_manifest['sha256'])):
        raise ValueError('Use the validated current prepared document-manifest reference')
    root = Path(workspace).resolve()
    directory = private_path(root, Path(destination) / 'native-query-01.json').parent
    if directory.exists() and not directory.is_dir():
        raise ValueError('Native-work destination must be a private directory')
    relative = directory.relative_to(root)
    # Long paths are not silently shortened or aliased in executable argv.
    if len(str(relative).encode('utf-8')) > 160:
        raise ValueError('Native-work private path exceeds bounded contract budget')

    def path(filename):
        target = private_path(root, relative / filename)
        if target.exists():
            raise FileExistsError('Native-work command path exists; inspect exact prior evidence, do not overwrite or retry')
        return str(target.relative_to(root))

    paths = {name: path(filename) for name, filename in {
        'query': 'native-query-01.json', 'candidates': 'native-candidates-01.json',
        'records': 'native-records-01.json', 'receipts': 'native-receipts-01.json',
        'settlement': 'native-settlement-01.json', 'status': 'native-status-01.json',
    }.items()}
    records = TOPICS['records']['request']
    contract = {
        'schema_version': 1,
        'commands': {
            'candidate_context': ['eisledger-odoo', 'inspect', '--query-file', paths['query'], '--save', paths['candidates']],
            'apply_recipes': ['eisledger-odoo', 'apply', paths['records'], '--recipes', '--save', paths['receipts']],
            'settle': ['eisledger-odoo', 'settle', '--save', paths['settlement']],
            'status': ['eisledger-odoo', 'status', '--save', paths['status']],
        },
        'input_retention': 'Author existing JSON directly; stdin - requires --input-save at the corresponding new input path. Files are never overwritten. After uncertain execution select status --key EXACT_KEY and native readback; never change keys or retry blindly.',
        'candidate_query': {
            'envelope': {'candidate_context': {'direction': 'SELECT_purchase_OR_sale'}, 'limit': 10},
            'selectors': 'direction purchase/sale required; matching move_type optional. Omit unused partner_name/account_name or partner_ids/account_ids/tax_ids. Names nonblank <=160 characters; IDs actual positive integers, <=20/selector; limit 1..20.',
            'meaning': 'Read-only native history/labels/signed tax/report ancestry; no identity, relevance or treatment inferred. Unknown/truncated metadata uses exact returned native queries or ordinary inspect.',
        },
        'sources': {
            'manifest': dict(source_manifest), 'pointer': '/attachments',
            'selection': 'Current manifest source_path -> sources[].reference; sha256 -> sources[].sha256. Inspect omitted rows; use exact text handles. Current body/instructions stay fresh.',
        },
        'recipe_template': {'records': [{
            'key': 'SELECT_STABLE_SOURCE_BOUND_OPERATION_KEY',
            'sources': [{'reference': 'SELECT_ACTUAL_MANIFEST_SOURCE_PATH', 'sha256': 'SELECT_ACTUAL_MANIFEST_SHA256'}],
            'model': 'SELECT ACTUAL NATIVE MODEL', 'ids': 'SELECT_NULL_OR_ACTUAL_POSITIVE_IDS',
            'values': 'SELECT_EXPLICIT_NATIVE_INPUT_OBJECT',
            'actions': 'SELECT_PUBLIC_ACTION_ARRAY', 'expected': 'SELECT_EXPLICIT_EXPECTATION_OBJECT',
        }]},
        'records': {key: records[key] for key in ('records', 'ids', 'actions', 'children')},
        'judgments': 'Replace every placeholder. Sol selects every input, account/tax, source comparison and action. Numeric inputs/expectations are source-stated literals; Odoo owns all calculations. No default passed checks/classification. Unsupported recipe contexts/custom signatures/related shapes use ordinary apply; preserve real native gaps and unaffected work.',
        'help': {
            'record_inputs_children': ['eisledger-odoo', 'workbench-help', 'records', '--field', '/request'],
            'bank': ['eisledger-odoo', 'workbench-help', 'bank', 'reconcile', '--field', '/topics/bank/request', '--field', '/topics/reconcile/request_schema'],
            'source_audit': ['eisledger-odoo', 'workbench-help', 'audit', '--field', '/request', '--field', '/fact_selections'],
            'result': ['eisledger-odoo', 'workbench-help', 'result', '--field', '/decisions_contract'],
            'generic_apply': ['eisledger-odoo', 'workbench-help', 'apply', '--field', '/request_schema'],
        },
        'settlement': 'After ledger changes ensure affected native scopes/drafts/artifacts; unchanged ledger reuses fingerprints. Retain source audit, native receipts, artifacts, actual review and precise owner blockers; no external authority implied.',
    }
    payload = json.dumps(contract, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(payload) > MAX_CONTRACT_BYTES:
        raise ValueError('Native-work contract exceeds 4KiB; use shorter job-private paths or ordinary help')
    return contract
