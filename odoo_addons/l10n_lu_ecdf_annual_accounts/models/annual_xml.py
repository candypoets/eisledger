import hashlib
import json
from odoo import fields, models
from odoo.exceptions import UserError
from odoo.addons.l10n_lu_ecdf_annual_accounts.services.annual_xml import annual_snapshot, build_annual_accounts_xml, validate_source_evidence, pcn_mapping_issues
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import build_file_reference


class AnnualAccountsXml(models.Model):
    _inherit = 'lu.annual.accounts'
    small_entity_confirmed = fields.Boolean(help='Evidenced eligibility for abbreviated small-entity presentation')
    average_staff = fields.Float()
    average_staff_confirmed = fields.Boolean()
    pcn_account_mapping_json = fields.Text(default="{}", help="Explicit source account code to official PCN leaf mapping, supported by retained evidence")
    xml_source_evidence_json = fields.Text(help='Retained references and SHA-256 digests supporting classification, staff and source accounts')
    xml_file_reference = fields.Char(copy=False)
    ecdf_reference_request_key = fields.Char(readonly=True, copy=False)
    filing_version_id = fields.Many2one('ecdf.filing.version',readonly=True,copy=False)
    working_snapshot_json = fields.Text(readonly=True, copy=False)

    def write(self, values):
        if set(values) & {'period_start','period_end','company_id','source_mode','current_snapshot_csv','previous_snapshot_csv','small_entity_confirmed','average_staff','average_staff_confirmed','pcn_account_mapping_json','xml_source_evidence_json','previous_period_start','previous_period_end','closing_move_ids','earnings_evidence_json'}:
            values={**values,'filing_version_id':False,'xml_file_reference':False,'working_snapshot_json':False}
            # Invalidate review metadata too; existing immutable versions survive.
            values.update({key:False for key in ('pcn_pdf','pcn_pdf_filename','pcn_pdf_sha256','balance_pdf','balance_pdf_filename','balance_pdf_sha256','pnl_pdf','pnl_pdf_filename','pnl_pdf_sha256','pdf_generated_at','validated_at')})
            values['state']='draft'
        return super().write(values)

    def action_prepare_xml_package(self):
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the annual-accounts company before preparation.')
        company=self.company_id
        try:
            try:
                evidence=json.loads(self.xml_source_evidence_json or '[]')
            except (ValueError,TypeError):
                raise ValueError('xml_source_evidence_json must be valid JSON: an array of reference/sha256 objects') from None
            # Snapshot mode also supplies the two retained CSV references below.
            validate_source_evidence(evidence, allow_empty=self.source_mode=='audited_snapshot')
            accounts,current_sha,previous_sha=self._profile_inputs()
            if not self.average_staff_confirmed:
                raise ValueError('Evidenced average staff value must be confirmed, including zero')
            accounts = self._classified_accounts(accounts)
            if self.source_mode=='audited_snapshot':
                if not self.previous_snapshot_csv:
                    raise ValueError('Comparative audited snapshot required; do not invent zero comparatives')
                evidence += [{'reference':self.current_snapshot_filename or 'current_snapshot_csv','sha256':current_sha},{'reference':self.previous_snapshot_filename or 'previous_snapshot_csv','sha256':previous_sha}]
            elif self.source_mode == 'ledger_comparative':
                evidence += [{'reference': self.previous_snapshot_filename or 'previous_snapshot_csv', 'sha256': previous_sha}]
            evidence.append({'reference': 'odoo-ledger-annual-inputs',
                'sha256': hashlib.sha256(json.dumps(accounts, sort_keys=True).encode()).hexdigest()})
            snapshot=annual_snapshot(year=self.period_start.year,period_start=str(self.period_start),period_end=str(self.period_end),as_of=str(fields.Date.context_today(self)),accounts=accounts,average_staff=self.average_staff,small_entity_confirmed=self.small_entity_confirmed,source_evidence=evidence)
            snapshot['source_mode']=self.source_mode
            previous_start,previous_end=self._financial_periods()
            snapshot['previous_period_start']=str(previous_start)
            snapshot['previous_period_end']=str(previous_end)
            snapshot['closing_move_ids']=self._checked_closing_moves().ids
            snapshot['earnings_evidence']=json.loads(self.earnings_evidence_json or '{}')
            snapshot['company_name']=company.name
            snapshot['current_source_sha256']=current_sha
            snapshot['previous_source_sha256']=previous_sha
            identifiers={'MatrNbr':company.l10n_lu_ecdf_matricule or '', 'RCSNbr':company.company_registry or 'NE','VATNbr':(company.vat or 'NE').removeprefix('LU')}
            reference=company._lu_reference_for(self,{'snapshot':snapshot,'identifiers':identifiers}, 'xml_file_reference')
            xml=build_annual_accounts_xml(snapshot=snapshot,file_reference=reference,interface=company._lu_ecdf_interface(),agent=identifiers,declarer=identifiers)
        except (ValueError,TypeError,KeyError) as exc:
            raise UserError(str(exc)) from exc
        version=self.env['ecdf.filing.version'].prepare_version(self.name,self._name,self.id,snapshot,xml,{'state':'generated','public_mapping_and_arithmetic':'passed','developer_xsd':'not available','authority_acceptance':False,'mapping':'standard','narrative_attachments':'separate'})
        self.write({'filing_version_id':version,'xml_file_reference':reference,
                    'state':'locally_validated','computed_at':fields.Datetime.now(),
                    'validated_at':fields.Datetime.now(),'validation_errors':False,'generation_exceptions':False,
                    'current_snapshot_sha256':current_sha,'previous_snapshot_sha256':previous_sha})
        return version

    def inspect_preparation(self):
        """Read-only setup/mapping diagnostics, not approval or artifact generation."""
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the annual-accounts company before preparation.')
        blockers = []
        for field, present in (
            ('company.l10n_lu_ecdf_matricule', bool(self.company_id.l10n_lu_ecdf_matricule)),
            ('small_entity_confirmed', self.small_entity_confirmed),
            ('average_staff_confirmed', self.average_staff_confirmed),
        ):
            if not present:
                blockers.append({'input': field, 'problem': 'not_configured; inspect retained evidence before asking client'})
        accounts = []
        mapping_issues = []
        try:
            evidence = json.loads(self.xml_source_evidence_json or '[]')
            validate_source_evidence(evidence, allow_empty=self.source_mode == 'audited_snapshot')
        except (ValueError, TypeError) as exc:
            blockers.append({'input': 'xml_source_evidence_json', 'problem': str(exc)})
        try:
            accounts, _, _ = self._profile_inputs()
            mapped = self._classified_accounts(accounts)
            mapping_issues = pcn_mapping_issues(self.period_start.year, mapped)
        except (UserError, ValueError, TypeError) as exc:
            blockers.append({'input': 'source_accounts', 'problem': str(exc)})
        return {'record_id': self.id, 'source_mode': self.source_mode,
                'blockers': blockers, 'unmapped_accounts': mapping_issues,
                'accounts': accounts, 'artifact_generation_attempted': False,
                'interpretation': 'Setup diagnostics only; does not establish completeness or review readiness'}

    def _classified_accounts(self, accounts):
        """Use durable account configuration, with legacy snapshot overrides."""
        mapping = json.loads(self.pcn_account_mapping_json or '{}')
        if not isinstance(mapping, dict) or any(not isinstance(value, str) for value in mapping.values()):
            raise ValueError('Mapping must be an object of source codes to PCN leaf-code strings')
        if set(mapping) - {item['code'] for item in accounts}:
            raise ValueError('Account mapping contains codes absent from source')
        ids = [item['account_id'] for item in accounts if item.get('account_id')]
        configured = {account.id: account.lu_pcn_code or account.lu_default_pcn_code
                      for account in self.env['account.account'].browse(ids)}
        return [{**item, **({'pcn_code': configured.get(item.get('account_id')) or mapping.get(item['code'])}
                if configured.get(item.get('account_id')) or mapping.get(item['code']) else {})} for item in accounts]

    def action_compute(self):
        """Calculate a native draft without filing configuration or references."""
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the annual-accounts company before calculation.')
        self.action_reset()
        accounts, current_sha, previous_sha = self._profile_inputs()
        accounts = self._classified_accounts(accounts)
        evidence = json.loads(self.xml_source_evidence_json or '[]')
        if current_sha:
            evidence.append({'reference': self.current_snapshot_filename or 'current_snapshot_csv', 'sha256': current_sha})
        if previous_sha:
            evidence.append({'reference': self.previous_snapshot_filename or 'previous_snapshot_csv', 'sha256': previous_sha})
        evidence.append({'reference': 'odoo-ledger-annual-inputs',
            'sha256': hashlib.sha256(json.dumps(accounts, sort_keys=True).encode()).hexdigest()})
        snapshot = annual_snapshot(year=self.period_start.year, period_start=str(self.period_start),
            period_end=str(self.period_end), as_of=str(fields.Date.context_today(self)), accounts=accounts,
            average_staff=self.average_staff if self.average_staff_confirmed else None,
            small_entity_confirmed=self.small_entity_confirmed, source_evidence=evidence, provisional=True)
        previous_start, previous_end = self._financial_periods()
        snapshot.update(source_mode=self.source_mode, current_source_sha256=current_sha,
            previous_source_sha256=previous_sha, previous_period_start=str(previous_start),
            previous_period_end=str(previous_end), closing_move_ids=self._checked_closing_moves().ids,
            earnings_evidence=json.loads(self.earnings_evidence_json or '{}'))
        self.write({'working_snapshot_json': json.dumps(snapshot, sort_keys=True), 'state': 'computed',
            'computed_at': fields.Datetime.now(), 'current_snapshot_sha256': current_sha,
            'previous_snapshot_sha256': previous_sha})
        self._populate_review_lines(snapshot)
        return True

    def action_validate(self):
        self.action_prepare_xml_package()
        self._populate_review_lines()
        return True

    def _populate_review_lines(self, snapshot=None):
        self.ensure_one()
        self.line_ids.unlink()
        snapshot=snapshot if snapshot is not None else json.loads(self.filing_version_id.snapshot_json)
        rows=[]
        for section,form in [('pcn','CA_PLANCOMPTA'),('balance','CA_BILANABR'),('pnl','CA_COMPPABR')]:
            values=snapshot['forms'][form]
            for key,value in sorted(values.items()):
                if section != 'pcn' and int(key)%2 == 0:
                    continue
                rows.append({'annual_accounts_id':self.id,'section':section,'field_id':key,
                    'label':snapshot.get('field_labels',{}).get(form,{}).get(key,form+' '+key),'current_amount':float(value),
                    'previous_amount':float(values.get(str(int(key)+1),0)) if section!='pcn' else 0})
        self.env['lu.annual.accounts.line'].create(rows)

    def working_draft_values(self):
        self.ensure_one()
        if not self.working_snapshot_json:
            raise UserError('Native annual calculation is unavailable')
        snapshot = json.loads(self.working_snapshot_json)
        rows = []
        for form in ('CA_BILANABR', 'CA_COMPPABR', 'CA_PLANCOMPTA'):
            values = snapshot['forms'][form]
            for key, value in sorted(values.items()):
                if form != 'CA_PLANCOMPTA' and int(key) % 2 == 0: continue
                previous = values.get(str(int(key)+1), '') if form != 'CA_PLANCOMPTA' else ''
                if value == '0.00' and previous in {'', '0.00'} and key not in {'201', '405', '321', '669'}: continue
                rows.append({'code': form + ':' + key, 'label': snapshot['field_labels'][form].get(key, key),
                    'current': value, 'previous': previous})
        unmapped = {issue['source_code'] for issue in snapshot['issues'] if issue['kind'] == 'pcn_classification_missing'}
        rows += [{'code': 'unclassified:' + item['code'], 'label': item.get('name', item['code']),
                  'current': item['current'], 'previous': item.get('previous', '')}
                 for item in snapshot['accounts'] if item['code'] in unmapped]
        return {'rows': rows, 'issues': snapshot['issues'], 'filing_ready': False,
                'native_calculation': snapshot,
                'basis': 'Native provisional balance sheet, profit and loss, and PCN; unresolved accounts shown separately'}

    def action_generate_pdfs(self):
        self.ensure_one()
        if not self.filing_version_id:
            self.action_prepare_xml_package()
        self._populate_review_lines()
        version=self.filing_version_id
        version.action_generate_annual_statement_pdfs()
        values={}
        for section,artifact in version.annual_statement_pdfs.items():
            values.update({section+'_pdf':artifact['data'], section+'_pdf_sha256':artifact['sha256'],
                section+'_pdf_filename':f'annual-accounts-{self.period_start.year}-{section}-v{version.id}.pdf'})
        self.write({**values,'pdf_generated_at':fields.Datetime.now()})
        return True

    def action_reset(self):
        result=super().action_reset()
        self.write({'filing_version_id':False,'xml_file_reference':False,
                    'working_snapshot_json':False,
                    'pcn_pdf_sha256':False,'balance_pdf_sha256':False,'pnl_pdf_sha256':False,
                    'pcn_pdf_filename':False,'balance_pdf_filename':False,'pnl_pdf_filename':False})
        return result
