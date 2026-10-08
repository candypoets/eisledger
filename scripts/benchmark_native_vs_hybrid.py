"""Dedicated live integration comparator. Execute in the mock-mail test orchestrator.

Usage: python benchmark_native_vs_hybrid.py FIXTURE_JSON OUTPUT_DIRECTORY --live-integration
The fixture contains legal_name and ordered mails with source_job, subject, text,
and base64 attachments. Never supplies or copies a client database template.
"""
from __future__ import annotations
import argparse
import concurrent.futures
from dataclasses import replace
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import time

from eisledger.config import Settings
from eisledger.models import MockMail
from eisledger.odoo import OdooClient, OdooCredentials
from eisledger.service import EisledgerService


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')
    path.chmod(0o600)


def native_snapshot(service, tenant):
    client=OdooClient(OdooCredentials.from_file(service.odoo.secret_path(tenant['id']),
                    expected_tenant_id=tenant['id'], expected_database=tenant['odoo_database']))
    def read(model, fields, domain=None):
        return client.execute_kw(model,'search_read',[domain or []],{'fields':fields,'limit':10000,'order':'id'})
    return {'company':read('res.company',['name','vat','company_registry','country_id','currency_id']),
            'moves':read('account.move',['name','ref','move_type','state','date','invoice_date','partner_id',
                                          'amount_untaxed','amount_tax','amount_total','amount_residual','payment_state']),
            'lines':read('account.move.line',['move_id','account_id','name','tax_ids','price_unit','quantity',
                                             'price_subtotal','price_total','debit','credit','balance']),
            'bank_lines':read('account.bank.statement.line',['date','payment_ref','amount','journal_id','statement_id','is_reconciled']),
            'accounts':read('account.account',['code','name','account_type']),
            'taxes':read('account.tax',['name','amount','amount_type','type_tax_use']),
            'counts':{m:client.execute_kw(m,'search_count',[[]]) for m in
                      ['account.move','account.bank.statement.line','account.bank.statement','account.payment']}}


def route_run(route, fixture, output, fixture_sha, settings):
    service=EisledgerService(replace(settings, agent_engine=route))
    folder=output/route;folder.mkdir(exist_ok=True,parents=True)
    manifest_path=folder/'manifest.json'
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text())
        if manifest['fixture_sha256']!=fixture_sha:
            raise ValueError('Existing campaign belongs to a different source fixture')
        tenant=service.store.get_tenant(manifest['tenant_id'])
    else:
        start=time.monotonic()
        email=f'comparison-{route}-{secrets.token_hex(8)}@eisledger.invalid'
        tenant,_=service.create_client(email,fixture['legal_name'])
        profile_path=service.workspaces.workspace(tenant['id'])/'company/profile.json'
        profile=json.loads(profile_path.read_text());profile['simulation']={'enabled':True,'source':'trusted live integration comparison'}
        save(profile_path,profile);service.workspaces._ownership(profile_path)
        before=native_snapshot(service,tenant)
        if before['counts']['account.move'] or before['counts']['account.bank.statement.line']:
            raise ValueError('Comparison requires an empty newly provisioned ledger')
        save(folder/'ledger-before.json',before)
        manifest={'route':route,'model':'gpt-6.1-sol','reasoning_effort':os.getenv('EISLEDGER_OPERATOR_REASONING_EFFORT','medium'),
                  'fixture_sha256':fixture_sha,'tenant_id':tenant['id'],'email':email,
                  'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'provision_seconds':round(time.monotonic()-start,2),'steps':[],'status':'running',
                  'preparation_policy':{'auto_prepare_reports':settings.auto_prepare_reports}}
        save(manifest_path,manifest)
    try:
        for index, source in enumerate(fixture['mails']):
            if index<len(manifest['steps']):
                step=manifest['steps'][index]
                job=service.store.get_job(step['job_id'])
                # Observe existing work, never rerun a running or completed worker.
                while job['status']=='running':
                    time.sleep(10);job=service.store.get_job(step['job_id'])
                if job['status']=='failed':raise RuntimeError('Retained failed job needs explicit recovery: '+job['id'])
            else:
                message_id=f'<comparison-{tenant["id"]}-{index}@eisledger.invalid>'
                payload={key:source[key] for key in ('subject','text','attachments')}
                payload.update(message_id=message_id,**{'from':manifest['email']})
                if manifest['steps']:
                    payload.update(in_reply_to=manifest['steps'][-1]['message_id'],references=[s['message_id'] for s in manifest['steps']])
                job,_=service.receive_mail(MockMail.model_validate(payload))
                step={'source_job':source['source_job'],'job_id':job['id'],'message_id':message_id,
                      'source_body_sha256':hashlib.sha256(source['text'].encode()).hexdigest()}
                manifest['steps'].append(step);save(manifest_path,manifest)
            if job['status']=='queued':
                start=time.monotonic();job=service.process_job(job['id']);step['process_elapsed_seconds']=round(time.monotonic()-start,2)
            step.update(status=job['status'],started_at=job.get('started_at'),finished_at=job.get('finished_at'))
            save(folder/f'{index+1:02d}-job.json',job)
            save(folder/f'{index+1:02d}-ledger.json',native_snapshot(service,tenant))
            save(manifest_path,manifest)
            print(json.dumps({'route':route,'source_job':source['source_job'],'job_id':job['id'],'status':job['status']}),flush=True)
            if job['status']!='succeeded':raise RuntimeError('Accounting job did not complete: '+str(job.get('error')))
        save(folder/'ledger-final.json',native_snapshot(service,tenant))
        manifest.update(status='finished',finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    except Exception as error:
        manifest.update(status='incomplete',error=str(error))
    save(manifest_path,manifest)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--live-integration',action='store_true',required=True)
    args=parser.parse_args();settings=Settings.from_env()
    if settings.mail_mode!='mock' or settings.odoo_provisioner!='live':
        raise ValueError('Requires the dedicated mock-mail, live-Odoo integration environment')
    fixture_bytes=args.fixture.read_bytes();fixture=json.loads(fixture_bytes)
    if not fixture.get('mails'):raise ValueError('An ordered source fixture is required')
    args.output.mkdir(exist_ok=True,parents=True);args.output.chmod(0o700)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(route_run,route,fixture,args.output,hashlib.sha256(fixture_bytes).hexdigest(),settings)
                 for route in ('sol-baseline','hybrid')]
        results=[future.result() for future in futures]
    save(args.output/'campaign.json',{'routes':results,'same_sources':True,
        'execution_complete':all(r['status']=='finished' for r in results),
        'equivalent_work_verified':False})


if __name__=='__main__':main()
