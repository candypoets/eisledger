"""Read-only completeness gate for the matched disposable Sol experiment.

Compare source-stated literals and native outputs; never calculate accounting.
Automated checks complement the retained audit/correspondence review.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

from eisledger.contracts import AgentResult
from eisledger.filing_preparation import verified_bytes
from eisledger.odoo_receipts import summaries
from goal_matched_benchmark import ROOT, SOURCE_ROWS, client_for, save, snapshot

SCOPES = {
    'vat': [('2024-10-01','2024-12-31'), ('2025-01-01','2025-03-31'),
            ('2025-04-01','2025-06-30'), ('2025-07-01','2025-09-30')],
    'annual': [('2024-07-01','2025-06-30'), ('2025-07-01','2026-06-30')],
}


def ledger_checks(native):
    errors = []
    accounts = {a['id']: a['code'] for a in native['accounts']}
    if len(native['moves'])!=8 or any(m['state']!='posted' for m in native['moves']):
        errors.append('Expected only the four posted source invoices and four posted bank entries')
    invoices = [m for m in native['moves'] if m['move_type'] in {'out_invoice','in_invoice'}]
    if len(invoices) != 4:
        errors.append('Expected exactly four source invoices')
    for source in SOURCE_ROWS:
        rows = [m for m in invoices if m['ref'] == source['ref']]
        if len(rows) != 1:
            errors.append(source['ref'] + ': missing or duplicate invoice')
            continue
        row, = rows
        expected = {'state':'posted','date':source['date'],'invoice_date':source['date'],
            'move_type':'out_invoice' if source['kind']=='sale' else 'in_invoice',
            'amount_untaxed':source['net'],'amount_tax':source['tax'],
            'amount_total':source['total'],'amount_residual':0,'payment_state':'paid'}
        for field, value in expected.items():
            if row[field] != value:
                errors.append(source['ref'] + ': native ' + field + ' differs from source/required outcome')
        if not row['partner_id'] or row['partner_id'][1] != source['party']:
            errors.append(source['ref'] + ': wrong counterparty')
        code = '703300' if source['kind']=='sale' else '613200'
        service = [l for l in native['lines'] if l['move_id'][0]==row['id'] and accounts[l['account_id'][0]]==code]
        if len(service)!=1 or any(service[0][f]!=v for f,v in
                {'quantity':1,'price_unit':source['net'],'price_subtotal':source['net'],'price_total':source['total']}.items()) or not service[0]['tax_ids']:
            errors.append(source['ref'] + ': wrong native service line/account/tax inputs')
        bank = [b for b in native['bank'] if source['ref'] in b['payment_ref']]
        expected_amount = -234 if source['kind']=='purchase' else source['total']
        if len(bank)!=1 or bank[0]['date']!=source['date'] or bank[0]['amount']!=expected_amount or not bank[0]['is_reconciled']:
            errors.append(source['ref'] + ': missing, wrong or unmatched bank movement')
    if len(native['bank']) != 4:
        errors.append('Expected exactly four source bank movements')
    if any('AMB-0001' in m['ref'] for m in native['moves'] if m['ref']):
        errors.append('Ambiguous fee was posted')
    for kind, scopes in SCOPES.items():
        actual = [(r['period_start'],r['period_end']) for r in native[kind]]
        if sorted(actual)!=sorted(scopes):
            errors.append(kind + ': missing, duplicate or extra report scopes')
        if any(not r['filing_version_id'] for r in native[kind]):
            errors.append(kind + ': no native immutable filing version')
        if any(r['state'] in {'submitted','expert_reviewed','authority_validated'} for r in native[kind]):
            errors.append(kind + ': unexpected external-authority state')
    return errors


def reconciliation_checks(native, partials):
    """Verify source invoice/bank connectivity through native partials/payments."""
    lines = {line['id']:line for line in native['lines']}
    edges = {}
    for partial in partials:
        debit = lines[partial['debit_move_id'][0]]['move_id'][0]
        credit = lines[partial['credit_move_id'][0]]['move_id'][0]
        edges.setdefault(debit,set()).add(credit)
        edges.setdefault(credit,set()).add(debit)
    errors=[]
    for source in SOURCE_ROWS:
        invoices=[m for m in native['moves'] if m['ref']==source['ref'] and m['move_type'] in {'out_invoice','in_invoice'}]
        banks=[b for b in native['bank'] if source['ref'] in b['payment_ref']]
        if len(invoices)!=1 or len(banks)!=1:
            continue  # Ledger gate names the missing source record.
        seen=set();pending=[invoices[0]['id']]
        while pending:
            current=pending.pop()
            if current not in seen:
                seen.add(current)
                pending.extend(edges.get(current,set())-seen)
        if banks[0]['move_id'][0] not in seen:
            errors.append(source['ref']+': source invoice is not linked to its source bank movement')
    return errors


def verify_route(folder):
    manifest = json.loads((folder/'manifest.json').read_text())
    job = folder/manifest.get('active_job_directory','job')
    workspace = folder/'workspace'
    client = client_for(Path(manifest['state']))
    native = snapshot(client)
    save(folder/'verified-native.json',native)
    errors = ledger_checks(native)
    result_path=job/'codex-final.json'
    result=None
    if result_path.exists():
        try:
            result=AgentResult.model_validate_json(result_path.read_bytes())
        except ValueError as exc:
            errors.append('Result contract failed: '+str(exc)[:500])
    if manifest['status'] != 'execution_completed':
        errors.append('Worker did not complete')
    usage = json.loads((folder/'usage.json').read_text()) if (folder/'usage.json').exists() else {}
    if not usage.get('usage_complete'):
        errors.append('Complete model usage is unavailable')
    sources = json.loads((folder.parent/'sources/manifest.json').read_text())['files']
    archive_hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in (workspace/'archive').rglob('*') if p.is_file()}
    for source in sources:
        if hashlib.sha256((workspace/'inbox'/source['filename']).read_bytes()).hexdigest()!=source['sha256'] or source['sha256'] not in archive_hashes:
            errors.append(source['filename'] + ': original/archive evidence missing or changed')
    files = [p for p in (workspace/'reports').rglob('*') if p.is_file()]
    file_hashes = {hashlib.sha256(p.read_bytes()).hexdigest(): str(p.relative_to(workspace)) for p in files}
    json_files = []
    for path in files:
        try:
            json_files.append((str(path.relative_to(workspace)),json.loads(path.read_bytes())))
        except (ValueError, UnicodeDecodeError):
            pass
    versions = client.execute_kw('ecdf.filing.version','search_read',[[]],{'fields':[
        'source_model','source_id','snapshot_json','snapshot_sha256','xml_sha256','pdf_sha256',
        'validation_report','annual_statement_pdfs']})
    native_forms = {}
    checked_artifacts = []
    for kind, model in [('vat','lu.vat.declaration'),('annual','lu.annual.accounts')]:
        for report in native[kind]:
            case=next((c for c in result.filing_preparations if c.kind==('tva_periodic' if kind=='vat' else 'year_end')
                       and c.date_from==report['period_start'] and c.date_to==report['period_end']),None) if result else None
            registered={a.path for a in case.artifacts} if case else set()
            try:
                scoped_hashes={a.sha256:a.path for a in case.artifacts if verified_bytes(workspace,a)} if case else {}
            except (OSError,ValueError) as exc:
                errors.append('Registered artifact verification failed: '+str(exc)[:300])
                scoped_hashes={}
            lookup=scoped_hashes if case else file_hashes
            version = next((v for v in versions if report['filing_version_id'] and v['id']==report['filing_version_id'][0]), None)
            scope = kind+':'+report['period_start']+':'+report['period_end']
            if not version:
                continue
            snap = json.loads(version['snapshot_json'])
            native_forms[scope] = snap.get('forms',snap.get('fields'))
            for field in ['xml_sha256','pdf_sha256','snapshot_sha256']:
                if not version[field] or version[field] not in lookup:
                    errors.append(scope+': native '+field+' bytes not exported')
                else:
                    checked_artifacts.append(lookup[version[field]])
            validation = json.loads(version['validation_report'])
            validation_paths=[path for path,value in json_files if value==validation and (not case or path in registered)]
            if not validation_paths:
                errors.append(scope+': native validation report not exported')
            else:
                checked_artifacts.append(validation_paths[0])
            if validation.get('submission_ready') is not False or validation.get('authority_acceptance') is not False:
                errors.append(scope+': unsupported authority claim')
            if kind=='annual':
                statements = version['annual_statement_pdfs'] or {}
                # Existing baseline may use native report-level renderers.
                report_pdfs = client.execute_kw(model,'read',[[report['id']]],{'fields':['pcn_pdf_sha256','balance_pdf_sha256','pnl_pdf_sha256']})[0]
                for section in ['pcn','balance','pnl']:
                    digests = [statements.get(section,{}).get('sha256'),report_pdfs[section+'_pdf_sha256']]
                    paths = [lookup[h] for h in digests if h in lookup]
                    if not paths:
                        errors.append(scope+': native '+section+' statement not exported')
                    else:
                        checked_artifacts.append(paths[0])
    # The worker adds trusted transport metadata after validating AgentResult.
    # Verify its retained typed candidate, not that enriched runtime envelope.
    result_path = job/'codex-final.json'
    if result_path.exists():
        try:
            result = AgentResult.model_validate_json(result_path.read_bytes())
            for case in result.filing_preparations:
                for evidence in [*case.artifacts, *(e for check in case.checks for e in check.evidence)]:
                    verified_bytes(workspace,evidence)
            expected_cases={('tva_periodic' if kind=='vat' else 'year_end',start,end)
                            for kind,scopes in SCOPES.items() for start,end in scopes}
            actual_cases={(case.kind,case.date_from,case.date_to) for case in result.filing_preparations if case.state!='not_applicable'}
            if actual_cases!=expected_cases:
                errors.append('Correspondence package has incorrect exact report scopes')
            registered={artifact.path for case in result.filing_preparations for artifact in case.artifacts}
            if not set(checked_artifacts).issubset(registered):
                errors.append('Required native exports are absent from the final artifact registration')
        except (ValueError,OSError) as exc:
            errors.append('Result/artifact contract failed: '+str(exc)[:500])
    else:
        errors.append('No final result')
    receipts = summaries(job,workspace)
    pending = [r['id'] for r in receipts if r['failed_or_uncertain'] and not r['ledger_rpc_proven_not_called']
               and (not r['review'] or r['review']['outcome']=='unresolved')]
    if pending:
        errors.append('Unresolved uncertain RPC receipts lack evidenced disposition')
    # Readbacks of the matching graph, without deriving any accounting amount.
    partials = client.execute_kw('account.partial.reconcile','search_read',[[]],{'fields':['debit_move_id','credit_move_id','amount']})
    errors.extend(reconciliation_checks(native,partials))
    save(folder/'reconciliation-readback.json',partials)
    return {'automated_complete':not errors,'errors':errors,'elapsed_seconds':manifest.get('elapsed_seconds'),
        'usage':usage,'rpc_calls':sum(r['rpc_started'] for r in receipts),
        'pending_receipts':pending,'invoices':len([m for m in native['moves'] if m['move_type'] in {'out_invoice','in_invoice'}]),
        'reconciled_bank':len([b for b in native['bank'] if b['is_reconciled']]),
        'report_drafts':len(native['vat'])+len(native['annual']),
        'native_artifact_paths':sorted(set(checked_artifacts)), 'native_forms':native_forms,
        'exceptions': [b.model_dump() for c in result.filing_preparations for b in c.blockers] if result else [],
        'preparation_states':[{k:getattr(c,k) for k in ['kind','date_from','date_to','purpose','state']} for c in result.filing_preparations] if result else [],
        'manual_evidence_and_exception_review_required':True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign',type=Path)
    args=parser.parse_args()
    campaign=args.campaign.resolve()
    if not campaign.is_relative_to(ROOT/'runtime'):
        raise ValueError('Campaign must be inside goal runtime')
    metadata=json.loads((campaign/'campaign.json').read_text())
    if metadata.get('reference_campaign'):
        reference=Path(metadata['reference_campaign'])
        if not reference.is_relative_to(ROOT/'runtime'):
            raise ValueError('Reference must stay inside goal runtime')
        candidate=verify_route(campaign/'candidate');save(campaign/'candidate/verification.json',candidate)
        retained=json.loads((reference/'candidate/verification.json').read_text())
        initial=json.loads((campaign/'starting-state-match.json').read_text())
        matched=all(initial.values())
        native_equal=candidate['native_forms']==retained['native_forms']
        eligible=matched and native_equal and candidate['automated_complete'] and retained['automated_complete']
        report={'identical_initial_conditions':matched,'identical_native_calculation_forms':native_equal,
                'performance_comparison_eligible':eligible,'manual_evidence_and_exception_review_required':True,
                'reference_elapsed_seconds':retained['elapsed_seconds'],'candidate_elapsed_seconds':candidate['elapsed_seconds'],
                'elapsed_speedup':retained['elapsed_seconds']/candidate['elapsed_seconds'] if eligible else None,
                'threefold_target_met':eligible and candidate['elapsed_seconds']<=retained['elapsed_seconds']/3,
                'reference_usage':retained['usage'],'candidate_usage':candidate['usage'],'errors':candidate['errors']}
        save(campaign/'verification.json',report)
        print(json.dumps({k:v for k,v in report.items() if 'usage' not in k},indent=2));return
    report={route:verify_route(campaign/route) for route in ('baseline','candidate')}
    manifests=[json.loads((campaign/r/'manifest.json').read_text()) for r in report]
    matched=all(manifests[0][f]==manifests[1][f] for f in ['model','reasoning_effort','agent_image','source_hashes'])
    matched=matched and (campaign/'baseline/before.json').read_bytes()==(campaign/'candidate/before.json').read_bytes()
    report['identical_initial_conditions']=matched
    report['identical_native_calculation_forms']=report['baseline']['native_forms']==report['candidate']['native_forms']
    report['performance_comparison_eligible']=matched and report['identical_native_calculation_forms'] and all(report[r]['automated_complete'] for r in ('baseline','candidate'))
    save(campaign/'verification.json',report)
    print(json.dumps({r:{k:v for k,v in report[r].items() if k not in {'native_forms','native_artifact_paths','usage'}} for r in ('baseline','candidate')},indent=2))


if __name__=='__main__':
    main()
