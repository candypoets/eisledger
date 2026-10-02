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
        'inspection': 'native-inspection-01',
    }.items()}
    records = TOPICS['records']['request']
    contract = {
        'schema_version': 1,
        'commands': {
            'candidate_context': ['eisledger-odoo', 'inspect', '--query-file', paths['query'], '--save', paths['candidates']],
            'apply_recipes': ['eisledger-odoo', 'apply', paths['records'], '--recipes', '--save', paths['receipts']],
            'settle': ['eisledger-odoo', 'settle', '--save', paths['settlement']],
            'status': ['eisledger-odoo', 'status', '--save', paths['status']],
            'artifact_check': ['eisledger-odoo', 'artifact-check', paths['settlement'], '--output', paths['inspection']],
        },
        'input_retention': 'JSON file or stdin - with --input-save at a new path; never overwrite. Uncertain execution: status --key KEY plus native readback; no changed-key/blind retry.',
        'candidate_query': {
            'envelope': {'candidate_context': {'direction': 'SELECT_purchase_OR_sale'}, 'limit': 10},
            'selectors': 'purchase/sale; matching move_type optional. Omit unused names/IDs. Nonblank partner_name/account_name<=160; positive partner_ids/account_ids/tax_ids<=20/selector; limit1..20. tax_ids: mapping_selection={scope:selected_taxes}; positions needs position_ids; all_company is broad.',
            'meaning': 'History/signed tax/report ancestry never decides identity/relevance/treatment. Unknown/truncated: query exactly.',
        },
        'sources': {
            'manifest': dict(source_manifest), 'pointer': '/attachments',
            'selection': 'Actual source_path/sha256 -> sources[].reference/sha256. Inspect omissions/exact text; current request stays fresh.',
        },
        'recipe_template': {'records': [{
            'key': 'CHOOSE_STABLE_KEY',
            'sources': [{'reference': 'CHOOSE_SOURCE_PATH', 'sha256': 'CHOOSE_SHA256'}],
            'model': 'CHOOSE_MODEL', 'ids': 'CHOOSE_NULL_OR_IDS',
            'values': 'CHOOSE_INPUTS',
            'actions': 'CHOOSE_ACTIONS', 'expected': 'CHOOSE_EXPECTED',
        }]},
        'records': {key: records[key] for key in ('ids', 'actions', 'children')},
        'judgments': 'Replace placeholders. Sol chooses inputs/treatment/comparisons/actions; numbers are source literals, Odoo calculates. No default passes/classification. Unsupported recipe shapes: ordinary apply; retain gaps/continue work.',
        'help': {
            'record_inputs_children': ['eisledger-odoo', 'workbench-help', 'records', '--field', '/request'],
            'bank': ['eisledger-odoo', 'workbench-help', 'bank', 'reconcile', '--field', '/topics/bank/request', '--field', '/topics/reconcile/request_schema'],
            'source_audit': ['eisledger-odoo', 'workbench-help', 'audit', '--field', '/request', '--field', '/fact_selections', '--field', '/preview_review'],
            'result': ['eisledger-odoo', 'workbench-help', 'result', '--field', '/decisions_contract'],
            'generic_apply': ['eisledger-odoo', 'workbench-help', 'apply', '--field', '/request_schema'],
            'coverage': ['eisledger-odoo', 'workbench-help', 'reports', '--field', '/coverage_apply'],
        },
        'settlement': 'Native boundaries own source-bound coverage. After changes settle ensures drafts/artifacts; unchanged fingerprints reuse versions. Retain all evidence/owner blockers; no external authority.',
        'review': 'Use saved settlement in artifact-check; view previews/flags. audit review_limits.preview_review pins inspection.json/findings/actual coverage. Mechanical checks are not visual/expert review.',
    }
    payload = json.dumps(contract, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(payload) > MAX_CONTRACT_BYTES:
        raise ValueError('Native-work contract exceeds 4KiB; use shorter job-private paths or ordinary help')
    return contract
