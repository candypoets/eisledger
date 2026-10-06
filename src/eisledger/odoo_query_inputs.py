"""Literal native read selectors; no field inference or accounting decisions."""
from decimal import Decimal
import csv
import io
import json
import math
import re


OPERATORS = {'=', '!=', '>', '>=', '<', '<=', '=?', 'like', 'not like',
             'ilike', 'not ilike', '=like', '=ilike', 'in', 'not in',
             'child_of', 'parent_of'}


def native_filters(selectors):
    """Compile explicit FIELD OP TYPE:VALUE triples to an implicit-AND domain.

    Prefixes prevent numeric identifiers or the word 'false' being silently
    retyped. Complex native domains continue to use the ordinary JSON interface.
    """
    result = []
    for field, operator, literal in selectors or []:
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*', field):
            raise ValueError('Filter requires an actual native field name or dotted relation path')
        if operator not in OPERATORS:
            raise ValueError('Unknown filter operator; use the documented native operators or an explicit JSON domain')
        kind, separator, value = literal.partition(':')
        if not separator or kind not in {'text', 'texts', 'int', 'number', 'bool', 'ids'}:
            raise ValueError('Filter value requires text:, texts:, int:, number:, bool: or ids:; no implicit type conversion')
        if kind == 'text':
            parsed = value
        elif kind == 'texts':
            try:
                rows = list(csv.reader(io.StringIO(value), strict=True))
            except csv.Error:
                raise ValueError('Text-list filter requires one CSV row of exact strings') from None
            if len(rows) != 1 or not 1 <= len(rows[0]) <= 100 or any(not s for s in rows[0]):
                raise ValueError('Text-list filter requires 1..100 nonempty comma-separated strings; quote embedded commas with CSV quotes')
            parsed = rows[0]
            if operator not in {'in', 'not in'}:
                raise ValueError('Text-list filters require in or not in')
        elif kind == 'bool':
            if value not in {'true', 'false'}:
                raise ValueError('Boolean filter requires bool:true or bool:false')
            parsed = value == 'true'
        elif kind == 'int':
            if not re.fullmatch(r'-?(?:0|[1-9][0-9]*)', value):
                raise ValueError('Integer filter requires int: followed by an integer literal')
            parsed = int(value)
        elif kind == 'ids':
            items = value.split(',')
            if not 1 <= len(items) <= 100 or any(not re.fullmatch(r'[1-9][0-9]*', item) for item in items):
                raise ValueError('IDs filter requires 1..100 positive native IDs, comma-separated')
            parsed = [int(item) for item in items]
            if len(set(parsed)) != len(parsed):
                raise ValueError('IDs filter requires distinct native IDs')
        else:
            try:
                parsed = json.loads(value)
                exact = Decimal(value)
            except (ValueError, ArithmeticError):
                raise ValueError('Numeric filter requires a finite numeric literal; no formulas') from None
            if (type(parsed) not in {int, float} or not exact.is_finite()
                    or type(parsed) is float and not math.isfinite(parsed)
                    or Decimal(str(parsed)) != exact):
                raise ValueError('Numeric filter must retain the exact finite literal in native JSON')
        if operator in {'in', 'not in'} and kind not in {'ids', 'texts'}:
            raise ValueError('Membership filters require ids:17,18 or texts:FR,DE,IE; no implicit scalar-to-list conversion')
        if kind == 'ids' and operator not in {'in', 'not in', 'child_of', 'parent_of'}:
            raise ValueError('IDs lists require in, not in, child_of or parent_of')
        result.append([field, operator, parsed])
    return result
