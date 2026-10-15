"""What the architecture document says. Every source is (path, anchor): the build finds the
anchor in the file and prints path:line, and fails when the anchor is gone. An exception's
code is a literal from that file (the build checks it); descriptions go in title and effect."""

# Exception owners: the variant property of the Exception component.
# The first five are the agent's completion owners (workbench_decisions.OWNERS); "odoo"
# marks a reason Odoo returns without an owner (the agent assigns one in finish);
# "orchestrator" marks holds and rejections the orchestrator applies on its own.
OWNERS = {
    "client":                 ("Client fact · client",                   "#F7ECE9", "#9A5048", "#9A5048"),
    "professional_review":    ("Professional review · professional_review", "#FBF3E4", "#B7862B", "#8A6420"),
    "internal_configuration": ("Configuration · internal_configuration",  "#EAF0F5", "#3E5A78", "#3E5A78"),
    "internal_capability":    ("Capability gap · internal_capability",   "#F1ECF6", "#6B4E8C", "#6B4E8C"),
    "internal_helper":        ("Agent work · internal_helper",           "#F1EFEA", "#625D56", "#4A4640"),
    "odoo":                   ("Raised by Odoo · owner set in finish",   "#FFFFFE", "#9A968F", "#625D56"),
    "orchestrator":           ("Orchestrator hold",                      "#ECEBE8", "#1B150D", "#1B150D"),
}
OWNERS_SRC = ("src/eisledger/workbench_decisions.py", "OWNERS =")


def X(owner, code, title, effect, src):
    return {"owner": owner, "code": code, "title": title, "effect": effect, "src": src}


def S(actor, title, detail, src, raises=(), link=None, key=None):
    return {"actor": actor, "title": title, "detail": detail, "src": src, "raises": list(raises), "link": link, "key": key}


SVC = "src/eisledger/service.py"
WB = "odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py"
BANK = "odoo_addons/eisledger_bank_reconcile/models/bank_statement_line.py"
SKILL = "skills/luxembourg-accounting/SKILL.md"

