# Ledger v3 — design brief

Status: exploration (FigCraft), 13 Oct 2026. Alternative to the OpenDesign
`eisledger-vault-dashboard` direction; it does not replace it until chosen.

## 1. Who opens the Ledger

**Primary — the owner/manager of one small Luxembourg company** (S.à r.l.,
sole activity). The only person who can log in (magic link → 8 h session).
Not an accountant; reads English, thinks in French/German terms for
authorities (TVA, CCSS, ACD, RCS). Opens the Ledger from an Eisledger email,
very often on a phone, a few times per quarter. Three questions, in order:

1. **Does anything need me?** — a fact to send, a service to buy, a mandate
   to sign, a payment to make.
2. **What is coming, and is it handled?** — TVA periods, payroll months,
   annual TVA, year-end — each with its true state.
3. **Where do I stand?** — income, expenses, bank book, payroll cost; each
   with its source and whether it is complete.

**Not users of the Ledger UI:** the Eisledger reviewing professional (works
through the professional case API), email contributors (retired),
co-signatories (sign the mandate document, not the UI).

## 2. Principles

- **Answer first, evidence second.** Every screen opens with one plain
  sentence; provenance ("About this figure", sources, coverage) sits one
  level down, never removed.
- **The year is a ledger of obligations.** The spine of the product is the
  list of periods the company owes something for, not a list of documents.
- **Independent state rails, never one "done" badge.** Each obligation shows
  Prepared · Reviewed · Paid · Submitted as separate steps; a step is only
  filled when evidence exists.
- **Every price comes from the configured catalog.** No configured price → no
  buy button. The UI never computes prices or VAT; Stripe shows the lines.
- **Stripe is a handoff, not a page of ours.** We announce leaving, show what
  is being paid, and wait for the verified webhook — the return redirect is
  never shown as "paid".
- **Unknown is "Unavailable — why", never zero.**
- One accent for "act now", one for "attention", one for "done"; nothing else
  is coloured.

## 3. Information architecture

| Area | Purpose | Contents |
|---|---|---|
| **Today** (home) | Q1 + Q2 + Q3 in one view | Needs you (0–n action cards) · Year of obligations strip · Where you stand (4 key figures) · Latest from Eisledger |
| **Obligations** | Every filing period for the year | TVA (quarterly/monthly + annual), Payroll (months), Year-end; filter by kind; state rails; deadlines |
| Obligation detail | One period end-to-end | What was prepared (package, artifacts, blockers) · Service coverage · Review request · Submission evidence · History |
| **Books** | The ledger itself | Key figures with provenance · General ledger table · account detail · CSV |
| **Payroll** | Team & months | Team roster · months with payslips/declarations · per-employee blockers isolated |
| **Documents** | Source evidence | Search, 14 types, correspondence with "Ask about this letter" |
| **Account** | Persistent, not year-scoped | Company facts · Mandate · Subscription (€99/yr) · Service purchases |

Global: year switcher (FY label by start year, exact dates shown), "Email
Eisledger", secure-session indicator, sign out. Desktop: left rail.
Mobile: top bar + 5-item bottom bar (Today, Obligations, Books, Documents,
Account; Payroll is reached from Obligations/Today).

## 4. Obligation model shown in the UI

Kinds: TVA quarterly (TVA_DECT), TVA monthly (TVA_DECM), TVA annual
(TVA_DECA/DECAS), Year-end annual accounts, Payroll month
(DECSAL/DECMAL/DECAFF), Payroll annual (RTS/ECSP).

Rails (each independent, labelled from evidence only):

| Rail | Shown states |
|---|---|
| Prepared | Preparing · Needs your input · Prepared · Not applicable · Unsupported · Out of date |
| Coverage | Not covered · Checkout open · Covered (paid) · Checkout expired |
| Review | Not requested · Requested · In review · Changes requested · Approved |
| Payment | — · Pending at Stripe · Paid (Stripe-confirmed) · Expired |
| Submitted | Not started · Ready for submission · In progress · Reported submitted — receipt pending · Receipt received · Accepted · Rejected |

Plus: deadline (when published), mandate coverage, blockers with the exact
requested fact.

## 5. Pricing & Stripe handoff

Source of truth: `COMMERCIAL_DECISIONS.md` and the implemented catalog in
`src/eisledger/stripe_sandbox.py` / `service_billing.py` (8 Oct 2026).

| Product | Billing | Price excl. VAT |
|---|---|---|
| AI-augmented Ledger support | The only subscription, yearly | **€99 / year** |
| Year-end accounts and annual business tax | One-time, per selected year | **€200** |
| Quarterly and annual TVA | One-time, per selected year (up to four quarterly returns + annual) | **€100** |
| Payroll | One-time, per selected month × employee count | **€15 / employee** |

Professional review and submission of the agreed scope are included in each
service; covered reviews have no additional fee. Nothing but the subscription
renews. Authority charges and out-of-scope work are separate.

The UI never computes prices or VAT: it shows the configured Stripe catalog
price and Stripe's checkout lines. A purchase is bound to tenant, service,
period, quantity and terms version (`service_orders`).

Obligation detail shows coverage, not a quote:

- **Covered** — "Covered by your 2026 TVA service · Request review" (per-case
  handoff, `POST /vault/filings/{case}/handoff`, bound to the package version).
- **Not covered** — "Buy 2026 TVA — €100" → consent (terms version) → Stripe.

Handoff flow (service purchase):

1. Obligation detail or Settings › Billing → service card for the period.
2. Owner ticks consent (service, period, terms version) → **Continue to secure
   payment**.
3. Interstitial: "You're leaving for Stripe" — amount, what it covers, what it
   does not (authority charges, taxes owed, salaries).
4. Stripe Checkout (hosted).
5. Return page: **Confirming payment…** until Stripe confirms the session
   server-side. Never "paid" from the redirect.
6. Paid → period shows covered; purchase listed in Settings › Billing.
   Expired → buy again; an open checkout is reused, never duplicated.

Subscription: always-visible offer in Settings › Billing and a quiet line on
Today; Checkout to subscribe, Stripe Customer Portal to manage; states offer,
active, past-due, cancelled, ended.

Never collected through Stripe: TVA owed to AED, salaries, CCSS, authority
fees — the UI says so on every payment surface.

Implementation gap: review requests do not yet check coverage
(`service_entitlement: not_verified`), and review/submission states after
payment are not tracked.

## 6. Screens in this exploration

1. Today — desktop
2. Obligations — year view
3. Obligation detail — Q3 TVA with coverage and review request
4. Stripe handoff — leaving / confirming / paid
5. Account — mandate, subscription, purchases
6. Today + service coverage — mobile

## 7. Open product decisions surfaced by the design

- Single-quarter TVA purchase (today TVA is sold per year only).
- Linking review requests to paid coverage (entitlement check).
- Refunds, rework and disputes.
- Free AI allowance size and the meter wording (SALES_PITCH "starts free"
  vs €99/yr).
- Deadlines publication and client-safe "needs you" projection (needed for
  the Today screen; data exists only in the professional API today).
- FR/DE localisation of the Ledger.
