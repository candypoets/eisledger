import base64
import hashlib
import json
from odoo import api, fields, models
from odoo.exceptions import UserError
from ..services.ecdf import transport_provenance


class EcdfFilingVersion(models.Model):
    _name = 'ecdf.filing.version'
    _description = 'Immutable eCDF preparation snapshot'
    _order = 'id desc'

    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self:self.env.company)
    source_model = fields.Char(required=True)
    source_id = fields.Integer(required=True)
    snapshot_json = fields.Text(required=True)
    snapshot_sha256 = fields.Char(required=True)
    xml_content = fields.Text(required=True)
    xml_sha256 = fields.Char(required=True)
    validation_report = fields.Text(required=True)
    pdf_file = fields.Binary(attachment=False)
    pdf_sha256 = fields.Char()
    _sql_constraints = [('snapshot_unique','unique(company_id,source_model,source_id,snapshot_sha256,xml_sha256)','Identical preparation version already exists.')]

    @api.model
    def prepare_version(self, name, source_model, source_id, snapshot, xml, validation):
        provenance = transport_provenance(xml)
        snapshot = dict(snapshot, integration_configuration=provenance)
        validation = dict(validation, integration_configuration=provenance, submission_ready=False,
                          authority_acceptance=False)
        canonical = json.dumps(snapshot,sort_keys=True,separators=(',', ':'),ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        xml_digest = hashlib.sha256(xml.encode()).hexdigest()
        existing=self.search([('company_id','=',self.env.company.id),('source_model','=',source_model),('source_id','=',source_id),('snapshot_sha256','=',digest),('xml_sha256','=',xml_digest)],limit=1)
        if existing:
            return existing.id
        return self.create(dict(name=name,source_model=source_model,source_id=source_id,snapshot_json=canonical,snapshot_sha256=digest,xml_content=xml,xml_sha256=xml_digest,validation_report=json.dumps(validation,sort_keys=True))).id

    def write(self, values):
        raise UserError('Preparation versions are immutable; create a new version for changed facts.')

    def unlink(self):
        raise UserError('Preparation versions are retained as audit evidence.')

    def action_generate_pdf(self):
        self.ensure_one()
        if not self.pdf_file:
            report=self.env.ref('l10n_lu_ecdf_base.action_report_filing_version')
            payload,_=report._render_qweb_pdf(report.report_name,res_ids=self.ids)
            super().write({'pdf_file':base64.b64encode(payload),'pdf_sha256':hashlib.sha256(payload).hexdigest()})
        return True

    def _review_rows(self):
        self.ensure_one()
        snapshot=json.loads(self.snapshot_json)
        forms=snapshot.get('forms') or {snapshot.get('type','TVA'):snapshot.get('fields',{})}
        return [(form,key,str(value)) for form,values in forms.items() for key,value in sorted(values.items())]