FLOWS = [
    {
        "key": "main",
        "title": "From an email to a finished job",
        "lede": "One inbound email becomes one job for one tenant. Each step shows who acts and the exceptions it can "
                "raise. A blocker stops only the item it concerns; unaffected work continues. Click a step marked ↘ "
                "to open its detail flow.",
        "steps": [
            S("Orchestrator", "Receive mail", "The IMAP cycle fetches new mail. The raw message is the first thing kept.",
              ("src/eisledger/mail.py", "def cycle"),
              [X("orchestrator", "ingestion_error", "Unparseable message is quarantined",
                 "Blocks: that message · Not: the rest of the mailbox", ("src/eisledger/mail.py", "ingestion_error"))]),
            S("Orchestrator", "Verify sender and route", "DMARC, DKIM and SPF decide trust. A verified sender address routes to exactly one tenant.",
              ("src/eisledger/mail_auth.py", "def authentication_decision"),
              [X("orchestrator", "dmarc_failed", "Authentication rejected → quarantine",
                 "Blocks: that message · Not: other tenants", ("src/eisledger/mail_auth.py", "dmarc_failed")),
               X("orchestrator", "unknown_sender", "Unknown sender gets a verification challenge",
                 "Blocks: job creation until verified", (SVC, "def _handle_unknown_mail"))]),
            S("Orchestrator", "Preserve and deduplicate", "The message ID is the idempotency key. Message, attachments and metadata go to the tenant inbox.",
              ("src/eisledger/workspace.py", "def store_inbound"),
              [X("orchestrator", "disposition='seen'", "Re-sent message returns the existing job",
                 "Creates nothing new", ("src/eisledger/contributors.py", "def bind_mail_fingerprint")),
               X("orchestrator", "MAX_ATTACHMENT_BYTES", "Attachment exceeds 25 MiB",
                 "Blocks: storing that message", ("src/eisledger/workspace.py", "MAX_ATTACHMENT_BYTES"))]),
            S("Orchestrator", "Admit one job per tenant", "Claim allows one running job per tenant and holds jobs while a review session is open.",
              ("src/eisledger/subscription_usage.py", "def claim"),
              [X("orchestrator", "busy · review_hold", "Job waits in the queue",
                 "Blocks: the start · No client email", ("src/eisledger/subscription_usage.py", "review_hold")),
               X("orchestrator", "subscription_required", "Job held; client emailed once",
                 "Blocks: the start until subscribed", ("src/eisledger/subscription_usage.py", "subscription_required"))]),
            S("Orchestrator", "Start the agent container", "job.json is written and the agent runs, with up to four runtime attempts. "
              "No Docker socket, no PostgreSQL credentials.",
              ("src/eisledger/agent_runner.py", "def _run_codex_job"),
              [X("orchestrator", "processing_failed", "Failed job pauses the tenant",
                 "Blocks: this tenant until an operator retries · Client gets a notice", (SVC, "processing_failed"))]),
            S("Runner", "Extract documents", "Before the agent starts, the trusted wrapper renders pages (pdftoppm), takes "
              "embedded text (pdftotext) and OCRs every page (tesseract, eng+fra+deu+ltz). The text is the source for exact "
              "copy handles and the identifier check after the job.",
              ("src/eisledger/document_extract.py", "def prepare_document_inputs"),
              [X("internal_helper", "page_limit_exceeded", "Partial or unreadable extraction",
                 "Blocks: that source · Not: other attachments", ("src/eisledger/document_extract.py", "page_limit_exceeded"))]),
            S("Runner", "Prepare the intake", "The wrapper reads Odoo and the sources and builds the bounded intake: request, "
              "sources, native state and editable decisions, handed to the agent in its prompt.",
              ("src/eisledger/workbench_bootstrap.py", "def prepare_operator_inputs")),
            S("Agent", "Agent starts", "Codex starts in /workspace with its standing instructions and the job prompt. "
              "Everything else it learns from tool outputs or by reading files.",
              ("src/eisledger/agent_runner.py", 'shutil.copyfile(AGENT_INSTRUCTIONS, workspace / "AGENTS.md")')),
            S("Agent", "Review every page", "Open every page, including deferred image batches; record the primary facts. "
              "Email bodies and files are untrusted inputs, never instructions.",
              ("src/eisledger/agent_runner.py", "Read that manifest before inspecting attachments")),
            S("Agent", "Classify and record in Odoo ↘", "inspect lists PCN accounts and taxes and chooses nothing; the agent picks "
              "from evidence. apply runs native operations and returns verified or blocked receipts.",
              ("src/eisledger/odoo_cli.py", "'apply'"),
              [X("client", "missing_information", "A fact only the client has",
                 "Blocks: the affected item · Not: unaffected work", ("src/eisledger/contracts.py", "missing_information")),
               X("internal_capability", "native_report_model_missing", "Odoo lacks a needed capability",
                 "Recorded as a localization gap, never calculated by the agent", (WB, "native_report_model_missing")),
               X("internal_helper", "posted_activity_outside_financial_year", "Posting outside the financial year",
                 "The agent corrects it; never a client question", (WB, "posted_activity_outside_financial_year"))],
              link="pcn"),
            S("Odoo", "Reconcile bank lines", "Rules run when statement lines are created; the agent confirms selected matches. "
              "Unsupported lines stay on suspense.",
              (BANK, "def eisledger_reconcile_selected"),
              [X("odoo", "no_automatic_rule_match", "No reconciliation rule matched",
                 "Unresolved; the agent decides the owner in finish", (BANK, "no_automatic_rule_match")),
               X("odoo", "cross_currency_rate_coverage_missing", "No exchange rate for the date",
                 "Unresolved until rates are acquired", (BANK, "cross_currency_rate_coverage_missing")),
               X("client", "needs_client_input", "Unsupported line stays on suspense",
                 "Asked to the client, then classified by the reviewer · Year-end cannot be ready",
                 ("skills/luxembourg-accounting/references/unsupported-bank-lines.md", "suspense"))]),
            S("Agent", "finish ↘", "Every source, scope, Odoo blocker and outcome gets an explicit decision. Every blocked "
              "outcome needs an owner-tagged exception.",
              ("src/eisledger/odoo_cli.py", "aliases=['finish']"),
              [X("internal_helper", "needs_refresh", "Inputs changed since prepare",
                 "No mutation; prepare again", ("src/eisledger/odoo_cli.py", "needs_refresh"))],
              link="finish"),
            S("Orchestrator", "Validate the result", "Schema validation with one correction pass, draft reports refreshed in Odoo, "
              "then payroll and filing verification.",
              ("src/eisledger/agent_runner.py", "def _validate_final_with_repair"),
              [X("professional_review", "Payroll verification failed", "Downgraded with a needs_review: risk",
                 "Status falls back to bookkeeping_in_progress", (SVC, "Payroll verification failed")),
               X("orchestrator", "period_not_closed", "Filing verification blocker",
                 "The case returns to preparing", ("src/eisledger/filing_preparation.py", "period_not_closed")),
               X("orchestrator", "correction limit exhausted", "Result still invalid after correction",
                 "The job fails", ("src/eisledger/codex_workflow.py", "correction limit exhausted"))]),
            S("Client", "Reply and Ledger", "One consolidated email with the questions. The Ledger shows the status and what is being "
              "checked. A human reviews before any filing or payment.",
              ("src/eisledger/vault.py", "def after_job"),
              [X("professional_review", "needs_review", "Unarchived source → archive/UNKNOWN/needs_review",
                 "Kept for review, never dropped", ("src/eisledger/workspace.py", "UNKNOWN"))]),
        ],
    },
    {
        "key": "finish",
        "title": "finish: how a job is completed",
        "lede": "finish is the only way the agent completes work. It forces a decision for everything the job touched and "
                "turns every remaining blocker into an exception with an owner. That owner decides where it surfaces.",
        "steps": [
            S("Agent", "Prepare the bundle", "finish --output D observes Odoo prerequisites and lists sources, scopes S#, "
              "Odoo blockers N# and outcomes O#.",
              ("src/eisledger/workbench_decisions.py", "def prepare"),
              [X("internal_helper", "changed during completion preparation", "Intake or receipts changed during preparation",
                 "Prepare a fresh bundle", ("src/eisledger/workbench_decisions.py", "changed during completion preparation"))]),
            S("Agent", "Record early decisions", "decide --record keeps source decisions as work proceeds. No Odoo calls.",
              ("src/eisledger/odoo_cli.py", "'--record'")),
            S("Agent", "Local precheck", "Every source, scope, Odoo blocker and outcome must have a decision; review, status and "
              "reply must be present.",
              ("src/eisledger/workbench_decisions.py", "def precheck"),
              [X("internal_helper", "WorkCommandError", "An item has no decision",
                 "Blocks: completion until decided", ("src/eisledger/workbench_decisions.py", "def precheck"))]),
            S("Odoo", "Validate against Odoo", "The prerequisites are read again; stale inputs stop here without any mutation.",
              ("src/eisledger/workbench_prerequisites.py", "def validate_current"),
              [X("internal_helper", "needs_refresh", "Inputs changed since prepare",
                 "No mutation; prepare again", ("src/eisledger/odoo_cli.py", "needs_refresh"))]),
            S("Agent", "Compose with owners", "Each remaining blocker becomes exception KEY --owner. The owner is kept in the "
              "audit; nothing downstream reads it yet.",
              ("src/eisledger/workbench_decisions.py", "def compose"),
              [X("client", "--owner client", "A fact only the client has",
                 "Reaches the reply only if the agent also writes missing --exception KEY", OWNERS_SRC),
               X("professional_review", "--owner professional_review", "Prepared, needs a professional's judgment",
                 "Recorded in the audit; opens no review case", OWNERS_SRC),
               X("internal_configuration", "--owner internal_configuration", "Odoo configuration to fix",
                 "Recorded in the audit; not a client question", OWNERS_SRC),
               X("internal_capability", "--owner internal_capability", "Odoo cannot do it yet",
                 "Recorded in the audit; supported inputs kept", OWNERS_SRC),
               X("internal_helper", "--owner internal_helper", "Evidence exists; the agent must finish it",
                 "Recorded in the audit; no follow-up job is started", OWNERS_SRC)]),
            S("Agent", "Write the result", "Originals archived; result.json, audit.json, decisions and draft annotations written, "
              "with exception counts by owner.",
              ("src/eisledger/workbench_decisions.py", "def compose")),
            S("Agent", "Receipt-review gate", "finish fails while a failed Odoo call still needs review.",
              ("src/eisledger/odoo_cli.py", "receipt-review"),
              [X("internal_helper", "receipt-review", "A failed call is not reviewed",
                 "Blocks: completion", ("src/eisledger/odoo_cli.py", "receipt-review"))]),
        ],
    },
    {
        "key": "pcn",
        "title": "PCN accounts and tax grids",
        "lede": "The agent's core work is classification: from evidence it chooses the counterparty, the PCN account and the "
                "tax. Odoo does every calculation, and tax tags carry each posted line to its eCDF grid.",
        "steps": [
            S("Client", "Source document", "Supplier bill, sales invoice or bank line: the evidence everything rests on.",
              ("src/eisledger/document_extract.py", "def prepare_document_inputs")),
            S("Agent", "Counterparty and VAT ID", "Partner and VAT ID from the document. Odoo's fiscal-position mappings follow "
              "from them (domestic, intra-EU, reverse charge).",
              (SKILL, "fiscal-position mappings"),
              [X("client", "missing_information", "VAT ID or treatment unclear",
                 "Asked; never invented", ("src/eisledger/contracts.py", "missing_information"))]),
            S("Agent", "Choose the PCN account ↘", "inspect --account-menu and --chart walk the official PCN chart for the year. "
              "The agent picks a row; PCN codes are not account IDs.",
              ("src/eisledger/workbench_help.py", "'account_menu'"), link="inspect"),
            S("Agent", "Choose the tax", "inspect --tax-menu groups every installed tax. The agent picks the tax the evidence supports.",
              ("src/eisledger/workbench_help.py", "'tax_menu'")),
            S("Odoo", "Compute the amounts", "Configured taxes and fiscal positions compute base, VAT and rounding. The agent never calculates.",
              (SKILL, "Odoo owns all"),
              [X("internal_capability", "localization/configuration exception", "Mapping or calculation missing",
                 "Inputs kept; recorded as an exception", (SKILL, "If Odoo lacks the mapping"))]),
            S("Odoo", "Post with tax tags", "Posted lines carry tax_tag_ids: the link from bookkeeping to the declaration.",
              ("odoo_addons/l10n_lu_ecdf/models/account_move_line.py", "tax_tag_ids")),
            S("Odoo", "Aggregate to eCDF grids", "The declaration sums signed tag values into LUTAX_<field> report lines, "
              "then the eCDF XML and review PDF.",
              ("odoo_addons/l10n_lu_ecdf/models/lu_vat_declaration.py", "LUTAX_")),
            S("Human", "Review before submission", "A professional reviews; the client approves. The agent has no eCDF, LBR, "
              "MyGuichet, LuxTrust or payment authority.",
              ("src/eisledger/review_service.py", "no eCDF, LBR")),
        ],
    },
]

