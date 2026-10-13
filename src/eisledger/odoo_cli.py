from __future__ import annotations

import argparse
import base64
import binascii
from difflib import get_close_matches
import hashlib
import re
import json
import os
import sys
from pathlib import Path
from typing import Any

from .odoo import OdooClient, OdooCredentials, OdooProvisioningError
from .odoo_artifacts import export_payslip
from .odoo_output import knowledge_view, payroll_view, records_page
from .odoo_batch import load_plan, run_batch, validate_plan
from .odoo_discovery import bank_context, reconciliation_check
from .odoo_evidence import application_step, read_json_file
from .odoo_receipts import CURRENT, CommandReceipt, RecordedClient, summaries, review
from .source_identifiers import SourceSelectorSyntaxError, SourceTextIdError, describe, has_sources, load_catalog, resolve_sources


CLI_EXAMPLES = {
    'result': 'eisledger-odoo result SAVED_RESULT_HANDLE [--operation KEY] [--model MODEL --fields FIELD ...]\nLists actual operation keys/readback models; --ids selects retained records. No RPC. Saved bytes are historical.',
    'context': 'eisledger-odoo context',
    'summary': 'eisledger-odoo summary --year 2024 --save internal/financial-overview.json\nOdoo owns totals and rounding. --year selects a returned period by its start year; no agent calculations.',
    'receipts': 'eisledger-odoo receipts',
    'receipt-review': 'eisledger-odoo receipt-review FAILED_ID --outcome corrected --audit internal/call-review.md --verified-by READBACK_ID',
    'source-text': 'eisledger-odoo source-text\neisledger-odoo source-text s1-embedded --first 1 --count 20',
    'knowledge': ('eisledger-odoo knowledge\neisledger-odoo knowledge payroll\n'
                  'eisledger-odoo knowledge payroll-documents --document eisledger_lu_payroll/knowledge/payroll-documents.md --section 2\n'
                  'Use --full only when the complete topic is needed; reuse sections already read.'),
    'fields': ('eisledger-odoo fields hr.payslip --match hours --match digest\n'
               'eisledger-odoo fields hr.payslip lu_input_digest lu_output_digest'),
    'bank-context': 'eisledger-odoo bank-context --journal-id 7',
    'reconcile-check': 'eisledger-odoo reconcile-check 17 18',
    'batch': 'eisledger-odoo batch internal/plan.json --receipt internal/execution-01.jsonl',
    'call': ('eisledger-odoo call res.partner read --args-json \'[[17],["name"]]\'\n'
             'eisledger-odoo call res.partner write --args-json \'[[17],{"name":"Example customer"}]\'\n'
             'eisledger-odoo call eisledger.lu.payroll.case inspect --args-json \'[[17]]\'\n'
             'eisledger-odoo call eisledger.lu.payroll.case inspect --args-json \'[[17]]\' --full\n'
             '--full controls CLI output; do not put it inside --kwargs-json.\n'
             'Custom methods retain their Odoo signatures: inspect installed knowledge/source.\n'
             'inspect returns {schema_version,cases}; default summary retains issues, hours, amounts and artifacts.'),
    'search-read': ('eisledger-odoo search-read res.partner --args-json \'[[["name","ilike","Example"]]]\' '
                    '--kwargs-json \'{"fields":["name"],"limit":10}\'\n'
                    'Returns the raw Odoo list. Prefer records for explicit continuation metadata.'),
    'records': ('eisledger-odoo records res.country --fields id name --in code FR DE IE\n'
                'eisledger-odoo records account.move.line --fields account_id balance --eq move_id 13\n'
                'Simple filters use native field types; text identifiers preserve leading zeros. --unset FIELD selects absent values.\n'
                'eisledger-odoo records account.account --fields code name account_type '
                '--where code =like text:62% --limit 40\n'
                'eisledger-odoo records account.move --fields ref state amount_total '
                '--where id in ids:17,18 --save internal/moves.json --field /records\n'
                '--where FIELD OP TYPE:VALUE repeats as AND; types: text, texts (CSV strings for in/not in), int, number, bool, ids. '
                'Quote values/operators containing spaces. Complex domains retain --domain-json/--domain-file.\n'
                'Returns {records,count,has_more,next_after}; pass --after NEXT_AFTER with the same domain and context. '
                '--include-inactive explicitly sets native active_test=false.'),
    'evidence-apply': ('eisledger-odoo evidence-apply --evidence 7 --model res.company --write 1 '
                       '--values-file internal/company-values.json --receipt internal/company-apply-01.jsonl\n'
                       'Values file: JSON object. Odoo records evidence and writes values atomically; never auto-retry.'),
    'evidence-contract': 'eisledger-odoo evidence-contract eisledger.lu.tax.card',
    'export-xml': 'eisledger-odoo export-xml 17 reports/return-v1.xml',
    'export-pdf': 'eisledger-odoo export-pdf 17 reports/return-v1.pdf\neisledger-odoo export-pdf 17 reports/balance-v1.pdf --statement balance',
    'export-payslip': ('eisledger-odoo export-payslip 17 reports/payroll_social/2025/2025-01/payslip-v1.pdf\n'
                       'Create the parent directory first. Returns {path,bytes,sha256,odoo_model,odoo_id,attachment_id}; '
                       'no base64, rendering, calculation or state change.'),
}


def _source_catalog() -> dict:
    return load_catalog(Path(os.getenv("EISLEDGER_JOB_DIR", "/run/job")),
                        Path(os.getenv("EISLEDGER_WORKSPACE", "/workspace")))


def _copy_sources(value):
    return resolve_sources(value, _source_catalog()) if has_sources(value) else value


def _copy_work_sources(value):
    from .source_identifiers import resolve_work_sources
    return resolve_work_sources(value, _source_catalog()) if has_sources(value) else value


