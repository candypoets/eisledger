"""Canonical agent output and preparation contracts.

Odoo owns accounting records; these models reference them and preserve assessments.
External observations record supplied evidence, never authorize external actions.
"""
from __future__ import annotations
import calendar
from datetime import date
from pathlib import PurePosixPath
from typing import Annotated, Literal, get_args
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CHECKS = {"period_confirmed", "scope_confirmed", "records_complete", "reconciled",
          "treatments_resolved", "prior_filing_checked", "generation_checked"}
AccountingStatus = Literal["needs_client_input", "bookkeeping_in_progress",
    "reconciliation_in_progress", "period_ready", "ready_for_expert_review",
    "expert_changes_requested", "approved_for_submission", "work_complete"]
ExternalState = Literal["expert_reviewed", "authority_platform_validated",
    "client_reported_submitted", "externally_submitted"]
ALLOWED_STATUSES = set(get_args(AccountingStatus))


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Evidence(StrictModel):
    path: str = Field(min_length=1, max_length=500, description="Canonical tenant-relative path, e.g. company/profile.json or archive/source.pdf. Do not include /workspace/. Traversal and symlinks are forbidden.")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("path")
    @classmethod
    def safe_path(cls, value):
        if value.startswith("/workspace/"):
            value = value.removeprefix("/workspace/")
        path = PurePosixPath(value)
        if (path.is_absolute() or ".." in path.parts or "\\" in value
                or str(path) != value or not path.parts
                or path.parts[0] not in {"reports", "archive", "internal", "company", "inbox"}):
            raise ValueError("Evidence must use a canonical tenant-relative path")
        return value


class OdooRecordReference(StrictModel):
    model: str = Field(min_length=1, max_length=200)
    id: int = Field(gt=0)
    payload_sha256: str | None = Field(pattern=r"^[0-9a-f]{64}$")


class ExternalEvidence(StrictModel):
    state: ExternalState
    authority: str | None
    reference: str = Field(min_length=1, max_length=500)
    evidence: list[Evidence] = Field(min_length=1, max_length=30)


class Artifact(Evidence):
    role: Literal["review_pdf", "filing_export", "supporting_document"]
    content_type: Literal["application/pdf", "application/xml", "text/csv", "application/json", "text/plain"]
    generator: str = Field(min_length=1, max_length=200)
    generator_version: str = Field(min_length=1, max_length=100)
    schema_id: str | None
    odoo_records: list[OdooRecordReference] = Field(default_factory=list, max_length=30)


class Check(StrictModel):
    code: Literal["period_confirmed", "scope_confirmed", "records_complete", "reconciled",
                  "treatments_resolved", "prior_filing_checked", "generation_checked"]
    status: Literal["passed", "blocked", "unknown"]
    evidence: list[Evidence] = Field(max_length=30)


class Blocker(StrictModel):
    code: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=2000)