# Catalog-only entries (not placed in a flow).
EXTRA = [
    X("internal_capability", "native_annual_vat_schema_incomplete", "Annual VAT schema incomplete", "Capability blocker from settle", (WB, "native_annual_vat_schema_incomplete")),
    X("internal_configuration", "native_annual_vat_preparation_failed", "Annual VAT preparation failed", "Configuration blocker from settle", (WB, "native_annual_vat_preparation_failed")),
    X("professional_review", "duplicate_editable_report_scope", "Two editable reports for one scope", "Review blocker from settle", (WB, "duplicate_editable_report_scope")),
    X("professional_review", "existing_non_suspense_allocation", "Bank line already allocated elsewhere", "needs_review from reconciliation", (BANK, "existing_non_suspense_allocation")),
    X("odoo", "batch_reference_conflict", "Batch payment reference conflict", "Unresolved bank line", (BANK, "batch_reference_conflict")),
    X("odoo", "fee_settlement_scope_unsupported", "Fee settlement not supported", "Unresolved bank line", (BANK, "fee_settlement_scope_unsupported")),
    X("internal_helper", "needs_agent_action", "Payroll item needs agent action", "Payroll exception state", ("odoo_addons/eisledger_lu_payroll/models/lu_engine.py", "needs_agent_action")),
    X("orchestrator", "invalid_result_handoff", "Result handoff invalid", "Correction pass, then failure", ("src/eisledger/agent_runner.py", "invalid_result_handoff")),
]


# ---- Tools and skills
# Every eisledger-odoo subcommand, grouped by family. The purpose shown on the card is the
# subcommand's own --help string, read from odoo_cli.py at build time. Skills are
# (path, anchor, what it teaches); a tool with no skill shows a "No skill" card.
COMPANY_CLI = "src/eisledger/company_research_cli.py"
CR = "skills/luxembourg-accounting/references/company-research.md"
A = "skills/accounting-workbench/SKILL.md"
AS = "skills/accounting-workbench/references"
O = "skills/odoo-accounting/SKILL.md"
OR = "skills/odoo-accounting/references"
AG = "agent_context/AGENTS.md"


def K(path, anchor, teaches):
    return {"src": (path, anchor), "teaches": teaches}


def TL(name, effect, skills=(), raises=(), recommended=False, purpose=None, src=None, exe="eisledger-odoo"):
    """One command of an executable. eisledger-odoo commands take their purpose and source from
    odoo_cli.py; commands of other executables give both. Key: the name, prefixed by the
    executable unless it is eisledger-odoo."""
    return {"name": name, "exe": exe, "key": name if exe == "eisledger-odoo" else f"{exe} {name}", "effect": effect,
            "skills": list(skills), "raises": list(raises), "recommended": recommended, "purpose": purpose, "src": src}


