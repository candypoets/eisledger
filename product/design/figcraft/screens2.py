"""Eisledger vault — complete screen set in the DESIGN.md language (synthetic data).

Each screen has a desktop (1440) and a mobile (390) frame.
"""
from fc import F, H, Vt, R, E
from vault import *
from vault_screens import shell, IN, bank_questions, dividend_decision, OPTIONS

SAMPLE = "Sample amount · review prices not set"


def gap(h):
    return F("gap", w=1, h=h)


def cols2(left, right, lw, rw, g=60):
    return H(Vt(*left, w=lw, gap=0, name="left"), Vt(*right, w=rw, gap=0, name="right"), gap=g, sh="fill",
             name="two columns")


def chev(on=True):
    return body("›" if on else "", 20, MUTED)


# =========================================================== 1 Overview ======
LINKS_D = {"See the quote": "tva_q3_d", "What was prepared": "tva_q3_d", "See the draft payslips": "payroll_month_d",
           "Reply by email": "payroll_month_d"}


def need(kicker, title, text, links, w):
    return Vt(mono(kicker, 11, ACCENT, "Bold"), dpara(title, w, 26, 32), para(text, w, 15, 24),
              H(*[L(link(l) if i == 0 else body(l, 15, FG, "Medium"), LINKS_D.get(l, "overview_d")) for i, l in enumerate(links)], gap=24),
              gap=12, w=w, pad=[0, 0, 0, 22], stroke=ACCENT, strokeSides=[0, 0, 0, 2], name="need: " + title)


YEAR_ROWS = [
    ("TVA · Q3 2026", "Jul–Sep", "15 Nov", ("Prepared", "ok", "11 Oct"), ("Quote available", "you", "decide by 31 Oct"),
     ("—", "idle", None), ("Not started", "idle", None)),
    ("Payroll · September", "4 employees", "20 Oct", ("Needs your answer", "you", "Léa M. · hours"),
     ("Not requested", "idle", None), ("—", "idle", None), ("Not started", "idle", None)),
    ("Payroll · August", "4 employees", "10 Sep", ("Prepared", "ok", "2 Sep"), ("Approved", "ok", "5 Sep"),
     ("Paid", "ok", "4 Sep"), ("Receipt received", "ok", "CCSS · 8 Sep")),
    ("TVA · Q2 2026", "Apr–Jun", "15 Aug", ("Prepared", "ok", "18 Jul"), ("Approved", "ok", "24 Jul"),
     ("Paid", "ok", "21 Jul"), ("Accepted", "ok", "AED · 2 Aug")),
    ("Payroll · July", "4 employees", "10 Aug", ("Prepared", "ok", "1 Aug"), ("Approved", "ok", "4 Aug"),
     ("Paid", "ok", "3 Aug"), ("Reported submitted", "work", "receipt pending")),
    ("TVA · Q1 2026", "Jan–Mar", "15 May", ("Prepared", "ok", "14 Apr"), ("Not requested", "idle", "you filed it"),
     ("—", "idle", None), ("Not tracked", "idle", None)),
    ("Annual TVA 2025", "TVA_DECA", "1 Mar", ("Prepared", "ok", "2 Feb"), ("Approved", "ok", "16 Feb"),
     ("Paid", "ok", "12 Feb"), ("Accepted", "ok", "AED · 20 Feb")),
]


def obligation_table(rows):
    cols = [("Obligation", None, "left"), ("Due", 90, "left"), ("Prepared", 170, "left"), ("Review", 180, "left"),
            ("Review fee", 130, "left"), ("Submitted", 170, "left")]
    out = []
    for name, sub, due, *rails in rows:
        urgent = due in ("15 Nov", "20 Oct")
        out.append([Vt(body(name, 15, FG, "Medium"), body(sub, 13, MUTED), gap=2),
                    body(due, 14, ACCENT if urgent else MUTED, "Medium" if urgent else "Regular"),
                    *[st(l, t, s) for l, t, s in rails]])
    return table(cols, out)


def metrics(items, w, cols=4):
    grid = Vt(sh="fill", stroke=BORDER, strokeSides=[1, 0, 1, 0], name="metrics")
    cw = w / cols
    for r in range(0, len(items), cols):
        row = H(sh="fill", name="metrics row")
        for i, (num, label, src, warn) in enumerate(items[r:r + cols]):
            row.add(Vt(disp(num, 28), body(label, 14, MUTED), mono(src, 10.5, ACCENT if warn else MUTED),
                       gap=6, w=cw, pad=[22, 22, 20, 0 if i == 0 else 22],
                       stroke=BORDER, strokeSides=[1 if r else 0, 0, 0, 1 if i else 0], name="metric: " + label))
        grid.add(row)
    return grid


FIGS = [("€148,320.00", "Income recorded", "Books · to 30 Sep", False),
        ("€97,410.55", "Expenses recorded", "Books · to 30 Sep", False),
        ("€42,118.07", "Bank balance in the books", "Matches statement of 31 Aug", False),
        ("€61,240.00", "Payroll cost", "Partial · September open", True)]


