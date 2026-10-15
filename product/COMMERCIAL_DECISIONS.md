# Approved commercial decisions

User-approved model: the €99/year subscription is the only subscription (5 October
2026); professional services are one-time purchases at the landing-page prices
confirmed on 8 October 2026 and implemented in `src/eisledger/stripe_sandbox.py`
and `src/eisledger/service_billing.py`. This supersedes the 7 September 2026 annual
bundles (EUR 299/399) and recurring payroll pricing.

| Service | Billing | Price excluding VAT | Included scope |
| --- | --- | --- | --- |
| AI-augmented Ledger support | The only subscription; annual renewal | EUR 99/year | AI-assisted bookkeeping, email service and Ledger |
| Year-end | One-time purchase per selected year | EUR 200 | Preparation, professional review and submission of year-end accounts and agreed annual business tax filings |
| Quarterly and annual TVA | One-time purchase per selected year | EUR 100 | Up to four quarterly TVA returns and the annual TVA return, with professional review and submission |
| Payroll | One-time purchase per selected month | EUR 15/employee | Preparation, professional review and submission of the agreed payroll declarations for that month and employee count |

- Only the subscription renews. Each service purchase binds the tenant, service,
  covered period, quantity and terms version to its Stripe payment evidence.
- Professional review and submission are included for the purchased scope; covered
  reviews incur no additional fee. Subscription payment alone does not establish a
  purchased service.
- Payment does not approve or submit a filing. Professional assignment and an
  applicable mandate remain required before submission.
- Authority charges, taxes owed, salaries and work outside the agreed scope are
  separate; do not invent their amounts. Monthly TVA, catch-up work and complex
  scope are quoted separately.
- Stripe is the payment provider: one annual subscription checkout and separate
  one-time service checkouts, sandbox or live by configuration.
- Acquisition goal: at least 1,000 mandates; no target date or achieved mandate
  count has been established.
- Still to define: professional/representative identity and authority, mandate
  terms, rework/refund policy, and whether a single TVA quarter can be bought.

## Subscription invitation and usage threshold

User clarified on 5 October 2026: the EUR 99/year subscription offer is always
available in Ledger. Subscribing becomes mandatory only after the tenant has
consumed its free AI allowance (`src/eisledger/subscription_usage.py`); missing
telemetry must not be silently treated as zero.