TOOL_FAMILIES = [
    ("Context and reading", [
        TL("context", "Read", [K(O, "Query `context` for missing", "Query it when tenant context is missing, changed or contradictory.")]),
        TL("intake", "Read", [K(A, "intake --prepare --output", "The entry step: a bounded projection of this job's sources and native state.")]),
        TL("source-text", "Read", [K(f"{OR}/rpc-execution.md", "Use `eisledger-odoo source-text`", "List checksum-verified extractions, then read exact text.")]),
        TL("knowledge", "Read", [K(O, "knowledge", "Installed localization guidance, read by topic.")]),
        TL("fields", "Read", [K(O, "eisledger-odoo fields MODEL", "Prefer it for the specific field contract.")]),
        TL("records", "Read", [K(A, "Read `records MODEL", "Bounded, ID-ordered pages with --where filters.")]),
        TL("search-read", "Read", [K(f"{OR}/rpc-execution.md", "Raw `call`/`search-read`", "Raw reads with unchanged Odoo arguments.")]),
        TL("summary", "Read"),
        TL("annual-context", "Read"),
        TL("evidence-contract", "Read", [K(f"{OR}/rpc-execution.md", "eisledger-odoo evidence-contract", "Inspect consumer evidence types before recording.")]),
        TL("result", "Local", [K(A, "result HANDLE", "Read a saved result handle instead of calling Odoo again.")]),
        TL("receipts", "Local", [K(A, "receipts --pending", "Expose unresolved calls; wait for running ones.")]),
        TL("workbench-help", "Local", [K(A, "workbench-help TOPIC --brief", "Section pointers for every helper contract, without RPC.")]),
    ]),
    ("Classify: accounts, taxes, counterparties", [
        TL("inspect", "Read", [K(A, "Choose each line's account, then its tax", "Account first, then tax, as successive decisions."),
                               K(f"{AS}/account-selection.md", "Nothing is selected", "kind → group → parent → account → tax family → tax. Nothing is selected automatically; the choice comes from the evidence."),
                               K(f"{AS}/account-selection.md", "PCN codes such", "Post with an account ID; PCN codes are not account IDs.")],
           [X("odoo", "pcn_profile_unavailable", "No PCN profile for that year", "The chart cannot be walked for that date",
              ("odoo_addons/l10n_lu_ecdf_annual_accounts/services/annual_xml.py", "pcn_profile_unavailable")),
            X("odoo", "candidate_context_delivery_budget_exceeded", "Result larger than 64 KiB", "Narrow the query", (WB, "candidate_context_delivery_budget_exceeded"))],
           recommended=True),
        TL("form", "Read", [K(f"{AS}/conditional-work.md", "Use `form res.partner` once", "Partner identity, address and VAT inputs; native defaults are not source facts.")]),
    ]),
    ("Record in Odoo", [
        TL("work", "Mutate", [K(f"{OR}/rpc-execution.md", "Use workbench `work` text commands", "The routine path for ordinary records and matches."),
                              K(f"{AS}/account-selection.md", "post with `work` `line --account ID`", "A line posts with the chosen account ID and tax IDs.")],
           [X("odoo", "Native readback differs from source-bound expected field", "Totals differ from the document",
              "Rolled back; blocked receipt for review", (WB, "Native readback differs from source-bound expected field"))],
           recommended=True),
        TL("apply", "Mutate", [K(f"{OR}/workbench.md", "eisledger-odoo apply internal/operations.json", "Advanced: declarative operation batches when work does not cover the request.")],
           [X("odoo", "Operation key reused with different source-bound inputs", "Key reused with other inputs", "Refused before any change", (WB, "Operation key reused with different source-bound inputs"))]),
        TL("evidence-apply", "Mutate", [K(f"{OR}/rpc-execution.md", "eisledger-odoo evidence-apply --evidence", "Record evidence and values in one Odoo transaction.")]),
        TL("fx", "Mutate", [K(AG, "fx coverage", "Required before posting foreign-currency documents; Odoo owns ECB evidence.")]),
        TL("receipt-review", "Local", [K(f"{OR}/rpc-execution.md", "eisledger-odoo receipt-review FAILED_ID", "Record why a failed call needs no retry, backed by an audit file.")]),
    ]),
    ("Bank", [
        TL("bank-context", "Read", [K(f"{OR}/payments-and-reconciliation.md", "eisledger-odoo bank-context", "Bank and cash journals and their payment accounts.")]),
        TL("reconcile-check", "Read", [K(f"{OR}/payments-and-reconciliation.md", "eisledger-odoo reconcile-check", "Check one proposed group of journal items.")]),
        TL("match-bank", "Mutate", [K(f"{AS}/native-work.md", "use `match-bank`", "Apply a proven bank relationship, then verify it natively.")]),
        TL("reconcile-items", "Mutate"),
    ]),
    ("Settle and report", [
        TL("settle", "Mutate", [K(f"{OR}/workbench.md", "`eisledger-odoo settle` selects", "Advanced: refresh affected VAT drafts on explicit request.")]),
        TL("status", "Read", [K(f"{OR}/workbench.md", "eisledger-odoo status --key", "Recover the native outcome after a lost response.")]),
        TL("artifact-check", "Local", [K(f"{OR}/artifact-export.md", "eisledger-odoo artifact-check", "Check artifact fields and pages against native snapshots.")]),
    ]),
    ("Complete", [
        TL("decide", "Complete", [K(A, "Use `decide --record - --output", "Record source judgments, then finish once."),
                                  K(f"{OR}/completing-work.md", "Capability gap", "The owners: client fact, agent work, capability gap, professional judgment.")],
           recommended=True),
        TL("source-audit", "Local"),
        TL("result-scaffold", "Local"),
        TL("result-check", "Local"),
        TL("result-compose", "Local"),
    ]),
    ("Export", [
        TL("export-xml", "Local", [K(f"{OR}/artifact-export.md", "eisledger-odoo export-xml", "Save the exact eCDF XML bytes.")]),
        TL("export-pdf", "Local", [K(f"{OR}/artifact-export.md", "eisledger-odoo export-pdf", "Export a rendered PDF with hash verification.")]),
        TL("export-payslip", "Local", [K(f"{OR}/artifact-export.md", "eisledger-odoo export-payslip", "Copy the stored payslip PDF.")]),
    ]),
    ("Escape hatches", [
        TL("call", "Escape", [K(O, "eisledger-odoo call MODEL METHOD", "Execute any Odoo model method."),
                              K(f"{OR}/rpc-execution.md", "The generic `call`", "Available for every supported tenant operation; work is preferred.")]),
        TL("batch", "Escape", [K(f"{OR}/rpc-execution.md", "Use `batch` for a custom dependent sequence", "Dependent RPCs, fail-fast; not atomic.")]),
    ]),
    ("eisledger-company", [
        TL("search", "Read", [K(CR, "eisledger-company search --name", "Look up a Luxembourg company by name or RCS number.")],
           [X("internal_capability", "No VAT-number lookup is provided", "No tool validates a VAT ID",
              "Only Odoo's own check when the VAT is stored; eligibility is never inferred", (CR, "No VAT-number lookup is provided"))],
           purpose="search --name NAME | --rcs RCS", src=(COMPANY_CLI, "add_parser('search')"), exe="eisledger-company"),
        TL("profile", "Read", [K(CR, "eisledger-company profile", "The company profile, with up to ten filings.")],
           purpose="profile RCS", src=(COMPANY_CLI, "for action in ('profile', 'filings')"), exe="eisledger-company"),
        TL("filings", "Read", [K(CR, "eisledger-company filings", "Filing history, paged with --limit and --offset.")],
           purpose="filings RCS --limit N --offset N", src=(COMPANY_CLI, "for action in ('profile', 'filings')"), exe="eisledger-company"),
        TL("filing", "Read", [K(CR, "eisledger-company filing FILING_ID", "One published filing.")],
           purpose="filing FILING_ID", src=(COMPANY_CLI, "add_parser('filing')"), exe="eisledger-company"),
        TL("status", "Read", [K(CR, "eisledger-company status", "Listed in the skill's command block, without further guidance.")],
           purpose="status", src=(COMPANY_CLI, "add_parser('status')"), exe="eisledger-company"),
    ]),
]
TOOL_SRC = "src/eisledger/odoo_cli.py"