def overview():
    hero_ = hero("Overview · Tuesday 13 October 2026", "Two things need you this week.", "Atelier Marie L. S.à r.l.",
                 "Your Q3 TVA return is prepared and can be reviewed. September payroll waits on one fact about "
                 "Léa M.; the other three payslips are ready.", IN)
    needs = section("Needs you", None, H(
        need("Needs your answer · Payroll September · asked 9 Oct", "Confirm Léa M.’s hours from 1 September",
             "Her contract says 40 hours a week; the September timesheet says 32. Reply with the signed amendment "
             "or confirm 40 hours.", ["Reply by email", "See the draft payslips"], 540),
        need("Review available · TVA Q3 · due 15 Nov", "Have your Q3 TVA reviewed and submitted",
             "Prepared on 11 October from 214 bank lines and 96 documents. A named professional checks it and, "
             "if you agree, submits it on eCDF.", ["See the quote", "What was prepared"], 540),
        gap=100, sh="fill"), w=IN, count="2 open")
    year = section("This year", None, obligation_table(YEAR_ROWS[:5]), gap(18),
                   H(L(link("All returns and reviews", size=15), "review_d"), sh="fill"), w=IN, count="21 obligations")
    stand = section("Where you stand", None, metrics(FIGS, IN), gap(20),
                    H(body("Bank statement: 165 of 200 lines reconciled · 9 being matched · 22 asked you · 4 with your reviewer",
                           15, FG), spacer(), L(link("Open the bank statement", size=15), "bank_statement_d"), sh="fill", cross="center"),
                    w=IN, count="Records updated 12 Oct, 22:10")
    corr = section("From Eisledger", None, table(
        [("Date", 140, "left"), ("Message", None, "left"), ("", 200, "right")],
        [[body("Today 08:12", 14, MUTED), body("Q3 TVA prepared — review available", 15, FG, "Medium"), link("Open", size=14)],
         [body("9 October", 14, MUTED), body("Question about Léa M.’s hours — we are holding her payslip only", 15, FG, "Medium"), link("Reply", size=14)],
         [body("2 October", 14, MUTED), body("Questions about 22 bank lines without a document", 15, FG, "Medium"), link("See the lines", size=14)],
         [body("2 October", 14, MUTED), body("Letter from the AED: notice of assessment 2024 — filed under Documents", 15, FG, "Medium"), body("Open", 14, FG, "Medium")]]),
        w=IN)
    return shell("Overview — desktop", [hero_, needs, year, stand, corr], primary="Overview")


def m_need(kicker, title, text, cta):
    return Vt(mono(kicker, 10, ACCENT, "Bold"), dpara(title, MIN - 18, 22, 27), para(text, MIN - 18, 14, 21),
              L(link(cta, size=15), {"See the quote": "tva_q3_m"}.get(cta, "payroll_month_m")), gap=10, sh="fill", pad=[4, 0, 4, 16], stroke=ACCENT, strokeSides=[0, 0, 0, 2])


def overview_m():
    return m_shell("Overview — mobile", ["Overview"], [
        m_hero("Tue 13 Oct 2026", "Two things need you this week.",
               "Q3 TVA is prepared. September payroll waits on one fact about Léa M."),
        m_section("Needs you",
                  m_need("Needs your answer · asked 9 Oct", "Confirm Léa M.’s hours from 1 September",
                         "Contract 40 h a week, timesheet 32 h. The other payslips are ready.", "Reply by email"),
                  gap(24),
                  m_need("Review available · due 15 Nov", "Have Q3 TVA reviewed and submitted",
                         "A named professional checks it and submits it on eCDF if you agree.", "See the quote"),
                  gap(24), count="2 open"),
        m_section("This year",
                  m_row("TVA · Q3 2026", "Due 15 Nov", chev(False), st("Quote available", "you")),
                  m_row("Payroll · September", "Due 20 Oct", chev(False), st("Needs your answer", "you")),
                  m_row("Payroll · August", "Receipt 8 Sep", chev(False), st("Receipt received", "ok")),
                  m_row("TVA · Q2 2026", "Accepted 2 Aug", chev(False), st("Accepted", "ok")),
                  H(L(link("All returns and reviews", size=15), "review_m"), pad=[14, 0], sh="fill"), count="21"),
        m_section("Where you stand",
                  *[m_row(l, s, disp(n, 19)) for n, l, s, _ in FIGS[:3]],
                  L(m_row("Bank statement", "165 of 200 lines reconciled", chev(), st("35 open", "you")), "bank_statement_m"),
                  gap(12)),
    ])


# =========================================================== 2 Review ======
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LANE = 150
MCOL = (IN - LANE) / 12


def lane_block(label, months, tone, sub):
    col = TONE[tone]
    return Vt(mono(label, 10.5, col, "Bold"), body(sub, 13, MUTED), gap=3, w=months * MCOL - 6, pad=[10, 0, 12, 0],
              stroke=col, sw=2, strokeSides=[2, 0, 0, 0], name="block: " + label)


def lane(name, blocks):
    return H(body(name, 15, FG, "Medium", w=LANE), H(*blocks, gap=6), sh="fill", pad=[16, 0], cross="min",
             stroke=BORDER, strokeSides=[0, 0, 1, 0], name="lane: " + name)


def year_grid():
    head = H(F("pad", w=LANE, h=1), *[H(mono(m, 10.5, ACCENT if m == "Oct" else MUTED, "Bold" if m == "Oct" else "Book"),
                                       w=MCOL) for m in MONTHS],
             sh="fill", pad=[0, 0, 10, 0], stroke=FG, strokeSides=[0, 0, 1, 0], name="months")
    return Vt(head,
              lane("TVA", [lane_block("Q1", 3, "ok", "Prepared · you filed"), lane_block("Q2", 3, "ok", "Accepted"),
                           lane_block("Q3", 3, "you", "Quote available"), lane_block("Q4", 3, "idle", "After 31 Dec")]),
              lane("Payroll", [lane_block(m, 1, "ok", "Done") for m in MONTHS[:8]] +
                   [lane_block("Sep", 1, "you", "Input"), lane_block("Oct", 1, "idle", "—"),
                    lane_block("Nov", 1, "idle", "—"), lane_block("Dec", 1, "idle", "—")]),
              lane("Annual", [lane_block("Annual TVA 2025", 3, "ok", "Accepted 20 Feb"), F("gap", w=6 * MCOL - 6, h=1),
                              lane_block("Year-end 2026", 3, "idle", "Starts January 2027")]),
              sh="fill", name="year grid")