def _json_array(value: str) -> list[Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        raise argparse.ArgumentTypeError("value must be valid JSON (array)") from None
    if not isinstance(parsed, list):
        raise argparse.ArgumentTypeError("value must be a JSON array")
    return parsed


def _json_object(value: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        raise argparse.ArgumentTypeError("value must be valid JSON (object)") from None
    if not isinstance(parsed, dict):
        raise argparse.ArgumentTypeError("value must be a JSON object")
    return parsed


def _rpc_inputs(parser, *, default_args):
    args = parser.add_mutually_exclusive_group()
    args.add_argument("--args-json", type=_json_array, default=default_args)
    args.add_argument("--args-file", type=Path, help="Read the arguments array from JSON; avoids shell quoting")
    kwargs = parser.add_mutually_exclusive_group()
    kwargs.add_argument("--kwargs-json", type=_json_object, default={})
    kwargs.add_argument("--kwargs-file", type=Path, help="Read the keyword-arguments object from JSON")


def _validate_call(method: str, args: list[Any], kwargs: dict[str, Any]) -> None:
    """Catch malformed positional ORM writes, without guessing model signatures."""
    if method != "write" or not args:
        return  # Custom methods and keyword-only signatures remain Odoo-owned.
    hint = 'write expects separate IDs and values: --args-json \'[[17],{"name":"Example"}]\''
    if not isinstance(args[0], list) or any(type(item) is not int for item in args[0]):
        raise ValueError(hint)
    if len(args) >= 2 and not isinstance(args[1], dict):
        raise ValueError(hint)
    # Overrides use different values-parameter names; do not impose one here.
    if len(args) == 1 and not (set(kwargs) - {"context"}):
        raise ValueError(hint)


def _client(timeout=15) -> OdooClient:
    path = Path(os.environ.get("EISLEDGER_ODOO_SECRET", "/run/secrets/odoo.json"))
    credentials = OdooCredentials.from_file(
        path,
        expected_tenant_id=os.environ.get("EISLEDGER_TENANT_ID"),
        expected_database=os.environ.get("EISLEDGER_ODOO_DATABASE"),
    )
    return OdooClient(credentials, timeout=timeout)


def export_xml(client: OdooClient, version_id: int, destination: Path) -> dict[str, Any]:
    """Export immutable UTF-8 XML exactly, without shell/text newline conversion."""
    if type(version_id) is not int or version_id <= 0:
        raise ValueError("A positive immutable filing version ID is required")
    records = client.execute_kw("ecdf.filing.version", "read",
        [[version_id], ["xml_content", "xml_sha256"]], {})
    if len(records) != 1 or records[0].get("id") != version_id:
        raise ValueError("The requested immutable XML version was not returned")
    record = records[0]
    text, expected = record.get("xml_content"), record.get("xml_sha256")
    if not isinstance(text, str) or not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("The immutable XML or stored SHA-256 is missing")
    payload = text.encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    if digest != expected:
        raise ValueError("Immutable XML does not match its stored SHA-256; no file written")
    destination = Path(destination)
    # O_EXCL also refuses existing symlinks. Never overwrite retained evidence.
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    return {"path": str(destination), "bytes": len(payload), "sha256": digest,
            "odoo_model": "ecdf.filing.version", "odoo_id": version_id}


def export_pdf(client: OdooClient, version_id: int, destination: Path,
               statement: str | None = None) -> dict[str, Any]:
    """Read a rendered immutable-version PDF; never generate or alter accounting."""
    if type(version_id) is not int or version_id <= 0:
        raise ValueError("A positive immutable filing version ID is required")
    if statement not in (None, "pcn", "balance", "pnl"):
        raise ValueError("Statement must be pcn, balance or pnl")
    fields = ["xml_sha256", "annual_statement_pdfs"] if statement else ["xml_sha256", "pdf_file", "pdf_sha256"]
    records = client.execute_kw("ecdf.filing.version", "read", [[version_id], fields],
                                {"context": {"bin_size": False}})
    if len(records) != 1 or records[0].get("id") != version_id:
        raise ValueError("The requested immutable PDF version was not returned")
    record = records[0]
    if statement:
        cache = record.get("annual_statement_pdfs")
        artifact = cache.get(statement) if isinstance(cache, dict) else None
        artifact = artifact if isinstance(artifact, dict) else {}
        encoded, expected = artifact.get("data"), artifact.get("sha256")
    else:
        encoded, expected = record.get("pdf_file"), record.get("pdf_sha256")
    xml_digest = record.get("xml_sha256")
    if (not isinstance(encoded, str) or not encoded or
            not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected) or
            not isinstance(xml_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", xml_digest)):
        raise ValueError("Rendered PDF or version hashes missing; generate through the documented Odoo operation first")
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Stored PDF is not valid base64; no file written") from None
    digest = hashlib.sha256(payload).hexdigest()
    if not payload.startswith(b"%PDF-") or digest != expected:
        raise ValueError("Stored PDF signature or SHA-256 mismatch; no file written")
    destination = Path(destination)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    return {"path": str(destination), "bytes": len(payload), "sha256": digest,
            "xml_sha256": xml_digest, "odoo_model": "ecdf.filing.version",
            "odoo_id": version_id, "statement": statement}


def describe_fields(client: OdooClient, model: str, names: list[str],
                    match: str | list[str] | None = None) -> dict[str, Any]:
    """Return the live field contract, not guessed fields or method signatures."""
    attributes = (["string", "type", "required", "readonly", "relation", "selection", "help"]
                  if names else ["string", "type", "required", "relation", "selection"])
    fields = client.execute_kw(model, "fields_get", [names], {
        "attributes": attributes})
    matches = [match] if isinstance(match, str) else match
    if matches is not None:
        fields = {name: info for name, info in fields.items()
                  if any(term.casefold() in (name + " " + info.get("string", "")).casefold()
                         for term in matches)}
    result = {"model": model, "fields": fields,
              "missing": [name for name in names if name not in fields]}
    if matches is not None:
        result.update(match_mode='literal_substring_any', matches=matches)
        if not fields:
            result['hint'] = ('No matching fields. --match is literal, not regex; '
                              'use --match tax --match credit for alternatives. '
                              'No field name was validated by this empty result.')
    if result['missing']:
        result['hint'] = 'Missing names are not valid fields; discover alternatives with fields MODEL --match TEXT'
    return result


def _recorded_client(timeout=15):
    client = _client() if timeout == 15 else _client(timeout=timeout)
    receipt = CURRENT.get()
    return RecordedClient(client, receipt) if receipt is not None else client


def _field_error_details(model, field):
    """One tenant-bound schema read, never retry/substitute the failed operation."""
    details = {'schema_lookup': 'unavailable', 'candidates': {},
               'hint': f'eisledger-odoo fields {model}; inspect actual names before retrying'}
    try:
        fields = _recorded_client().execute_kw(model, 'fields_get', [[]],
            {'attributes': ['type', 'relation', 'required']})
        # Bound displayed metadata, not the available accounting operations.
        fields = {name: meta for name, meta in fields.items()
                  if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,127}', name)
                  and isinstance(meta, dict)}
        names = (sorted(fields) if len(fields) <= 8 else
                 get_close_matches(field, sorted(fields), n=8, cutoff=0.35))
        details.update(schema_lookup='available', candidates={name: {
            key: fields[name][key] for key in ('type', 'relation', 'required')
            if key in fields[name]} for name in names},
            complete_field_list=len(fields) <= 8,
            candidate_scope='Live field names, not semantic replacements; no values substituted')
    except Exception:
        # Diagnostic failure must not replace the original error or echo secrets.
        pass
    return details


def _print_json(value, pretty=False):
    # Add a local inspection handle without changing retained evidence.
    if isinstance(value, dict) and isinstance(value.get('saved'), dict) and {'path', 'sha256'} <= value['saved'].keys():
        from .workbench_results import result_handle
        value = {**value, 'result_handle': result_handle(value['saved'])}
    print(json.dumps(value, ensure_ascii=False, default=str,
                     indent=2 if pretty else None,
                     separators=None if pretty else (',', ':')))


def _run_with_diagnostics():
    from .workbench_commands import WorkCommandError
    try:
        _main()
    except WorkCommandError as error:
        command = next((arg for arg in sys.argv[1:] if arg != '--pretty'), None)
        topic = 'decide' if command in {'decide', 'finish'} else 'work'
        print(json.dumps({'error': 'invalid_decision_command' if topic == 'decide' else 'invalid_work_command', 'reason': str(error)[:768],
            'ledger_dispatch': getattr(error, 'ledger_dispatch', 'not_called'), 'retried': False,
            **({'recovery_argv': error.recovery_argv} if hasattr(error, 'recovery_argv') else {}),
            'help_argv': ['eisledger-odoo', 'workbench-help', topic],
            'correction': 'Retain failed input; correct only the explicit local issue into a new unused output directory.'},
            ensure_ascii=False, separators=(',', ':')), file=sys.stderr)
        raise SystemExit(2) from None
    except SourceTextIdError as error:
        receipt = CURRENT.get()
        if receipt is not None and receipt.rpc_started:
            raise
        print(json.dumps({'error': 'unknown_source_text_id', 'reason': str(error),
            'ledger_dispatch': 'not_called', 'retried': False, 'available_text_ids': error.choices,
            'truncated': error.truncated, 'help_argv': ['eisledger-odoo', 'source-text'],
            'recovery_argv': [['eisledger-odoo', 'inspect', '--source', key, '--tokens'] for key in error.choices]},
            separators=(',', ':')), file=sys.stderr)
        raise SystemExit(2) from None
    except SourceSelectorSyntaxError as error:
        receipt = CURRENT.get()
        if receipt is not None and receipt.rpc_started:
            raise
        _print_source_selector_error(error)
        raise SystemExit(2) from None
    except OdooProvisioningError as error:
        known = {
            'Unknown or unavailable knowledge topic. Run knowledge without a topic.': {
                'error': 'unknown_knowledge_topic', 'help_argv': ['eisledger-odoo', 'knowledge'],
                'recovery': 'Use an actual topic from the native overview; the failed RPC receipt remains.'},
            'Operation key reused with different source-bound inputs': {
                'error': 'operation_key_conflict',
                'recovery': 'Inspect retained request/receipt, status --key ORIGINAL_KEY and actual native state. Preserve the original outcome; changed source-bound inputs require an explicit reviewed revision. Do not replay or rename a key blindly.'},
        }
        if str(error).strip() in known:
            print(json.dumps({**known[str(error).strip()], 'ledger_dispatch': 'rpc_called',
                              'retried': False}, separators=(',', ':')), file=sys.stderr)
            raise SystemExit(2) from None
        # Only a known schema error is rewritten. No raw error/arguments/secrets
        # are echoed, and the failed RPC receipt remains failed, without retry.
        invalid = re.fullmatch(r"Invalid field ['\"]([A-Za-z_][A-Za-z0-9_]*)['\"] on model ['\"]([A-Za-z_][A-Za-z0-9_.]*)['\"]\.?", str(error).strip())
        if invalid is None:
            raise
        field, model = invalid.groups()
        print(json.dumps({'error': 'invalid_field', 'model': model, 'field': field,
                          **_field_error_details(model, field),
                          'retried': False}), file=sys.stderr)
        raise SystemExit(2) from None


def _print_source_selector_error(error):
    print(json.dumps({'error': 'invalid_source_selector', 'reason': str(error),
        'ledger_dispatch': 'not_called', 'retried': False,
        'help_argv': ['eisledger-odoo', 'workbench-help', 'inspect',
                      '--field', '/field_copy', '--field', '/full_line_copy', '--field', '/column_copy'],
        'hint': 'Select exact retained source text; keep ambiguous or missing facts unresolved.'},
        ensure_ascii=False, separators=(',', ':')), file=sys.stderr)


def _fresh_save(args, workspace, stem):
    from .workbench_artifacts import private_path
    base = Path(args.save).with_name(stem)
    for index in range(1, 100):
        candidate = base.with_name(base.name + ('' if index == 1 else '-' + str(index)) + '.json')
        if not private_path(workspace, candidate).exists():
            return str(candidate)
    return str(base) + '-NEW.json'


def _tax_next_steps(menu, args, workspace):
    """Ready-to-run command for each family, keeping the evidenced filters."""
    for family in menu.get('families') or []:
        family['next_argv'] = (['eisledger-odoo', 'inspect', '--candidates', args.candidates, '--tax-family', family['family']]
            + [flag for ids in ([['--account-ids', *map(str, args.account_ids)]] if args.account_ids else []) for flag in ids]
            + (['--tax-rate', ('%g' % args.tax_rate)] if args.tax_rate is not None else [])
            + (['--include-archived-taxes'] if args.include_archived_taxes else [])
            + ['--save', _fresh_save(args, workspace, 'tax-' + family['family'])])
    if menu.get('family') or menu.get('defaults'):
        menu['post_with'] = 'Post with the chosen tax id (work line --tax ID); taxes come from installed configuration only.'


class _Once(argparse.Action):
    """A single-value selector given twice is an error, not a silent last-one-wins."""
    def __call__(self, parser, namespace, values, option_string=None):
        previous = getattr(namespace, self.dest)
        if previous is not None and previous != self.default:
            parser.error(f'{option_string} takes one value per call (got {previous!r} and {values!r}); '
                         'run one call per value, each with its own --save')
        setattr(namespace, self.dest, values)


def _chart_next_steps(chart, args, workspace):
    """Ready-to-run commands for the next chart level and the ID to post with."""
    from .workbench_artifacts import private_path
    def fresh(code):
        base = Path(args.save).with_name('chart-' + (code or 'root'))
        for index in range(1, 100):
            candidate = base.with_name(base.name + ('' if index == 1 else '-' + str(index)) + '.json')
            if not private_path(workspace, candidate).exists():
                return str(candidate)
        return str(base) + '-NEW.json'
    def argv(code):
        return (['eisledger-odoo', 'inspect', '--candidates', args.candidates, '--chart', code]
                + (['--accounting-date', args.accounting_date] if args.accounting_date else [])
                + ['--save', fresh(code)])
    for child in chart.get('children') or []:
        child['next_argv'] = argv(child['code'])
    if chart.get('account_ids'):
        chart['post_with'] = ('Post with an account row id from candidate_context.accounts '
                              '(work line --account ID). Chart codes are PCN codes, not account IDs.')


def main() -> None:
    job = Path(os.environ.get('EISLEDGER_JOB_DIR', '/run/job'))
    if 'EISLEDGER_JOB_DIR' in os.environ and not job.is_dir():
        raise ValueError('Configured job directory is unavailable; no RPC made')
    # Outside a job the CLI remains usable without creating unrelated data.
    # Inspection/review commands cannot create recursive review obligations.
    # --pretty is the only global presentation option and can precede the command.
    command = next((arg for arg in sys.argv[1:] if arg != '--pretty'), None)
    if not job.is_dir() or command in {'receipts', 'receipt-review', 'source-text', 'workbench-help'}:
        return _run_with_diagnostics()
    receipt = CommandReceipt(job)
    token = CURRENT.set(receipt)
    try:
        _run_with_diagnostics()
    except BaseException as error:
        succeeded = isinstance(error,SystemExit) and error.code in (0,None)
        receipt.event('succeeded' if succeeded else 'failed',
                      **({'ledger_dispatch':'not_called'} if not succeeded and receipt.rpc_started==0 else {}))
        raise
    else:
        receipt.event('succeeded')
    finally:
        CURRENT.reset(token)
        receipt.output.close()


class _ArgumentParser(argparse.ArgumentParser):
    """Concise local diagnostics without confusing later RPCs with preflight."""

    def error(self, message, *, ledger_dispatch=None, recovery_argv=None):
        receipt = CURRENT.get()
        parsing = not getattr(self, 'arguments_parsed', False)
        dispatched = ledger_dispatch or ('not_called' if parsing or receipt is not None and not receipt.rpc_started
                      else 'dispatched' if receipt is not None else 'unknown')
        # Unknown argument values can include whole private documents/JSON.
        if message.startswith('unrecognized arguments:'):
            options = re.findall(r'(?<!\S)--[A-Za-z][A-Za-z0-9-]*', message)
            message = 'unrecognized arguments' + (': ' + ' '.join(options) if options else '')
        message = re.sub(r"invalid (int|float) value: .*", r'requires a valid \1 literal', message)
        message = re.sub(r"invalid choice: .*? \(choose from .*", 'unknown choice; consult command help', message)
        command = getattr(self, 'selected_command', None)
        if not command:
            first = next((arg for arg in sys.argv[1:] if arg != '--pretty'), None)
            command = first if first in getattr(self, 'commands', {}) else None
        help_argv = ['eisledger-odoo', *([command] if command else []), '--help']
        recovery = {'recovery_argv': recovery_argv} if recovery_argv else {}
        if command == 'records':
            recovery['contract_argv'] = ['eisledger-odoo', 'workbench-help', 'query']
        if '--candidate-section' in message:
            from .workbench_views import CANDIDATE_SECTIONS
            recovery['available_candidate_sections'] = sorted(CANDIDATE_SECTIONS)
            recovery['hint'] = 'taxes includes repartitions, signed_tags, reporting and fiscal_mappings.'
        if any(flag in message for flag in ('--tax-ids', '--partner-ids', '--account-ids')):
            recovery['hint'] = 'Separate actual IDs with spaces: --tax-ids ID1 ID2; --where uses ids:ID1,ID2.'
        print(json.dumps({'error': 'invalid_cli_input', 'reason': message[:512],
                          'ledger_dispatch': dispatched, 'retried': False,
                          'help_argv': help_argv, **recovery}, ensure_ascii=False, separators=(',', ':')), file=sys.stderr)
        raise SystemExit(2)


def _main() -> None:
    parser = _ArgumentParser(
        description="Call the Odoo database bound to this Eisledger tenant"
    )
    parser.add_argument('--pretty', action='store_true',
                        help='Indent single JSON responses; batch receipts remain JSONL')
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("context", help="Show the verified tenant company context")
    receipts = subcommands.add_parser("receipts", help="Inspect call outcomes; --pending retains full history and shows unresolved native calls; no RPC")
    receipts.add_argument('--pending', action='store_true')
    receipts.add_argument('--save', type=Path)
    receipts.add_argument('--limit', type=int, default=20)
    receipts.add_argument('--after', type=int, default=0)
    disposition = subcommands.add_parser("receipt-review", help="Record a failed-call disposition backed by a private audit file; no retry")
    disposition.add_argument("receipt_id")
    disposition.add_argument("--outcome", choices=('corrected', 'unresolved', 'not-applicable'), required=True)
    disposition.add_argument("--audit", type=Path, required=True)
    disposition.add_argument("--verified-by", help="Successful verification-call receipt required for corrected")
    source = subcommands.add_parser("source-text", help="Inspect verified extraction and exact-copy $source references; no RPC")
    source.add_argument("text_id", nargs="?")
    source.add_argument("--first", type=int, default=1)
    source.add_argument("--count", type=int, default=40)
    inspect = subcommands.add_parser('inspect', help='Bounded current work, native candidates, or exact source/record fields')
    inspect.add_argument('--query-file', type=Path)
    inspect.add_argument('--source', help='Exact source-text ID; returns bounded excerpts/handles')
    inspect.add_argument('--first', type=int, default=1)
    inspect.add_argument('--limit', type=int, default=20)
    inspect.add_argument('--after', type=int, default=0)
    inspect.add_argument('--field', action='append', help='Exact JSON Pointer projection; repeat to select fields')
    inspect.add_argument('--save', type=Path)
    inspect.add_argument('--facts', type=Path, help='Inspect a retained source-audit checkpoint locally; exact --field reads its full JSON without dumping it')
    inspect.add_argument('--saved',type=Path,help='Exact local private JSON evidence fields; requires --field, no RPC')
    inspect.add_argument('--rows', action='store_true', help='Page one exact saved array with full cells and explicit display coverage')
    inspect.add_argument('--columns', nargs='+', help='Literal saved row column names; requires --saved --rows')
    inspect.add_argument('--sha256',help='Optional exact saved evidence SHA-256; requires --saved')
    inspect.add_argument('--tokens', action='store_true', help='Include exact token handles for selected source lines; default returns compact exact text')
    inspect.add_argument('--literal', help='Return all bounded exact literal occurrences and copy handles; requires --source')
    inspect.add_argument('--prepare', action='store_true', help='Bounded current-work projection including useful source excerpts and trusted request/clock; no mutations')
    inspect.add_argument('--preparation', help='Native model with inspect_preparation; each selected ID gets its own singleton diagnostic call')
    inspect.add_argument('--ids', type=int, nargs='+', help='Actual selected IDs for native preparation diagnostics')
    inspect.add_argument('--candidates', choices=('purchase', 'sale'), help='Ranked native candidates; no query JSON or source payload')
    inspect.add_argument('--bank-context', action='store_true', help='Only native journal/liquidity relationships and Odoo balances at --accounting-date')
    inspect.add_argument('--capabilities', nargs='+', help='Bounded installed model/module and account.move field discovery for explicit terms, e.g. deferred asset revenue')
    inspect.add_argument('--partner-name', action=_Once)
    inspect.add_argument('--account-name', action=_Once)
    inspect.add_argument('--account-code', action=_Once, help='Chart code prefix, e.g. 61; lists candidates with reporting consequences')
    inspect.add_argument('--account-menu', action='store_true',
                         help='Official PCN menu for the direction: kind > group > parent with company account counts; '
                              'call once per job and reuse the saved file')
    inspect.add_argument('--tax-menu', action='store_true',
                         help='Installed taxes for this direction grouped by native VAT-return effect; '
                              'with --account-ids the chosen account\'s default taxes are marked')
    inspect.add_argument('--tax-family', action=_Once, metavar='KEY', help='List one family returned by --tax-menu')
    inspect.add_argument('--tax-rate', type=float, metavar='PERCENT', help='Evidenced printed rate; also lists archived taxes at that rate')
    inspect.add_argument('--include-archived-taxes', action='store_true', help='Also list archived taxes (earlier rates)')
    inspect.add_argument('--chart', dest='chart_prefix', action=_Once, nargs='?', const='', metavar='PCN_CODE',
                         help='Walk the official PCN chart: no code lists the classes; a code lists its child nodes '
                              'with this company\'s accounts placed on them, and lists the accounts once few remain')
    inspect.add_argument('--reporting-search', help='Literal annual form label search for the selected accounting date; no report record needed')
    inspect.add_argument('--reporting-form', choices=['TVA_DECA', 'TVA_DECAS'], help='Metadata form; default standard TVA_DECA, not an eligibility decision')
    inspect.add_argument('--reporting-after', type=int, help='Reporting label continuation offset')
    inspect.add_argument('--accounting-date', help='Source accounting date YYYY-MM-DD for native PCN year/balances; requires --candidates or --bank-context')
    inspect.add_argument('--partner-ids', type=int, nargs='+', action='extend')
    inspect.add_argument('--account-ids', type=int, nargs='+', action='extend')
    inspect.add_argument('--tax-ids', type=int, nargs='+', action='extend')
    from .workbench_views import CANDIDATE_SECTIONS
    inspect.add_argument('--candidate-section', choices=sorted(CANDIDATE_SECTIONS), action='append',
                         help='Scope native query and output; repeat. Taxes includes reporting/mappings; only requested observations are saved')
    apply = subcommands.add_parser('apply', help='Source-bound declarative native operation batches with idempotent readback receipts')
    apply.add_argument('plan', type=Path)
    apply.add_argument('--save', type=Path)
    apply.add_argument('--recipes', action='store_true', help='Compile explicit generic native record recipes into the same atomic source-bound batches; no classification or calculation')
    form = subcommands.add_parser('form', help='Compact native input form; defaults are observations, not source facts')
    form.add_argument('model')
    form.add_argument('--ids', nargs='+', type=int)
    form.add_argument('--fields', nargs='+')
    form.add_argument('--save', type=Path)
    work = subcommands.add_parser('work', help='Concise invoice/record/child or bank-match commands; helper owns source bindings, JSON and native readback envelopes')
    work.add_argument('commands', type=Path, help='Line-command file or - for a quoted text heredoc; no JSON or Python writer')
    work.add_argument('--output', type=Path, required=True, help='New private run directory retaining exact text, generated native request and receipts')
    work.add_argument('--decisions', help='Pinned source-decision checkpoint for declared --depends-on conditions')
    work.add_argument('--decisions-sha256')
    from .workbench_help import TOPICS
    helper = subcommands.add_parser('workbench-help', help='Public bounded helper contracts/schemas; no authentication, RPC or code inspection')
    helper.add_argument('topic', nargs='*', help='One or several explicit public topics; no topics returns discovery')
    helper.add_argument('--brief', action='store_true', help='Compact command and actual section pointers; no contracts or RPC')
    helper.add_argument('--topic', dest='topic_option', choices=sorted(TOPICS), help='Equivalent explicit topic selector')
    helper.add_argument('--field', action='append', help='Exact JSON Pointer selection within the selected public contract; no RPC')
    intake = subcommands.add_parser('intake', help='Bounded native/source inspection and operator-selected empty-ledger intake composition; no accounting judgments or mutations')
    intake.add_argument('bundle', type=Path, nargs='?')
    intake.add_argument('decisions', type=Path, nargs='?')
    intake.add_argument('--prepare', action='store_true')
    intake.add_argument('--output', type=Path, required=True, help='New private preparation directory or composed result file')
    summary = subcommands.add_parser('summary', help='Native Odoo financial overview, totals and coverage; read-only, no calculation scripts')
    summary.add_argument('--year', type=int, help='Select periods by start year (not calendar relabelling)')
    summary.add_argument('--field', action='append', help='Select exact JSON Pointers from the native output')
    summary.add_argument('--save', type=Path, help='Retain the complete native overview privately')
    fx = subcommands.add_parser('fx', help='Native ECB coverage, durable acquisition/status, and explicit draft invoice revaluation')
    fx.add_argument('action', choices=['coverage', 'acquire', 'status', 'revalue'])
    fx.add_argument('--company-id', type=int, required=True)
    fx.add_argument('--currency')
    fx.add_argument('--date', dest='fx_date')
    fx.add_argument('--date-to')
    fx.add_argument('--request-key')
    fx.add_argument('--move-ids', type=int, nargs='+')
    fx.add_argument('--save', type=Path)
    annual_context = subcommands.add_parser('annual-context', help='Read installed year/form field labels and annual mapping inputs; no calculations or mapping decisions')
    annual_context.add_argument('record_id', type=int)
    annual_context.add_argument('--search', help='Literal search in the pinned official field labels')
    annual_context.add_argument('--fields', nargs='+', help='Explicit annual form field IDs')
    annual_context.add_argument('--limit', type=int, default=20)
    annual_context.add_argument('--after', type=int, default=0)
    annual_context.add_argument('--save', type=Path)
    settle = subcommands.add_parser('settle', help='Ensure affected native drafts, calculate changed inputs and deliver artifacts')
    settle.add_argument('--field', action='append')
    settle.add_argument('--current', action='store_true', help='Include current provisional periods; does not establish obligations or nil activity')
    settle.add_argument('--prepare-filings', action='store_true', help='Explicitly prepare filing exports in addition to native working drafts')
    settle.add_argument('--save', type=Path, help='Retain complete settlement privately; print compact scope receipts')
    settle.add_argument('--prepare', type=Path, help='Prepare one completion bundle using retained current-job receipts; native result survives partial export')
    settle.add_argument('--receipts', type=Path, nargs='*', default=None, help='Override current-job receipt discovery with explicit saved files')
    settle.add_argument('--previous', type=Path, help='Current source-only decision checkpoint for completion')
    settle.add_argument('--previous-sha256', help='Pin the selected source checkpoint exactly')
    status = subcommands.add_parser('status', help='Compact settlement and mutation status; exact keys include readback receipts')
    status.add_argument('--key', action='append')
    status.add_argument('--limit', type=int, default=40)
    status.add_argument('--after', type=int, default=0)
    status.add_argument('--field', action='append')
    status.add_argument('--deliver', action='store_true', help='Read back already settled drafts and recover export delivery; no recomputation')
    status.add_argument('--save', type=Path)
    artifacts = subcommands.add_parser('artifact-check', help='Check immutable artifact fields/pages against native snapshots; prepare visual previews')
    artifacts.add_argument('settlement', type=Path)
    artifacts.add_argument('--output', type=Path, required=True, help='New private inspection directory')
    artifacts.add_argument('--working', action='store_true', help='Verify provisional snapshots, hashes and PDF parsing locally; no visual previews or readiness claim')
    artifacts.add_argument('--company', help='Exact expected company label for --working snapshot comparison')
    artifacts.add_argument('--currency', help='Exact expected currency label for --working snapshot comparison')
    scaffold = subcommands.add_parser('result-scaffold', help='Build complete artifact metadata and unknown readiness checks, without accounting judgments')
    scaffold.add_argument('settlement', type=Path)
    scaffold.add_argument('--output', type=Path, required=True)
    scaffold.add_argument('--decisions-output', type=Path, help='Also create a compact editable shared-check/operator-judgment template; unknown until Sol completes it')
    check = subcommands.add_parser('result-check', help='Validate full result/evidence and return only its checksum handoff or exact issues')
    check.add_argument('result', type=Path)
    compose = subcommands.add_parser('result-compose', help='Apply explicit operator assessments to native artifact metadata without retyping it')
    compose.add_argument('scaffold', type=Path)
    compose.add_argument('decisions', type=Path)
    compose.add_argument('--output', type=Path, required=True)
    decide = subcommands.add_parser('decide', aliases=['finish'], help='Complete supported work with native prerequisites and source judgments; finish without a bundle prepares the view')
    decide.add_argument('bundle', type=Path, nargs='?')
    decide.add_argument('commands', type=Path, nargs='?')
    mode = decide.add_mutually_exclusive_group()
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--record', action='store_true', help='Retain source decisions incrementally before settlement; no RPC')
    decide.add_argument('--settlement', type=Path)
    decide.add_argument('--receipts', type=Path, nargs='*', default=None)
    decide.add_argument('--previous', type=Path)
    decide.add_argument('--previous-sha256')
    decide.add_argument('--output', type=Path, required=True)
    selected = subcommands.add_parser('reconcile-items', help='Execute source-selected ledger items with JEV native relationship/readback guards; no classification or arithmetic')
    selected.add_argument('selection', type=Path)
    selected.add_argument('--save',type=Path,help='Retain exact native receipts privately; print compact outcome')
    bank_selected = subcommands.add_parser('match-bank', help='Execute selected native bank/item relationship with JEV structural guards and atomic readbacks; no matching/classification model')
    bank_selected.add_argument('selection', type=Path)
    bank_selected.add_argument('--save',type=Path,help='Retain exact native receipts privately; print compact outcome')
    audit = subcommands.add_parser('source-audit', help='Retain explicit Sol source facts/review/dispositions, archive exact originals and bind selected verified native receipts; no RPC or calculations')
    audit.add_argument('plan', type=Path, nargs='?')
    audit.add_argument('--output', type=Path, required=True, help='New private audit checkpoint; never overwrite prior evidence')
    audit.add_argument('--previous', type=Path, help='Reuse verified unchanged same-intake facts/receipts and apply only explicit checkpoint deltas')
    audit.add_argument('--template', action='store_true', help='Create unassessed current-intake/source/selected-receipt inventory; no archive, RPC or review claims')
    audit.add_argument('--receipts', type=Path, nargs='*', default=[], help='Explicit verified native receipt files to join mechanically by exact source hash in a template')
    audit.add_argument('--template-file', type=Path, help='Bind compact explicit per-source decisions to an unchanged current-intake template')
    knowledge = subcommands.add_parser(
        "knowledge", help="List installed localization guidance or read one topic"
    )
    knowledge.add_argument("topic", nargs="?")
    knowledge.add_argument('--full', action='store_true', help='Return all document text and field metadata')
    knowledge.add_argument('--document', help='Exact resource path from the topic overview')
    knowledge.add_argument('--section', type=int, help='Section number from the document overview')
    fields = subcommands.add_parser("fields", help="List live field names/types, or describe selected fields")
    fields.add_argument("model")
    fields.add_argument("names", nargs="*")
    fields.add_argument("--match", action='append', help="Literal name/label substring, not regex; repeat for OR")
    bank = subcommands.add_parser("bank-context", help="Inspect bank/cash journals and payment accounts; no mutations")
    bank.add_argument("--journal-id", type=int)
    reconcile = subcommands.add_parser("reconcile-check", help="Inspect one proposed journal-item group; no reconciliation")
    reconcile.add_argument("ids", type=int, nargs="+")
    batch = subcommands.add_parser("batch", help="Run dependent RPCs fail-fast with a one-use durable receipt; not atomic")
    batch.add_argument("plan", type=Path, help="JSON file containing steps with id/model/method/args/kwargs")
    batch.add_argument("--receipt", type=Path, required=True, help="New private JSONL receipt; refuses existing files/symlinks")
    call = subcommands.add_parser("call", help="Execute an Odoo model method")
    call.add_argument("model")
    call.add_argument("method")
    _rpc_inputs(call, default_args=[])
    call.add_argument('--full', action='store_true', help='Full payroll inspect evidence; other RPC results are unchanged')
    search = subcommands.add_parser("search-read", aliases=["search_read"],
        help="Read-only shorthand for call MODEL search_read; same JSON arguments")
    search.add_argument("model")
    _rpc_inputs(search, default_args=[[]])
    search.add_argument('--domain', type=_json_array, help='Read-only domain shorthand; cannot mix with explicit RPC args')
    search.add_argument('--fields', type=_json_array, help='Exact field-name JSON array; cannot mix with explicit RPC kwargs')
    result_reader = subcommands.add_parser('result', help='Read a saved result handle locally; no Odoo call')
    result_reader.add_argument('handle')
    result_reader.add_argument('--operation', help='Actual native operation key, independent of envelope layout')
    result_reader.add_argument('--model', help='Actual readback model')
    result_reader.add_argument('--fields', nargs='+', help='Exact record field names')
    result_reader.add_argument('--ids', nargs='+', type=int)
    result_reader.add_argument('--field', action='append', help='Exact pointer for other saved objects')
    result_reader.add_argument('--limit', type=int, default=20)
    result_reader.add_argument('--after', type=int, default=0)
    records = subcommands.add_parser('records', help='Read selected fields in bounded ID-ordered pages; no mutations')
    records.add_argument('model')
    records.add_argument('--fields', nargs='+', required=True)
    domain = records.add_mutually_exclusive_group()
    domain.add_argument('--domain-json', type=_json_array)
    domain.add_argument('--domain-file', type=Path)
    records.add_argument('--where', nargs='+', action='append', metavar='FIELD OP VALUE',
                         help="AND filter, e.g. --where code =like '61%%' or --where name ilike deposit; "
                              'untyped values take the native field type, TYPE:VALUE stays explicit')
    from .odoo_query_inputs import SIMPLE_FILTERS
    for flag, (_, count) in SIMPLE_FILTERS.items():
        records.add_argument('--' + flag, dest='filter_' + flag.replace('-', '_'), nargs=count, action='append',
                             metavar='LITERAL', help='Native metadata-typed AND filter: FIELD' + (' VALUE ...' if count == '+' else ' VALUE' if count == 2 else ''))
    records.add_argument('--include-inactive', action='store_true', help='Explicit native context active_test=false')
    records.add_argument('--save', type=Path, help='Retain full native page in a new private file before selecting output')
    records.add_argument('--field', action='append', help='With --save, print an exact JSON Pointer plus saved hash/page coverage')
    records.add_argument('--limit', type=int, default=40, help='Page size, 1–100; default 40')
    records.add_argument('--after', type=int, default=0, help='Previous next_after ID; keep the same domain')
    evidence = subcommands.add_parser("evidence-apply",
        help="Record evidence and apply values in one Odoo transaction; no automatic retry")
    evidence.add_argument("--evidence", type=int, nargs="+", required=True, help="Actual evidence document IDs")
    evidence.add_argument("--model", required=True, help="Destination Odoo model")
    operation = evidence.add_mutually_exclusive_group(required=True)
    operation.add_argument("--create", action="store_true", help="Create one destination record")
    operation.add_argument("--write", type=int, nargs="+", help="Write these existing destination IDs")
    evidence.add_argument("--values-file", type=Path, required=True, help="JSON object of evidenced destination values")
    evidence.add_argument("--receipt", type=Path, required=True, help="New private execution receipt; refuses reuse")
    evidence_contract = subcommands.add_parser("evidence-contract",
        help="Inspect installed consumer evidence types, facts and links before recording; no mutation")
    evidence_contract.add_argument("model")
    export = subcommands.add_parser("export-xml", help="Save exact immutable eCDF XML bytes; refuse overwrites")
    export.add_argument("version_id", type=int)
    export.add_argument("destination", type=Path)
    pdf = subcommands.add_parser("export-pdf", help="Export a rendered immutable PDF with hash verification; no generation or overwrite")
    pdf.add_argument("version_id", type=int)
    pdf.add_argument("destination", type=Path)
    pdf.add_argument("--statement", choices=("pcn", "balance", "pnl"),
                     help="Select one cached annual-accounts statement instead of the general review PDF")
    payslip = subcommands.add_parser('export-payslip', help='Copy the stored payslip PDF; verify owner/hash, no rendering or overwrite')
    payslip.add_argument('payslip_id', type=int)
    payslip.add_argument('destination', type=Path)
    # Examples belong at the command boundary, not in every phase prompt.
    for command, example in CLI_EXAMPLES.items():
        target = subcommands.choices[command]
        target.formatter_class = argparse.RawDescriptionHelpFormatter
        target.epilog = 'Examples (replace sample IDs/paths with actual returned values):\n' + example
    for target in set(subcommands.choices.values()):
        target.add_argument('--pretty', action='store_true', default=argparse.SUPPRESS,
                            help='Indent single JSON responses; batch receipts remain JSONL')
    from .workbench_operator_input import STDIN_ARGUMENTS, route_stdin
    for name in STDIN_ARGUMENTS:
        subcommands.choices[name].add_argument('--input-save', type=Path,
            help="With JSON input '-', retain exact stdin object bytes at a new private internal/ path before ordinary dispatch; no overwrite or retry")
    parser.commands = subcommands.choices
    for target in set(subcommands.choices.values()):
        target.commands = subcommands.choices
    args = parser.parse_args()
    if args.command == 'finish':
        args.command = 'decide'
        if not args.bundle and not args.commands and not args.record:
            args.prepare = True
    parser.arguments_parsed = True
    parser.selected_command = args.command
    route_stdin(args, parser, Path(os.environ.get('EISLEDGER_WORKSPACE','/workspace')),
                getattr(sys.stdin, 'buffer', sys.stdin))
    if args.command == 'decide':
        from .workbench_decisions import prepare, compose
        from .workbench_commands import MAX_INPUT_BYTES
        job = Path(os.environ.get('EISLEDGER_JOB_DIR', '/run/job'))
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        if args.record:
            from .workbench_decision_record import record
            if args.bundle is not None and args.commands is None:
                args.commands = args.bundle
                args.bundle = None
            if not args.commands or args.bundle or args.settlement or args.receipts or args.previous_sha256 and not args.previous:
                parser.error('Record requires COMMANDS|- and --output; optional pinned previous source record, no settlement')
            stream = getattr(sys.stdin, 'buffer', sys.stdin) if str(args.commands) == '-' else args.commands.open('rb')
            try:
                payload = stream.read(MAX_INPUT_BYTES + 1)
            finally:
                if str(args.commands) != '-': stream.close()
            if isinstance(payload, str): payload = payload.encode('utf-8')
            result = record(job, workspace, payload, args.output, previous=args.previous, previous_sha256=args.previous_sha256)
        elif args.prepare:
            if args.bundle or args.commands or bool(args.previous) != bool(args.previous_sha256):
                parser.error('Prepare accepts an optional settlement and pinned source decisions; no decision input')
            from .workbench_completion import receipts
            selected = args.receipts if args.receipts is not None else receipts(job, workspace)
            from .workbench_prerequisites import observe
            prerequisites = observe(_recorded_client())
            result = prepare(job, workspace, args.settlement, selected, args.output,
                             previous=args.previous, previous_sha256=args.previous_sha256, prerequisites=prerequisites)
            result['compose_argv'][1] = 'finish'
        else:
            if not args.bundle or not args.commands or args.settlement or args.receipts or args.previous_sha256 and not args.previous:
                parser.error('Compose requires BUNDLE COMMANDS|-; preparation flags are separate')
            if str(args.commands) == '-':
                stream = getattr(sys.stdin, 'buffer', sys.stdin)
                payload = stream.read(MAX_INPUT_BYTES + 1)
                if isinstance(payload, str): payload = payload.encode('utf-8')
            else:
                with args.commands.open('rb') as stream: payload = stream.read(MAX_INPUT_BYTES + 1)
            from .workbench_prerequisites import validate_current
            from .workbench_decisions import _load, precheck
            current_bundle, _ = _load(workspace, args.bundle)
            # Local decision validation first: an incomplete composition fails
            # before any native call, so it never needs receipt review.
            precheck(workspace, args.bundle, payload, previous=args.previous, previous_sha256=args.previous_sha256)
            if current_bundle.get('native_prerequisites'):
                if not validate_current(_recorded_client(), workspace, args.bundle):
                    _print_json({'valid': False, 'state': 'needs_refresh', 'mutation_performed': False,
                        'next_action': 'Native inputs changed. Run finish --output NEW_DIR, then use the new completion view.'}, args.pretty)
                    return
            result = compose(job, workspace, args.bundle, payload, args.output,
                previous=args.previous, previous_sha256=args.previous_sha256)
            from .odoo_receipts import feedback
            issues = feedback(job, workspace, exclude_current_local_check=True,
                exclude_current_completed_operations=('eisledger.accounting.workbench.completion_validate',))
            if issues:
                result.pop('handoff', None)
                result.update(valid=False, issues=issues,
                              next_action='Resolve the listed receipt-review issues, then compose into a new output directory. No valid handoff is available yet.')
        _print_json(result, args.pretty)
        if result.get('valid') is False: raise SystemExit(1)
        return
    if args.command == 'work':
        from .workbench_commands import MAX_INPUT_BYTES, run_commands
        if str(args.commands) == '-':
            stream = getattr(sys.stdin, 'buffer', sys.stdin)
            payload = stream.read(MAX_INPUT_BYTES + 1)
            if isinstance(payload, str):
                payload = payload.encode('utf-8')
        else:
            with args.commands.open('rb') as stream:
                payload = stream.read(MAX_INPUT_BYTES + 1)
        result = run_commands(payload,
            Path(os.environ.get('EISLEDGER_JOB_DIR', '/run/job')),
            Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace')), args.output,
            _recorded_client, _copy_work_sources, decisions=args.decisions, decisions_sha256=args.decisions_sha256)
        from .workbench_completion import register
        indexed = register(Path(os.environ.get('EISLEDGER_JOB_DIR', '/run/job')),
                           Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace')), result['saved'])
        if indexed['state'] != 'indexed':
            result['receipt_index'] = indexed
        _print_json(result, args.pretty)
        return
    if args.command == 'workbench-help':
        from .workbench_help import help_contract, brief_help
        if args.topic and args.topic_option:
            parser.error('Select one topic, positional or --topic')
        topics=args.topic or ([args.topic_option] if args.topic_option else [])
        if len(topics)!=len(set(topics)) or any(t not in TOPICS for t in topics):
            parser.error('Select distinct known public topics; workbench-help lists them')
        from .accounting_workbench import select_fields
        contract = {'topics':{t:help_contract(t) for t in topics}} if len(topics)>1 else help_contract(topics[0] if topics else None)
        if args.brief and args.field:
            parser.error('Select --brief discovery or exact --field detail')
        if args.brief:
            _print_json(brief_help(topics), args.pretty)
            return
        try:
            selected = select_fields(contract, args.field)
        except ValueError as error:
            print(json.dumps({'error': 'invalid_help_field', 'reason': str(error),
                'ledger_dispatch': 'not_called', 'retried': False,
                'help_argv': ['eisledger-odoo', 'workbench-help', *topics, '--brief']},
                ensure_ascii=False, separators=(',', ':')), file=sys.stderr)
            raise SystemExit(2) from None
        if args.field and len(json.dumps(selected, ensure_ascii=False, separators=(',', ':')).encode()) > 8192:
            parser.error('Selected public fields exceed 8KiB; select narrower actual JSON pointers or one full topic')
        _print_json(selected, args.pretty)
        return
    if args.command == 'result':
        from .workbench_results import inspect_result
        try:
            result = inspect_result(Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace')), args.handle,
                operation=args.operation, model=args.model, fields=args.fields, ids=args.ids,
                pointers=args.field, limit=args.limit, after=args.after)
        except (ValueError, OSError, KeyError, TypeError) as error:
            parser.error(str(error), ledger_dispatch='not_called')
        _print_json(result, args.pretty)
        return
    if args.command in {'reconcile-items','match-bank'}:
        from .jev_helpers import reconcile_items, match_bank, match_banks
        selection = read_json_file(args.selection, dict)
        is_bank_batch = args.command == 'match-bank' and 'matches' in selection
        if is_bank_batch and not args.save:
            parser.error('Batched bank matching requires --save for durable per-match checkpoints')
        if args.save:
            from .workbench_artifacts import private_path
            target=private_path(Path(os.environ.get('EISLEDGER_WORKSPACE','/workspace')),args.save)
            if target.exists():raise FileExistsError('Receipt destination exists; inspect its exact prior outcome before execution')
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE','/workspace'))
        if is_bank_batch:
            from .workbench_artifacts import save_private
            # Reserve/check every checkpoint path before any native operation.
            # A later uncertain RPC leaves earlier hash-bound outcomes intact.
            if not isinstance(selection['matches'],list) or not 1 <= len(selection['matches']) <= 100:
                parser.error('Bank batch requires 1..100 explicit matches')
            checkpoints = [target.with_name(target.stem + f'-match-{i:03d}.json')
                           for i in range(1,len(selection['matches'])+1)]
            for path in checkpoints:
                if private_path(workspace,path).exists():
                    raise FileExistsError('Match checkpoint exists; inspect prior outcomes before execution')
            def checkpoint(index,item):
                return save_private(workspace,checkpoints[index-1],item)
            result = match_banks(_recorded_client(),selection,workspace,checkpoint)
        else:
            execute = reconcile_items if args.command=='reconcile-items' else match_bank
            result = execute(_recorded_client(),selection,workspace)
        if args.save:
            from .workbench_artifacts import save_private
            workspace=Path(os.environ.get('EISLEDGER_WORKSPACE','/workspace'))
            ref=save_private(workspace,args.save,result)
            result={k:v for k,v in result.items() if k not in {'receipts','receipt','readbacks'}}|{'saved':ref,
                'receipt_states':[{'key':r['key'],'state':r['state']} for r in result.get('receipts',[])],
                'native_readbacks':'Retained exactly in saved evidence; source audit accepts this file without conversion'}
            if is_bank_batch:
                result['items'] = [{'key':item['key'],'bank_id':item['bank_id'],
                    **{k:v for k,v in item['outcome'].items() if k in
                       {'status','owner','reason','mutation_performed','native_capability','generic_native_api_available'}}}
                    for item in result['items']]
        _print_json(result,args.pretty)
        return
    if args.command=='intake':
        from .workbench_intake import prepare, compose
        job=Path(os.environ.get('EISLEDGER_JOB_DIR','/run/job'))
        workspace=Path(os.environ.get('EISLEDGER_WORKSPACE','/workspace'))
        if args.prepare:
            if args.bundle or args.decisions:parser.error('Intake preparation has no bundle/decisions inputs')
            result=prepare(_recorded_client(),job,workspace,args.output)
        else:
            if not args.bundle or not args.decisions:parser.error('Intake composition requires bundle and explicit operator decisions')
            result=compose(_recorded_client(),job,workspace,args.bundle,args.decisions,args.output)
        _print_json(result,args.pretty)
        if result.get('valid') is False and result.get('fallback')!='ordinary_workbench':raise SystemExit(1)
        return
    if args.command=='source-audit':
        from .workbench_audit import source_audit, audit_template, template_plan
        from .workbench_artifacts import save_private
        job=Path(os.environ.get('EISLEDGER_JOB_DIR','/run/job'));workspace=Path(os.environ.get('EISLEDGER_WORKSPACE','/workspace'))
        if args.template:
            if args.plan or args.previous or args.template_file:parser.error('Template generation has no plan/previous/template-file')
            value=audit_template(job,workspace,args.receipts)
            result={'template':save_private(workspace,args.output,value),'documents':len(value['plan']['documents']),
                    'readiness':'Unassessed; explicit archive/disposition/actual pages/facts.assessment per source and all top-level judgments required'}
        else:
            if not args.plan or args.receipts or args.previous and args.template_file:parser.error('Select plan plus previous or template-file; --receipts is only for template generation')
            plan=_copy_sources(read_json_file(args.plan,dict))
            if args.template_file:plan=template_plan(plan,args.template_file,job,workspace)
            result=source_audit(plan,job,workspace,args.output,args.plan,args.previous)
        _print_json(result,args.pretty)
        return
    if args.command in {'artifact-check', 'result-scaffold', 'result-check', 'result-compose'}:
        from .workbench_artifacts import artifact_check, result_scaffold, result_check, result_compose
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        if args.command == 'artifact-check':
            if args.working:
                from .workbench_working_drafts import working_draft_check
                result = working_draft_check(args.settlement, workspace, args.output, company=args.company, currency=args.currency)
            else:
                if args.company or args.currency: parser.error('--company/--currency require --working')
                result = artifact_check(read_json_file(args.settlement, dict), workspace, args.output)
        elif args.command == 'result-scaffold':
            result = result_scaffold(read_json_file(args.settlement, dict), workspace, args.output)
            if args.decisions_output:
                from .workbench_artifacts import decisions_template, save_private, private_path
                value = read_json_file(private_path(workspace,args.output), dict)
                result['decisions_template'] = save_private(workspace,args.decisions_output,decisions_template(value))
                from .workbench_help import compact_decision_contract
                result['decision_contract']=compact_decision_contract()
        elif args.command == 'result-compose':
            from .odoo_receipts import feedback
            issues=feedback(Path(os.environ.get('EISLEDGER_JOB_DIR','/run/job')),workspace,exclude_current_local_check=True)
            if issues:
                _print_json({'valid':False,'issues':issues,'output_written':False},args.pretty)
                raise SystemExit(1)
            result = result_compose(read_json_file(args.scaffold, dict), read_json_file(args.decisions, dict), workspace, args.output)
        else:
            result = result_check(args.result, workspace)
        if args.command in {'result-compose','result-check'} and result.get('valid'):
            from .odoo_receipts import feedback
            issues=feedback(Path(os.environ.get('EISLEDGER_JOB_DIR','/run/job')),workspace,exclude_current_local_check=True)
            if issues:
                result.pop('handoff',None)
                result.update(valid=False,issues=issues)
        _print_json(result, args.pretty)
        if result.get('valid') is False:
            raise SystemExit(1)
        return
    if args.command in {'receipts', 'receipt-review'}:
        job = Path(os.environ.get('EISLEDGER_JOB_DIR', '/run/job'))
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        if not job.is_dir():
            parser.error('Receipt inspection requires an existing job directory')
        if args.command == 'receipts':
            if args.pending and not args.save or not args.pending and (args.save or args.limit != 20 or args.after):
                parser.error('Use receipts --pending --save NEW_PRIVATE_JSON [--limit N --after N], or receipts for full legacy history')
            if not 1 <= args.limit <= 100 or args.after < 0:
                parser.error('Pending receipt view requires limit1..100 and nonnegative after')
            if args.save:
                from .workbench_artifacts import private_path
                if private_path(workspace, args.save).exists():
                    raise FileExistsError('Receipt snapshot exists; inspect its pinned fields or select a new path')
        try:
            result = (summaries(job, workspace) if args.command == 'receipts' else
                      review(job, workspace, args.receipt_id, args.outcome, args.audit, args.verified_by))
        except ValueError as error:
            parser.error(str(error))
        except (OSError, KeyError, TypeError):
            parser.error('Invalid receipt review or unreadable audit; inspect job receipts and supply an in-workspace audit and verification receipt')
        if args.command == 'receipts' and args.pending:
            from .workbench_artifacts import save_private
            from .workbench_views import pending_view
            reference = save_private(workspace, args.save, {'receipts': result})
            result = pending_view(result, reference, args.limit, args.after)
        _print_json(result, args.pretty)
        return
    if args.command == 'fx':
        from .workbench_fx import run_fx
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        try:
            result = run_fx(args, workspace, lambda: _recorded_client(timeout=120))
        except (ValueError, FileExistsError) as exc:
            parser.error(str(exc))
        _print_json(result, args.pretty)
        return
    if args.command == 'annual-context':
        if args.record_id <= 0 or not 1 <= args.limit <= 100 or args.after < 0:
            parser.error('Annual context needs a positive native record ID, --limit 1..100 and --after >= 0')
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        if args.save:
            from .workbench_artifacts import private_path
            if private_path(workspace, args.save).exists():
                parser.error('Annual context destination exists; reuse its saved fields or select a new path')
        result = _recorded_client().execute_kw('lu.annual.vat.declaration', 'mapping_context', [[args.record_id]],
            {'search': args.search, 'field_ids': args.fields, 'limit': args.limit, 'after': args.after})
        if args.save:
            from .workbench_artifacts import save_private
            result['saved'] = save_private(workspace, args.save, result)
        _print_json(result, args.pretty)
        return
    if args.command in {'inspect', 'apply', 'settle', 'status'}:
        from .accounting_workbench import MODEL, bound_sources, document_manifest, deliver_settlement, select_fields, validate_operations
        job = Path(os.environ.get('EISLEDGER_JOB_DIR', '/run/job'))
        workspace = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        if args.command=='inspect' and sum(bool(v) for v in (args.source,args.facts,args.query_file,args.prepare,args.preparation,args.saved,args.candidates,args.bank_context,args.capabilities))>1:
            parser.error('Select one native query, source text or retained facts projection')
        if args.command=='inspect' and (any((args.partner_name,args.account_name,args.account_code,args.partner_ids,args.account_ids,args.tax_ids)) or args.chart_prefix is not None or args.tax_menu or args.account_menu) and not args.candidates:
            parser.error('Candidate selector flags require --candidates purchase|sale')
        if args.command=='inspect' and any(v is not None for v in (args.reporting_search, args.reporting_form, args.reporting_after)) and not (args.candidates and args.accounting_date):
            parser.error('Reporting metadata requires --candidates and the actual --accounting-date')
        if args.command=='inspect' and args.accounting_date and not (args.candidates or args.bank_context):
            parser.error('--accounting-date requires --candidates or --bank-context')
        if args.command=='inspect' and args.candidate_section and (not args.candidates or args.field):
            parser.error('--candidate-section requires --candidates and is separate from exact --field')
        if args.command=='inspect' and args.sha256 and not args.saved:
            parser.error('--sha256 requires --saved')
        if args.command=='inspect' and (args.rows and not args.saved or args.columns and not (args.saved and args.rows)):
            parser.error('--rows requires --saved; --columns requires --saved --rows')
        if args.command=='inspect' and args.literal and (not args.source or args.tokens):
            parser.error('--literal requires --source, separate from --tokens')
        if args.command=='inspect' and args.saved:
            if args.save or args.ids:parser.error('Saved inspection reads exact fields without output copy or native IDs')
            from .workbench_inspect import saved_projection
            try:
                result = saved_projection(workspace,args.saved,args.field,args.sha256,
                        rows=args.rows,limit=args.limit,after=args.after,columns=args.columns)
            except (ValueError, OSError) as error:
                parser.error(str(error))
            _print_json(result,args.pretty)
            return
        if args.command=='inspect' and args.ids and not args.preparation:
            parser.error('--ids requires --preparation MODEL')
        if args.command=='inspect' and args.field and not any((args.source,args.facts,args.query_file,args.prepare,args.preparation,args.candidates,args.bank_context,args.capabilities)) and all(
                p=='/native_account_field_contract' or p.startswith('/native_account_field_contract/') for p in args.field):
            from .workbench_inspect import account_field_contract
            result={'native_account_field_contract':account_field_contract(_recorded_client())}
            if args.save:
                from .workbench_artifacts import save_private
                result['saved']=save_private(workspace,args.save,result)
            _print_json(select_fields(result,args.field),args.pretty)
            return
        if args.command=='inspect' and args.preparation:
            if not args.ids or len(args.ids)>100 or any(i<=0 for i in args.ids) or len(set(args.ids))!=len(args.ids):
                parser.error('Select 1..100 distinct actual positive native IDs')
            client=_recorded_client()
            result={'preparations':[{'model':args.preparation,'id':i,
                'native':client.execute_kw(args.preparation,'inspect_preparation',[[i]],{})} for i in args.ids]}
            if args.save:
                from .workbench_artifacts import save_private
                result['saved']=save_private(workspace,args.save,result)
            _print_json(select_fields(result,args.field),args.pretty)
            return
        if args.command=='inspect' and args.facts:
            from .workbench_audit import facts_projection
            result=facts_projection(workspace,args.facts,args.limit,args.after,args.field)
            _print_json(result,args.pretty)
            return
        if args.command == 'inspect' and args.source:
            if args.first < 1 or not 1 <= args.limit <= 100:
                parser.error('Source excerpts require --first >= 1 and --limit 1..100; request another bounded excerpt for later lines')
            if args.literal:
                from .source_identifiers import literal_occurrences
                result = literal_occurrences(_source_catalog(), args.source, args.literal, args.first, args.limit)
            else:
                result = describe(_source_catalog(), args.source, args.first, args.limit, tokens=args.tokens)
        else:
            if args.command == 'apply':
                if args.save:
                    from .workbench_artifacts import private_path
                    if private_path(workspace,args.save).exists():
                        raise FileExistsError('Receipt destination exists; inspect its exact prior outcome before execution')
                plan = read_json_file(args.plan, dict)
                if set(plan) != ({'records'} if args.recipes else {'operations'}):
                    parser.error('Plan must contain only records with --recipes, otherwise only operations')
                if args.recipes:
                    from .workbench_recipes import compile_records
                    raw = compile_records(plan)
                else:
                    raw = plan['operations']
                operations = bound_sources(validate_operations(_copy_sources(raw)), workspace)
            elif args.command == 'inspect':
                if not 1 <= args.limit <= 100 or args.after < 0:
                    parser.error('Use limit 1..100 and nonnegative after')
                query = read_json_file(args.query_file, dict) if args.query_file else {}
                if args.bank_context:
                    query = {'bank_context': True, 'accounting_date': args.accounting_date}
                if args.capabilities:
                    query = {'capabilities': args.capabilities}
                if args.candidates:
                    if not args.save:
                        parser.error('Candidate flags require --save NEW_PRIVATE_JSON; exact full evidence is retained before printing a bounded view')
                    from .workbench_artifacts import private_path
                    if private_path(workspace, args.save).exists():
                        raise FileExistsError('Candidate evidence destination exists; inspect pinned fields or select a new path before another native read')
                    context = {'direction': args.candidates}
                    for name in ('partner_name', 'account_name', 'account_code', 'chart_prefix', 'partner_ids', 'account_ids', 'tax_ids', 'accounting_date', 'reporting_search', 'reporting_form', 'reporting_after'):
                        value = getattr(args, name)
                        if name.endswith('_ids') and value is not None:
                            value = list(dict.fromkeys(value))
                        if value is not None: context[name] = value
                    sections = args.candidate_section
                    if sections is None:
                        sections = []
                        if args.partner_ids or args.partner_name: sections += ['partners', 'history']
                        if args.account_ids or args.account_name or args.account_code or args.chart_prefix is not None: sections.append('accounts')
                        if args.tax_ids: sections.append('taxes')
                        if not sections: sections = ['partners', 'history']
                    context['sections'] = list(dict.fromkeys(sections))
                    if args.account_menu:
                        if any((args.partner_name, args.account_name, args.account_code, args.partner_ids, args.account_ids,
                                args.tax_ids, args.tax_menu, args.tax_family)) or args.chart_prefix is not None:
                            parser.error('--account-menu is a standalone read; use --chart PARENT next')
                        context = {'direction': args.candidates, 'account_menu': True,
                                   **({'accounting_date': args.accounting_date} if args.accounting_date else {})}
                    if args.tax_family or args.tax_rate is not None or args.include_archived_taxes:
                        args.tax_menu = True
                    if args.tax_menu:
                        if any((args.partner_name, args.account_name, args.account_code, args.partner_ids, args.tax_ids)) or args.chart_prefix is not None:
                            parser.error('--tax-menu takes only the chosen --account-ids; select the account first')
                        context = {'direction': args.candidates,
                                   **({'account_ids': list(dict.fromkeys(args.account_ids))} if args.account_ids else {}),
                                   **({'accounting_date': args.accounting_date} if args.accounting_date else {}),
                                   'tax_menu': {k: v for k, v in (('family', args.tax_family),
                                       ('rate', int(args.tax_rate) if args.tax_rate is not None and args.tax_rate == int(args.tax_rate) else args.tax_rate),
                                       ('include_archived', True if args.include_archived_taxes else None)) if v is not None}}
                    if args.tax_ids and 'taxes' in sections: context['mapping_selection'] = {'scope': 'selected_taxes'}
                    query = {'candidate_context': context}
                query.setdefault('limit', args.limit)
                query.setdefault('after', args.after)
            if args.command == 'settle' and args.receipts is not None and not args.prepare:
                parser.error('--receipts belongs to settle --prepare NEW_DIR')
            if args.command == 'settle' and (args.previous or args.previous_sha256):
                if not args.prepare or bool(args.previous) != bool(args.previous_sha256):
                    parser.error('Source checkpoint requires --prepare, --previous and --previous-sha256')
                from .workbench_completion_view import source_checkpoint
                from .workbench_audit import audit_template
                source_checkpoint(job, workspace.resolve(), audit_template(job, workspace, retain_unverified=True),
                                  args.previous, args.previous_sha256)
            if args.command == 'settle' and args.prepare:
                from .workbench_completion import snapshot
                from .workbench_artifacts import private_path
                if private_path(workspace, args.prepare).exists():
                    parser.error('Completion destination exists; reuse its bundle or choose a new directory')
                indexed_receipts = snapshot(job, workspace) if args.receipts is None else None
                selected_receipts = args.receipts if args.receipts is not None else [row['path'] for row in indexed_receipts]
                if not args.save:
                    args.save = Path(str(args.prepare) + '-settlement.json')
            if args.command in {'settle', 'status'} and args.save:
                from .workbench_artifacts import private_path
                if private_path(workspace, args.save).exists():
                    parser.error('Saved destination exists; inspect its pinned result or select a new path')
            client = _recorded_client(timeout=120) if args.command == 'settle' or getattr(args, 'deliver', False) else _recorded_client()
            if args.command == 'apply':
                result = client.execute_kw(MODEL, 'apply', [operations], {})
            elif args.command == 'inspect':
                result = client.execute_kw(MODEL, 'inspect', [query], {})
                if not query.get('model') and not any(k in query for k in ('candidate_context', 'bank_context', 'capabilities')):
                    result['sources'] = document_manifest(job, args.limit, args.after)
                    if (job / 'source-text.json').exists():
                        snapshot = _source_catalog()
                        catalog = describe(snapshot)
                        items = list(catalog.items())
                        result['source_texts'] = {key: {**row, 'excerpt': [{'line': i + 1, 'text': text[:360], 'truncated': len(text) > 360}
                                for i, text in enumerate(snapshot['texts'][key]['lines'][:6])]}
                            for key, row in items[args.after:args.after + args.limit]}
                        result['source_texts_has_more'] = len(items) > args.after + args.limit
                    if args.prepare:
                        from .workbench_inspect import prepare_sources, account_field_contract
                        result.update(prepare_sources(job,snapshot if (job/'source-text.json').exists() else {'texts':{}},args.limit,args.after))
                        from .workbench_history import prior_work
                        message = read_json_file(job/'job.json',dict).get('message',{})
                        result['prior_work'], result['prior_evidence'] = prior_work(
                            workspace,message.get('message_id'),result['sources']['documents'])
                    if (args.prepare and not args.field) or any(p=='/native_account_field_contract' or p.startswith('/native_account_field_contract/') or (p=='' and args.prepare) for p in (args.field or [])):
                        from .workbench_inspect import account_field_contract
                        result['native_account_field_contract']=account_field_contract(client)
            elif args.command == 'status':
                result = client.execute_kw(MODEL, 'status', [], {'keys': args.key, 'limit': args.limit, 'after': args.after})
                if args.deliver:
                    if result['drafts_has_more']:
                        raise ValueError('Draft delivery needs exact scopes; more than 100 native drafts')
                    result = {'reports': result['drafts'], 'blockers': [], 'external_authority': False}
            else:
                options = {'include_current': True} if args.current else {}
                if args.prepare_filings: options['prepare_filings'] = True
                result = client.execute_kw(MODEL, 'settle', [], options)
            if args.command == 'settle' or args.command == 'status' and args.deliver:
                from uuid import uuid4
                from .workbench_artifacts import save_private
                from .accounting_workbench import deliver_settlement_partial
                observation = save_private(workspace, 'internal/native-settlements/' + uuid4().hex + '.json', result)
                result = deliver_settlement_partial(client, result, workspace)
                result['native_observation'] = observation
        if getattr(args, 'save', None):
            from .workbench_artifacts import save_private, settlement_brief
            reference = save_private(workspace, args.save, result)
            if args.command=='apply':
                from .workbench_receipts import saved_apply_brief
                from .workbench_completion import register
                register(job, workspace, reference)
                result=saved_apply_brief(result,operations,reference)
            else:
                result = ({'settlement': reference, **settlement_brief(result)} if args.command in {'settle','status'}
                          else {**result, 'saved': reference})
                if args.command == 'settle' and args.prepare:
                    from .workbench_completion import prepare, snapshot
                    if indexed_receipts is not None and snapshot(job, workspace) != indexed_receipts:
                        raise ValueError('Current-job native receipt inventory changed during settlement; retained native result remains available, prepare from verified current evidence')
                    completion = prepare(job, workspace, reference['path'], selected_receipts, args.prepare,
                                         previous=args.previous, previous_sha256=args.previous_sha256)
                    result = {key: result[key] for key in ('settlement', 'delivery_state', 'export_errors', 'native_observation', 'open_bank_movements')}
                    result['completion'] = completion
                if args.command == 'inspect' and args.candidates and not args.field:
                    from .workbench_views import candidate_view
                    request = query['candidate_context']
                    result = candidate_view(result, reference, args.limit,
                        request.get('sections') or (['tax_menu'] if 'tax_menu' in request else
                                                    ['account_menu'] if 'account_menu' in request else None))
                    chart = (result.get('candidate_context') or {}).get('chart')
                    if isinstance(chart, dict) and chart.get('state') == 'resolved':
                        _chart_next_steps(chart, args, workspace)
                    menu = (result.get('candidate_context') or {}).get('tax_menu')
                    if isinstance(menu, dict):
                        _tax_next_steps(menu, args, workspace)
        _print_json(select_fields(result, getattr(args, 'field', None)), args.pretty)
        return
    if args.command in {"search-read", "search_read"}:
        if args.domain is not None or args.fields is not None:
            if args.args_file or args.kwargs_file or args.args_json != [[]] or args.kwargs_json:
                parser.error('Do not mix query shorthand with explicit RPC arguments')
            if args.domain is not None:args.args_json=[args.domain]
            if args.fields is not None:
                if not args.fields or any(not isinstance(f,str) or not f for f in args.fields):
                    parser.error('Select explicit native field names')
                args.kwargs_json={'fields':args.fields}
        args.command, args.method, args.full = "call", "search_read", False

    if args.command == 'knowledge':
        if ((args.full and (args.document or args.section is not None)) or
                ((args.document or args.section is not None) and not args.topic) or
                (args.section is not None and (not args.document or args.section < 1))):
            parser.error('Use knowledge TOPIC --full, or --document RESOURCE [--section NUMBER]')
    if args.command == 'form':
        from .workbench_record_inputs import record_form
        from .workbench_artifacts import private_path, save_private
        root = Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace'))
        if args.save and private_path(root, args.save).exists():
            parser.error('Form destination exists; select a new private path', ledger_dispatch='not_called')
        result = record_form(_recorded_client(), args.model, args.ids, args.fields)
        if args.save:
            result['saved'] = save_private(root, args.save, result)
        _print_json(result)
        return
    if args.command == 'records':
        def query_error(message, recovery_argv=None):
            parser.error(message, ledger_dispatch='not_called', recovery_argv=recovery_argv)
        if args.limit < 1 or args.after < 0:
            query_error('Use --limit 1..100 and a nonnegative --after ID')
        # Larger pages are clamped; has_more/next_after keep the result complete.
        args.limit_requested, args.limit = args.limit, min(args.limit, 100)
        from .odoo_query_inputs import simple_selectors, split_where
        try:
            args.simple_filters = simple_selectors(args)
            args.where, untyped_where = split_where(args.where)
            args.simple_filters += untyped_where
        except ValueError as error:
            query_error(str(error))
        if args.simple_filters and (args.domain_json is not None or args.domain_file):
            query_error('Use simple/typed filters or an explicit domain separately')
        if args.where and (args.domain_json is not None or args.domain_file):
            query_error('Use repeated --where filters or one explicit JSON domain, not both')
        if args.field and not args.save:
            query_error('Record --field selection requires --save to retain the full native evidence')
        if any(pointer and not pointer.startswith('/') for pointer in args.field or []):
            query_error('Record output fields must be exact JSON Pointers')
        from .odoo_query_inputs import native_filters
        try:
            typed_domain = native_filters(args.where)
        except ValueError as error:
            from .odoo_query_inputs import recover_untyped_filters
            query_error(str(error), recover_untyped_filters(sys.argv[1:]))
        try:
            if args.save:
                from .workbench_artifacts import private_path
                if private_path(Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace')), args.save).exists():
                    query_error('Record evidence destination exists; inspect its saved hash/fields or choose a new path')
            args.domain_json = _copy_sources(read_json_file(args.domain_file, list)
                if args.domain_file else typed_domain if args.where else args.domain_json or [])
        except (ValueError, OSError, KeyError):
            query_error('Record query domain or private destination unavailable or invalid; no RPC made')

    if args.command == "evidence-apply":
        try:
            values = read_json_file(args.values_file, dict)
            step = application_step(args.evidence, args.model, values, args.write)
            plan = _copy_sources(validate_plan({"steps": [step]}, _validate_call))
        except (ValueError, OSError, KeyError) as exc:
            parser.error(str(exc) if isinstance(exc, ValueError) else "Evidence inputs unavailable; no RPC made")
        try:
            succeeded = run_batch(plan, args.receipt, _recorded_client, _validate_call,
                                  emit=lambda line: print(line, flush=True), atomic_operation=True)
        except FileExistsError:
            parser.error("Receipt exists; read back the prior outcome before any new application")
        if not succeeded:
            raise SystemExit(1)
        return

    if args.command == "source-text":
        try:
            result = describe(_source_catalog(), args.text_id, args.first, args.count)
        except (ValueError, OSError, KeyError):
            parser.error("Source text unavailable or selection invalid; inspect the preserved extraction manifest")
        _print_json(result, args.pretty)
        return
    if args.command == "fields" and args.match is not None and args.names:
        parser.error("Use named fields or --match, not both")
    if args.command == "batch":
        try:
            plan = load_plan(args.plan, _validate_call)
            # Resolve every source before authentication or the first RPC. $ref
            # results still resolve sequentially within the ordinary batch.
            plan = _copy_sources(plan)
        except (ValueError, OSError, KeyError) as exc:
            parser.error(str(exc) if isinstance(exc, ValueError) else "Batch plan could not be read")
        try:
            succeeded = run_batch(plan, args.receipt, _recorded_client, _validate_call,
                                  emit=lambda line: print(line, flush=True))
        except FileExistsError:
            parser.error("Receipt exists; inspect its completed/uncertain steps instead of replaying the batch")
        if not succeeded:
            raise SystemExit(1)
        return
    if args.command == "call":
        try:
            if args.args_file is not None:
                args.args_json = read_json_file(args.args_file, list)
            if args.kwargs_file is not None:
                args.kwargs_json = read_json_file(args.kwargs_file, dict)
            args.args_json, args.kwargs_json = _copy_sources([args.args_json, args.kwargs_json])
            _validate_call(args.method, args.args_json, args.kwargs_json)
            if ((args.model, args.method) == ('eisledger.lu.payroll.case', 'inspect')
                    and 'full' in args.kwargs_json):
                parser.error('--full is a CLI output flag, not an Odoo keyword; '
                             "use call eisledger.lu.payroll.case inspect --args-json '[[ID]]' --full")
        except (ValueError, OSError, KeyError) as exc:
            parser.error(str(exc) if isinstance(exc, ValueError) else "Source text could not be read; no RPC made")
    client = _recorded_client(timeout=120) if args.command == "summary" else _recorded_client()
    if args.command == "summary":
        from .accounting_workbench import select_fields
        from .workbench_artifacts import save_private
        result = client.execute_kw("eisledger.accounting.financial.summary", "generate", [], {})
        reference = save_private(Path(os.environ.get("EISLEDGER_WORKSPACE", "/workspace")), args.save, result) if args.save else None
        if args.year is not None:
            result = {**result, "periods": [p for p in result["periods"] if p["date_from"][:4] == str(args.year)]}
        result = select_fields(result, args.field)
        if reference is not None:
            result = {**result, "saved": reference}
    elif args.command == "context":
        result = client.company_context()
    elif args.command == "export-xml":
        result = export_xml(client, args.version_id, args.destination)
    elif args.command == "export-pdf":
        result = export_pdf(client, args.version_id, args.destination, args.statement)
    elif args.command == 'export-payslip':
        result = export_payslip(client, args.payslip_id, args.destination)
    elif args.command == "fields":
        result = describe_fields(client, args.model, args.names, args.match)
    elif args.command == "bank-context":
        result = bank_context(client, args.journal_id)
    elif args.command == "reconcile-check":
        result = reconciliation_check(client, args.ids)
    elif args.command == "knowledge":
        result = client.execute_kw(
            "eisledger.accounting.knowledge", "describe",
            [args.topic] if args.topic is not None else [], {},
        )
        try:
            result = knowledge_view(result, full=args.full, document=args.document, section=args.section)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == 'records':
        result = records_page(client, args.model, args.fields, args.domain_json, args.limit, args.after,
                              include_inactive=args.include_inactive, selectors=args.simple_filters)
        if args.limit_requested != args.limit:
            result['limit'] = {'requested': args.limit_requested, 'applied': args.limit,
                               'meaning': 'Page size is at most 100; follow next_after while has_more is true.'}
        receipt=CURRENT.get()
        if result.get('query_executed') is False and receipt is not None:
            receipt.event('preflight_blocked',target_model=args.model,target_method='search_read',reason=result['blocker']['reason'])
        if args.save:
            from .workbench_artifacts import save_private
            from .accounting_workbench import select_fields
            result['query'] = {'model': args.model, 'fields': args.fields, 'domain': result.get('resolved_domain', args.domain_json),
                               **({'simple_filters': args.simple_filters} if args.simple_filters else {}),
                               'limit': args.limit, 'after': args.after,
                               'context': {'active_test': False} if args.include_inactive else {}}
            reference = save_private(Path(os.environ.get('EISLEDGER_WORKSPACE', '/workspace')), args.save, result)
            coverage = {key: result[key] for key in ('model', 'state', 'query_executed', 'blocker',
                        'supported_requested_fields', 'count', 'has_more', 'next_after', 'scope') if key in result}
            try:
                selected = select_fields(result, args.field)
            except ValueError as error:
                print(json.dumps({'error': 'invalid_saved_field', 'reason': str(error)[:1024],
                    'ledger_dispatch': 'dispatched', 'retried': False, 'saved': reference, **coverage,
                    'recovery': 'Read exact pointers from this saved page with inspect --saved --sha256; do not repeat the native query.'},
                    ensure_ascii=False, separators=(',', ':')), file=sys.stderr)
                raise SystemExit(2) from None
            result = {**selected, 'saved': reference, **coverage}
    elif args.command == "evidence-contract":
        result = client.execute_kw("eisledger.authority.document", "describe_application", [args.model], {})
    else:
        result = client.execute_kw(args.model, args.method, args.args_json, args.kwargs_json)
        if (args.model, args.method) == ('eisledger.lu.payroll.case', 'inspect') and not args.full:
            result = payroll_view(result)
    _print_json(result, args.pretty)


if __name__ == "__main__":
    main()
