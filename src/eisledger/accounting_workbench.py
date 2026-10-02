"""Source selection and artifact delivery for the ordinary tenant Odoo workbench."""
from __future__ import annotations
import hashlib
import json
import os
import importlib.util
from pathlib import Path

MODEL = 'eisledger.accounting.workbench'


def transport_contract():
    """Use the same pure transport contract before dispatch and inside Odoo."""
    path = Path(__file__).resolve().parents[2] / 'odoo_addons/l10n_lu_ecdf_base/services/workbench.py'
    spec = importlib.util.spec_from_file_location('eisledger_workbench_contract', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_operations(operations):
    return transport_contract().validate_operations(operations)


def selection_diagnostics(container, parent_pointer, budget=768):
    """Immediate actual JSON paths only: no values, aliases or recursive subtree.

    The caller reserves space for its unchanged error prefix; even hostile key
    sizes cannot enlarge the diagnostic or cause an oversized name to be echoed.
    """
    kind = ('object' if isinstance(container, dict) else 'array' if isinstance(container, list)
            else 'null' if container is None else 'boolean' if isinstance(container, bool)
            else 'string' if isinstance(container, str) else 'number')
    omitted = len(json.dumps(parent_pointer, ensure_ascii=True).encode()) > 256
    result = {'parent_pointer': None if omitted else parent_pointer,
              'container_type': kind, 'available_child_pointers': [], 'truncated': omitted}
    if omitted:
        result['parent_pointer_omitted'] = True
    if isinstance(container, dict):
        result['key_count'] = len(container)
        children = iter(container)
    elif isinstance(container, list):
        result['array_length'] = len(container)
        children = (str(index) for index in range(min(20, len(container))))
    else:
        children = iter(())
    count = len(container) if isinstance(container, (dict, list)) else 0
    for index, key in enumerate(children):
        if index >= 20:
            result['truncated'] = True
            break
        if omitted or not isinstance(key, str) or len(key) > 256 or len(json.dumps(key, ensure_ascii=True).encode()) > 256:
            result['truncated'] = True
            continue
        pointer = parent_pointer + '/' + key.replace('~', '~0').replace('/', '~1')
        result['available_child_pointers'].append(pointer)
        if len(json.dumps(result, ensure_ascii=True, separators=(',', ':')).encode()) > budget:
            result['available_child_pointers'].pop()
            result['truncated'] = True
            break
    if count > len(result['available_child_pointers']):
        result['truncated'] = True
    return result


def selection_error(prefix, container, parent_pointer, requested_pointer=None):
    """Bound the complete error to 1KiB, including input pointer text."""
    if requested_pointer is not None:
        displayed = json.dumps(requested_pointer, ensure_ascii=True)[1:-1]
        prefix += (displayed if len(displayed.encode()) <= 128 else '[oversized pointer omitted]')
    separator = '; diagnostics='
    diagnostics = selection_diagnostics(container, parent_pointer,
        1024 - len((prefix + separator).encode()))
    return ValueError(prefix + separator + json.dumps(diagnostics, ensure_ascii=True, separators=(',', ':')))


def select_fields(value, pointers):
    """RFC 6901 exact field projection; missing fields never silently disappear."""
    if not pointers:
        return value
    selected = {}
    for pointer in pointers:
        if not isinstance(pointer, str) or (pointer and not pointer.startswith('/')):
            raise ValueError('Fields must be JSON Pointers')
        child, resolved = value, []
        for encoded in pointer.split('/')[1:] if pointer else []:
            token = encoded.replace('~1', '/').replace('~0', '~')
            try:
                if isinstance(child, list):
                    # Impossible large indices stay a missing field, not int-parser errors.
                    if not token.isascii() or not token.isdigit() or len(token) > 19:
                        raise IndexError
                    index = int(token)
                    next_child, actual_token = child[index], str(index)
                else:
                    next_child, actual_token = child[token], token
            except (KeyError, IndexError, TypeError):
                parent = ''.join('/' + item.replace('~', '~0').replace('/', '~1') for item in resolved)
                raise selection_error('Selected field is absent: ', child, parent, pointer) from None
            child = next_child
            resolved.append(actual_token)
        selected[pointer] = child
    return selected


def bound_sources(operations, workspace):
    """Verify all retained bytes before the first accounting RPC; no path escapes."""
    checked = {}
    root = Path(workspace).resolve()
    if not isinstance(operations, list) or not 1 <= len(operations) <= 100:
        raise ValueError('Supply 1 to 100 source-bound operations')
    for operation in operations:
        if not isinstance(operation, dict) or not operation.get('sources'):
            raise ValueError('Each operation needs retained sources')
        for source in operation['sources']:
            reference = source.get('reference')
            expected = source.get('sha256')
            if not isinstance(reference, str) or not isinstance(expected, str):
                raise ValueError('Source reference and SHA-256 required')
            path = (root / reference).resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Source must be retained inside this tenant workspace')
            if path not in checked:
                hasher = hashlib.sha256()
                with path.open('rb') as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        hasher.update(block)
                checked[path] = hasher.hexdigest()
            if checked[path] != expected:
                raise ValueError('Retained source SHA-256 mismatch; no accounting RPC made')
    return operations


def document_manifest(job, limit=20, after=0):
    path = Path(job) / 'document-extraction.json'
    if not path.exists():
        return {'documents': [], 'has_more': False, 'next_after': after}
    value = json.loads(path.read_text())
    sources = value.get('attachments', [])
    names = ('source_path', 'sha256', 'status', 'warnings', 'embedded_text_path',
             'page_count', 'filename', 'detected_content_type')
    rows = [{'source_id': index + 1, **{key: row[key] for key in names if key in row},
             'prepared_images': len(row.get('page_images', [])),
             'deferred_images': len(row.get('deferred_image_paths', [])),
             'ocr_channels': len(row.get('ocr_text_paths', []))}
            for index, row in enumerate(sources) if index >= after][:limit]
    return {'documents': rows, 'has_more': len(sources) > after + limit,
            'next_after': after + len(rows), 'manifest_path': str(path)}


def _save_native_json(client, version, field, destination, expected=None):
    rows = client.execute_kw('ecdf.filing.version', 'read', [[version], [field]], {})
    if len(rows) != 1 or rows[0]['id'] != version or not isinstance(rows[0].get(field), str):
        raise ValueError('Native artifact readback missing')
    payload = rows[0][field].encode('utf-8')
    json.loads(payload)
    checksum = hashlib.sha256(payload).hexdigest()
    if expected is not None and checksum != expected:
        raise ValueError('Native JSON artifact hash mismatch')
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return {'path': str(destination), 'bytes': len(payload), 'sha256': checksum,
            'odoo_model': 'ecdf.filing.version', 'odoo_id': version}


def fiscal_folder(report):
    """Format native fiscal boundaries; do not reconstruct company periods."""
    from datetime import date
    native=report.get('financial_year',{})
    try:
        start,end=(date.fromisoformat(native[field]) for field in ('date_from','date_to'))
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError('Native financial-year projection missing; inspect installed workbench version') from exc
    if start>end:
        raise ValueError('Native financial-year boundaries conflict')
    return str(start.year) if start.year==end.year else str(start.year)+'-'+str(end.year)


def deliver_settlement(client, result, workspace):
    from .odoo_cli import export_xml, export_pdf
    root = Path(workspace).resolve()
    for report in result['reports']:
        if not report.get('version_id'):
            continue
        if not report.get('financial_year'):
            if report['kind'] == 'annual_vat':
                raise ValueError('Native annual VAT calendar-year projection missing')
            # Compatibility with the previous native workbench. Read actual
            # report dates/company, then select a native annual scope; never
            # infer a fiscal year in the worker.
            native = client.execute_kw(report['model'], 'read', [[report['record_id']],
                ['company_id', 'period_start', 'period_end']], {})
            if len(native) != 1 or native[0]['id'] != report['record_id'] or any(
                    native[0][field] != report['scope'][field] for field in ('period_start', 'period_end')):
                raise ValueError('Native report scope readback changed before delivery')
            row = native[0]
            if report['kind'] == 'year_end':
                report['financial_year'] = {'date_from': row['period_start'], 'date_to': row['period_end']}
            else:
                annual = client.execute_kw('lu.annual.accounts', 'search_read', [[
                    ['company_id', '=', row['company_id'][0]], ['period_start', '<=', row['period_end']],
                    ['period_end', '>=', row['period_end']]]], {'fields': ['period_start', 'period_end'], 'limit': 2})
                if len(annual) != 1:
                    raise ValueError('Native financial-year projection missing or ambiguous; inspect installed workbench version')
                report['financial_year'] = {'date_from': annual[0]['period_start'], 'date_to': annual[0]['period_end']}
        version = report['version_id']
        category = 'vat_tva' if report['kind'] in {'vat', 'annual_vat'} else 'annual_accounts'
        folder = root / 'reports' / category / fiscal_folder(report) / ('native-v' + str(version))
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not folder.resolve().is_relative_to(root):
            raise ValueError('Artifact destination escaped tenant workspace')
        exported = []
        targets = [('xml', report['artifacts']['xml_sha256']), ('pdf', report['artifacts']['pdf_sha256']),
                   ('snapshot_json', report['artifacts']['snapshot_sha256']), ('validation_report', None)]
        if report['kind'] == 'annual_vat':
            if report.get('readiness') == 'draft_generated_requires_review' and not all(
                    expected for kind, expected in targets if kind != 'validation_report'):
                raise ValueError('Native annual VAT generated version lacks required artifacts')
            # A blocked native PDF generator can leave a supported immutable
            # XML/snapshot. Deliver those without manufacturing a PDF/readiness.
            targets = [(kind, expected) for kind, expected in targets
                       if expected or kind == 'validation_report']
        if category == 'annual_accounts':
            rows = client.execute_kw('ecdf.filing.version', 'read', [[version], ['annual_statement_pdfs']], {})
            if len(rows) != 1 or rows[0]['id'] != version:
                raise ValueError('Annual native statement readback missing')
            cache = rows[0]['annual_statement_pdfs']
            targets += [(section, cache[section]['sha256']) for section in ('pcn', 'balance', 'pnl')]
        for kind, expected in targets:
            destination = folder / (kind + ('.xml' if kind == 'xml' else '.json' if kind in {'snapshot_json', 'validation_report'} else '.pdf'))
            if destination.exists():
                # Fixed-point delivery never overwrites an existing artifact.
                actual = hashlib.sha256(destination.read_bytes()).hexdigest()
                if expected is None:
                    rows = client.execute_kw('ecdf.filing.version', 'read', [[version], [kind]], {})
                    expected = hashlib.sha256(rows[0][kind].encode()).hexdigest()
                if actual != expected or destination.is_symlink():
                    raise ValueError('Previously delivered native artifact has changed')
                receipt = {'path': str(destination), 'sha256': actual, 'odoo_id': version,
                           'odoo_model': 'ecdf.filing.version', 'reused': True}
            elif kind == 'xml':
                receipt = export_xml(client, version, destination)
            elif kind in {'pdf', 'pcn', 'balance', 'pnl'}:
                receipt = export_pdf(client, version, destination, None if kind == 'pdf' else kind)
            else:
                receipt = _save_native_json(client, version, kind, destination, expected)
            exported.append(receipt)
        report['delivered_artifacts'] = exported
    return result