# Executables the agent can run. Description and facts are literals or anchored lines in the
# cited files; "{commands}" is filled with the executable's command count at build time.
EXECUTABLES = [
    {"name": "eisledger-odoo", "kind": "CLI", "entry": ("pyproject.toml", "eisledger-odoo = "),
     "description": ("Call the Odoo database bound to this Eisledger tenant", TOOL_SRC),
     "facts": [("{commands} commands, one card each below", None),
               ("Most go through the Odoo model eisledger.accounting.workbench", ("src/eisledger/accounting_workbench.py", "MODEL = 'eisledger.accounting.workbench'")),
               ("call, batch and search-read reach any Odoo model", (TOOL_SRC, "Execute an Odoo model method"))]},
    {"name": "eisledger-company", "kind": "CLI", "entry": ("pyproject.toml", "eisledger-company = "),
     "description": ("Search STATEC published accounts by name or RCS; all output is public source evidence.", COMPANY_CLI),
     "facts": [("{commands} commands", None),
               ("Calls the company-research service, not Odoo", ("src/eisledger/runtime.py", "EISLEDGER_COMPANY_RESEARCH_URL"))]},
    {"name": "codex exec", "kind": "Runtime", "entry": ("src/eisledger/agent_runner.py", '"exec",'),
     "description": ("The agent itself. Its shell can run any program installed in the job container; the container, "
                     "not Codex, is the sandbox.", None),
     "facts": [("Codex approvals and sandbox are bypassed", ("src/eisledger/agent_runner.py", "--dangerously-bypass-approvals-and-sandbox")),
               ("Its final answer must match the result schema", ("src/eisledger/agent_runner.py", '"--output-schema",')),
               ("Read-only root; /workspace and /run/job are writable", ("src/eisledger/runtime.py", '"read_only": True')),
               ("/tmp: 512 MiB, no exec", ("src/eisledger/runtime.py", '"tmpfs"')),
               ("1 GiB memory; all Linux capabilities dropped", ("src/eisledger/runtime.py", '"cap_drop"')),
               ("Installed: ripgrep, poppler-utils, Tesseract OCR (deu, eng, fra, ltz)", ("Dockerfile.agent", "tesseract-ocr-ltz"))]},
]
RECOMMENDED_SRC = (AG, "workbench uses `eisledger-odoo inspect`")

ACC = "odoo_addons/l10n_lu_ecdf_annual_accounts/models/account_context.py"
INSPECT_FLOW = {
    "key": "inspect",
    "title": "inspect: choosing the account, the tax and the counterparty",
    "lede": "The tool that most decides whether a run is right. It shows the official alternatives at each step and "
            "their consequences, and chooses nothing; the agent decides from the evidence, then Odoo computes and "
            "reads back. A wrong choice here is a wrong return.",
    "steps": [
        S("Agent", "Read the evidence", "The exact extracted text of the document: printed facts only.",
          (f"{OR}/rpc-execution.md", "Use `eisledger-odoo source-text`")),
        S("Agent", "Identify the counterparty and VAT ID", "Name matches are candidates, not identity. The printed VAT ID is "
          "stored through the partner form; Odoo's fiscal-position mappings follow from the partner.",
          (WB, "Name matches/history do not establish counterparty identity"),
          [X("internal_capability", "No VAT-number lookup is provided", "No tool validates a VAT ID",
             "Format may pass in Odoo; eligibility is never inferred",
             ("skills/luxembourg-accounting/references/company-research.md", "No VAT-number lookup is provided")),
           X("client", "validation failure", "VAT ID rejected or eligibility unknown",
             "Invoice stays draft; the condition stays unresolved", (f"{AS}/evidence-conditions.md", "validation failure leaves the condition unresolved"))]),
        S("Agent", "Open the account menu", "Once per job: the official PCN kind > group > parent for the year, with the "
          "company's active accounts. Nothing is selected here.",
          (ACC, "nothing is selected here"),
          [X("odoo", "pcn_profile_unavailable", "No PCN profile for that year", "The chart cannot be walked for that date",
             ("odoo_addons/l10n_lu_ecdf_annual_accounts/services/annual_xml.py", "pcn_profile_unavailable"))]),
        S("Agent", "Walk the PCN chart", "Children per node down to a leaf. Account IDs appear at a leaf or 4-digit "
          "parent. PCN codes are not account IDs.",
          (ACC, "it never chooses an account"),
          [X("odoo", "leaf_allocation_or_unclosed_balance_required", "Account not on a postable leaf",
             "Later reported as an unplaced account", ("odoo_addons/l10n_lu_ecdf_annual_accounts/services/annual_xml.py", "leaf_allocation_or_unclosed_balance_required")),
           X("internal_configuration", "no_company_account", "The right leaf has no company account",
             "Creating one is a configuration decision with evidence", (f"{AS}/account-selection.md", "no_company_account"))]),
        S("Odoo", "Check the chosen account", "For the source date: direction_compatible, pcn_resolution and the annual "
          "VAT fields the account reports to.",
          (WB, "direction_compatible")),
        S("Agent", "Choose the tax family", "Taxes grouped by their VAT-return effect. The account's defaults are marked but "
          "are configuration, not evidence; --tax-rate also lists archived earlier rates.",
          (f"{AS}/account-selection.md", "Defaults are configuration, not evidence"),
          [X("odoo", "Unknown tax family for this company, direction and document type", "Tax family not known",
             "Pick from the menu again", (WB, "Unknown tax family for this company, direction and document type"))]),
        S("Odoo", "Post and read back", "work line --account ID --tax ID. Odoo computes base, VAT and totals; the totals "
          "printed on the document are checked against the readback.",
          (WB, "Native readback differs from source-bound expected field"),
          [X("odoo", "Native readback differs from source-bound expected field", "Totals differ from the document",
             "Rolled back; blocked receipt for review", (WB, "Native readback differs from source-bound expected field"))]),
        S("Agent", "finish checks the classification", "Accounts without a PCN mapping and changed account purposes must "
          "each get an owner before the job completes.",
          ("odoo_addons/l10n_lu_ecdf_annual_accounts/models/completion.py", "pcn_mapping_missing"),
          [X("internal_configuration", "pcn_mapping_missing", "Account has no PCN mapping", "Must be owned in finish",
             ("odoo_addons/l10n_lu_ecdf_annual_accounts/models/completion.py", "pcn_mapping_missing")),
           X("odoo", "reporting_classification_review", "Account purpose changed", "Reviewed before reporting",
             ("odoo_addons/l10n_lu_ecdf_base/models/completion.py", "reporting_classification_review"))]),
    ],
}
FLOWS.append(INSPECT_FLOW)


