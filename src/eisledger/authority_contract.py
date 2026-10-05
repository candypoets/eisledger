"""Read the shipped native evidence input declarations; no Odoo import or RPC."""
import ast
from pathlib import Path


def input_contract():
    path = Path(__file__).resolve().parents[2] / 'odoo_addons/eisledger_authority_evidence/models/authority_document.py'
    wanted = {'AuthorityDocument': {'_INGEST_FIELDS', '_INGEST_REQUIRED_FIELDS'},
              'AuthorityFact': {'_INGEST_FIELDS', '_VALUE_FIELD_BY_TYPE'}}
    selected = {}
    for node in ast.parse(path.read_text()).body:
        if not isinstance(node, ast.ClassDef) or node.name not in wanted:
            continue
        for assignment in node.body:
            if isinstance(assignment, ast.Assign):
                for target in assignment.targets:
                    if isinstance(target, ast.Name) and target.id in wanted[node.name]:
                        selected[(node.name, target.id)] = ast.literal_eval(assignment.value)
    # Missing declarations remain an explicit discovery gap, not fabricated input.
    return {'source': 'shipped native ingestion declarations; consumer bindings require evidence-contract',
        'document_required': sorted(selected[('AuthorityDocument', '_INGEST_REQUIRED_FIELDS')]),
        'document_accepted': sorted(selected[('AuthorityDocument', '_INGEST_FIELDS')] | {'facts', 'employee_ids'}),
        'fact_accepted': sorted(selected[('AuthorityFact', '_INGEST_FIELDS')]),
        'fact_value_fields': selected[('AuthorityFact', '_VALUE_FIELD_BY_TYPE')],
        'fact_required': 'fact_key and the source-stated typed value field; value_type defaults to text in native Odoo. Preserve optional unit, effective periods, employee and source_locator when evidenced.',
        'name_default': 'Native ingest uses supplied source_filename when name is omitted; this copies provenance, not a new accounting fact.'}