def review():
    hero_ = hero("Review · Financial year 2026", "Returns and reviews", "21 obligations this year · 2 need you",
                 "Every return Eisledger prepares for Atelier Marie L. and how far it has got. A step is shown only "
                 "when there is evidence for it: a review approval, a Stripe confirmation, an authority receipt.", IN)
    glance = section("The year at a glance", None, year_grid(), gap(16),
                     H(*[H(R(14, 2, TONE[k]), body(l, 13, MUTED), gap=8, cross="center") for k, l in
                         [("ok", "Complete, with evidence"), ("you", "Waiting on you"), ("idle", "Not started")]], gap=28),
                     w=IN, count="Today · 13 October")
    ot = obligation_table(YEAR_ROWS)
    L(ot.children[1], "tva_q3_d"); L(ot.children[2], "payroll_month_d"); L(ot.children[4], "tva_q2_d")
    allrows = section("All obligations", None, ot, gap(18),
                      H(body("A human review is bought per issued quote. Ledger support (€99 / year excl. VAT) never "
                             "includes one.", 14, MUTED), spacer(), link("Download the list (CSV)", size=14), sh="fill"),
                      w=IN, count="7 of 21 shown")
    return shell("Review — desktop", [hero_, glance, allrows], primary="Review")


def review_m():
    rows = []
    for name, sub, due, prep, rev, fee, subm in YEAR_ROWS[:6]:
        rail = Vt(*[H(mono(k, 10, MUTED, "Book", ), spacer(), mono(v[0], 10, TONE[v[1]], "Bold"), sh="fill")
                    for k, v in [("Prepared", prep), ("Review", rev), ("Submitted", subm)]], gap=5, sh="fill", pad=[8, 0, 0, 0])
        rows.append(Vt(H(Vt(body(name, 15, FG, "Medium"), body(sub, 13, MUTED), gap=2, sh="fill"),
                         body("Due " + due, 13, ACCENT if due in ("15 Nov", "20 Oct") else MUTED, "Medium"), sh="fill"),
                       rail, sh="fill", pad=[14, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]))
    return m_shell("Review — mobile", ["Review"], [
        m_hero("Financial year 2026", "Returns and reviews", "21 obligations this year. 2 need you."),
        m_section("Needs you", *rows[:2], count="2"),
        m_section("Everything else", *rows[2:], gap(8), link("All 21 obligations", size=15), gap(16)),
    ])


# =========================================================== 3 TVA Q3 + quote ======
def hstep(label, title, sub, state, w):
    col = {"done": SUCCESS, "current": ACCENT, "next": MUTED}[state]
    return Vt(mono(label, 10.5, col, "Bold"), body(title, 16, FG if state != "next" else MUTED, "Medium"), body(sub, 13, MUTED),
              gap=4, w=w, pad=[14, 0, 0, 0], stroke=col if state != "next" else BORDER, sw=2, strokeSides=[2, 0, 0, 0],
              name="step: " + label)


def quote_panel(w, consent=True):
    inner = w - 56
    inc = [("✓", "A named professional checks the return against your books and documents", FG),
           ("✓", "Submitted on eCDF under your mandate once you approve", FG),
           ("✓", "The AED receipt is filed in your vault", FG),
           ("×", "Not the €5,591.67 TVA you owe — you pay the AED directly", MUTED)]
    return Vt(
        H(mono("Human review · issued quote", 10.5, FG, "Bold"), spacer(), mono("Sample", 10.5, ACCENT, "Bold"), sh="fill"),
        dpara("Review and submit Q3 TVA", inner, 28, 34),
        Vt(*[H(body(g, 14, c, "Bold", w=14), para(t, inner - 26, 14, 21, c), gap=12, sh="fill") for g, t, c in inc],
           gap=8, sh="fill"),
        Vt(kv("Review and eCDF submission", "€180.00", sub="J. Weber, expert-comptable", strong=True, rule=False),
           para("Excl. VAT; VAT is added on the Stripe invoice. Sample amount: review prices are not set yet.", inner, 13, 20),
           gap=6, sh="fill"),
        para("Quote Q-2026-0412 · package v3 · valid until 31 Oct", inner, 13, 20),
        H(checkbox(consent), para("I agree to this scope and the review terms (v2026-10).", inner - 32, 14, 21, FG),
          gap=12, sh="fill"),
        L(button("Continue to secure payment", sh="fill"), "pay_leaving_d" if w > 400 else "pay_leaving_m"),
        para("You pay on a Stripe page. Nothing is charged until you confirm there.", inner, 13, 20),
        gap=18, w=w, pad=28, fill=SURF, stroke=BORDER, name="quote panel")


def tva_q3():
    hero_ = hero("Accounting · TVA · Q3 2026", "Your Q3 TVA return is prepared.", "1 July – 30 September 2026 · due 15 November",
                 "Ask for a human review to have it checked and submitted, or download the files and file it yourself.", IN)
    sw = (IN - 3 * 24) / 4
    steps = H(hstep("Prepared", "Prepared", "11 October · package v3", "done", sw),
              hstep("Review", "Quote available", "Decide by 31 October", "current", sw),
              hstep("Review fee", "Not paid", "After you agree", "next", sw),
              hstep("Submitted", "Not started", "After approval", "next", sw), gap=24, sh="fill", pad=[0, 0, 56, 0])
    LW, RW = 700, IN - 700 - 60
    left = [
        H(disp("What was prepared", 32), spacer(), mono("Calculated in Odoo · v3", 10.5), sh="fill", cross="center",
          pad=[0, 0, 14, 0], stroke=FG, strokeSides=[0, 0, 1, 0]),
        kv("Sales taxed at 17%", "€61,200.00", "52 invoices"), kv("TVA on sales", "€10,404.00", "On the 17% sales"),
        kv("Reverse-charge services received", "€4,850.00", "3 suppliers outside Luxembourg"),
        kv("Deductible input TVA", "−€4,812.33", "88 supplier invoices"),
        kv("TVA you owe the AED", "€5,591.67", "Pay by 15 November", strong=True),
        H(st("214 of 214 bank lines reconciled", "ok"), st("96 documents", "work"), st("No open questions", "ok"),
          gap=28, pad=[14, 0, 0, 0]),
        gap(48),
        group_title("Files", body("2 files", 13, MUTED)),
        doc_row("TVA_DECT_2026_Q3.xml", "eCDF file · ready for submission · 14 KB", "Download"),
        doc_row("Q3_2026_review_pack.pdf", "Box-by-box workings with sources · 38 pages", "Download"),
        gap(48),
        group_title("History", None),
        table([("When", 140, "left"), ("What happened", None, "left")],
              [[body(d, 14, MUTED), body(e, 15, FG)] for d, e in
               [("13 Oct 08:12", "Quote issued for package v3"),
                ("11 Oct 21:40", "Package v3 prepared — two late supplier invoices added"),
                ("4 Oct 18:02", "Package v2 prepared (superseded)")]], header_rule=BORDER),
    ]
    body_ = Vt(steps, cols2(left, [quote_panel(RW)], LW, RW), sh="fill", pad=[0, 0, 64, 0])
    return shell("TVA Q3 with review quote — desktop", [hero_, body_], sub_active="TVA")