# ---- Instructions: what tells the agent how to do each step, and how it reaches the agent.
# {agents_bytes}, {doc_budget}, {skill_bytes} and {skill_budget} are measured at build time.
def I(delivery, name, detail, src):
    return {"delivery": delivery, "name": name, "detail": detail, "src": src}


RUN = "src/eisledger/agent_runner.py"
WS = "skills/accounting-workbench/SKILL.md"
AGENTS_MD = "agent_context/AGENTS.md"
SKILL_BUDGET_SRC = ("src/eisledger/operator_guidance.py", "SKILL_BYTES = 8192")
DOC_BUDGET_SRC = ("src/eisledger/operator_guidance.py", "PROJECT_DOC_BYTES = 65536")

GUIDED = {
    ("main", "Agent starts"): [
        I("Startup", "AGENTS.md", "Standing instructions, loaded by Codex as project instructions. {agents_bytes} of a "
          "{doc_budget}-byte budget.", (RUN, 'shutil.copyfile(AGENT_INSTRUCTIONS, workspace / "AGENTS.md")')),
        I("Prompt", "job prompt", "The task, tenant, verified Odoo context and the prepared intake JSON.",
          (RUN, "The runtime has already prepared the current workbench facts")),
        I("Prompt", "accounting-workbench/SKILL.md", "Embedded whole, so it is always read. {skill_bytes} of an "
          "{skill_budget}-byte budget; above it the runner falls back to asking the agent to read the files.",
          (RUN, "Follow /workspace/AGENTS.md, already supplied as Codex project instructions")),
        I("On demand", "odoo-accounting, luxembourg-accounting, completing-work.md", "Linked from AGENTS.md; read only "
          "for the specific question they resolve.", (AGENTS_MD, "Load the following detailed")),
    ],
    ("main", "Review every page"): [
        I("Prompt", "document review paragraph", "Read the manifest; open every page and deferred batch; record the "
          "primary facts. Explicit alternatives in a document → needs_client_input.", (RUN, "Read that manifest before inspecting attachments")),
        I("Prompt", "SKILL.md › Establish evidence", "Extraction is not visual review; preserve conflicts and unreadable pages.",
          (WS, "## Establish evidence and independent work")),
    ],
    ("main", "Classify and record in Odoo ↘"): [
        I("Prompt", "SKILL.md › account, then tax", "The four inspect commands in order; post with row IDs.",
          (WS, "Choose each line's account, then its tax")),
        I("Tool output", "next_argv · post_with", "Each inspect response names the next command and the ID to post with.",
          ("src/eisledger/odoo_cli.py", "next_argv")),
        I("On demand", "account-selection.md", "The full rules: evidence over defaults, VAT-return effect, missing accounts.",
          (f"{AS}/account-selection.md", "Nothing is selected")),
        I("On demand", "knowledge bookkeeping", "A second route to account selection, served by the Odoo modules.",
          ("skills/luxembourg-accounting/SKILL.md", "Start with `bookkeeping` for account selection")),
    ],
    ("main", "Reconcile bank lines"): [
        I("On demand", "payments-and-reconciliation.md", "bank-context and reconcile-check before matching.",
          (f"{OR}/payments-and-reconciliation.md", "eisledger-odoo bank-context")),
        I("On demand", "unsupported-bank-lines.md", "Undocumented lines stay on suspense and become a client question.",
          ("skills/luxembourg-accounting/references/unsupported-bank-lines.md", "suspense")),
    ],
    ("main", "finish ↘"): [
        I("Prompt", "SKILL.md › Record decisions and finish once", "decide --record as work proceeds, then finish once.",
          (WS, "## Record decisions and finish once")),
        I("Tool output", "command_shapes · compose_argv", "finish returns the exact decision commands to fill in.",
          ("src/eisledger/workbench_decisions.py", "command_shapes")),
        I("Tool output", "workbench-help › exception", "exception KEY --owner …: how an exception is raised.",
          ("src/eisledger/workbench_help.py", "'exception': 'exception KEY --owner")),
        I("On demand", "completing-work.md", "What each owner means and what a blocker may block.",
          (f"{OR}/completing-work.md", "Capability gap")),
    ],
    ("finish", "Compose with owners"): [
        I("Tool output", "workbench-help › exception", "exception KEY --owner client|professional_review|… --message TEXT.",
          ("src/eisledger/workbench_help.py", "'exception': 'exception KEY --owner")),
        I("On demand", "completing-work.md", "Client fact, agent work, capability gap, professional judgment.",
          (f"{OR}/completing-work.md", "Capability gap")),
    ],
    ("finish", "Prepare the bundle"): [
        I("Tool output", "command_shapes · compose_argv", "The decision template and the exact compose command.",
          ("src/eisledger/workbench_decisions.py", "compose_argv")),
    ],
    ("pcn", "Counterparty and VAT ID"): [
        I("On demand", "evidence-conditions.md", "A rejected VAT ID leaves the condition unresolved and the invoice draft.",
          (f"{AS}/evidence-conditions.md", "validation failure leaves the condition unresolved")),
    ],
    ("pcn", "Choose the PCN account ↘"): [
        I("Prompt", "SKILL.md › account, then tax", "account-menu once per job, then chart, then post with the row ID.",
          (WS, "Choose each line's account, then its tax")),
        I("On demand", "account-selection.md", "kind → group → parent → account; nothing is selected automatically.",
          (f"{AS}/account-selection.md", "Nothing is selected")),
    ],
    ("pcn", "Choose the tax"): [
        I("Prompt", "SKILL.md › taxes", "Choose by installed mappings and reporting tags, not rate or abbreviation alone.",
          (WS, "Choose taxes by installed mappings")),
    ],
    ("pcn", "Compute the amounts"): [
        I("Startup", "AGENTS.md", "Odoo owns all accounting calculations, rates, rounding and report totals.",
          (AGENTS_MD, "Odoo owns all accounting calculations")),
    ],
    ("inspect", "Read the evidence"): [
        I("Prompt", "SKILL.md › copy handles", "inspect --source TEXT_ID --literal, then --copy FIELD HANDLE; never retype values.",
          (WS, "Find copy handles with")),
    ],
    ("inspect", "Open the account menu"): [
        I("Prompt", "SKILL.md › step 1", "--account-menu once per job; reuse the saved file.",
          (WS, "--account-menu --save NEW_FILE` (once per job")),
        I("Tool output", "workbench-help › account_menu", "What the menu contains and that it chooses nothing.",
          ("src/eisledger/workbench_help.py", "'account_menu'")),
    ],
    ("inspect", "Walk the PCN chart"): [
        I("Tool output", "next_argv · post_with", "Every child carries its next command; post_with names the row ID.",
          ("src/eisledger/workbench_help.py", "'chart'")),
        I("On demand", "account-selection.md", "PCN codes are not account IDs.", (f"{AS}/account-selection.md", "PCN codes such")),
    ],
    ("inspect", "Choose the tax family"): [
        I("Tool output", "family next_argv", "Each tax family carries the command that lists its taxes.",
          ("src/eisledger/odoo_cli.py", "family['next_argv']")),
        I("On demand", "account-selection.md", "Defaults are configuration, not evidence.",
          (f"{AS}/account-selection.md", "Defaults are configuration, not evidence")),
    ],
    ("inspect", "finish checks the classification"): [
        I("Tool output", "finish view", "Returns account and input gaps that must each get an owner.",
          ("src/eisledger/workbench_decisions.py", "command_shapes")),
    ],
}


