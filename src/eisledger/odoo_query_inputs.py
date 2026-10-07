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


TYPED_KINDS = ('text', 'texts', 'int', 'number', 'bool', 'ids')


def split_where(rows):
    """Separate typed --where triples from untyped ones typed later by native metadata.

    Accepts FIELD OP VALUE as separate arguments or one quoted 'FIELD OP VALUE'
    argument, including multi-word operators such as 'not ilike'. The operator is
    always kept exactly; only the value's type comes from the field definition.
    """
    typed, untyped = [], []
    for row in rows or []:
        if len(row) == 1:
            parts = row[0].strip().split(None, 1)
            if len(parts) != 2:
                raise ValueError("Use --where FIELD OP VALUE, e.g. --where code =like '61%'")
            field, rest = parts
            operator = next((op for op in sorted(OPERATORS, key=len, reverse=True)
                             if rest.startswith(op + ' ')), None)
            if operator is None:
                raise ValueError('Unknown filter operator; use one of: ' + ', '.join(sorted(OPERATORS)))
            value = rest[len(operator):].strip()
        elif len(row) >= 3:
            field, operator, value = row[0], ' '.join(row[1:-1]), row[-1]
        else:
            raise ValueError("Use --where FIELD OP VALUE, e.g. --where code =like '61%'")
        if operator not in OPERATORS:
            raise ValueError('Unknown filter operator; use one of: ' + ', '.join(sorted(OPERATORS)))
        kind = value.partition(':')[0]
        if ':' in value and kind in TYPED_KINDS:
            typed.append((field, operator, value))
            continue
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', field):
            raise ValueError('Dotted relation filters need a typed value, e.g. --where partner_id.name ilike text:Acme')
        if operator in {'child_of', 'parent_of'}:
            raise ValueError('child_of/parent_of need typed IDs, e.g. --where id child_of ids:17')
        values = [item for item in value.split(',')] if operator in {'in', 'not in'} else [value]
        if not value or any(item == '' for item in values):
            raise ValueError('Filter value is empty; use --unset FIELD for absent values')
        untyped.append((field, operator, values))
    return typed, untyped


# One contract supplies parser flags, validation and public help.
SIMPLE_FILTERS = {
    'eq': ('=', 2), 'ne': ('!=', 2), 'gt': ('>', 2), 'ge': ('>=', 2),
    'lt': ('<', 2), 'le': ('<=', 2), 'in': ('in', '+'), 'not-in': ('not in', '+'),
    'like': ('ilike', 2), 'unset': ('=', 1),
}


def simple_selectors(namespace):
    result = []
    for flag, (operator, _) in SIMPLE_FILTERS.items():
        for row in getattr(namespace, 'filter_' + flag.replace('-', '_'), None) or []:
            field, *values = row
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', field):
                raise ValueError('Simple filters require a direct native field; dotted paths use --where or a native domain')
            if flag != 'unset' and not 1 <= len(values) <= 100:
                raise ValueError('Filter --' + flag + ' requires FIELD and 1..100 literal values')
            result.append((field, operator, None if flag == 'unset' else values))
    return result


def metadata_filters(selectors, metadata):
    """Literal conversion using native types, never values guessed from spelling."""
    from datetime import date, datetime
    result = []
    for field, operator, values in selectors:
        if field not in metadata:
            raise ValueError('Unknown native filter field: ' + field)
        info = metadata[field]
        kind = info.get('type')
        if values is None:
            if kind not in {'char', 'text', 'html', 'selection', 'boolean', 'many2one', 'date', 'datetime'}:
                raise ValueError('--unset is unsupported for native field ' + field)
            result.append([field, '=', False])
            continue
        if operator == 'ilike' and kind not in {'char', 'text', 'html', 'selection'}:
            raise ValueError('--like requires a native text field: ' + field)
        parsed = []
        for value in values:
            if kind in {'char', 'text', 'html'}:
                literal = value
            elif kind == 'selection':
                choices = info.get('selection')
                if not isinstance(choices, list) or not all(isinstance(c, (list, tuple)) and len(c) == 2 for c in choices):
                    raise ValueError('Native selection choices unavailable: ' + field)
                if value not in [c[0] for c in choices]:
                    raise ValueError('Unknown native selection value for ' + field + '; inspect fields MODEL ' + field)
                literal = value
            elif kind in {'integer', 'many2one', 'many2many', 'one2many'}:
                literal = native_filters([[field, '=', 'int:' + value]])[0][2]
                if (field == 'id' or kind != 'integer') and literal <= 0:
                    raise ValueError('Native relation/record IDs must be positive; use --unset for absent values')
            elif kind in {'float', 'monetary'}:
                literal = native_filters([[field, '=', 'number:' + value]])[0][2]
            elif kind == 'boolean':
                literal = native_filters([[field, '=', 'bool:' + value]])[0][2]
            elif kind in {'date', 'datetime'}:
                try:
                    day = date.fromisoformat(value) if kind == 'date' else datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
                    canonical = day.isoformat() if kind == 'date' else day.strftime('%Y-%m-%d %H:%M:%S')
                    if canonical != value: raise ValueError()
                except ValueError:
                    raise ValueError('Use native ISO date or UTC YYYY-MM-DD HH:MM:SS for ' + field) from None
                literal = value
            else:
                raise ValueError('Unsupported simple-filter native type for ' + field + '; use an explicit --where or native domain')
            parsed.append(literal)
        if operator not in {'=', '!=', 'in', 'not in'} and kind in {'boolean', 'many2one', 'many2many', 'one2many', 'selection'}:
            raise ValueError('This operator requires a native scalar ordered/text field: ' + field)
        result.append([field, operator, parsed if operator in {'in', 'not in'} else parsed[0]])
    return result


def recover_untyped_filters(argv):
    """Executable equivalent for legacy untyped triples; never change an operator.

    Only direct fields and scalar operators with an exact simple equivalent can
    be translated. Native typed/dotted/complex filters keep their original form.
    """
    replacements = {'=': '--eq', '!=': '--ne', '>': '--gt', '>=': '--ge',
                    '<': '--lt', '<=': '--le', 'ilike': '--like'}
    result = ['eisledger-odoo']; changed = False; i = 0
    while i < len(argv):
        if argv[i] == '--where' and i + 3 < len(argv):
            field, operator, literal = argv[i + 1:i + 4]
            if (re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', field) and operator in replacements
                    and ':' not in literal and not literal.startswith('-')):
                result.extend([replacements[operator], field, literal])
                changed = True; i += 4; continue
        result.append(argv[i]); i += 1
    return result if changed else None