def tva_q3_m():
    return m_shell("TVA Q3 with review quote — mobile", ["Accounting", "TVA", "Q3 2026"], [
        m_hero("Due 15 November 2026", "Your Q3 TVA return is prepared.",
               "Ask for a review to have it checked and submitted, or download it and file it yourself."),
        Vt(*[H(mono(k, 10, MUTED), spacer(), mono(v, 10, TONE[t], "Bold"), sh="fill", pad=[9, 0], stroke=BORDER,
               strokeSides=[0, 0, 1, 0]) for k, v, t in
             [("Prepared", "11 Oct · v3", "ok"), ("Review", "Quote available", "you"), ("Review fee", "Not paid", "idle"),
              ("Submitted", "Not started", "idle")]], sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]),
        gap(28),
        quote_panel(MIN),
        gap(28),
        m_section("What was prepared",
                  kv("TVA on sales", "€10,404.00"), kv("Deductible input TVA", "−€4,812.33"),
                  kv("TVA you owe the AED", "€5,591.67", "Pay by 15 November", strong=True), gap(8),
                  doc_row("TVA_DECT_2026_Q3.xml", "eCDF file · 14 KB", "Get"),
                  doc_row("Review pack (PDF)", "38 pages", "Get"), gap(12)),
    ])


# =========================================================== 4 Payment handoff ======
def phase(n, where, title, text, extra, w, tone="work"):
    return Vt(mono(f"{n} · {where}", 10.5, TONE[tone], "Bold"), dpara(title, w, 22, 28), para(text, w, 14, 21),
              *extra, gap=12, w=w, pad=[16, 0, 0, 0], stroke=TONE[tone], sw=2, strokeSides=[2, 0, 0, 0], name="phase: " + title)


def payment_handoff():
    hero_ = hero("Review · How payment works", "How a human review is paid", "One quote, one payment, one confirmation",
                 "Every price comes from an issued quote bound to one package version. Stripe takes the payment on "
                 "its own page; only Stripe’s signed confirmation marks a review paid.", IN)
    pw = (IN - 4 * 28) / 5
    flow = H(
        phase(1, "In your vault", "Agree to the quote", "Scope, named professional and price exactly as issued. Tick consent.",
              [body("€180.00 excl. VAT · sample", 14, FG, "Medium"), button("Continue to secure payment", sh="fill", h=40)], pw, "you"),
        phase(2, "Handoff", "You are leaving for Stripe",
              "You pay Eisledger S.à r.l. for the Q3 2026 TVA review. Card or SEPA Direct Debit.",
              [st("Not the TVA you owe", "rev"), st("Not salaries or CCSS", "rev"), button("Go to Stripe", sh="fill", h=40)], pw),
        phase(3, "Stripe", "Stripe-hosted checkout",
              "Stripe’s own page. VAT and the total come from Stripe. We do not design or imitate it.",
              [Vt(body("Stripe page", 13, MUTED), sh="fill", h=96, main="center", cross="center", stroke=BORDER, fill="#F1EFEA")], pw),
        phase(4, "Back in your vault", "Confirming your payment",
              "Stripe sent you back. We mark the review paid only when Stripe confirms it, usually within a minute.",
              [st("Review fee: pending at Stripe", "work")], pw),
        phase(5, "Confirmed", "Paid. Review requested.", "J. Weber starts the review. The AED receipt will be filed here.",
              [st("Review fee: paid 13 Oct", "ok"), link("Invoice EIS-2026-0188 (PDF)", size=14)], pw, "ok"),
        gap=28, sh="fill")
    ew = (IN - 3 * 28) / 4
    edges = H(*[phase(k, "Edge", t, b, [link(a, size=14)], ew, tone) for k, t, b, a, tone in [
        ("A", "Payment did not go through", "Nothing was charged. The quote stays valid until 31 October.", "Try again", "you"),
        ("B", "The package changed", "Two invoices arrived after you agreed, so version 4 needs a new quote. Your earlier consent no longer applies.", "See what changed", "you"),
        ("C", "This quote expired", "Quotes last 14 days so the price matches the work. Ask for a fresh one.", "Request a new quote", "idle"),
        ("D", "Payment is taking longer", "Stripe has not confirmed yet. Do not pay again; we update this page and email you.", "Email Eisledger", "work")]],
              gap=28, sh="fill")
    rules = Vt(*[H(body("—", 15, MUTED, w=20), body(r, 15, FG), sh="fill", pad=[10, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]) for r in [
        "The price shown is the issued quote for this package version. No quote, no button.",
        "Prices show excluding VAT; VAT and totals come from the Stripe invoice.",
        "A browser return never shows “Paid”; only Stripe’s verified confirmation does.",
        "Taxes, salaries and CCSS contributions are never collected through Stripe.",
        "Ledger support (€99 / year excl. VAT) is separate and never buys a human review."]], sh="fill")
    return shell("Payment handoff — desktop", [hero_,
                                              section("The five steps", None, flow, w=IN),
                                              section("When it does not go to plan", None, edges, w=IN),
                                              section("Rules on every payment surface", None, rules, w=IN)],
                 primary="Review")