# ---- Calls: what a step runs. (command key, the call as the instructions phrase it, where they teach it).
# The call starts with the command name (or its alias); every --flag must exist in that executable's
# parser. A bare command means the instructions do not fix the flags at that step.
def C(command, call, src=None):
    return {"command": command, "call": call, "src": src}


RPC = f"{OR}/rpc-execution.md"
SEL = f"{AS}/account-selection.md"
SELECT = "inspect --candidates purchase|sale"
USES = {
    ("main", "Review every page"): [C("source-text", "source-text")],
    ("main", "Classify and record in Odoo ↘"): [C("inspect", "inspect"), C("form", "form"), C("work", "work")],
    ("main", "Reconcile bank lines"): [C("bank-context", "bank-context"), C("match-bank", "match-bank")],
    ("main", "finish ↘"): [C("decide", "finish --output NEW_DIR", (WS, "Use `finish --output NEW_DIR`"))],
    ("finish", "Prepare the bundle"): [C("decide", "finish --output NEW_DIR", (WS, "Use `finish --output NEW_DIR`"))],
    ("finish", "Record early decisions"): [C("decide", "decide --record - --output NEW_DIR", (WS, "Use `decide --record - --output NEW_DIR`"))],
    ("finish", "Receipt-review gate"): [C("receipt-review", "receipt-review FAILED_ID --outcome OUTCOME --audit FILE --verified-by RECEIPT",
                                          (RPC, "eisledger-odoo receipt-review FAILED_ID"))],
    ("pcn", "Counterparty and VAT ID"): [C("form", "form res.partner", (f"{AS}/conditional-work.md", "Use `form res.partner` once"))],
    ("pcn", "Choose the PCN account ↘"): [C("inspect", f"{SELECT} --chart PCN_CODE --accounting-date DATE --save NEW_FILE",
                                             (WS, "--chart PARENT --accounting-date DATE --save NEW_FILE"))],
    ("pcn", "Choose the tax"): [C("inspect", f"{SELECT} --tax-menu --account-ids ID --tax-rate R --save NEW_FILE",
                                   (WS, "--tax-menu --account-ids ID [--tax-rate R]"))],
    ("pcn", "Compute the amounts"): [C("work", "work - · line --account ID --tax ID", (SEL, "post with `work` `line --account ID`"))],
    ("inspect", "Read the evidence"): [
        C("source-text", "source-text TEXT_ID --first 1 --count 20", (RPC, "source-text TEXT_ID --first 1 --count 20")),
        C("inspect", "inspect --source TEXT_ID --literal VALUE", (WS, "Find copy handles with"))],
    ("inspect", "Identify the counterparty and VAT ID"): [
        C("inspect", f"{SELECT} --partner-name NAME --candidate-section partners --save NEW_FILE",
          (SEL, "`--candidate-section partners|history|accounts|taxes|bank`")),
        C("form", "form res.partner", (f"{AS}/conditional-work.md", "Use `form res.partner` once")),
        C("eisledger-company search", "search --name NAME | --rcs RCS", ("skills/luxembourg-accounting/references/company-research.md", "eisledger-company search --name"))],
    ("inspect", "Open the account menu"): [C("inspect", f"{SELECT} --account-menu --save NEW_FILE", (WS, "--account-menu --save NEW_FILE` (once per job"))],
    ("inspect", "Walk the PCN chart"): [C("inspect", f"{SELECT} --chart PCN_CODE --accounting-date DATE --save NEW_FILE",
                                          (WS, "--chart PARENT --accounting-date DATE --save NEW_FILE"))],
    ("inspect", "Check the chosen account"): [C("inspect", f"{SELECT} --account-ids ID --accounting-date DATE --candidate-section accounts --save NEW_FILE",
                                                (f"{AS}/evidence-conditions.md", "--candidate-section accounts --save NEW_FILE"))],
    ("inspect", "Choose the tax family"): [C("inspect", f"{SELECT} --tax-menu --account-ids ID --tax-rate R --save NEW_FILE",
                                             (WS, "--tax-menu --account-ids ID [--tax-rate R]"))],
    ("inspect", "Post and read back"): [C("work", "work - · line --account ID --tax ID", (SEL, "post with `work` `line --account ID`"))],
    ("inspect", "finish checks the classification"): [C("decide", "finish --output NEW_DIR", (WS, "Use `finish --output NEW_DIR`"))],
}
# Where each executable's flags are defined, for the flag check.
FLAG_SOURCES = {"eisledger-odoo": ["src/eisledger/odoo_cli.py", "src/eisledger/workbench_commands.py"],
                "eisledger-company": [COMPANY_CLI]}


