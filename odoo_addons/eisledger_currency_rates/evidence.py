"""Source validation and publication calendar only. No exchange calculations.

ECB rates are published on TARGET business days. Require the exact expected
publication, never an arbitrary old rate or Odoo's implicit 1:1 fallback.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import re
from xml.etree import ElementTree
from dateutil.easter import easter

ECB_URL = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml'
MAX_BYTES = 16 * 1024 * 1024


def publication_day(day):
    while True:
        holidays = {(1, 1), (5, 1), (12, 25), (12, 26)}
        sunday = easter(day.year)
        if (day.weekday() < 5 and (day.month, day.day) not in holidays
                and day not in (sunday - timedelta(days=2), sunday + timedelta(days=1))):
            return day
        day -= timedelta(days=1)


def requirements(rows, today=None):
    today = today or date.today()
    if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
        raise ValueError('currency_requirements_invalid')
    result = set()
    for row in rows:
        currency = row.get('currency', '')
        if not re.fullmatch('[A-Z]{3}', currency):
            raise ValueError('currency_code_invalid')
        start = date.fromisoformat(row['date_from'])
        end = date.fromisoformat(row.get('date_to', row['date_from']))
        if start > end or end > today or start < date(2000, 1, 1) or (end-start).days > 731:
            raise ValueError('historical_currency_range_invalid')
        while start <= end:
            result.add((currency, start.isoformat(), publication_day(start).isoformat()))
            start += timedelta(days=1)
    if len(result) > 12000:
        raise ValueError('currency_coverage_budget_exceeded')
    return sorted(result)


def parse_download(raw, expected_sha=None):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise ValueError('currency_download_size_invalid')
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha and digest != expected_sha:
        raise ValueError('currency_download_hash_mismatch')
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('currency_download_entities_forbidden')
    root = ElementTree.fromstring(raw)
    if root.tag != '{http://www.gesmes.org/xml/2002-08-01}Envelope':
        raise ValueError('currency_download_envelope_invalid')
    namespace = '{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}'
    result = {}
    for cube in root.findall(f'.//{namespace}Cube[@time]'):
        day = date.fromisoformat(cube.attrib['time']).isoformat()
        if day in result:
            raise ValueError('currency_download_duplicate_day')
        rates = {}
        for entry in cube:
            currency, literal = entry.get('currency', ''), entry.get('rate', '')
            if not re.fullmatch('[A-Z]{3}', currency) or currency in rates or currency == 'EUR':
                raise ValueError('currency_download_duplicate_or_invalid_currency')
            # ECB uses plain decimal literals. Bound their representation before
            # OCA converts to a native float; finite Decimal alone permits a
            # malicious exponent that would overflow/underflow native rates.
            if len(literal) > 64 or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', literal):
                raise ValueError('currency_download_invalid_rate')
            try:
                number = Decimal(literal)
                if not number.is_finite() or number <= 0:
                    raise ValueError('currency_download_invalid_rate')
            except InvalidOperation as exc:
                raise ValueError('currency_download_invalid_rate') from exc
            rates[currency] = literal  # Preserve source literal, never invert here.
        if not rates:
            raise ValueError('currency_download_empty_day')
        result[day] = rates
    if not result:
        raise ValueError('currency_download_empty')
    return digest, result
