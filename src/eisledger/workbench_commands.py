"""Concise operator commands compiled through the existing accounting boundary.

Text is parsed, never executed. No classification, calculations, guessed native
inputs, scheduler, or retries. Native JSON and readback envelopes are helper-owned.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import math
import os
from pathlib import Path
import re
import shlex

from .accounting_workbench import MODEL, bound_sources, document_manifest, validate_operations
from .jev_helpers import match_banks, validate_bank_selection
from .workbench_artifacts import private_path, save_private
from .workbench_recipes import compile_records

MAX_INPUT_BYTES = 4 * 1024 * 1024


class WorkCommandError(ValueError):
    """Local request error, never an accounting classification or RPC failure."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise WorkCommandError(message[:512])


def _positive(value):
    if not re.fullmatch(r'[1-9][0-9]*', value):
        raise WorkCommandError('Use an actual positive native ID')
    return int(value)


def _ids(value):
    result = [_positive(item) for item in value.split(',')]
    if len(result) != len(set(result)) or len(result) > 100:
        raise WorkCommandError('Select at most 100 distinct native IDs, comma-separated')
    return result


def _number(value):
    if not re.fullmatch(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', value):
        raise WorkCommandError('Supply a source-stated numeric literal; no formulas')
    result = int(value) if re.fullmatch(r'-?[0-9]+', value) else float(value)
    if not math.isfinite(result):
        raise WorkCommandError('Supply a finite source-stated numeric literal')
    # Literal representation check only. Never silently alter a source number
    # while converting to ordinary JSON/native input; no accounting arithmetic.
    if Decimal(str(result)) != Decimal(value):
        raise WorkCommandError('Numeric representation would change the source literal; retain exact source and inspect native input support')
    return result


def _boolean(value):
    if value not in {'true', 'false'}:
        raise WorkCommandError('Boolean input must be true or false')
    return value == 'true'


def _fields(parser):
    parser.add_argument('--set', nargs=2, action='append', default=[])
    parser.add_argument('--expect', nargs=2, action='append', default=[])
    parser.add_argument('--clear', action='append', default=[])
    for option in ('text', 'number', 'id', 'boolean', 'many', 'expect-text', 'expect-number', 'expect-id', 'expect-boolean'):
        parser.add_argument('--' + option, nargs=2, action='append', default=[])
    parser.add_argument('--copy-line', nargs=3, action='append', default=[])
    parser.add_argument('--copy', nargs=2, action='append', default=[])
    parser.add_argument('--copy-span', nargs=5, action='append', default=[])
    parser.add_argument('--copy-after', nargs=4, action='append', default=[])
    parser.add_argument('--copy-between', nargs=5, action='append', default=[])
    parser.add_argument('--copy-column', nargs=5, action='append', default=[])
    parser.add_argument('--as-number', action='append', default=[])
    parser.add_argument('--read', action='append', default=[])


def _parser(kind):
    parser = _Parser(prog=kind, add_help=False, allow_abbrev=False)
    if kind not in {'line', 'child'}:
        parser.add_argument('key')
        parser.add_argument('--source', type=_positive, action='append', default=[])
        parser.add_argument('--evidence', nargs=2, action='append', default=[])
        parser.add_argument('--depends-on', action='append', default=[], help='Condition handle in a pinned source-decision checkpoint')
    if kind in {'record', 'child'}:
        parser.add_argument('--model', required=True)
        _fields(parser)
        if kind == 'record':
            parser.add_argument('--review', nargs=3, action='append', default=[])
            choice = parser.add_mutually_exclusive_group(required=True)
            choice.add_argument('--create', action='store_true')
            choice.add_argument('--ids', type=_ids)
            parser.add_argument('--action', action='append', default=[])
            parser.add_argument('--archive', help='Authority document: explicit CATEGORY/NATIVE_YEAR[/PERIOD]; helper preserves original bytes/path/hash')
        else:
            parser.add_argument('--field', required=True)
    elif kind == 'invoice':
        parser.add_argument('--type', required=True, choices=('in_invoice', 'out_invoice', 'in_refund', 'out_refund'))
        for option in ('partner', 'currency'):
            parser.add_argument('--' + option, type=_positive, required=True)
        for option in ('invoice-date', 'date'):
            parser.add_argument('--' + option, required=True)
        action = parser.add_mutually_exclusive_group(required=True)
        action.add_argument('--post', action='store_true')
        action.add_argument('--draft', action='store_true')
        reference = parser.add_mutually_exclusive_group()
        reference.add_argument('--ref')
        reference.add_argument('--no-ref', action='store_true')
        parser.add_argument('--journal', type=_positive)
        deadline = parser.add_mutually_exclusive_group()
        deadline.add_argument('--due-date')
        deadline.add_argument('--payment-term', type=_positive)
        deadline.add_argument('--due-unknown', action='store_true')
        for option in ('total', 'tax-total', 'untaxed'):
            parser.add_argument('--' + option, type=_number)
        _fields(parser)
    elif kind == 'line':
        parser.add_argument('--name', required=True)
        parser.add_argument('--qty', required=True, type=_number)
        parser.add_argument('--price', required=True, type=_number)
        parser.add_argument('--account', required=True, type=_positive)
        tax = parser.add_mutually_exclusive_group(required=True)
        tax.add_argument('--tax', type=_ids)
        tax.add_argument('--no-tax', action='store_true')
        _fields(parser)
    elif kind == 'match':
        for option in ('bank', 'counterpart', 'account', 'partner'):
            parser.add_argument('--' + option, required=True, type=_positive)
        parser.add_argument('--items', required=True, type=_ids)
        complete = parser.add_mutually_exclusive_group(required=True)
        complete.add_argument('--full', action='store_true')
        complete.add_argument('--partial', action='store_true')
    else:
        raise WorkCommandError('Use invoice/line, record/child, or match commands')
    return parser


def _parse(kind, tokens):
    parser = _parser(kind)
    # argparse ordinarily silently takes the last singleton value. Reject it.
    repeatable = {name for action in parser._actions if isinstance(action, argparse._AppendAction)
                  for name in action.option_strings}
    counts = Counter(token.split('=', 1)[0] for token in tokens if token.startswith('--'))
    if any(count > 1 and option not in repeatable for option, count in counts.items()):
        raise WorkCommandError('Repeated singleton flag; supply one explicit value')
    return parser.parse_args(tokens)


def _put(target, field, value):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', field) or field in target:
        raise WorkCommandError('Select a distinct actual native field; duplicate input refused')
    target[field] = value


def _inputs(args, values=None, expected=None):
    values = {} if values is None else values
    expected = {} if expected is None else expected
    converters = {'text': str, 'number': _number, 'id': _positive, 'boolean': _boolean,
                  'many': lambda value: [[6, 0, [] if value == 'none' else _ids(value)]]}
    for option, convert in converters.items():
        for field, value in getattr(args, option):
            _put(values, field, convert(value))
    for option in ('text', 'number', 'id', 'boolean'):
        for field, value in getattr(args, 'expect_' + option):
            _put(expected, field, converters[option](value))
    for option, target in [('set', values), ('expect', expected)]:
        for field, value in getattr(args, option):
            _put(target, field, {'$literal': value})
    for field in args.clear:
        _put(values, field, {'$clear': True})
    for field, text, line in args.copy_line:
        _put(values, field, {'$source': {'text': text, 'line': _positive(line)}})
    for field, handle in args.copy:
        _put(values, field, {'$source': handle})
    for field, text, line, start, end in args.copy_span:
        if not start.isdecimal() or not end.isdecimal() or int(end) <= int(start):
            raise WorkCommandError('Copy span uses explicit zero-based start and exclusive end')
        _put(values, field, {'$source': {'text': text, 'line': _positive(line), 'start': int(start), 'end': int(end)}})
    for field, text, line, prefix in args.copy_after:
        _put(values, field, {'$source': {'text': text, 'line': _positive(line), 'after': prefix}})
    for field, text, line, prefix, suffix in args.copy_between:
        _put(values, field, {'$source': {'text': text, 'line': _positive(line), 'after': prefix, 'before': suffix}})
    for field, text, line, separator, column in args.copy_column:
        _put(values, field, {'$source': {'text': text, 'line': _positive(line), 'separator': separator, 'column': _positive(column)}})
    for field in args.as_number:
        value = values.get(field)
        if not isinstance(value, dict) or set(value) != {'$source'}:
            raise WorkCommandError('--as-number requires a distinct source-copied field')
        if field in expected:
            raise WorkCommandError('Numeric source copies verify the copied value; omit the separate expectation')
        values[field] = {**value, '$as': 'number'}
    return values, expected


def _sources(args, manifest):
    sources = []
    for source_id in args.source:
        rows = [row for row in manifest if row['source_id'] == source_id]
        if len(rows) != 1 or 'source_path' not in rows[0] or 'sha256' not in rows[0]:
            raise WorkCommandError('Select an actual source ID from the current manifest')
        sources.append({'reference': rows[0]['source_path'], 'sha256': rows[0]['sha256']})
    sources.extend({'reference': reference, 'sha256': checksum} for reference, checksum in args.evidence)
    if not sources or any(not re.fullmatch('[0-9a-f]{64}', s['sha256']) for s in sources):
        raise WorkCommandError('Every command needs source IDs or explicit retained evidence path and SHA-256')
    if len({s['reference'] for s in sources}) != len(sources):
        raise WorkCommandError('Duplicate source reference; select each once')
    return sources


def compile_commands(text, manifest, *, conditions=None):
    """Build ordinary recipe/selection envelopes, with no RPC or accounting math."""
    if not isinstance(text, str) or len(text.encode('utf-8')) > MAX_INPUT_BYTES or '\x00' in text:
        raise WorkCommandError('Command input must be UTF-8 text, at most 4MiB, without NUL')
    recipes, matches, current, invoice_keys = [], [], None, set()
    for lineno, line in enumerate(text.splitlines(), 1):
        try:
            tokens = shlex.split(line, comments=True, posix=True)
            if not tokens:
                continue
            kind = tokens.pop(0)
            args = _parse(kind, tokens)
            if kind not in {'line', 'child'} and args.depends_on:
                for name in args.depends_on:
                    condition = (conditions or {}).get(name)
                    if condition is None:
                        raise WorkCommandError('Unknown dependency ' + name + '; pass --decisions PATH --decisions-sha256 SHA')
                    if not (kind == 'invoice' and args.draft) and condition['state'] != 'supported':
                        raise WorkCommandError('Unresolved dependency ' + name + ': ' + condition['state'] + '. Preserve affected invoice as --draft; continue independent work. ' + condition['reason'])
            if kind in {'line', 'child'}:
                if current is None or current['ids'] is not None:
                    raise WorkCommandError('Child line must follow its explicit create record')
                if kind == 'line':
                    if current['key'] not in invoice_keys:
                        raise WorkCommandError('Use line after invoice; child for other native relations')
                    field, model = 'invoice_line_ids', 'account.move.line'
                    values = {'name': args.name, 'quantity': args.qty, 'price_unit': args.price,
                              'account_id': args.account, 'tax_ids': [[6, 0, args.tax or []]]}
                    reads = ['price_subtotal', 'price_total', *args.read]
                else:
                    field, model, values, reads = args.field, args.model, {}, args.read
                values, expected = _inputs(args, values)
                children = current.setdefault('children', {})
                if field in current['values'] and field not in children:
                    raise WorkCommandError('Child field conflicts with an explicit parent input')
                child = children.setdefault(field, {'model': model, 'expected': [], 'fields': []})
                if child['model'] != model:
                    raise WorkCommandError('Child relation model changed within a record')
                current['values'].setdefault(field, []).append([0, 0, values])
                child['expected'].append(expected)
                child['fields'] = list(dict.fromkeys([*child['fields'], *reads]))
                continue
            if len(recipes) + len(matches) >= 100:
                raise WorkCommandError('At most 100 source-bound commands per batch')
            sources = _sources(args, manifest)
            if kind == 'match':
                current = None
                match = {'key': args.key, 'sources': sources, 'bank_id': args.bank,
                         'counterpart_id': args.counterpart, 'item_ids': args.items,
                         'account_id': args.account, 'partner_id': args.partner, 'require_full': args.full}
                validate_bank_selection(match)
                matches.append(match)
                continue
            if kind == 'invoice':
                values = {'move_type': args.type, 'partner_id': args.partner, 'currency_id': args.currency,
                          'invoice_date': args.invoice_date, 'date': args.date}
                if args.ref is not None:
                    values['ref'] = args.ref
                if args.journal is not None:
                    values['journal_id'] = args.journal
                if args.due_date is not None:
                    values['invoice_date_due'] = args.due_date
                if args.payment_term is not None:
                    values['invoice_payment_term_id'] = args.payment_term
                expected = {'state': 'posted' if args.post else 'draft'}
                for option, field in [('total', 'amount_total'), ('tax_total', 'amount_tax'), ('untaxed', 'amount_untaxed')]:
                    if getattr(args, option) is not None:
                        expected[field] = getattr(args, option)
                values, expected = _inputs(args, values, expected)
                if args.due_unknown and any(values.get(f) for f in ('invoice_date_due', 'invoice_payment_term_id')):
                    raise WorkCommandError('Unknown deadline conflicts with a selected date or payment term')
                if args.no_ref and 'ref' in values:
                    raise WorkCommandError('No-ref conflicts with a selected ref input')
                if 'ref' not in values and not args.no_ref:
                    raise WorkCommandError('Invoice needs its evidenced ref, exact-copy ref selector, or explicit no-ref')
                model, ids, actions = 'account.move', None, ['action_post'] if args.post else []
                reads = ['state', 'amount_untaxed', 'amount_tax', 'amount_total', 'amount_residual', 'payment_state', *args.read]
                invoice_keys.add(args.key)
            else:
                values, expected = _inputs(args)
                model, ids, actions, reads = args.model, None if args.create else args.ids, args.action, args.read
                if args.archive:
                    from .workbench_provenance import archive_path
                    if model != 'eisledger.authority.document' or not args.create or len(args.source) != 1:
                        raise WorkCommandError('--archive selects one --source for an authority document create')
                    source = next(row for row in manifest if row['source_id'] == args.source[0])
                    for field, value in {'archive_path': archive_path(source['source_id'], source['source_path'], args.archive),
                                         'source_sha256': source['sha256']}.items():
                        if field in values and values[field] != value:
                            raise WorkCommandError('--archive conflicts with explicit ' + field)
                        values[field] = value
                    reads = [*reads, 'archive_path', 'source_sha256']
            current = {'key': args.key, 'sources': sources, 'model': model, 'ids': ids,
                       'values': values, 'actions': actions, 'expected': expected, 'fields': reads}
            if kind == 'record' and args.review:
                current['source_review'] = {}
                for group, state, reason in args.review:
                    _put(current['source_review'], group, {'state': state, 'reason': reason})
            recipes.append(current)
        except (ValueError, TypeError) as error:
            raise WorkCommandError(f'Line {lineno}: {error}') from None
    if not recipes and not matches or recipes and matches:
        raise WorkCommandError('Supply one record/invoice batch or one bank-match batch; read invoice receipts before selecting bank IDs')
    if matches:
        for field in ('key', 'bank_id', 'counterpart_id'):
            if len({m[field] for m in matches}) != len(matches):
                raise WorkCommandError('Bank batch needs distinct keys, bank IDs and counterpart IDs')
        return {'matches': matches}
    if any(r['key'] in invoice_keys and not r.get('children', {}).get('invoice_line_ids') for r in recipes):
        raise WorkCommandError('Every invoice needs its explicit source lines')
    # Compile now so every recipe error is known before dispatch.
    from .workbench_record_inputs import has_literals
    if not has_literals(recipes):
        compile_records({'records': recipes})
    return {'records': recipes}


def run_commands(payload, job, workspace, destination, client_factory, copy_sources, *, decisions=None, decisions_sha256=None):
    """Retain exact commands and native envelopes; reuse atomic dispatch/readback."""
    root = private_path(workspace, Path(destination) / 'commands.txt').parent
    root.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    root.mkdir(mode=0o700)  # Exclusive run directory: no overwrite/replay.
    retained = payload[:MAX_INPUT_BYTES + 1]
    with (root / 'commands.txt').open('xb') as stream:
        stream.write(retained)
        stream.flush()
        os.fsync(stream.fileno())
    (root / 'commands.txt').chmod(0o600)
    input_ref = {'path': str((root / 'commands.txt').relative_to(Path(workspace).resolve())),
                 'sha256': hashlib.sha256(retained).hexdigest(), 'complete_input': len(payload) <= MAX_INPUT_BYTES}
    phase, keys = 'local_validation', []
    try:
        if len(payload) > MAX_INPUT_BYTES:
            raise WorkCommandError('Command input exceeds 4MiB')
        try:
            text = payload.decode('utf-8')
        except UnicodeDecodeError:
            raise WorkCommandError('Command input must be UTF-8') from None
        manifest = document_manifest(job, limit=100)['documents']
        # Select IDs beyond the first page without changing their identity.
        after = len(manifest)
        while after:
            rows = document_manifest(job, limit=100, after=after)['documents']
            if not rows:
                break
            manifest.extend(rows)
            after += len(rows)
        conditions = None
        if decisions or decisions_sha256:
            if not decisions or not decisions_sha256:
                raise WorkCommandError('Dependencies require both --decisions and --decisions-sha256')
            from .workbench_decisions import _load
            from .workbench_decision_record import validate_checkpoint
            from .workbench_audit import audit_template
            checkpoint, checkpoint_ref = _load(Path(workspace).resolve(), decisions, decisions_sha256)
            validate_checkpoint(checkpoint, audit_template(job, workspace), job, workspace)
            conditions = checkpoint['decisions'].get('conditions', {})
            save_private(workspace, root / 'dependencies.json', {'checkpoint': checkpoint_ref, 'conditions': conditions})
        plan = compile_commands(text, manifest, conditions=conditions)
        save_private(workspace, root / 'plan.json', plan)
        records = 'records' in plan
        client = None
        from .workbench_record_inputs import has_literals, resolve_literals
        if has_literals(plan):
            def placeholder(value):
                if isinstance(value, dict):
                    if set(value) in ({'$literal'}, {'$clear'}): return False
                    return {k: placeholder(v) for k, v in value.items()}
                if isinstance(value, list): return [placeholder(v) for v in value]
                return value
            bound_sources(validate_operations(copy_sources(compile_records(placeholder(plan)))), workspace)
            phase = 'native_metadata_read'
            client = client_factory()
            plan = resolve_literals(plan, client)
            save_private(workspace, root / 'resolved-plan.json', plan)
        request = (bound_sources(validate_operations(copy_sources(compile_records(plan))), workspace)
                   if records else {'matches': bound_sources(plan['matches'], workspace)})
        keys = [op['key'] for op in (request if records else request['matches'])]
        save_private(workspace, root / 'request.json', {'operations': request} if records else request)
        if records:
            from .workbench_provenance import authority_archives
            from .workbench_audit import _archive
            # Use resolved recipe values, so exact-copy inputs are checked too.
            archive_records = copy_sources(plan)['records']
            selected_archives = authority_archives(archive_records, manifest, Path(workspace).resolve())
            retained_archives = [_archive(Path(workspace).resolve(), target.path, source, target.sha256)
                                 for target, source in selected_archives]
            if retained_archives:
                save_private(workspace, root / 'provenance.json', {'archives': retained_archives})
        phase = 'native_dispatch_outcome_uncertain'
        client = client or client_factory()
        if records:
            result = client.execute_kw(MODEL, 'apply', [request], {})
        else:
            result = match_banks(client, request, workspace,
                lambda index, item: save_private(workspace, root / f'match-{index:03d}.json', item))
        phase = 'native_response_received'
        saved = save_private(workspace, root / 'receipts.json', result)
        if records:
            from .workbench_receipts import saved_apply_brief
            brief = saved_apply_brief(result, request, saved)
        else:
            brief = {'saved': saved, 'items': [{
                'key': item['key'], 'bank_id': item['bank_id'], **{k: v for k, v in item['outcome'].items()
                    if k in {'status', 'owner', 'reason', 'mutation_performed'}}}
                for item in result['items']], 'receipt_states': [
                    {'key': row['key'], 'state': row['state']} for row in result['receipts']]}
        return {'input': input_ref, **brief}
    except Exception as error:
        save_private(workspace, root / 'failure.json', {
            'phase': phase, 'keys': keys, 'input': input_ref, 'error_type': type(error).__name__,
            'ledger_dispatch': 'not_called' if phase == 'local_validation' else 'metadata_only' if phase == 'native_metadata_read' else 'inspect_native_receipts_and_status',
            'retried': False})
        if phase in {'local_validation', 'native_metadata_read'}:
            failure = WorkCommandError(str(error))
            failure.ledger_dispatch = 'metadata_only' if phase == 'native_metadata_read' else 'not_called'
            if hasattr(error, 'recovery_argv'):
                failure.recovery_argv = error.recovery_argv
            raise failure from None
        raise
