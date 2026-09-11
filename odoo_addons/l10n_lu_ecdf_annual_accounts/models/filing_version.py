"""Three statement PDFs rendered and cached from the immutable XML snapshot."""
import base64
import hashlib
import json
from odoo import fields, models
from odoo.exceptions import UserError
from odoo.addons.l10n_lu_ecdf_base.models.filing_version import EcdfFilingVersion as BaseFilingVersion


class AnnualFilingVersion(models.Model):
    _inherit = 'ecdf.filing.version'

    annual_statement_pdfs = fields.Json(copy=False)

    def _annual_snapshot(self):
        self.ensure_one()
        snapshot=json.loads(self.snapshot_json)
        if self.source_model != 'lu.annual.accounts':
            raise UserError('Annual statement report requires an annual-accounts snapshot.')
        return snapshot

    def _annual_rows(self, form):
        snapshot=self._annual_snapshot()
        values=snapshot['forms'][form]
        return [(key,str(value),str(values.get(str(int(key)+1),'0.00')),snapshot.get('field_labels',{}).get(form,{}).get(key,form+' '+key))
                for key,value in sorted(values.items()) if form=='CA_PLANCOMPTA' or int(key)%2]

    def action_generate_annual_statement_pdfs(self):
        self.ensure_one()
        self._annual_snapshot()
        if not self.annual_statement_pdfs:
            artifacts={}
            for section in ('pcn','balance','pnl'):
                report=self.env.ref('l10n_lu_ecdf_annual_accounts.action_report_'+section)
                payload,_=report._render_qweb_pdf(report.report_name,res_ids=self.ids)
                artifacts[section]={'data':base64.b64encode(payload).decode(),
                    'sha256':hashlib.sha256(payload).hexdigest()}
            # As with the base PDF cache, only this render-once method may write
            # derived artifacts. Public write/unlink remain immutable.
            super(BaseFilingVersion,self).write({'annual_statement_pdfs':artifacts})
        return True
