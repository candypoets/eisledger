"""Bounded public helper contracts, progressively disclosed without code reads."""
from .accounting_workbench import transport_contract


TOPICS = {
    'reconcile': {
        'command': 'eisledger-odoo reconcile-items internal/selection.json',
        'request_schema': {'required':['key','sources','item_ids','require_full'],
            'key':'Stable idempotency key','sources':'[{reference: retained tenant path, sha256: actual hash}]',
            'item_ids':'2..100 distinct actual posted native ledger-item IDs selected/proved by Sol',
            'require_full':'boolean; true requires native zero residual/full settlement readback'},
        'response':'Verified/blocked native source-bound receipts and readbacks, or one exact owner/reason before mutation. No independent amounts, model calls or event replay.',
        'reused_jev_piece':'reconcileItems structural company/account/currency/partner checks, native reconcile and current readback; source-bound atomic receipts supplied by existing workbench.',
        'scope':'Selected items on the same reconcilable account/currency/partner. Partial native outcomes are preserved when require_full=false. A helper-shape mismatch does not establish a native capability gap; generic native APIs remain available.',
        'recovery':'status --key KEY, compare native selection intent and current record readbacks. Never rerun uncertain reconciliation blindly.'},
    'inspect': {
        'command': 'eisledger-odoo inspect [--query-file FILE] [--field /JSON/POINTER] [--save internal/inspection.json]',
        'source_command': 'eisledger-odoo inspect --source SOURCE_TEXT_ID --first 1 --limit 20',
        'query_example': {'model': 'account.move', 'fields': ['ref', 'state', 'amount_total'],
                          'domain': [['ref', '=', 'EXACT_SOURCE_IDENTIFIER']], 'limit': 20, 'after': 0},
        'history_query': {'partner_ids': ['ACTUAL_NATIVE_PARTNER_ID'], 'partner_name': 'SOURCE_NAME', 'limit': 20},
        'response': 'Current bounded company/configuration, source manifest/excerpts/hashes, records, ranked history candidates, open bank/match hints, settlement and blockers. Exact fields return JSON Pointer projection.',
        'continuation': 'Follow has_more/next_after using unchanged domain. Hints are not treatment decisions.'},
    'apply': {
        'command': 'eisledger-odoo apply internal/operations.json',
        'response': 'receipts: key, state, source-bound native readbacks/results or precise blocker; idempotent unchanged keys reuse receipts.',
        'references': {'prior_result': {'$ref': 'EARLIER_STEP_ID', 'path': ['FIELD']},
                       'source_copy': {'$source': 'EXACT_SOURCE_TEXT_HANDLE'}},
        'failure': 'Malformed envelope is rejected before RPC. An ambiguous classification is not an operation: retain its source alternatives/blocker and continue supported source operations. No model classification prepass or trial permutations.',
        'recovery': 'status --key KEY then exact native record readback. Do not change keys or blindly replay uncertain calls.'},
    'settle': {
        'command': 'eisledger-odoo settle --save internal/settlement.json',
        'response': 'Compact exact scopes, native fiscal boundaries, immutable versions, readiness/blockers, artifact count and hash-bound private full settlement path.',
        'semantics': 'Native posted activity and filing configuration select VAT periods; native fiscal boundaries select years. Ensure one editable draft per scope; unchanged fingerprint reuses immutable version. Odoo generates every accounting amount/artifact. External authority remains false.',
        'recovery': 'After uncertain native generation, read status. For an already completed settlement, status --deliver --save internal/recovered-settlement.json exports without recalculation. A missing receipt while execution may continue is not failure.'},
    'status': {
        'command': 'eisledger-odoo status [--key KEY] [--limit 40 --after ID]',
        'response': 'Current native operation states and settlement scopes. Exact keys include verified results/readbacks; ordinary status omits full history.',
        'deliver': 'eisledger-odoo status --deliver --save internal/recovered-settlement.json',
        'failure': 'Native ambiguous scopes or changed artifact bytes are retained as exact internal exceptions. Do not overwrite or bypass them.'},
    'artifacts': {
        'command': 'eisledger-odoo artifact-check internal/settlement.json --output internal/inspection',
        'response': 'Hash-bound full inspection evidence plus bounded field errors, page counts/flags and visual preview paths.',
        'coverage': 'Every delivered hash, every PDF snapshot cell including zeros, every exported XML financial cell, omitted nonzero snapshot cells, all page text/bounds. Native validation owns required XML presence and schema controls.',
        'operator_work': 'Open previews and flagged pages; investigate source/period/content/layout. Record actual visual coverage. Mechanical checks do not assert expert/visual review or authority acceptance.',
        'failure': 'Unsupported artifact contracts remain internal gaps requiring explicit inspection, not a request for different client documents.'},
    'result': {
        'scaffold': 'eisledger-odoo result-scaffold internal/settlement.json --output internal/result.json',
        'response': 'Complete native artifact metadata and scope list with unknown readiness/checks; no accounting judgment.',
        'operator_work': 'Edit assessments, evidenced checks, precise scope/owner blockers, source audit summary/record references and the consolidated client reply; retain artifacts. Full AgentResult schema remains available for payroll/corrections.',
        'check': 'eisledger-odoo result-check internal/result.json',
        'compose': 'eisledger-odoo result-compose internal/scaffold.json internal/decisions.json --output internal/result.json',
        'decisions_contract': {'required': ['status','reply','summary','cases'],
            'cases': 'One per scaffold exact kind/date_from/date_to; supply state, assessment, blockers, checks and optional purpose/correction_reference/trigger/external_evidence. Native scope/artifacts are preserved and cannot be overridden.',
            'summary': 'Full AgentResult summary: actions, missing_information, odoo_records, risks, payroll_case_ids, payroll_client_document_issues, payroll_review_packages, odoo_context.',
            'case_defaults':'Optional explicit shared operator decisions for the case fields above, with per-case overrides. No automatic pass/readiness judgments.',
            'evidence_handle':{'$evidence':'internal/ACTUAL_AUDIT_FILE.json'},
            'evidence_semantics':'Inside case check evidence arrays, $evidence records the selected file current hash; it does not establish that the check passed.'},
        'handoff': 'Return only the checked schema_version=1/result_path/sha256 receipt when the runtime requests it. Full result remains private and fully validated. Never print/repeat the full file.',
        'failure': 'Exact validation issues; correct existing file/work only. Runtime still verifies source identifiers, receipts and complete contract.'},
}


def help_contract(topic=None):
    if topic is None:
        return {'schema_version': 1, 'interface': 'existing tenant Odoo workbench CLI/API',
                'accountant': 'one continuous Sol operator; helpers make no classifications or accounting calculations',
                'topics': {name: value.get('command', value.get('scaffold')) for name, value in TOPICS.items()},
                'detail': 'eisledger-odoo workbench-help TOPIC',
                'native_api': 'eisledger.accounting.workbench: inspect(query), apply(operations), settle(), status(keys=None,limit=40,after=0). contract() on current native versions.',
                'generic_escape_hatch': 'Tenant call/batch/evidence APIs remain available; helper topics are not a permission allowlist.'}
    value = {'schema_version': 1, 'topic': topic, **TOPICS[topic]}
    if topic == 'apply':
        value['request_schema'] = transport_contract().operation_schema()
        value['semantics'] = transport_contract().contract()['semantics']
    return value
