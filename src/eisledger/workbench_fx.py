"""FX transport only. Native Odoo owns rates, conversion and revaluation."""
from datetime import date
import re
from .workbench_artifacts import private_path, save_private


def run_fx(args, workspace, client_factory):
    if args.company_id <= 0:
        raise ValueError('FX requires a positive tenant company ID')
    if args.save and private_path(workspace, args.save).exists():
        raise FileExistsError('FX destination exists; reuse retained evidence or select a new path')
    if args.action == 'revalue':
        if (not args.move_ids or len(args.move_ids) > 100 or
                any(i <= 0 for i in args.move_ids) or len(set(args.move_ids)) != len(args.move_ids)):
            raise ValueError('FX revalue requires 1..100 distinct positive draft invoice IDs')
        if any((args.currency, args.fx_date, args.date_to, args.request_key)):
            raise ValueError('FX revalue selects moves, not acquisition requirements')
        method, values = 'revalue_drafts', [args.company_id, args.move_ids]
    else:
        if args.move_ids or not re.fullmatch('[A-Z]{3}', args.currency or ''):
            raise ValueError('FX coverage/acquisition requires a three-letter currency and dates, not move IDs')
        try:
            start = date.fromisoformat(args.fx_date)
            end = date.fromisoformat(args.date_to or args.fx_date)
        except (TypeError, ValueError):
            raise ValueError('FX dates must be YYYY-MM-DD') from None
        if start > end:
            raise ValueError('FX date range is reversed')
        requested = [{'currency': args.currency, 'date_from': start.isoformat(), 'date_to': end.isoformat()}]
        if args.action in {'acquire', 'status'}:
            if not args.request_key or len(args.request_key) > 200:
                raise ValueError('FX acquire/status requires the same durable --request-key (1..200 characters)')
            method = 'acquire' if args.action == 'acquire' else 'acquisition_status'
            values = [args.company_id, requested, args.request_key]
        else:
            if args.request_key:
                raise ValueError('FX coverage takes no acquisition key')
            method, values = 'inspect_coverage', [args.company_id, requested]
    result = client_factory().execute_kw('eisledger.currency.rates', method, values)
    if args.save:
        result = {**result, 'saved': save_private(workspace, args.save, result)}
    return result
