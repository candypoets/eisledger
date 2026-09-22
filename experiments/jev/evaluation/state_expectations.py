"""Evaluator-only comparisons. Never imported by accounting/model execution.

Expected numeric values are compared directly; no accounting is calculated here.
Authoring-database IDs and sequence numbers are deliberately not used for identity.
"""
from decimal import Decimal, InvalidOperation
from datetime import date
import json
import re
from pathlib import Path
import sys
import hashlib


def scalar(value):
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return value


def relation_name(value):
    return value[1] if isinstance(value, list) and len(value) == 2 else value


def canonical_date(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{1,2}-\d{1,2}',value):return value
    try:return date(*map(int,value.split('-'))).isoformat()
    except ValueError:return value


def account_key(alias,currency,period):
    return json.dumps([alias,currency,period])


def source_account_map(directory):
    """Evaluator-only binding from pack filenames to their actual source headers.

    No account prefix, number, transaction amount or expected answer is invented.
    Ambiguous aliases remain unbound. Frozen extraction hashes are checked.
    """
    return account_map_from_documents(doc for path in directory.glob('stage-*-inputs.json')
                                      for doc in json.loads(path.read_text())['documents'])


def account_map_from_documents(documents):
    candidates={}
    for doc in documents:
        name=re.fullmatch(r'bank-(.+)-(\d{4}-\d{2})\.pdf',Path(doc['path']).name)
        if not name:continue
        if hashlib.sha256(doc['text'].encode()).hexdigest()!=doc['textSha256']:
            raise ValueError('Frozen bank extraction hash mismatch')
        headers=re.findall(r'^Account:\s*([^\n|]+?)\s*\|\s*Currency:\s*([A-Z]{3})\s*$',doc['text'],re.M)
        if len(headers)!=1:continue
        number,currency=headers[0]
        kind='cash' if re.match(r'\s*CASHBOOK\b',doc['text'],re.I) else 'bank'
        key=account_key(name[1],currency,name[2]);values=candidates.setdefault(key,{})
        values.setdefault((number.strip(),kind),set()).add(doc['sha256'])
    return {key:{'accountNumber':next(iter(values))[0], 'journalType':next(iter(values))[1], 'sourceHashes':sorted(next(iter(values.values())))}
            for key,values in candidates.items() if len(values)==1}


def movement_account(row):
    return row.get('journal_name') if row.get('journal_type')=='cash' else row.get('bank_account_number')


def evaluate(expected, snapshot, account_map=None):
    if snapshot.get('scope') != 'complete_tenant_snapshot':
        raise ValueError('Complete tenant snapshot required; truncated queries cannot prove absence')
    results = []
    def record(group, identity, candidates, fields):
        if len(candidates) != 1:
            results.append(dict(group=group, identity=identity, status='missing' if not candidates else 'duplicate', matches=len(candidates)))
            return
        row = candidates[0]
        date_fields={'date','invoice_date','invoice_date_due','date_from','date_to'}
        mismatch = {key: {'expected': value, 'actual': row.get(key)} for key, value in fields.items()
                    if (canonical_date(row.get(key)) != canonical_date(value) if key in date_fields else scalar(row.get(key)) != scalar(value))}
        results.append(dict(group=group, identity=identity, status='mismatch' if mismatch else 'matched', mismatch=mismatch, observedId=row['id']))
    moves = snapshot.get('invoices', [])
    for key, expectation in expected.get('invoices', {}).items():
        source = expectation['source']
        candidates = [m for m in moves if m['ref'] == source['id']]
        # Partner and document type are checked, not used to hide wrong-entity rows.
        fields = {k: expectation[k] for k in ('amount_untaxed', 'amount_tax', 'amount_total')}
        fields.update(invoice_date=source['date'], invoice_date_due=source['due'],
                      partner_name=source['partner'], currency_name=source['currency'], state='posted')
        move_types={'sale':'out_invoice','purchase':'in_invoice','sale_credit':'out_refund','purchase_credit':'in_refund'}
        if source.get('kind') in move_types:
            fields['move_type']=move_types[source['kind']]
            if source.get('pos') and source['kind']=='sale' and len(candidates)==1 and candidates[0].get('move_type') in ['out_receipt','out_invoice']:
                fields['move_type']=candidates[0]['move_type']
        record('invoice', key, candidates, fields)
    identity_checks=[]
    for item in expected.get('bank', []):
        candidates = [r for r in snapshot.get('bank', []) if r['payment_ref'] == item['reference'] and canonical_date(r['date']) == canonical_date(item['date']) and r['currency_name'] == item['currency']]
        fields={'amount':item['amount']}
        binding=(account_map or {}).get(account_key(item.get('account'),item['currency'],str(canonical_date(item['date']))[:7]))
        if binding:
            scoped=[r for r in candidates if movement_account(r)==binding['accountNumber']]
            if scoped:candidates=scoped
            elif len(candidates)>1:candidates=[]
            if len(candidates)==1 and movement_account(candidates[0]):
                fields['journal_name' if candidates[0].get('journal_type')=='cash' else 'bank_account_number']=binding['accountNumber']
                if binding.get('journalType'):fields['journal_type']=binding['journalType']
                identity_checks.append({'identity':item['id'],'status':'verified' if movement_account(candidates[0])==binding['accountNumber'] and (not binding.get('journalType') or candidates[0].get('journal_type')==binding['journalType']) else 'mismatch'})
            else:identity_checks.append({'identity':item['id'],'status':'unverified'})
        else:identity_checks.append({'identity':item['id'],'status':'source_account_alias_unbound'})
        record('bank', item['id'], candidates, fields)
    for item in expected.get('payroll_periods', []):
        candidates = [r for r in snapshot.get('payroll', []) if r['employee_name'] == item['employee'] and r['date_from'] == item['date_from'] and r['date_to'] == item['date_to']]
        record('payroll_period_exists', json.dumps(item, sort_keys=True), candidates, {})
    # Named semantic checks lack executable assertions in this file. Do not pass
    # them from record existence, matching amounts, or an absence of RPC errors.
    unscored = [{'check': key, 'status': 'not_scored', 'reason': 'requires_independent_semantic_assertion'} for key in expected.get('checks', [])]
    counts = {name: sum(r['status'] == name for r in results) for name in ('matched','missing','duplicate','mismatch')}
    return {'scope': 'golden_record_comparison_not_complete_accounting_certification','version':'record-comparison/v2-source-account-identity',
            'completeScenarioPass': False, 'counts': counts, 'results': results,
            'bankAccountIdentityChecks':identity_checks,'sourceAccountMap':account_map or {},
            'semanticChecks': unscored, 'oracleLimit': expected.get('semantic_review'),
            'limitations': ['Expected source-authoring totals are not an independent tax oracle.',
                           'Payroll-period presence does not verify payroll calculations or corrections.',
                           'Bank amount matches do not establish correct counterpart allocation or reconciliation.',
                           'Missing direct records may have journal/import/reversal representations requiring semantic review.',
                           'Business reference collisions are reported; authoring database IDs are never reused.']}


if __name__ == '__main__':
    expected, snapshot, out = map(Path, sys.argv[1:4])
    intake=Path(sys.argv[4]) if len(sys.argv)>4 else Path(__file__).resolve().parents[1]/'runs/scenario-comparison-v1/full-year-intake'/expected.parent.name
    bindings=source_account_map(intake) if intake.is_dir() else {}
    report = evaluate(json.loads(expected.read_text()), json.loads(snapshot.read_text()),bindings)
    with out.open('x') as f:
        json.dump(report, f, indent=2)
    print(json.dumps({'counts':report['counts'], 'completeScenarioPass':False}))