class Preparation(StrictModel):
    kind: Literal["tva_periodic", "tva_annual", "year_end", "payroll"]
    # Distinguish payroll declarations, delivery-only payslips, corrections etc.
    scope: str = Field(min_length=1, max_length=100)
    date_from: str | None
    date_to: str | None
    period_basis: Literal["calendar_month", "calendar_quarter", "calendar_year", "financial_year", "unknown"]
    purpose: Literal["original", "correction", "draft"]
    correction_reference: str | None
    state: Literal["preparing", "needs_input", "prepared", "unsupported", "not_applicable"]
    trigger: Literal["closed_period", "client_requested", "payroll_due", "historical_check", "current_draft"]
    assessment: str = Field(min_length=1, max_length=4000)
    blockers: list[Blocker] = Field(max_length=50)
    checks: list[Check] = Field(max_length=7)
    artifacts: list[Artifact] = Field(max_length=30)
    external_evidence: list[ExternalEvidence] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def consistent(self):
        if (self.date_from is None) != (self.date_to is None):
            raise ValueError("Both exact period dates must be supplied or unknown")
        if self.date_from is not None:
            start, end = date.fromisoformat(self.date_from), date.fromisoformat(self.date_to)
            if str(start) != self.date_from or str(end) != self.date_to or start > end:
                raise ValueError("Invalid exact period")
            if self.period_basis == "calendar_month" and (
                    start.day != 1 or end.year != start.year or end.month != start.month
                    or end.day != calendar.monthrange(start.year, start.month)[1]):
                raise ValueError("Period is not an exact calendar month")
            if self.period_basis == "calendar_quarter" and (
                    start.day != 1 or start.month not in {1, 4, 7, 10}
                    or end.year != start.year or end.month != start.month + 2
                    or end.day != calendar.monthrange(end.year, end.month)[1]):
                raise ValueError("Period is not an exact calendar quarter")
            if self.period_basis == "calendar_year" and (
                    start.month != 1 or start.day != 1 or end.year != start.year
                    or end.month != 12 or end.day != 31):
                raise ValueError("Period is not an exact calendar year")
        if (self.purpose == "correction") != bool(self.correction_reference):
            raise ValueError("Corrections require their prior filing reference")
        if len({artifact.path for artifact in self.artifacts}) != len(self.artifacts):
            raise ValueError("Record each preparation artifact path once")
        if len({c.code for c in self.checks}) != len(self.checks):
            raise ValueError("Duplicate readiness check")
        if self.state == "prepared":
            if not self.date_from or self.period_basis == "unknown" or self.purpose == "draft" or self.blockers:
                raise ValueError("Prepared package requires exact period and no blockers")
            if {c.code for c in self.checks} != CHECKS or any(c.status != "passed" or not c.evidence for c in self.checks):
                raise ValueError("Prepared package requires all evidenced preparation checks")
            if not any(a.role == "review_pdf" and a.content_type == "application/pdf" for a in self.artifacts):
                raise ValueError("Prepared package requires a review PDF")
            delivery_only = self.kind == "payroll" and self.scope.split(":")[0] == "payslip_delivery"
            if self.kind in {"tva_periodic", "tva_annual", "payroll"} and not delivery_only:
                if not any(a.role == "filing_export" and a.schema_id for a in self.artifacts):
                    raise ValueError("Prepared declaration requires its applicable export/schema")
        return self


class Reply(StrictModel):
    language: Literal["en", "fr", "de", "lb"] | None = None
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)


class RecordAction(StrictModel):
    model: str
    reference: str
    action: str


class PayrollIssue(StrictModel):
    case_id: int = Field(gt=0)
    issue_id: int = Field(gt=0)


class PayrollPackage(StrictModel):
    model: Literal["eisledger.lu.payroll.review.package"]
    id: int = Field(gt=0)
    case_id: int = Field(gt=0)
    reference: str = Field(min_length=1)
    state: Literal["ready_for_expert_review"]
    payload_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class EmptyContext(StrictModel):
    pass


class Summary(StrictModel):
    actions: list[str]
    missing_information: list[str]
    odoo_records: list[RecordAction]
    risks: list[str]
    payroll_case_ids: list[Annotated[int, Field(gt=0)]]
    payroll_client_document_issues: list[PayrollIssue]
    payroll_review_packages: list[PayrollPackage]
    odoo_context: EmptyContext


class AgentResult(StrictModel):
    schema_version: Literal[2]
    status: AccountingStatus
    filing_preparations: list[Preparation] = Field(max_length=100)
    reply: Reply
    summary: Summary


def result_schema() -> dict:
    schema = AgentResult.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    # Structured output requires all properties, including nullable/defaulted ones.
    def required_fields(value):
        if isinstance(value, dict):
            if value.get("type") == "object":
                value["required"] = list(value.get("properties", {}))
                value["additionalProperties"] = False
            value.pop("default", None)
            for item in value.values():
                required_fields(item)
        elif isinstance(value, list):
            for item in value:
                required_fields(item)
    required_fields(schema)
    return schema
