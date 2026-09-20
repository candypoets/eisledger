# Document dating in initial classification

The initial Jev request now includes issue-date and accounting-period source
selections, plus the semantic basis (transaction date, reporting/tax period or
explicit fiscal year). It does not add a second model request. Code retains exact
source/OCR hashes and UTF-8 byte occurrences and builds category/year/period paths.
The actual Odoo company context supplies available fiscal-year-end fields.

Supported lexical candidates: ISO dates/months, day.month.year, standalone years,
and English/French/German month names followed by a year. Invalid dates are not
turned into partial year candidates. Missing candidates, conflicting periods,
unknown fiscal setup and multi-year documents remain unresolved; arbitrary date
formats and OCR corruption need further extraction, not forced selections.

Calendar fiscal years use the native year-end configuration. Non-calendar or
irregular years require supplied native period boundaries and labels; the current
host passes them if available in context but does not yet fetch that period
catalog. Explicit source-labelled financial years can be retained directly.

Document workflow version is now 2. Existing version-1 cases require explicit
migration; previous decisions and archive destinations are not silently changed.
An already archived undated document still needs a controlled refile operation
when dating becomes available. The copy helper's pinned destination remains intact.

Not closed by this change: shared kind/role routing into the accounting executors,
bundle splitting, blanket OCR visual-review gating, guaranteed archive fallback
on a provider failure, and generated Odoo artifact export/registration.
No live Jev/Odoo tests or deployment were performed for this change.
