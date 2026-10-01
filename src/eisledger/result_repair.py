"""Bounded structural repair, with no runtime, tools, network or ledger access.

Only unresolved, artifact-free aggregate quarterly assessments can be expanded.
This never repairs accounting facts, readiness, money, references or client prose.
"""
import calendar
import copy
from datetime import date


def split_unresolved_quarters(candidate):
    repaired = copy.deepcopy(candidate)
    rows = repaired.get('filing_preparations', [])
    if not isinstance(rows, list) or len(rows) > 100:
        raise ValueError('No safe structural repair available')
    output = []; changes = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError('No safe structural repair available')
        if row.get('period_basis') != 'calendar_quarter':
            output.append(row); continue
        try:
            start = date.fromisoformat(row['date_from'])
            end = date.fromisoformat(row['date_to'])
        except (ValueError, TypeError, KeyError):
            output.append(row); continue
        months = (end.year - start.year) * 12 + end.month - start.month + 1
        if months == 3:
            output.append(row); continue
        if (months not in (6, 9, 12) or start.day != 1 or start.month not in (1, 4, 7, 10)
                or end.day != calendar.monthrange(end.year, end.month)[1]
                or row.get('kind') != 'tva_periodic' or row.get('state') != 'needs_input'
                or row.get('purpose') == 'correction' or row.get('correction_reference')
                or row.get('artifacts') or row.get('external_evidence')
                or not row.get('blockers') or len(row.get('assessment', '')) > 3500):
            raise ValueError('No safe structural repair available')
        periods = []
        for offset in range(0, months, 3):
            ordinal = start.year * 12 + start.month - 1 + offset
            year, month0 = divmod(ordinal, 12); month = month0 + 1
            first = date(year, month, 1)
            last = date(year, month + 2, calendar.monthrange(year, month + 2)[1])
            item = copy.deepcopy(row)
            item.update(date_from=str(first), date_to=str(last),
                        scope=row['scope'][:75] + f'_{year}_Q{month0 // 3 + 1}')
            item['assessment'] = (f'Unresolved aggregate assessment originally covered {start} through {end}. '
                                  'Split structurally; individual quarter completeness has not been established. '
                                  + row['assessment'])
            # Aggregate passed checks do not establish individual readiness.
            for check in item.get('checks', []):
                if check.get('status') == 'passed':
                    check['status'] = 'unknown'
            output.append(item); periods.append([str(first), str(last)])
        changes.append({'index': index, 'operation': 'split_unresolved_quarters', 'periods': periods})
    if not changes or len(output) > 100:
        raise ValueError('No safe structural repair available')
    repaired['filing_preparations'] = output
    return repaired, changes