def payment_handoff_m():
    return m_shell("Payment handoff — mobile", ["Review", "TVA Q3", "Payment"], [
        m_hero("Step 4 of 5 · back from Stripe", "Confirming your payment",
               "We mark the review paid only when Stripe confirms it, usually within a minute. You can close this "
               "page; we will email you."),
        Vt(*[H(mono(k, 10, MUTED), spacer(), mono(v, 10, TONE[t], "Bold"), sh="fill", pad=[10, 0], stroke=BORDER,
               strokeSides=[0, 0, 1, 0]) for k, v, t in
             [("Quote", "Q-2026-0412 · agreed", "ok"), ("Review fee", "Pending at Stripe", "work"),
              ("Review", "Starts after payment", "idle"), ("Submitted", "Not started", "idle")]],
           sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]),
        gap(24),
        callout("Do not pay again", "If this takes longer than a few minutes, Stripe may still be confirming. "
                "We update this page and email you either way.", MIN - 22),
        gap(28),
        button("Back to Q3 TVA", "secondary", sh="fill"),
        gap(32),
    ])


# =========================================================== 5 Billing ======
SETTINGS = ["Company", "Mandate", "Billing"]


def billing():
    hero_ = hero("Settings · Billing", "Billing", "Not tied to a financial year",
                 "Your Ledger support subscription and every human review you bought. Payment method and invoices "
                 "are managed on Stripe.", IN)
    sub = section("Ledger support", None,
                  kv("Ledger support · yearly", "€99 / year", "Excl. VAT · books, documents, payroll and filings prepared"),
                  kv("Status", "Active", "Renews 4 March 2027"),
                  kv("Human reviews", "Not included", "Bought one at a time, per issued quote"),
                  gap(18), H(link("Manage payment method and invoices on Stripe", size=15), sh="fill"), w=IN)
    cols = [("Date", 120, "left"), ("Purchase", None, "left"), ("Quote", 130, "left"), ("Excl. VAT", 120, "right"),
            ("Review", 150, "left"), ("Submitted", 170, "left"), ("Invoice", 80, "right")]
    rows = [["13 Oct 2026", "Q3 2026 TVA review and submission", "Q-2026-0412", "€180.00", ("Requested", "work"), ("Not started", "idle")],
            ["4 Sep 2026", "August payroll review and submission", "Q-2026-0371", "€60.00", ("Approved", "ok"), ("Receipt received", "ok")],
            ["21 Jul 2026", "Q2 2026 TVA review and submission", "Q-2026-0302", "€180.00", ("Approved", "ok"), ("Accepted", "ok")],
            ["4 Mar 2026", "Ledger support — yearly", "—", "€99.00", ("—", "idle"), ("—", "idle")]]
    tbl = table(cols, [[body(d, 14, MUTED), body(p, 15, FG, "Medium"), body(q, 13, MUTED), body(a, 15, FG, tnum=True),
                        st(*r), st(*s), link("PDF", size=14)] for d, p, q, a, r, s in rows])
    purchases = section("Purchases", None, tbl, gap(14),
                        body("Amounts are samples; review prices are not set. Refunds and disputes appear as their own rows.", 13, MUTED),
                        w=IN, count="4 purchases")
    return shell("Billing — desktop", [nav(SETTINGS, "Billing", IN, h=48), hero_, sub, purchases], primary="Settings")


def billing_m():
    return m_shell("Billing — mobile", ["Settings", "Billing"], [
        m_hero("Not tied to a year", "Billing", "Your subscription and the reviews you bought."),
        m_section("Ledger support",
                  kv("Yearly, excl. VAT", "€99"), kv("Status", "Active", "Renews 4 Mar 2027"),
                  kv("Human reviews", "Per quote"), gap(14), link("Manage on Stripe", size=15), gap(20)),
        m_section("Purchases",
                  m_row("Q3 2026 TVA review", "13 Oct · Q-2026-0412", disp("€180.00", 17), st("Requested", "work")),
                  m_row("August payroll review", "4 Sep · Q-2026-0371", disp("€60.00", 17), st("Receipt received", "ok")),
                  m_row("Q2 2026 TVA review", "21 Jul · Q-2026-0302", disp("€180.00", 17), st("Accepted", "ok")),
                  m_row("Ledger support — yearly", "4 Mar 2026", disp("€99.00", 17)),
                  gap(10), body("Sample amounts, excl. VAT.", 13, MUTED), gap(12), count="4"),
    ])


# =========================================================== 6 Bank statement ======
STMT = [  # date, description, counterparty/sub, amount, balance, status(label,tone,sub), reconciled
    ("Aug 2026", None),
    ("28 Aug", "Virement — Marie", "To LU28 0019 ···· 4410", "−€1,500.00", "€42,118.07", ("Asked you", "you", "Email of 2 Oct · salary, dividend or withdrawal?"), False),
    ("26 Aug", "Card settlement — weekly sales", "Worldline", "€1,018.35", "€43,618.07", ("Reconciled", "ok", "Card sales 19–25 Aug · 7060"), True),
    ("21 Aug", "Transfer — Brasserie Kirchberg", "Invoice 2026/0041", "€5,400.00", "€42,599.72", ("Reconciled", "ok", "Invoice 2026/0041 · paid in full"), True),
    ("19 Aug", "Transfer to J. Becker", "LU71 0030 ···· 2208", "−€750.00", "€37,199.72", ("With reviewer", "rev", "No answer after reminder · since 12 Oct"), False),
    ("17 Aug", "Card payment — Hornbach", "Materials", "−€463.90", "€37,949.72", ("Matching", "work", "Receipt on file · checking the TVA"), False),
    ("12 Aug", "Transfer — payroll August", "4 employees", "−€9,860.00", "€38,413.62", ("Reconciled", "ok", "Net pay August · payroll"), True),
    ("05 Aug", "Direct debit — Enovos", "Energy", "−€132.45", "€48,273.62", ("Reconciled", "ok", "Bill EN-88213 · 6061"), True),
    ("01 Aug", "Account maintenance fee", "BCEE", "−€12.00", "€48,406.07", ("Reconciled", "ok", "Bank charges · 6133"), True),
    ("Jul 2026", None),
    ("31 Jul", "Transfer — Cabinet Muller", "Invoice M-2026-112", "−€1,170.00", "€48,418.07", ("Reconciled", "ok", "Supplier bill · accounting fees"), True),
    ("24 Jul", "Card payment — Cactus Bereldange", "Supermarket", "−€186.40", "€49,588.07", ("Asked you", "you", "Email of 2 Oct · business or personal?"), False),
    ("15 Jul", "Transfer — AED", "TVA Q2 2026", "−€4,980.12", "€49,774.47", ("Reconciled", "ok", "TVA Q2 payment · 4614"), True),
]


