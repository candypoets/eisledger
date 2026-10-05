"""Read-only native overview API shared by Sol and the client ledger."""
from datetime import date, datetime, timezone

from odoo import api, models
from odoo.exceptions import UserError

from .financial_summary_service import build_financial_summary


PROVIDER = "eisledger.accounting.financial.summary"


def _wire_dates(rows):
    # search_read inside Odoo returns date objects; XML-RPC normally serializes
    # these at its boundary. The native service uses the same ISO input contract.
    return [{key: value.isoformat() if isinstance(value, (date, datetime)) else value
             for key, value in row.items()} for row in rows]


class FinancialSummary(models.AbstractModel):
    _name = PROVIDER
    _description = "Odoo financial overview and recorded coverage"

    @api.model
    def generate(self, document_years=None):
        """Return native totals, currency rounding, periods and precise gaps.

        Document years only select provisional browsing coverage. They establish
        neither statutory periods nor complete books. No records are mutated.
        Normal operator access and record rules apply; no privilege elevation.
        """
        if document_years is not None and (
            not isinstance(document_years, list) or len(document_years) > 100
            or any(type(year) is not int or not 1900 <= year <= 2200 for year in document_years)
        ):
            raise UserError("Document years must be at most 100 integers between 1900 and 2200.")
        stamp = datetime.now(timezone.utc).isoformat()
        companies = self.env["res.company"].with_context(active_test=False).search([], limit=2)
        if len(companies) != 1:
            return {"schema_version": 1, "provider": PROVIDER, "generated_at": stamp,
                    "status": "unavailable", "reasons": ["company_scope_missing_or_ambiguous"],
                    "currency": None, "periods": []}
        company = companies[0]
        domain = [("company_id", "=", company.id)]

        def read(model_name, fields, scope, bound, inactive=False):
            model = self.env[model_name]
            if inactive:
                model = model.with_context(active_test=False)
            rows = model.search_read(scope, fields, limit=bound + 1, order="id")
            if len(rows) > bound:
                raise UserError("Native financial overview exceeds the %s bound (%s)." % (model_name, bound))
            return _wire_dates(rows)

        company_fields = [key for key in ("currency_id", "fiscalyear_last_month", "fiscalyear_last_day")
                          if key in company._fields]
        ledger = {
            "companies": company.read(company_fields),
            "currencies": company.currency_id.read(["name", "decimal_places"]),
            "accounts": read("account.account", ["company_id", "code", "account_type"], domain, 10000, True),
            "entries": read("account.move.line", ["company_id", "account_id", "move_id", "date", "debit", "credit", "balance"],
                            domain + [("parent_state", "=", "posted")], 100000),
            "bank_journals": read("account.journal", ["company_id", "default_account_id"],
                                  domain + [("type", "=", "bank")], 1000, True),
            "financial_periods": read("lu.annual.accounts", ["company_id", "period_start", "period_end"], domain, 1000)
                                 if "lu.annual.accounts" in self.env else [],
            "extraction_complete": True,
        }
        payroll = {"payslips": [], "extraction_complete": True}
        if "hr.payslip" in self.env:
            model = self.env["hr.payslip"]
            fields = [key for key in ("company_id", "employee_id", "date_from", "date_to", "state", "credit_note",
                                      "lu_snapshot", "lu_statutory_result", "lu_history_locked", "lu_correction_kind")
                      if key in model._fields]
            payroll["payslips"] = read("hr.payslip", fields, domain, 20000)
        result = build_financial_summary(ledger, payroll, stamp, document_years=document_years)
        return {**result, "provider": PROVIDER, "company_id": company.id}
