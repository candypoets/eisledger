import hashlib
import json
import re
from datetime import date
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.addons.l10n_lu_ecdf.services.annual_tva import annual_numeric_fields, simplified_numeric_fields, build_annual_tva_xml, build_simplified_tva_xml, rcs_deposit_choice
from odoo.addons.l10n_lu_ecdf.services.annual_ledger import derive_annual_fields
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import build_file_reference


class LuAnnualVatDeclaration(models.Model):
    _name = 'lu.annual.vat.declaration'
    _description = 'Annual TVA preparation'
    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company',required=True,default=lambda self:self.env.company)
    year = fields.Integer(required=True)
    filing_regime = fields.Selection([('annual_only','Annual only'),('quarterly','Quarterly with annual reconciliation'),('monthly','Monthly with annual reconciliation')],required=True)
    form_type = fields.Selection([('TVA_DECA','Standard annual'),('TVA_DECAS','Simplified annual')],default='TVA_DECA',required=True)
    choice_fields_json = fields.Text(default='{}',required=True)
    source_mode = fields.Selection([('manual','Evidenced field inputs'),('ledger','Odoo ledger')],default='ledger',required=True)
    legacy_annual_mapping_json = fields.Text(readonly=True, copy=False,
        help='Archived pre-upgrade report mapping; never used for ledger classification. See native account overrides.')
    field_values_json = fields.Text(required=True,default='{}')
    adjustment_fields_json = fields.Text(default='{}',required=True)
    text_fields_json = fields.Text(default='{}',required=True)
    expense_rows_json = fields.Text(default='[]',required=True)
    source_evidence_json = fields.Text(default='[]',required=True)
    periodic_snapshots_json = fields.Text(default='[]',required=True)
    periodic_version_ids = fields.Many2many('ecdf.filing.version',string='Explicit periodic versions')
    reconciliation_notes_json = fields.Text(default='{}',required=True)
    ledger_snapshot_json = fields.Text(readonly=True,copy=False)
    exceptions_json = fields.Text(readonly=True,copy=False)
    preparation_state = fields.Selection([('draft','Draft'),('needs_review','Needs review'),('prepared','Prepared')],default='draft',required=True)
    file_reference = fields.Char(copy=False)
    ecdf_reference_request_key = fields.Char(readonly=True, copy=False)
    version_id = fields.Many2one('ecdf.filing.version',readonly=True,copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for values in vals_list:
            values = dict(values)
            if "filing_regime" not in values:
                company = self.env["res.company"].browse(
                    values.get("company_id") or self.env.company.id)
                values["filing_regime"] = company._lu_vat_declaration_regime()
            prepared.append(values)
        return super().create(prepared)

    @api.onchange("company_id")
    def _onchange_company_filing_regime(self):
        if self.company_id:
            self.filing_regime = self.company_id._lu_vat_declaration_regime()

    def write(self, values):
        inputs={'form_type','choice_fields_json','company_id','year','filing_regime','source_mode','field_values_json','adjustment_fields_json','text_fields_json','expense_rows_json','source_evidence_json','periodic_snapshots_json','periodic_version_ids','reconciliation_notes_json'}
        if set(values) & inputs:
            values={**values,'version_id':False,'file_reference':False,'preparation_state':'draft','ledger_snapshot_json':False,'exceptions_json':False}
        return super().write(values)

    def _periodic_sources(self):
        if self.filing_regime == 'annual_only':
            if self.periodic_version_ids:
                raise ValueError('Annual-only regime cannot carry periodic versions')
            return []
        form='TVA_DECM' if self.filing_regime=='monthly' else 'TVA_DECT'
        versions=self.periodic_version_ids
        if not versions:
            records=self.env['lu.vat.declaration'].search([
                ('company_id','=',self.company_id.id),('filing_frequency','=',self.filing_regime),
                ('period_start','>=',date(self.year,1,1)),('period_end','<=',date(self.year,12,31)),
                ('filing_version_id','!=',False)])
            versions=records.mapped('filing_version_id')
        result=[]
        for version in versions:
            if version.company_id != self.company_id or version.source_model != 'lu.vat.declaration':
                raise ValueError('Periodic version company/source mismatch')
            snapshot=json.loads(version.snapshot_json)
            if snapshot.get('type') != form or snapshot.get('year') != self.year:
                raise ValueError('Periodic version year/form mismatch')
            result.append({'type':form,'year':self.year,'period':snapshot['period'],'fields':{key:snapshot['fields'][key] for key in ('103','104','105')},'source_sha256':version.snapshot_sha256,'xml_sha256':version.xml_sha256,'version_id':version.id})
        return sorted(result,key=lambda item:(item['period'],item['version_id']))

    def mapping_context(self, search=None, field_ids=None, limit=20, after=0):
        """Expose native mapping gaps and pinned labels without choosing fields."""
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the declaration company before inspection.')
        from odoo.addons.l10n_lu_ecdf_base.services.profiles import field_context
        try:
            context = field_context(self.form_type, self.year, search=search,
                                    field_ids=field_ids, limit=limit, after=after)
            gaps = json.loads(self.exceptions_json or '[]')
            context.update(record_id=self.id, company_id=self.company_id.id,
                unresolved=gaps[:limit], unresolved_count=len(gaps), unresolved_has_more=len(gaps) > limit,
                full_mapping_fields=['exceptions_json'],
                mapping_provider='persistent_native_account_configuration',
                mapping_contract={'model': 'account.account', 'annual_fields': 'lu_annual_vat_fields',
                    'purchase_category': 'lu_vat_purchase_category',
                    'reason': 'lu_reporting_reason', 'evidence': 'lu_reporting_evidence_json',
                    'reassessment': 'lu_reporting_review_required',
                    'classification': 'Native defaults and explicit overrides are separate. Reassess retained overrides after purpose changes.'})
            return context
        except (ValueError, KeyError, TypeError) as exc:
            raise UserError(str(exc)) from exc

    def action_set_rcs_deposit_status(self, deposited, reference, sha256):
        """Record an attributed past/present filing fact, never a future election."""
        self.ensure_one()
        if self.form_type != 'TVA_DECA':
            raise UserError('RCS deposit status belongs to the standard annual TVA form')
        try:
            status = rcs_deposit_choice(deposited)
        except ValueError as exc:
            raise UserError(str(exc)) from exc
        if not isinstance(reference, str) or not reference.strip() or not isinstance(sha256, str) or not re.fullmatch(r'[a-f0-9]{64}', sha256):
            raise UserError('Retain the source reference and SHA-256 supporting the RCS deposit status')
        choices = json.loads(self.choice_fields_json or '{}')
        choices.update(status)
        evidence = json.loads(self.source_evidence_json or '[]')
        observation = {'reference': reference, 'sha256': sha256,
                       'fact': 'rcs_annual_accounts_deposit_performed',
                       'year': self.year, 'deposited': deposited}
        if observation not in evidence:
            evidence.append(observation)
        values = {'choice_fields_json': json.dumps(choices, sort_keys=True),
                  'source_evidence_json': json.dumps(evidence, sort_keys=True)}
        if any(self[field] != value for field, value in values.items()):
            self.write(values)
        return {'deposited': deposited, 'year': self.year, 'choices': status}

    @api.model
    def _ledger_reporting_inputs(self, year, form_type='TVA_DECA'):
        lines=self.env['account.move.line'].search([('company_id','=',self.env.company.id),('parent_state','=','posted'),('date','>=',date(year,1,1)),('date','<=',date(year,12,31))],order='id')
        # Delegate recognition to Odoo, including native cash-basis entries.
        eligible_ids=set(self.env['account.move.line'].search(
            [('id','in',lines.ids)] + self.env['account.move.line']._get_tax_exigible_domain()).ids)
        account_fields = lines.account_id._lu_annual_reporting_fields(year, form_type)
        entries=[]; issues=[]
        for line in lines:
            tags=[]
            for tag in line.with_context(lang='en_US').tax_tag_ids if line.id in eligible_ids else []:
                match=re.fullmatch(r'([+-])(\d{3})',(tag.name or '').strip())
                if match:
                    tags.append({'id':tag.id,'field':match[2],'sign':1 if match[1]=='+' else -1})
                elif line.balance and tag.country_id.code=='LU':
                    issues.append({'kind':'unrecognized_tax_tag','line_id':line.id,'tag_id':tag.id})
            entries.append({'id':line.id,'move_id':line.move_id.id,'date':str(line.date),'account_id':line.account_id.id,'account_type':line.account_id.account_type,'balance':str(line.balance),'tax_tag_invert':line.tax_tag_invert,'tags':tags,'tax_report_eligible':line.id in eligible_ids,
                'annual_fields': account_fields[line.account_id.id],
                'purchase_category':line._lu_purchase_category() if line.tax_line_id else line.account_id.lu_vat_purchase_category,
                'stock_purchase_field':line._lu_stock_purchase_field()})
        return entries, issues

    def action_compute(self):
        """Complete classified work and persist precise exceptions without rollback."""
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the declaration company before preparation.')
        if self.source_mode == 'manual':
            # Explicit imported/source inputs are not ledger outputs. Validate
            # and calculate them natively without erasing them on draft refresh.
            self.working_draft_values()
            return True
        old_reference=self.file_reference
        old_ledger=self.ledger_snapshot_json
        old_periods=self.periodic_snapshots_json
        super(LuAnnualVatDeclaration, self).write({'version_id':False,'file_reference':False,'preparation_state':'draft','field_values_json':'{}','ledger_snapshot_json':False,'exceptions_json':False})
        try:
            if self.year not in range(2023,2027):
                raise ValueError('Annual TVA year must have a pinned 2023–2026 profile')
            entries, issues = self._ledger_reporting_inputs(self.year, self.form_type)
            cash_basis=bool(json.loads(self.choice_fields_json).get('205'))
            values,unmapped,trace=derive_annual_fields(self.year,entries,None,self.form_type,cash_basis=cash_basis)
            issues.extend(unmapped)
            ledger={'company_id':self.company_id.id,'year':self.year,'entries':entries,'mapping_provider':'persistent_account_configuration_and_native_tax_postings','contributions':trace,'recognition_provider':'odoo.account.move.line._get_tax_exigible_domain','cash_basis':cash_basis}
            super(LuAnnualVatDeclaration, self).write({'field_values_json':json.dumps(values,sort_keys=True),'ledger_snapshot_json':json.dumps(ledger,sort_keys=True,separators=(',',':'))})
            try:
                periods=self._periodic_sources()
                super(LuAnnualVatDeclaration, self).write({'periodic_snapshots_json':json.dumps(periods,sort_keys=True)})
            except (ValueError,KeyError) as exc:
                issues.append({'kind':'periodic_sources','detail':str(exc)})
            super(LuAnnualVatDeclaration, self).write({'exceptions_json':json.dumps(issues,sort_keys=True),'preparation_state':'needs_review' if issues else 'draft'})
            if not issues and self.ledger_snapshot_json==old_ledger and self.periodic_snapshots_json==old_periods:
                self.file_reference=old_reference
        except (ValueError,TypeError,KeyError) as exc:
            super(LuAnnualVatDeclaration, self).write({'exceptions_json':json.dumps([{'kind':'computation','detail':str(exc)}]),'preparation_state':'needs_review'})
        return self.preparation_state != 'needs_review'

    def _annual_field_inputs(self):
        """Use the same evidenced additive inputs for drafts and filing output."""
        raw = json.loads(self.field_values_json)
        adjustments = json.loads(self.adjustment_fields_json)
        evidence = json.loads(self.source_evidence_json)
        if not isinstance(raw, dict) or not isinstance(adjustments, dict):
            raise ValueError('Annual numeric inputs and adjustments must be JSON objects')
        if not isinstance(evidence, list) or any(not isinstance(e, dict)
                or not isinstance(e.get('reference'), str) or not e['reference'].strip()
                or not isinstance(e.get('sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', e['sha256']) for e in evidence):
            raise ValueError('Annual source references and SHA-256 digests are required')
        if adjustments and not evidence:
            raise ValueError('Annual adjustment inputs require external source evidence')
        from odoo.addons.l10n_lu_ecdf_base.services.profiles import money
        for key, value in adjustments.items():
            raw[key] = str(money(raw.get(key, 0)) + money(value))
        return raw, adjustments, evidence

    def working_draft_values(self):
        """Calculate provisional figures without a filing reference or election.

        Ledger fields must already come from native action_compute. Never
        refresh accounting inputs, infer source completeness or allocate an
        external reference while inspecting a working draft.
        """
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the declaration company before preparation.')
        if self.source_mode == 'ledger' and not self.ledger_snapshot_json:
            raise ValueError('Native annual ledger calculation is unavailable')
        raw, adjustments, evidence = self._annual_field_inputs()
        if self.source_mode != 'ledger' and not evidence:
            raise ValueError('Annual source references and SHA-256 digests are required')
        expenses = json.loads(self.expense_rows_json)
        if not isinstance(expenses, list):
            raise ValueError('Annual expense rows must be a JSON array')
        if self.form_type == 'TVA_DECA':
            values, rounding, expenses = annual_numeric_fields(self.year, raw, expenses)
        elif self.form_type == 'TVA_DECAS':
            if (self.filing_regime != 'annual_only' or self.periodic_version_ids
                    or json.loads(self.periodic_snapshots_json) or expenses
                    or json.loads(self.text_fields_json) or json.loads(self.choice_fields_json)):
                raise ValueError('Simplified annual form has separate fields and no standard annex/periodic reconciliation')
            values, rounding = simplified_numeric_fields(self.year, raw)
        else:
            raise ValueError('Unsupported annual TVA form')
        from odoo.addons.l10n_lu_ecdf_base.services.profiles import load_profile
        profile = load_profile(self.form_type, self.year)
        displayed = set(raw) | set(profile['formulas']) | {key for key, value in values.items() if value}
        return {'fields': {key: str(value) for key, value in values.items() if key in displayed},
                'profile_sha256': profile['sha256'], 'source_evidence': evidence,
                'input_provenance': {
                    'base': {'kind': 'native_ledger_output' if self.source_mode == 'ledger' else 'evidenced_external_input',
                             'fields': sorted(json.loads(self.field_values_json)),
                             'evidence': evidence if self.source_mode != 'ledger' else [],
                             'literal_copy_proven': False if self.source_mode != 'ledger' else None},
                    'adjustments': {'kind': 'evidenced_external_adjustment', 'fields': sorted(adjustments),
                                    'evidence': evidence if adjustments else []},
                    'calculation_owner': 'Odoo',
                    'limits': 'External evidence binding is required; exact source-copy selectors and treatment justification remain in operation receipts. No independent agent calculations are authorized.'},
                'adjustment_fields': adjustments, 'expense_rows': expenses,
                'text_fields': json.loads(self.text_fields_json), 'choices': json.loads(self.choice_fields_json),
                'rounding_adjustments': rounding, 'issues': json.loads(self.exceptions_json or '[]'),
                'ledger_sha256': hashlib.sha256(self.ledger_snapshot_json.encode()).hexdigest() if self.ledger_snapshot_json else None,
                'filing_ready': False, 'completeness': 'unassessed'}

    def action_prepare(self):
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the declaration company before preparation.')
        if self.source_mode=='ledger' and not self.action_compute():
            return False
        company=self.company_id
        identifiers={'MatrNbr':company.l10n_lu_ecdf_matricule or '', 'RCSNbr':company.company_registry or 'NE','VATNbr':(company.vat or 'NE').removeprefix('LU')}
        try:
            raw, adjustments, evidence = self._annual_field_inputs()
            if self.source_mode=='ledger':
                evidence=evidence+[{'reference':'odoo-ledger-snapshot','sha256':hashlib.sha256(self.ledger_snapshot_json.encode()).hexdigest()}]
            if not evidence:
                raise ValueError('Annual source references and SHA-256 digests are required')
            # Adjustments are explicitly additive and remain separately evidenced.
            from odoo.addons.l10n_lu_ecdf_base.services.profiles import money
            periods=self._periodic_sources() if self.periodic_version_ids else json.loads(self.periodic_snapshots_json)
            reference=company._lu_reference_for(self,{'year':self.year,'form':self.form_type,
                'regime':self.filing_regime,'fields':raw,'periods':periods,'identifiers':identifiers,
                'text_fields':self.text_fields_json,'expense_rows':self.expense_rows_json,
                'choices':self.choice_fields_json,'evidence':evidence}, 'file_reference')
            transport=dict(file_reference=reference,interface=company._lu_ecdf_interface(),agent=identifiers,declarer=identifiers,year=self.year,fields=raw)
            if self.form_type=='TVA_DECAS':
                if self.filing_regime!='annual_only' or periods or json.loads(self.expense_rows_json) or json.loads(self.text_fields_json) or json.loads(self.choice_fields_json):
                    raise ValueError('Simplified annual form has separate fields and no standard annex/periodic reconciliation')
                if not json.loads(self.source_evidence_json):
                    raise ValueError('Simplified regime applicability requires supporting company evidence')
                xml,snapshot=build_simplified_tva_xml(**transport)
            else:
                xml,snapshot=build_annual_tva_xml(**transport,regime=self.filing_regime,periodic=periods,text_fields=json.loads(self.text_fields_json),expense_rows=json.loads(self.expense_rows_json),choices=json.loads(self.choice_fields_json))
            notes=json.loads(self.reconciliation_notes_json)
            unresolved=[{'kind':'annual_periodic_difference','field':key,**control} for key,control in snapshot['reconciliation'].items() if money(control['difference']) and self.filing_regime!='annual_only' and not str(notes.get(key,'')).strip()]
            snapshot.update(type=self.form_type,year=self.year,source_evidence=evidence,periodic_snapshots=periods,raw_fields=raw,adjustment_fields=adjustments,reconciliation_notes=notes,ledger_snapshot=json.loads(self.ledger_snapshot_json) if self.source_mode=='ledger' else None)
            snapshot['forms']={self.form_type:{**snapshot['fields'],**snapshot['text_fields'],**snapshot.get('choices',{})},**{'Expense row '+str(i):row for i,row in enumerate(snapshot['expense_rows'],1)},**{'Reconciliation '+key:control for key,control in snapshot['reconciliation'].items()}}
        except (ValueError,TypeError,KeyError) as exc:
            self.write({'version_id':False,'exceptions_json':json.dumps([{'kind':'preparation','detail':str(exc)}]),'preparation_state':'needs_review'})
            return False
        validation={'state':'generated','implemented_public_controls':'passed','official_public_v2_xsd':'passed','authority_acceptance':False,'exceptions':unresolved,'exclusions':['partial year','automatic cash allocation of untagged account balances'],'accounting_provider':'odoo','tax_recalculated':False}
        version=self.env['ecdf.filing.version'].prepare_version(self.name,self._name,self.id,snapshot,xml,validation)
        self.write({'file_reference':reference,'version_id':version,'exceptions_json':json.dumps(unresolved),'preparation_state':'needs_review' if unresolved else 'prepared'})
        return version

    def action_generate_pdf(self):
        self.ensure_one()
        if not self.version_id and not self.action_prepare():
            return False
        return self.version_id.action_generate_pdf()

    @api.model
    def calculate_cash_workpaper(self, year, operations):
        raise UserError('Use Odoo cash-basis entries and reconciliations; the separate cash calculator is not supported.')
