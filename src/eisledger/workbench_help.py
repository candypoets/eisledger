"""Bounded public helper contracts, progressively disclosed without code reads."""
from .accounting_workbench import transport_contract


TOPICS = {
    'records': {
        'command':'eisledger-odoo apply internal/records.json --recipes --save internal/record-receipts.json',
        'scope':'Generic native create/write and explicit public lifecycle actions. Sol inspects business/source identity before selecting create; selects every field, treatment and action. Helpers do not classify or select taxes/accounts.',
        'request':{'records':'1..100 recipes, each key,sources,model,ids,values,actions,expected; optional fields,children,related',
                   'ids':'null means explicit create; [actual IDs] means write. No inferred lookup or duplicate creation.',
                   'values':'Actual native inputs. Use exact $source handles for identifiers/text; numeric inputs/comparison expectations are source-stated numeric literals, never formulas. Scalar fields are read back automatically. Omit native-generated sequence numbers; native relation order must match selected inputs.',
                   'actions':'Selected public zero-extra-argument native record actions; [] for none. Custom signatures use generic apply.',
                   'expected':'Selected final field values and source-stated comparison totals. May override input expectation for an explicit lifecycle change such as state=posted. No independently calculated totals.',
                   'children':'Native one-to-many create field -> {model,fields,expected:[one object per explicitly created source line]}. Reuses JEV exact line/cardinality invariant; no aggregation.',
                   'related':'Selected relation field -> {model,values,expected}; explicit related creation only, after identity inspection. Its inputs and parent relation are read back atomically.'},
        'example':{'records':[{'key':'EXACT_SOURCE_ID:post-v1','sources':[{'reference':'inbox/source.pdf','sha256':'ACTUAL_SHA256'}],
             'model':'account.move','ids':None,'values':{'move_type':'out_refund','ref':{'$source':'EXACT_IDENTIFIER_HANDLE'},
                 'partner_id':17,'currency_id':126,'invoice_date':'SOURCE_DATE','date':'SOURCE_RECOGNITION_DATE',
                 'invoice_line_ids':[[0,0,{'name':'SOURCE_DESCRIPTION','quantity':2,'price_unit':15,'account_id':601,'tax_ids':[[6,0,[190]]]}]]},
             'actions':['action_post'],'expected':{'state':'posted','amount_total':'SOURCE_STATED_NUMERIC_GROSS'},
             'children':{'invoice_line_ids':{'model':'account.move.line','fields':['price_subtotal','price_total'],'expected':[{}]}}}]},
        'failure':'Envelope/shape/source mismatch fails before RPC. Native unsupported inputs/readback mismatch roll back that source operation and leave others progressing. No guessed repair variants; a helper shape limit is internal and generic apply remains available.',
        'recovery':'Use the same stable operation key and native status/readback; do not rebuild a changed request or blindly retry an uncertain call.'},
    'bank': {
        'command':'eisledger-odoo match-bank internal/selected-bank.json',
        'request':{'key':'Stable source-bound match key','sources':'Exact retained bank and selected invoice evidence references/hashes',
            'bank_id':'Actual native bank statement line ID','counterpart_id':'Its selected actual native suspense item ID',
            'item_ids':'1..99 selected posted receivable/payable item IDs','account_id':'Selected native reconcilable account ID',
            'partner_id':'Selected actual native party ID, also present on bank import','require_full':'true requires native full settlement; false preserves native partial outcomes'},
        'workflow':'Import native bank rows using records recipe: model=account.bank.statement.line, ids=null, native date/amount/payment_ref/journal_id/partner_id values, actions=[], expected={}. Select their native counterpart and invoice item IDs from readback; pass explicit source-proven relationship to match-bank.',
        'semantics':'JEV relationship/currency guards; native suspense reclassification and reconcile through atomic apply. Every original native bank/invoice amount and liquidity account is checked unchanged; actual source-bank partial reconciliation links are required. No amount allocation, rates, accounting math, classifier or graph replay.',
        'limits':'Two-line native bank shape, selected same-account/party/currency group. Unsupported split/currency/shape is an internal helper gap, not proof of missing native capability or a client question; use generic native operations for supported alternatives.',
        'recovery':'status --key KEY/current native readback; an existing verified selection is read back without replay. Changed selection cannot reuse its key.'},
    'reports': {
        'command':'eisledger-odoo settle --save internal/settlement.json',
        'configure':'Use records recipes on exact returned native report IDs, ids=[ID], actions=[], explicit evidenced values, expected={}; settle again only after changed inputs.',
        'native_models':{'vat':'lu.vat.declaration','year_end':'lu.annual.accounts','immutable_version':'ecdf.filing.version'},
        'annual_inputs':['small_entity_confirmed','average_staff','average_staff_confirmed','pcn_account_mapping_json','xml_source_evidence_json'],
        'source_evidence':'Native JSON text fields need their installed contract: inspect the specific annual knowledge section for source-evidence shape/PCN mapping and exact diagnostics. Do not read all unrelated annual sections or derive staff/eligibility values.',
        'inspection':'lu.annual.accounts inspect_preparation receives a singleton record ID list: [[ID]] per draft, not a batch of two IDs. Reuse saved diagnostics. It owns mapping/configuration/source blockers; capability issues stay internal.',
        'completion':'Native boundaries/fingerprints/artifacts remain settlement-owned. An unchanged settlement reuses versions. Current native workbench contains fiscal projection; older native versions use existing annual scope readback, never worker date calculations.'},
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
        'scaffold': 'eisledger-odoo result-scaffold internal/settlement.json --output internal/scaffold.json --decisions-output internal/decisions.json',
        'response': 'Complete native artifact metadata and scope list with unknown readiness/checks; no accounting judgment.',
        'operator_work': 'Edit assessments, evidenced checks, precise scope/owner blockers, source audit summary/record references and the consolidated client reply; retain artifacts. Full AgentResult schema remains available for payroll/corrections.',
        'check': 'eisledger-odoo result-check internal/result.json',
        'compose': 'eisledger-odoo result-compose internal/scaffold.json internal/decisions.json --output internal/result.json',
        'decisions_contract': {'required': ['status','reply','summary','cases'],
            'cases': 'One per scaffold exact kind/date_from/date_to; supply state, assessment, blockers, checks and optional purpose/correction_reference/trigger/external_evidence. Native scope/artifacts are preserved and cannot be overridden.',
            'summary': 'Full AgentResult summary: actions, missing_information, odoo_records, risks, payroll_case_ids, payroll_client_document_issues, payroll_review_packages, odoo_context.',
            'case_defaults':'Optional explicit shared operator decisions for the case fields above, with per-case overrides. No automatic pass/readiness judgments.',
            'checks':'Array of {code,status,evidence}, or map from the seven check codes to {status,evidence}. Missing map entries retain unknown, never passed.',
            'check_codes':['period_confirmed','scope_confirmed','records_complete','reconciled','treatments_resolved','prior_filing_checked','generation_checked'],
            'check_overrides':'Per-case check map overrides selected shared check statuses/evidence without repeating others.',
            'native_references':{'$draft_refs':True,'$readback_refs':['internal/SELECTED_VERIFIED_RECEIPTS.json']},
            'native_reference_semantics':'Optional summary.odoo_records handle selects exact scaffold report/version refs and selected verified receipt readback refs; no invented model names, raw event history or readiness inference.',
            'evidence_handle':{'$evidence':'internal/ACTUAL_AUDIT_FILE.json'},
            'case_evidence_handle':{'$case_artifacts':['xml','pdf','snapshot_json','validation_report']},
            'case_evidence_semantics':'Inside evidence arrays, expands selected actual basename stems from that exact scope to existing hash-verified artifact references. Missing/ambiguous selection fails; no check/readiness inference.',
            'evidence_semantics':'Inside case check evidence arrays, $evidence records the selected file current hash; it does not establish that the check passed.'},
        'handoff': 'Return only the checked schema_version=1/result_path/sha256 receipt when the runtime requests it. Full result remains private and fully validated. Never print/repeat the full file.',
        'template_method':'Edit generated decisions.json directly: set reply/status/summary, shared explicit checks with $evidence references, then per-case state/blockers/check_overrides. Unknown scaffold defaults and untouched placeholder text cannot finish. Concise summary references the full source audit; retain exact exceptions/review coverage there.',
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