def _with_balances(rows, closing=4211807):
    out, bal = [], closing
    for r in rows:
        if r[1] is None:
            out.append(r); continue
        cents = int(r[3].replace("−", "-").replace("€", "").replace(",", "").replace(".", ""))
        out.append(r[:4] + ("€{:,.2f}".format(bal / 100),) + r[5:])
        bal -= cents
    return out


STMT = _with_balances(STMT)


def statement_table(hover_idx=3, rows=None):
    cols = [("Date", 80, "left"), ("Description", None, "left"), ("Amount", 120, "right"), ("Balance", 120, "right"),
            ("Status", 330, "left"), ("", 24, "right")]
    t = Vt(sh="fill", name="statement")
    head = H(gap=20, cross="center", sh="fill", pad=[10, 0], stroke=FG, strokeSides=[0, 0, 1, 0], name="header")
    for l, w, al in cols:
        head.add(cell(mono(l, 10.5), w, al, fill=w is None))
    t.add(head)
    i = 0
    for r in (rows if rows is not None else STMT):
        if r[1] is None:
            t.add(H(disp(r[0], 20), spacer(), body("BCEE current account", 13, MUTED), sh="fill", pad=[26, 0, 10, 0],
                    stroke=BORDER, strokeSides=[0, 0, 1, 0], name="month " + r[0]))
            continue
        i += 1
        d, desc, sub, amt, bal, (sl, stn, ss), rec = r
        hov = i == hover_idx
        status = st(sl, stn, ss)
        if hov:
            status = Vt(mono(sl, 11, TONE[stn], "Bold"), link("Open book entry  →", size=13), gap=3)
        row = H(gap=20, cross="center", sh="fill", pad=[13, 0], fill=SURF if hov else None,
                stroke=FG if hov else BORDER, strokeSides=[0, 0, 1, 0], name="line " + desc)
        for (l, w, al), n in zip(cols, [body(d, 14, MUTED), Vt(body(desc, 15, FG, "Medium"), body(sub, 13, MUTED), gap=2),
                                        body(amt, 15, SUCCESS if not amt.startswith("−") else FG, tnum=True),
                                        body(bal, 14, MUTED, tnum=True), status,
                                        body("›" if rec else "", 22, ACCENT if hov else MUTED)]):
            row.add(cell(n, w, al, fill=w is None))
        if hov:
            L(row, "book_entry_d")
        t.add(row)
    return t


def bank_statement():
    hero_ = hero("Accounting · Bank transactions", "Bank statement", "1 January 2026 – 31 December 2026",
                 "Every line from your bank statements and what it became in your books. Select a reconciled line to "
                 "see its book entry. Open lines show what is happening with them.", IN)
    accounts = H(*[Vt(body(n, 15, FG if i == 0 else MUTED, "Medium" if i == 0 else "Regular"),
                      body(s, 13, MUTED), gap=2, pad=[0, 0, 12, 0], stroke=FG if i == 0 else None, sw=2,
                      strokeSides=[0, 0, 2, 0] if i == 0 else None) for i, (n, s) in
                   enumerate([("BCEE current account", "LU12 0019 ···· 7781 · 120 lines"),
                              ("BGL business account", "LU44 0030 ···· 1190 · 80 lines")])], gap=40,
                 sh="fill", stroke=BORDER, strokeSides=[0, 0, 1, 0], name="accounts")
    summary = strip([("200", "lines recorded through 31 Aug", None), ("165", "reconciled", "success"),
                     ("9", "being matched by Eisledger", None), ("22", "asked you", "accent"), ("4", "with your reviewer", None)], IN)
    fresh = H(body("Statement of 31 August: closing balance €42,118.07 · matches the books · updated 13 October", 13, MUTED),
              spacer(), L(link("Questions about bank lines (22)", size=14), "bank_questions_d"), sh="fill", pad=[14, 0, 0, 0])
    filters = H(mono("Show", 10.5), *[L(body(l, 14, FG if i == 0 else MUTED, "Medium" if i == 0 else "Regular"),
                                        "statement_open_d" if i == 1 else "bank_statement_d") for i, l in
                                      enumerate(["All lines", "Open (35)", "Reconciled (165)"])],
                spacer(), H(body("Search description or amount", 14, MUTED), w=320, h=40, pad=[0, 14], cross="center",
                            stroke=BORDER, fill=SURF),
                gap=22, sh="fill", cross="center", pad=[40, 0, 8, 0])
    lines = Vt(statement_table(), gap(18), H(body("Showing 12 of 120 lines · BCEE current account", 13, MUTED), spacer(),
                                               link("Load earlier lines", size=14), sh="fill"), sh="fill", pad=[0, 0, 72, 0])
    return shell("Bank statement — desktop", [hero_, accounts, gap(28), summary, fresh, filters, lines],
                 sub_active="Bank transactions")