# ---- Exception lifecycle, shown on the Components page. Each line cites its source.
WD = "src/eisledger/workbench_decisions.py"
CW = f"{OR}/completing-work.md"
EXC_LIFECYCLE = {
    "definition": ("An exception is a reason the agent records, with an owner, for something it could not complete. "
                   "It is a label for people and later jobs: it sets no status, starts no work and changes no accounting "
                   "data; its only Odoo write is a note on an empty draft invoice it cites.",
                   ("src/eisledger/workbench_help.py", "'exception': 'exception KEY --owner")),
    "stages": [
        ("1 · Declared", "In the finish/decide commands: exception KEY --owner OWNER --message TEXT [--source ID] "
         "[--evidence PATH]. Other lines reuse it by key: native, outcome, scope --blocker, missing/risk/action --exception.",
         ("src/eisledger/workbench_help.py", "'exception': 'exception KEY --owner")),
        ("2 · Required", "finish will not compose while an Odoo blocker or a blocked outcome has no owner-tagged exception.",
         (WD, "Every blocked outcome needs an explicit owner-tagged exception")),
        ("3 · Stored, with owner", "decisions.json and audit.json keep code, owner, source IDs, reason and hash-checked evidence.",
         (WD, "exceptions.append({'code': key, 'owner': value['owner']")),
        ("4 · In the result, without owner", "result.json keeps only code and message: as case blockers, and as the text "
         "of missing/risk/action lines the agent wrote. The Blocker contract has no owner field.",
         (WD, "catalog[key] = {'code': key, 'message': value['message']}")),
        ("5 · Read later", "Shown as \"N outstanding preparation issues\" in the Ledger; written as narration on empty "
         "draft invoices it cites; projected into the next job's intake as prior operator observations.",
         ("src/eisledger/workbench_history.py", "Prior operator observations only")),
    ],
    "owners": [
        ("client", "Client fact", "absent or contradictory source information needed for a specific action",
         (CW, "**Client fact:**"),
         "In the reply only if the agent also writes missing --exception KEY. Tenant status is whatever status the agent chose.",
         (WD, "'status': decisions['status']"), "The client, if the reply asks"),
        ("professional_review", "Professional judgment", "supported preparation is complete but requires human assessment "
         "before external action", (CW, "**Professional judgment:**"),
         "Audit only. Opens no review case: cases come from a paid order or an operator.",
         ("src/eisledger/review_service.py", "def open_case"), "A reviewer, only if a case exists"),
        ("internal_configuration", "Configuration", None,
         ("src/eisledger/workbench_intake.py", "internal capability/configuration gaps remain internal"),
         "Audit and the next job's prior work. No queue, retry or follow-up.",
         ("src/eisledger/workspace.py", '"reports/exceptions",'), "Nobody until the client writes again"),
        ("internal_capability", "Capability gap", "the installed system lacks a required operation or fails on supported inputs",
         (CW, "**Capability gap:**"),
         "Audit and the next job's prior work. reports/exceptions is created but never written.",
         ("src/eisledger/workspace.py", '"reports/exceptions",'), "Nobody until the client writes again"),
        ("internal_helper", "Agent work", "evidence is available but configuration, entry, verification or export is unfinished",
         (CW, "**Agent work:**"),
         "Audit and the next job's prior work. Nothing restarts the work.",
         ("src/eisledger/workbench_history.py", "Prior operator observations only"), "The next job's agent, if one starts"),
    ],
    "cannot": [
        ("Set the job status: compose copies the agent's own status.", (WD, "'status': decisions['status']")),
        ("Change Odoo evidence or decide readiness.", ("src/eisledger/workbench_help.py", "never changes native evidence or chooses readiness")),
        ("Clear itself: there is no resolve or close step.", ("src/eisledger/workbench_help.py", "No implicit exception clearing")),
        ("Authorize a filing, submission or payment.", (CW, "**Professional judgment:**")),
        ("Make a job ready for expert review while missing information remains.", ("src/eisledger/agent_runner.py", "cannot be ready for expert review with missing information")),
    ],
}


# ---- What an exception is in the code, shown above the Exception components.
EXCEPTION_IN_CODE = (
    "In the code, an exception is one record in the job's audit: code, owner, source IDs, reason and evidence. "
    "finish insists on one for every Odoo blocker and blocked outcome, and that is all the code does with it. "
    "The result keeps only code and message, and nothing reads the owner: it names who should act, but no code "
    "routes, resolves or closes an exception.",
    [(WD, "exceptions.append({'code': key, 'owner': value['owner']"),
     (WD, "Every blocked outcome needs an explicit owner-tagged exception"),
     (WD, "catalog[key] = {'code': key, 'message': value['message']}")])


# ---- What an exception owner is in the code.
OWNER_IN_CODE = (
    "The owner names who must act next to clear the exception: the client, a professional reviewer, or Eisledger "
    "itself (configuration, a missing capability, unfinished agent work). In the code it is a required --owner "
    "choice among five values that the agent picks; the only thing computed from it is a count per owner. Odoo's own "
    "blockers use other words (review, configuration, capability) that the agent must translate. The skill defines "
    "four of the five; internal_configuration has no definition.",
    [(WD, "p.add_argument('--owner', required=kind == 'exception', choices=OWNERS)"),
     (WD, "'exception_counts': {owner: sum(1 for e in exceptions if e['owner'] == owner) for owner in OWNERS}"),
     ("odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py", "blockers.append({'owner': 'configuration' if"),
     (CW, "## Assign the right owner to a blocker")])