def bank_statement_m():
    rows = []
    for r in STMT:
        if r[1] is None:
            rows.append(H(disp(r[0], 19), sh="fill", pad=[20, 0, 6, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]))
            continue
        d, desc, sub, amt, bal, (sl, stn, ss), rec = r
        short = desc.split(" — ")[-1] if len(desc) > 26 else desc
        short = short[:1].upper() + short[1:]
        rows.append(H(Vt(body(short, 15, FG, "Medium"), body(d + " · " + sub, 13, MUTED), mono(sl, 10, TONE[stn], "Bold"),
                         gap=3, sh="fill"),
                      Vt(body(amt, 15, SUCCESS if not amt.startswith("−") else FG, tnum=True), gap=0),
                      body("›" if rec else "", 20, MUTED, w=10), gap=10, sh="fill", pad=[12, 0], stroke=BORDER,
                      strokeSides=[0, 0, 1, 0], name="m line " + desc))
        if "Kirchberg" in desc:
            L(rows[-1], "book_entry_m")
    return m_shell("Bank statement — mobile", ["Accounting", "Bank"], [
        m_hero("BCEE current account · 2026", "Bank statement",
               "Tap a reconciled line to see its book entry."),
        H(*[Vt(disp(n, 22, color=c), body(l, 12, MUTED), gap=2, sh="fill") for n, l, c in
            [("165", "reconciled", SUCCESS), ("9", "matching", FG), ("22", "asked you", ACCENT), ("4", "reviewer", FG)]],
          gap=8, sh="fill", pad=[14, 0], stroke=BORDER, strokeSides=[1, 0, 1, 0]),
        H(body("All", 14, FG, "Medium"), L(body("Open (35)", 14, MUTED), "statement_open_m"), body("Reconciled", 14, MUTED), spacer(),
          body("BGL", 14, ACCENT, "Medium"), gap=18, sh="fill", pad=[18, 0, 4, 0]),
        H(L(link("Questions about bank lines (22)", size=14), "bank_questions_m"), sh="fill", pad=[4, 0, 8, 0]),
        *rows, gap(20),
    ])


# =========================================================== 7 Book entry ======
def book_entry():
    hero_ = hero("Accounting · Books · Entry BNK1/2026/0812", "Payment from Brasserie Kirchberg",
                 "21 August 2026 · €5,400.00 received",
                 "Reconciled by Eisledger on 22 August 2026. The bank line, the entry it created and the invoice it "
                 "paid are shown together; nothing here can be edited.", IN)
    back = H(L(link("←  Back to the bank statement", size=14), "bank_statement_d"), spacer(), body("Line 41 of BCEE statement August 2026", 13, MUTED),
             sh="fill", pad=[0, 0, 8, 0])
    bank = section("The bank line", None, table(
        [("Date", 120, "left"), ("Description", None, "left"), ("Account", 220, "left"), ("Amount", 140, "right")],
        [[body("21 Aug 2026", 14, MUTED), Vt(body("Transfer — Brasserie Kirchberg", 15, FG, "Medium"),
                                             body("Reference: Facture 2026/0041", 13, MUTED), gap=2),
          body("BCEE current account", 14, FG), body("€5,400.00", 15, SUCCESS, tnum=True)]]), w=IN)
    entry = section("Book entry", None, table(
        [("Account", 260, "left"), ("Label", None, "left"), ("Debit", 140, "right"), ("Credit", 140, "right")],
        [[body("5131 · BCEE current account", 15, FG, "Medium"), body("Brasserie Kirchberg — Facture 2026/0041", 15, FG),
          body("€5,400.00", 15, FG, tnum=True), body("", 15)],
         [body("4011 · Customers", 15, FG, "Medium"), body("Brasserie Kirchberg — Facture 2026/0041", 15, FG),
          body("", 15), body("€5,400.00", 15, FG, tnum=True)],
         [mono("Total", 10.5, FG, "Bold"), body("Balanced", 14, SUCCESS), body("€5,400.00", 15, FG, "Medium", tnum=True),
          body("€5,400.00", 15, FG, "Medium", tnum=True)]]),
        gap(14), H(body("Journal: Bank BCEE · posted 22 Aug 2026 · BNK1/2026/0812", 13, MUTED), spacer(),
                   L(link("Open account 4011 · Customers", size=14), "account_d"), sh="fill"), w=IN)
    matched = section("What it paid", None,
                      group_title("Invoice 2026/0041", st("Paid in full", "ok")),
                      table([("Issued", 120, "left"), ("Customer", None, "left"), ("Excl. VAT", 140, "right"),
                             ("TVA 17%", 120, "right"), ("Total", 140, "right")],
                            [[body("28 Jul 2026", 14, MUTED), body("Brasserie Kirchberg S.à r.l.", 15, FG, "Medium"),
                              body("€4,615.38", 15, FG, tnum=True), body("€784.62", 15, FG, tnum=True),
                              body("€5,400.00", 15, FG, "Medium", tnum=True)]], header_rule=BORDER),
                      gap(36),
                      group_title("Evidence", body("2 documents", 13, MUTED)),
                      doc_row("Facture 2026/0041 — Brasserie Kirchberg", "Issued 28 Jul 2026 · PDF", "Download"),
                      doc_row("BCEE statement — August 2026", "CSV · line 41 · imported 1 Sep 2026", "Download"),
                      w=IN)
    return shell("Book entry — desktop", [hero_, back, bank, entry, matched], sub_active="Books")


def book_entry_m():
    return m_shell("Book entry — mobile", ["Bank", "Entry 0812"], [
        H(L(link("←  Bank statement", size=14), "bank_statement_m"), sh="fill", pad=[18, 0, 0, 0]),
        m_hero("BNK1/2026/0812 · 21 Aug 2026", "Payment from Brasserie Kirchberg",
               "Reconciled by Eisledger on 22 August. Read-only."),
        m_section("The bank line",
                  m_row("Transfer — Brasserie Kirchberg", "BCEE · ref. Facture 2026/0041", body("€5,400.00", 15, SUCCESS, tnum=True)),
                  gap(12)),
        m_section("Book entry",
                  m_row("5131 · BCEE current account", "Debit", disp("€5,400.00", 17)),
                  L(m_row("4011 · Customers", "Credit", disp("€5,400.00", 17)), "account_m"),
                  H(mono("Balanced", 10, SUCCESS, "Bold"), spacer(), body("Posted 22 Aug", 13, MUTED), sh="fill", pad=[12, 0]),
                  gap(8)),
        m_section("What it paid",
                  m_row("Invoice 2026/0041", "Issued 28 Jul · incl. €784.62 TVA", disp("€5,400.00", 17), st("Paid in full", "ok")),
                  doc_row("Invoice PDF", "Facture 2026/0041", "Get"),
                  doc_row("Bank statement", "August 2026 · line 41", "Get"), gap(12)),
    ])


# =========================================================== 8 Bank questions (mobile) ======
def bank_questions_m():
    def grp(title, sub, lines, more):
        g = Vt(Vt(disp(title, 21, lh=26), body(sub, 13, MUTED), mono("Asked 2 Oct · reminded 9 Oct", 10, ACCENT, "Bold"),
                  gap=4, sh="fill", pad=[0, 0, 12, 0], stroke=FG, strokeSides=[0, 0, 1, 0]), sh="fill")
        for d, desc, amt in lines:
            g.add(m_row(desc, d, body(amt, 15, FG, tnum=True)))
        g.add(Vt(body(more, 14, FG, "Medium"), mono("Reply with one of", 10),
                 para("Salary · Dividend · Personal withdrawal · Business — send the receipt", MIN, 14, 21, FG),
                 gap=6, pad=[12, 0], sh="fill"))
        return g
    return m_shell("Bank questions — mobile", ["Accounting", "Bank", "Questions"], [
        m_hero("2026 · 47 lines without a document", "Bank lines we asked you about",
               "We asked by email on 2 October. Reply to that email to tell us what each group is; nothing changes here."),
        Vt(*[H(H(disp(n, 24, color=c), w=40), body(l, 14, MUTED), gap=12, cross="center", sh="fill", pad=[11, 0],
               stroke=BORDER, strokeSides=[0, 0, 1, 0]) for n, l, c in
             [("22", "waiting for your answer", ACCENT), ("21", "answered and recorded", SUCCESS), ("4", "with your reviewer", FG)]],
           sh="fill", stroke=BORDER, strokeSides=[1, 0, 0, 0]),
        gap(24), button("Open the email of 2 October", sh="fill"), gap(32),
        m_section("Waiting for your answer",
                  grp("Transfers to Marie Lefèvre", "BCEE → LU28 0019 ···· 4410 · 12 lines",
                      [("06 Jan 2026", "Virement — Marie", "−€1,500.00"), ("05 Feb 2026", "Virement — Marie", "−€1,500.00")],
                      "Show all 12 lines"),
                  gap(24),
                  grp("Card payments at supermarkets", "BGL · Delhaize, Cactus, Auchan · 7 lines",
                      [("14 Jan 2026", "Cactus Bereldange", "−€186.40")], "Show all 7 lines"), count="22"),
        m_section("Answered and recorded",
                  m_row("Transfer “Salaire Marie”", "8 lines", chev(False), st("Salary", "ok")),
                  m_row("Amazon EU — personal", "9 lines", chev(False), st("Personal withdrawal", "ok")),
                  L(m_row("Transfer “Dividende 2025”", "1 line", chev(False), st("Dividend · awaits decision", "you")), "dividend_m"),
                  gap(8), count="21"),
        m_section("With your reviewer",
                  m_row("Transfer to J. Becker", "2 lines", chev(False), st("With reviewer", "rev")),
                  m_row("Cash deposits", "2 lines", chev(False), st("With reviewer", "rev")), gap(8), count="4"),
    ])


# =========================================================== 9 Dividend (mobile) ======
def dividend_m():
    steps = [("Agreed", "€30,000.00 gross · your email of 6 Oct", "ok"),
             ("Prepared", "Odoo checked it · 8 Oct", "ok"),
             ("In review", "Your reviewer · since 9 Oct", "you"),
             ("Your signature", "After review", "idle"),
             ("Recorded", "After your signature", "idle")]
    return m_shell("Dividend decision — mobile", ["Year-end", "2025", "Dividend"], [
        m_hero("Year-end 2025", "Dividend decision for 2025",
               "Odoo checked the amount you agreed, set aside the legal reserve and withholding tax, and we "
               "prepared the decision in French. You sign it after review.", 32),
        m_section("Where it stands",
                  *[H(Vt(mono(l, 10, TONE[t], "Bold"), body(s, 14, FG if t != "idle" else MUTED), gap=3, sh="fill"),
                      sh="fill", pad=[11, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]) for l, s, t in steps],
                  gap(8), count="3 of 5"),
        m_section("What the decision says",
                  kv("Profit for 2025", "€40,000.00"), kv("To the legal reserve", "€1,200.00"),
                  kv("Available", "€38,800.00"), kv("Gross dividend", "€30,000.00"),
                  kv("Withholding tax, 15%", "€4,500.00"), kv("Carried forward", "€8,800.00"),
                  kv("Net to Marie Lefèvre", "€25,500.00", strong=True),
                  mono("Calculated in Odoo · 8 Oct 2026", 10), gap(14)),
        m_section("Documents",
                  doc_row("Décision de l’associé unique", "French · draft · PDF", "Get"),
                  doc_row("Signed copy", "Not received yet", "—", muted_action=True),
                  gap(20),
                  callout("After you sign", "You pay the net dividend from the company account; the company pays "
                          "the withholding tax to the ACD. Eisledger never moves money.", MIN - 22),
                  gap(16)),
    ], year="2025")


SCREENS = [
    ("01", "Overview", overview, overview_m),
    ("02", "Review — returns and reviews", review, review_m),
    ("03", "TVA Q3 with a review quote", tva_q3, tva_q3_m),
    ("04", "Payment handoff (Stripe)", payment_handoff, payment_handoff_m),
    ("05", "Settings · Billing", billing, billing_m),
    ("06", "Bank statement", bank_statement, bank_statement_m),
    ("07", "Book entry (from a reconciled bank line)", book_entry, book_entry_m),
    ("08", "Bank lines we asked you about", bank_questions, bank_questions_m),
    ("09", "Year-end · dividend decision", dividend_decision, dividend_m),
]
