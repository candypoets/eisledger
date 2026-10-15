"""Remaining vault screens (batch 1–3). Synthetic data; amounts are labelled as Odoo outputs or samples."""
from fc import F, H, Vt, R, E
from vault import *
from vault_screens import shell, IN
from screens2 import (gap, cols2, chev, metrics, FIGS, quote_panel, hstep, phase, statement_table, STMT,
                      SETTINGS, need)


def money(cents):
    s = "€{:,.2f}".format(abs(cents) / 100)
    return ("−" if cents < 0 else "") + s


def amt(cents, size=15, color=FG, style="Regular"):
    return body(money(cents) if cents is not None else "", size, color, style, tnum=True)


# ======================================================= 10 Accounting landing ==
SECTIONS = [("Books", "books", "Up to date · 30 Sep", "ok", "Trial balance, general ledger and every account."),
            ("TVA", "tva_list", "Q3 prepared · quote available", "you", "Quarterly returns and the annual declaration."),
            ("Payroll", "payroll", "September waits on you", "you", "Team, monthly payslips and declarations."),
            ("Year-end", "yearend", "2026 starts in January", "idle", "Annual accounts, dividend and filings."),
            ("Bank transactions", "bank_statement", "165 of 200 reconciled", "work", "Statements and what each line became.")]


def accounting():
    hero_ = hero("Accounting · Financial year 2026", "Accounting", "Records up to 30 September 2026",
                 "Your books, returns and payroll as Eisledger keeps them in Odoo. Everything here is read-only; "
                 "questions go by email.", IN)
    cw = IN / 3
    grid = Vt(sh="fill", stroke=BORDER, strokeSides=[1, 0, 0, 0], name="section index")
    for r in range(0, 5, 3):
        row = H(sh="fill")
        for i, (n, k, state, tone, text) in enumerate(SECTIONS[r:r + 3]):
            row.add(L(Vt(H(disp(n, 26), spacer(), body("→", 18, ACCENT), sh="fill"), mono(state, 10.5, TONE[tone], "Bold"),
                         para(text, cw - 48, 14, 21), gap=8, w=cw, pad=[24, 24, 24, 0 if i == 0 else 24],
                         stroke=BORDER, strokeSides=[0, 0, 1, 1 if i else 0], name="index: " + n), k + "_d"))
        grid.add(row)
    stand = section("Where you stand", None, metrics(FIGS, IN), w=IN, count="Records updated 12 Oct, 22:10")
    return shell("Accounting — desktop", [hero_, grid, gap(72), stand], primary="Accounting")


def accounting_m():
    return m_shell("Accounting — mobile", ["Accounting"], [
        m_hero("Financial year 2026", "Accounting", "Records up to 30 September 2026. Read-only."),
        Vt(*[L(m_row(n, text, chev(), st(state, tone)), k + "_m") for n, k, state, tone, text in SECTIONS],
           sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]),
        gap(24),
        m_section("Where you stand", *[m_row(l, s, disp(n, 19)) for n, l, s, _ in FIGS], gap(12)),
    ])


# ======================================================= 11 Books (trial balance) ==
TB = [("4011", "Customers", 1245000), ("4231", "Shareholder current account", 312040),
      ("4719", "Suspense — lines asked about", 948020), ("5131", "BCEE current account", 4211807),
      ("5132", "BGL business account", 1824033), ("6061", "Energy and water", 128460), ("6133", "Bank charges", 21475),
      ("6211", "Salaries", 4860000), ("6231", "Social security charges", 1264000),
      ("6xxx", "Other operating expenses", 3467120),
      ("1011", "Subscribed capital", -1200000), ("4411", "Suppliers", -841230), ("4614", "TVA payable", -559167),
      ("4621", "Social security payable", -398000), ("7060", "Sales of services", -14832000)]
TB.insert(10, ("1411", "Results brought forward", -sum(c for _, _, c in TB)))


def books():
    hero_ = hero("Accounting · Books", "Books", "Trial balance at 30 September 2026",
                 "Every account with a balance, as recorded in Odoo. Select an account to see its entries.", IN)
    tabs = H(*[Vt(body(n, 15, FG if i == 0 else MUTED, "Medium" if i == 0 else "Regular"), pad=[0, 0, 12, 0],
                  stroke=FG if i == 0 else None, sw=2, strokeSides=[0, 0, 2, 0] if i == 0 else None)
               for i, n in enumerate(["Trial balance", "General ledger", "Journals"])],
             gap=36, sh="fill", stroke=BORDER, strokeSides=[0, 0, 1, 0])
    cols = [("Account", 90, "left"), ("Name", None, "left"), ("Debit", 160, "right"), ("Credit", 160, "right"), ("", 24, "right")]
    rows = []
    for code, name, c in TB:
        n = body(name, 15, FG, "Medium")
        rows.append([body(code, 14, MUTED), n, amt(c if c > 0 else None), amt(-c if c < 0 else None), body("›", 20, MUTED)])
    tbl = table(cols, rows)
    for r, (code, *_ ) in zip(tbl.children[1:], TB):
        if code == "4011":
            L(r, "account_d")
    dr = sum(c for *_, c in TB if c > 0)
    total = H(H(mono("Total", 10.5, FG, "Bold"), w=90), body("Balanced · calculated in Odoo", 14, SUCCESS, sh="fill"),
              H(amt(dr, 15, FG, "Medium"), w=160, main="max"), H(amt(dr, 15, FG, "Medium"), w=160, main="max"), F("x", w=24, h=1),
              gap=20, sh="fill", pad=[14, 0], stroke=FG, strokeSides=[1, 0, 1, 0])
    return shell("Books — desktop", [hero_, tabs, gap(28), tbl, total, gap(14),
                                     H(body("Synthetic example balances. Download as CSV for your own checks.", 13, MUTED), spacer(),
                                       link("Download CSV", size=14), sh="fill"), gap(72)], sub_active="Books")


def books_m():
    rows = [L(m_row(f"{code} · {name}", "Debit" if c > 0 else "Credit", amt(abs(c))), "account_m") if code == "4011"
            else m_row(f"{code} · {name}", "Debit" if c > 0 else "Credit", amt(abs(c))) for code, name, c in TB]
    return m_shell("Books — mobile", ["Accounting", "Books"], [
        m_hero("Trial balance · 30 Sep 2026", "Books", "Tap an account to see its entries."),
        Vt(*rows, sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]),
        H(mono("Balanced", 10, SUCCESS, "Bold"), spacer(), body("Calculated in Odoo", 13, MUTED), sh="fill", pad=[14, 0, 24, 0]),
    ])


# ======================================================= 12 Account detail ==
ACC = [("01 Jul", "Opening balance", None, None, None),
       ("28 Jul", "Invoice 2026/0041", "Brasserie Kirchberg", 540000, None),
       ("02 Aug", "Invoice 2026/0042", "Atelier Noël", 351000, None),
       ("21 Aug", "Payment BNK1/2026/0812", "Brasserie Kirchberg", None, 540000),
       ("29 Aug", "Invoice 2026/0043", "Hôtel Parc Belair", 468000, None),
       ("12 Sep", "Payment BNK1/2026/0907", "Atelier Noël", None, 351000),
       ("30 Sep", "Invoice 2026/0044", "Café Um Bock", 342000, None)]
ACC_OPEN = 435000


def account():
    hero_ = hero("Accounting · Books · 4011", "4011 · Customers", "Balance at 30 September 2026: €12,450.00",
                 "Every entry on this account in the third quarter. A payment and the invoice it paid are marked "
                 "as matched.", IN)
    bal = ACC_OPEN
    rows = []
    for d, e, p, dr, cr in ACC:
        if dr is None and cr is None:
            rows.append([body(d, 14, MUTED), body(e, 15, MUTED), body("", 14), amt(None), amt(None), amt(bal, 14, MUTED), body("", 13)])
            continue
        bal += (dr or 0) - (cr or 0)
        matched = p in ("Brasserie Kirchberg", "Atelier Noël")
        rows.append([body(d, 14, MUTED), body(e, 15, FG, "Medium"), body(p, 14, FG), amt(dr), amt(cr), amt(bal, 14, MUTED),
                     mono("Matched" if matched else "Open", 10.5, SUCCESS if matched else ACCENT, "Bold")])
    assert bal == 1245000, bal
    tbl = table([("Date", 80, "left"), ("Entry", None, "left"), ("Partner", 200, "left"), ("Debit", 120, "right"),
                 ("Credit", 120, "right"), ("Balance", 130, "right"), ("Status", 90, "left")], rows)
    L(tbl.children[4], "book_entry_d")
    back = H(L(link("←  Books", size=14), "books_d"), spacer(), body("Synthetic example", 13, MUTED), sh="fill", pad=[0, 0, 24, 0])
    return shell("Account 4011 — desktop", [hero_, back, tbl, gap(18),
                                            H(body("Showing 1 July – 30 September · 6 entries", 13, MUTED), spacer(),
                                              link("Earlier entries", size=14), sh="fill"), gap(72)], sub_active="Books")


def account_m():
    rows, bal = [], ACC_OPEN
    for d, e, p, dr, cr in ACC[1:]:
        bal += (dr or 0) - (cr or 0)
        r = m_row(e, f"{d} · {p}", amt(dr or -cr), mono("Balance " + money(bal), 10, MUTED))
        rows.append(L(r, "book_entry_m") if "0812" in e else r)
    return m_shell("Account 4011 — mobile", ["Books", "4011"], [
        H(L(link("←  Books", size=14), "books_m"), sh="fill", pad=[18, 0, 0, 0]),
        m_hero("Balance 30 Sep 2026", "4011 · Customers", "€12,450.00 owed by customers."),
        Vt(*rows, sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]), gap(24),
    ])


# ======================================================= 13 TVA list ==
TVA_ROWS = [("Q3 2026", "Jul–Sep", "15 Nov", ("Prepared", "ok", "11 Oct"), ("Quote available", "you", None), ("Not started", "idle", None), 559167, "tva_q3"),
            ("Q2 2026", "Apr–Jun", "15 Aug", ("Prepared", "ok", "18 Jul"), ("Approved", "ok", "24 Jul"), ("Accepted", "ok", "AED · 2 Aug"), 498012, "tva_q2"),
            ("Q1 2026", "Jan–Mar", "15 May", ("Prepared", "ok", "14 Apr"), ("Not requested", "idle", "you filed it"), ("Not tracked", "idle", None), 412890, None),
            ("Annual 2025", "TVA_DECA", "1 Mar", ("Prepared", "ok", "2 Feb"), ("Approved", "ok", "16 Feb"), ("Accepted", "ok", "AED · 20 Feb"), 0, None),
            ("Q4 2026", "Oct–Dec", "15 Feb", ("Not started", "idle", "after 31 Dec"), ("—", "idle", None), ("—", "idle", None), None, None),
            ("Annual 2026", "TVA_DECA", "1 Mar 2027", ("Not started", "idle", "after year-end"), ("—", "idle", None), ("—", "idle", None), None, None)]


def tva_list():
    hero_ = hero("Accounting · TVA", "TVA", "Quarterly returns · financial year 2026",
                 "Each return is prepared in Odoo from your invoices, bills and bank lines. Open one to see what was "
                 "prepared, download the eCDF file or ask for a review.", IN)
    rows = []
    for p, sub, due, prep, rev, subm, owed, key in TVA_ROWS:
        r = [Vt(body("TVA · " + p, 15, FG, "Medium"), body(sub, 13, MUTED), gap=2), body(due, 14, ACCENT if due == "15 Nov" else MUTED),
             st(*prep), st(*rev), st(*subm),
             amt(owed) if owed else body("Nil" if owed == 0 else "—", 14, MUTED), body("›" if key else "", 20, MUTED)]
        rows.append((r, key))
    tbl = table([("Period", None, "left"), ("Due", 100, "left"), ("Prepared", 160, "left"), ("Review", 160, "left"),
                 ("Submitted", 160, "left"), ("TVA owed", 120, "right"), ("", 20, "right")], [r for r, _ in rows])
    for row, (_, key) in zip(tbl.children[1:], rows):
        if key:
            L(row, key + "_d")
    return shell("TVA — desktop", [hero_, tbl, gap(18),
                                   body("TVA owed is calculated in Odoo and paid by you to the AED. Eisledger never collects it.", 13, MUTED),
                                   gap(72)], sub_active="TVA")


def tva_list_m():
    rows = []
    for p, sub, due, prep, rev, subm, owed, key in TVA_ROWS:
        r = m_row("TVA · " + p, "Due " + due, amt(owed) if owed else body("—", 14, MUTED), st(subm[0] if subm[0] != "—" else prep[0], subm[1] if subm[0] != "—" else prep[1]))
        rows.append(L(r, key + "_m") if key else r)
    return m_shell("TVA — mobile", ["Accounting", "TVA"], [
        m_hero("Financial year 2026", "TVA", "Tap a period to see what was prepared."),
        Vt(*rows, sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]), gap(24)])


# ======================================================= 14 Payroll ==
TEAM = [("Marie Lefèvre", "Manager", "40 h", 520000, ("Ready", "ok")),
        ("Léa Martin", "Assistant", "40 h · timesheet 32 h", 310000, ("Needs your answer", "you")),
        ("Tom Hansen", "Technician", "40 h", 420000, ("Ready", "ok")),
        ("Sofia Pereira", "Technician", "20 h", 210000, ("Ready", "ok"))]
MONTHS_P = [("September 2026", "3 of 4 ready", ("Needs your answer", "you"), ("Not started", "idle"), "payroll_month"),
            ("August 2026", "4 payslips", ("Paid 4 Sep", "ok"), ("Receipt received", "ok"), None),
            ("July 2026", "4 payslips", ("Paid 3 Aug", "ok"), ("Reported submitted", "work"), None),
            ("June 2026", "4 payslips", ("Paid 2 Jul", "ok"), ("Receipt received", "ok"), None)]


def payroll():
    hero_ = hero("Accounting · Payroll", "Payroll", "4 employees · financial year 2026",
                 "Payslips and CCSS declarations are calculated in Odoo. A blocker for one employee never holds "
                 "back the others.", IN)
    team = section("Team", None, table(
        [("Employee", None, "left"), ("Role", 160, "left"), ("Contract", 220, "left"), ("Gross monthly", 150, "right"), ("September", 200, "left")],
        [[body(n, 15, FG, "Medium"), body(r, 14, MUTED), body(c, 14, FG), amt(g), st(*s)] for n, r, c, g, s in TEAM]),
        gap(12), body("Gross amounts come from the contracts on file. Synthetic example.", 13, MUTED), w=IN, count="4 employees")
    mt = table([("Month", None, "left"), ("Payslips", 180, "left"), ("Salaries", 200, "left"), ("CCSS declaration", 220, "left"), ("", 20, "right")],
               [[body(m, 15, FG, "Medium"), body(p, 14, FG), st(*s), st(*d), body("›" if k else "", 20, MUTED)] for m, p, s, d, k in MONTHS_P])
    L(mt.children[1], "payroll_month_d")
    months = section("Months", None, mt, w=IN)
    return shell("Payroll — desktop", [hero_, team, months], sub_active="Payroll")


def payroll_m():
    return m_shell("Payroll — mobile", ["Accounting", "Payroll"], [
        m_hero("4 employees · 2026", "Payroll", "A blocker for one employee never holds back the others."),
        m_section("Months", *[L(m_row(m, p, chev(bool(k)), st(*s)), "payroll_month_m") if k else m_row(m, p, chev(False), st(*s))
                              for m, p, s, d, k in MONTHS_P], gap(8)),
        m_section("Team", *[m_row(n, f"{r} · {c}", amt(g), st(*s)) for n, r, c, g, s in TEAM], gap(8)),
    ])


def payroll_month():
    hero_ = hero("Accounting · Payroll · September 2026", "September payroll", "3 of 4 payslips ready · pay by 30 September",
                 "Three payslips are calculated and ready for review. Léa Martin’s waits on one fact; we asked you "
                 "on 9 October.", IN)
    block = callout("Waiting for your answer · Léa Martin", "Her contract says 40 hours a week; the September timesheet "
                    "says 32. Reply with a signed contract amendment, or confirm she worked 40 hours. Her payslip is held "
                    "until then; the others are not.", 760)
    rows = [[body(n, 15, FG, "Medium"), amt(g), amt(net) if net else body("—", 14, MUTED), st(*s), link(a, size=14) if a else body("", 14)]
            for n, g, net, s, a in [("Marie Lefèvre", 520000, 401120, ("Ready", "ok"), "Payslip"),
                                    ("Léa Martin", None, None, ("Needs your answer", "you"), None),
                                    ("Tom Hansen", 420000, 327084, ("Ready", "ok"), "Payslip"),
                                    ("Sofia Pereira", 210000, 171310, ("Ready", "ok"), "Payslip")]]
    tbl = table([("Employee", None, "left"), ("Gross", 150, "right"), ("Net pay", 150, "right"), ("Status", 220, "left"), ("", 90, "right")], rows)
    L(tbl.children[3], "payslip_d")
    docs = section("Documents", None,
                   doc_row("Payslips — September 2026 (3)", "PDF · calculated in Odoo · 11 Oct", "Download"),
                   doc_row("CCSS declaration — September 2026", "Draft · completed when all payslips are ready", "Not ready", True),
                   gap(28),
                   H(body("Want a professional to check and submit it?", 15, FG), spacer(), L(link("See the payroll review quote", size=15), "yearend_quote_d"), sh="fill"),
                   w=IN)
    return shell("Payroll month — desktop", [hero_, block, gap(48),
                                             section("Payslips", None, tbl, w=IN, count="3 of 4 ready"), docs], sub_active="Payroll")


def payroll_month_m():
    return m_shell("Payroll month — mobile", ["Payroll", "September"], [
        m_hero("Pay by 30 September", "September payroll", "3 of 4 payslips ready."),
        callout("Waiting for your answer", "Léa Martin: contract 40 h a week, timesheet 32 h. Reply with the amendment or confirm 40 h.", MIN - 22),
        gap(24),
        m_section("Payslips",
                  m_row("Marie Lefèvre", "Gross €5,200.00", amt(401120), st("Ready", "ok")),
                  m_row("Léa Martin", "Held", body("—", 14, MUTED), st("Needs your answer", "you")),
                  L(m_row("Tom Hansen", "Gross €4,200.00", amt(327084), st("Ready", "ok")), "payslip_m"),
                  m_row("Sofia Pereira", "Gross €2,100.00", amt(171310), st("Ready", "ok")), gap(14),
                  L(link("Payroll review quote", size=15), "yearend_quote_m"), gap(16)),
    ])


SLIP = [("Base salary", "40 h a week", 420000, None), ("Gross salary", None, 420000, "strong"),
        ("Pension insurance", "8.00%", -33600, None), ("Health insurance", "3.05%", -12810, None),
        ("Dependency insurance", "1.40% after allowance", -5236, None), ("Income tax withheld", "Tax card class 1", -41270, None)]


def payslip():
    hero_ = hero("Accounting · Payroll · September 2026", "Payslip — Tom Hansen", "1 – 30 September 2026 · Technician",
                 "Calculated in Odoo from his contract, tax card and the September timesheet. Draft until the payroll is "
                 "reviewed.", IN)
    LW, RW = 720, IN - 720 - 60
    lines = [kv(k, money(v), sub, strong=bool(s)) for k, sub, v, s in SLIP]
    net = sum(v for k, _, v, s in SLIP if not s and k != "Base salary") + 420000
    assert net == 327084, net
    lines.append(kv("Net pay", money(net), "Paid to LU55 ···· 9012", strong=True))
    side = [Vt(mono("Employee", 10.5), body("Tom Hansen · matricule 1990 ···· 44", 15, FG), gap(16),
               mono("Employer", 10.5), body("Atelier Marie L. S.à r.l. · CCSS 2016 ···· 12", 15, FG), gap(16),
               mono("Hours", 10.5), body("173.33 h contract · 168 h worked", 15, FG), gap(16),
               mono("Status", 10.5), st("Draft · ready for review", "work"), gap(28),
               doc_row("Payslip PDF", "September 2026", "Download"), sh="fill")]
    back = H(L(link("←  September payroll", size=14), "payroll_month_d"), sh="fill", pad=[0, 0, 24, 0])
    return shell("Payslip — desktop", [hero_, back, cols2([*lines, mono("Calculated in Odoo · 11 Oct 2026 · synthetic example", 10.5)], side, LW, RW), gap(72)],
                 sub_active="Payroll")


def payslip_m():
    return m_shell("Payslip — mobile", ["Payroll", "Sep", "Tom H."], [
        H(L(link("←  September payroll", size=14), "payroll_month_m"), sh="fill", pad=[18, 0, 0, 0]),
        m_hero("September 2026 · draft", "Payslip — Tom Hansen", "Calculated in Odoo."),
        *[kv(k, money(v), sub, strong=bool(s)) for k, sub, v, s in SLIP],
        kv("Net pay", money(327084), strong=True), gap(20),
        doc_row("Payslip PDF", "September 2026", "Get"), gap(24)])


# ======================================================= 17 Year-end ==
YE = [("Annual accounts 2025", "Balance sheet, P&L and notes", ("Validated", "ok", "3 Oct 2026"), None),
      ("Annual TVA 2025", "TVA_DECA", ("Accepted", "ok", "AED · 20 Feb"), None),
      ("Dividend decision", "Sole shareholder", ("In review", "you", "since 9 Oct"), "dividend"),
      ("Filing with the LBR", "eCDF annual accounts", ("Quote available", "you", "mandate needs extending"), "yearend_quote"),
      ("Corporate income tax return", "Form 500", ("Not prepared by Eisledger", "idle", "your tax adviser files it"), None)]


def yearend():
    hero_ = hero("Accounting · Year-end 2025", "Year-end 2025", "Financial year 1 January – 31 December 2025",
                 "Everything that closes the 2025 year, and how far each part has got.", IN)
    rows = [[Vt(body(n, 15, FG, "Medium"), body(s, 13, MUTED), gap=2), st(*state), body("›" if k else "", 20, MUTED)] for n, s, state, k in YE]
    tbl = table([("Item", None, "left"), ("Status", 340, "left"), ("", 20, "right")], rows)
    for row, (*_, k) in zip(tbl.children[1:], YE):
        if k:
            L(row, k + "_d")
    docs = section("Documents", None,
                   doc_row("Annual accounts 2025", "Validated · PDF · 3 Oct 2026", "Download"),
                   doc_row("eCDF annual accounts file", "Ready for filing · XML", "Download"),
                   doc_row("Trial balance at 31 December 2025", "CSV", "Download"), w=IN)
    return shell("Year-end — desktop", [hero_, section("Where it stands", None, tbl, w=IN, count="2 of 5 complete"), docs],
                 sub_active="Year-end", year="2025")


def yearend_m():
    return m_shell("Year-end — mobile", ["Accounting", "Year-end"], [
        m_hero("Financial year 2025", "Year-end 2025", "Everything that closes the year."),
        Vt(*[L(m_row(n, s, chev(True), st(st_[0], st_[1])), k + "_m") if k else m_row(n, s, chev(False), st(st_[0], st_[1]))
             for n, s, st_, k in YE], sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]),
        gap(24),
        doc_row("Annual accounts 2025", "Validated · PDF", "Get"), gap(24)], year="2025")


# ======================================================= 18 Review quotes ==
def quote_generic(w, title, lines, price, who, quote_no, blocked=None):
    inner = w - 56
    kids = [H(mono("Human review · issued quote", 10.5, FG, "Bold"), spacer(), mono("Sample", 10.5, ACCENT, "Bold"), sh="fill"),
            dpara(title, inner, 28, 34),
            Vt(*[H(body(g, 14, c, "Bold", w=14), para(t, inner - 26, 14, 21, c), gap=12, sh="fill") for g, t, c in lines], gap=8, sh="fill"),
            kv(who[0], price, sub=who[1], strong=True, rule=False),
            para("Excl. VAT; VAT is added on the Stripe invoice. Sample amount: review prices are not set yet.", inner, 13, 20),
            para(quote_no, inner, 13, 20)]
    if blocked:
        kids += [callout("Your mandate does not cover this yet", blocked, inner - 22),
                 L(button("Extend your mandate", "secondary", sh="fill"), "mandate_d" if w > 400 else "mandate_m")]
    else:
        kids += [H(checkbox(True), para("I agree to this scope and the review terms (v2026-10).", inner - 32, 14, 21, FG), gap=12, sh="fill"),
                 L(button("Continue to secure payment", sh="fill"), "pay_leaving_d" if w > 400 else "pay_leaving_m")]
    return Vt(*kids, gap=18, w=w, pad=28, fill=SURF, stroke=BORDER, name="quote: " + title)


YE_LINES = [("✓", "A named professional checks the 2025 annual accounts and the notes", FG),
            ("✓", "Files them with the LBR through eCDF under your mandate once you approve", FG),
            ("✓", "The LBR filing receipt is filed in your vault", FG),
            ("×", "Not the corporate income tax return", MUTED)]
PR_LINES = [("✓", "A named professional checks September’s payslips and the CCSS declaration", FG),
            ("✓", "Submits the declaration to the CCSS under your mandate once you approve", FG),
            ("×", "Not paying salaries or contributions — you pay them from the company account", MUTED)]


def review_quotes():
    LW = IN - 480 - 60
    ye = cols2([mono("Year-end 2025 · filing with the LBR", 11, ACCENT, "Bold"), gap(10), dpara("Have your annual accounts reviewed and filed", LW, 36, 42),
                para("The accounts were validated in Odoo on 3 October. Filing them with the LBR is an external act, so a "
                     "professional reviews them first.", LW, 16, 26),
                gap(24), doc_row("Annual accounts 2025", "Validated · PDF", "Download"), doc_row("eCDF annual accounts file", "XML", "Download")],
               [quote_generic(480, "Review and file 2025 annual accounts", YE_LINES, "€450.00", ("Review and LBR filing", "J. Weber, expert-comptable"),
                              "Quote Q-2026-0419 · package v2 · valid until 27 Oct",
                              blocked="Your mandate covers TVA and payroll. Extend it to annual accounts before this review can start.")],
               LW, 480)
    pr = cols2([mono("Payroll · September 2026", 11, ACCENT, "Bold"), gap(10), dpara("Have September payroll reviewed and declared", LW, 36, 42),
                para("Available once all four payslips are ready. Shown here as it will appear after Léa Martin’s hours are confirmed.", LW, 16, 26)],
               [quote_generic(480, "Review and declare September payroll", PR_LINES, "€60.00", ("Review and CCSS declaration", "J. Weber, expert-comptable"),
                              "Quote Q-2026-0423 · package v1 · valid until 31 Oct")], LW, 480)
    hero_ = hero("Review · Quotes", "Review quotes", "Year-end and payroll",
                 "Every price comes from an issued quote for one prepared package. The same pattern serves TVA, "
                 "year-end and payroll.", IN)
    return shell("Review quotes — desktop", [hero_, section("Year-end", None, ye, w=IN), section("Payroll", None, pr, w=IN), gap(40)], primary="Review")


def review_quotes_m():
    return m_shell("Review quotes — mobile", ["Review", "Year-end 2025"], [
        m_hero("Year-end 2025", "Have your annual accounts reviewed and filed", "Validated in Odoo on 3 October.", 30),
        quote_generic(MIN, "Review and file 2025 annual accounts", YE_LINES, "€450.00", ("LBR filing", "J. Weber"),
                      "Quote Q-2026-0419 · valid until 27 Oct",
                      blocked="Your mandate covers TVA and payroll. Extend it to annual accounts first."), gap(28),
        quote_generic(MIN, "Review and declare September payroll", PR_LINES, "€60.00", ("CCSS declaration", "J. Weber"),
                      "Quote Q-2026-0423 · valid until 31 Oct"), gap(28)])


# ======================================================= 19 Payment states ==
PAY_STATES = {
    "leaving": ("You are leaving for Stripe", "€180.00 excl. VAT · sample amount.", "You pay Eisledger S.à r.l. for the Q3 2026 TVA review and eCDF submission. Card or SEPA Direct Debit. VAT and the total are shown by Stripe.",
                [("Quote", "Q-2026-0412 · agreed", "ok"), ("Not included", "The €5,591.67 TVA you owe", "rev"), ("Not included", "Salaries or CCSS", "rev")],
                ("Go to Stripe", "primary"), ("Back to the quote", "tva_q3")),
    "confirming": ("Confirming your payment", "Stripe sent you back.", "We mark the review paid only when Stripe confirms it, usually within a minute. You can close this page; we will email you.",
                   [("Quote", "Q-2026-0412 · agreed", "ok"), ("Review fee", "Pending at Stripe", "work"), ("Review", "Starts after payment", "idle")],
                   None, ("Back to Q3 TVA", "tva_q3")),
    "paid": ("Paid. Review requested.", "Stripe confirmed your payment.", "J. Weber starts the review. You will be asked to approve it before anything is submitted; the AED receipt is then filed here.",
             [("Review fee", "Paid 13 Oct · €180.00 excl. VAT", "ok"), ("Review", "Requested", "work"), ("Submitted", "Not started", "idle")],
             ("Download invoice EIS-2026-0188", "secondary"), ("Back to Q3 TVA", "tva_q3")),
    "failed": ("Payment did not go through", "Nothing was charged.", "Stripe declined the payment or you cancelled it. Your quote stays valid until 31 October.",
               [("Quote", "Q-2026-0412 · still valid", "ok"), ("Review fee", "Not paid", "you"), ("Review", "Not started", "idle")],
               ("Try again", "primary"), ("Back to Q3 TVA", "tva_q3")),
    "superseded": ("The package changed", "Version 4 needs a new quote.", "Two supplier invoices arrived after you agreed, so the return was prepared again. Your earlier consent no longer applies.",
                   [("Quote Q-2026-0412", "Superseded", "rev"), ("Package", "v3 → v4 · 13 Oct", "work"), ("New quote", "Being issued", "work")],
                   ("See what changed", "secondary"), ("Back to Q3 TVA", "tva_q3")),
    "expired": ("This quote expired", "Quotes last 14 days.", "Prices match the work prepared, so a quote expires after 14 days. Ask for a fresh one; nothing was charged.",
                [("Quote Q-2026-0388", "Expired 30 Sep", "idle"), ("Review fee", "Not paid", "idle")],
                ("Request a new quote", "primary"), ("Back to Q3 TVA", "tva_q3")),
    "slow": ("Payment is taking longer", "Do not pay again.", "Stripe has not confirmed yet. This page updates by itself and we email you as soon as Stripe confirms.",
             [("Review fee", "Pending at Stripe · 14 min", "work"), ("Review", "Starts after confirmation", "idle")],
             ("Email Eisledger", "secondary"), ("Back to Q3 TVA", "tva_q3")),
}


PAY_NEXT = {"leaving": "stripe", "failed": "stripe", "superseded": "tva_q3", "expired": "tva_q3", "slow": None, "paid": None}


def pay_state(kind, mobile=False):
    title, sub, text, rows, cta, (back, bk) = PAY_STATES[kind]
    sfx = "_m" if mobile else "_d"
    w = MIN if mobile else 760
    status = Vt(*[H(mono(k, 10.5, MUTED), spacer(), mono(v, 10.5, TONE[t], "Bold"), sh="fill", pad=[11, 0], stroke=BORDER,
                    strokeSides=[0, 0, 1, 0]) for k, v, t in rows], w=w, stroke=FG, strokeSides=[1, 0, 0, 0])
    acts = []
    if cta:
        b = button(cta[0], cta[1], sh="fill" if mobile else None)
        if PAY_NEXT.get(kind):
            L(b, PAY_NEXT[kind] + sfx)
        acts += [b, gap(16)] if mobile else [b]
    acts.append(L(link(back, size=15), bk + sfx))
    if kind == "confirming":
        if mobile:
            acts.append(gap(12))
        acts.append(L(link("Still waiting after a few minutes?", size=15), "pay_slow" + sfx))
    if kind == "leaving" and not mobile:
        acts.append(L(link("How payment works", size=15), "payment_handoff_d"))
    if mobile:
        f = m_shell(f"Payment — {title} — mobile", ["Review", "TVA Q3", "Payment"],
                    [m_hero("Review fee · TVA Q3 2026", title, sub + " " + text, 30), status, gap(24), *acts, gap(32)])
    else:
        body_ = Vt(mono("Review fee · TVA Q3 2026", 12), dpara(title, IN, 56, 60), disp(sub, 24, "Regular"), para(text, 720, 16, 26),
                   gap(16), status, gap(28), H(*acts, gap=28, cross="center"), gap=14, pad=[72, 0, 96, 0], sh="fill")
        f = shell(f"Payment — {title} — desktop", [body_], primary="Review")
    if kind == "confirming":
        L(f, "pay_paid" + sfx, "delay")
    return f


def stripe_page(mobile=False):
    """Neutral stand-in for Stripe's hosted checkout: we never design or imitate Stripe's page."""
    sfx = "_m" if mobile else "_d"
    w = MW if mobile else 1440
    inner = MIN if mobile else 520
    card = Vt(mono("Stand-in for Stripe Checkout", 11, MUTED, "Bold"),
              dpara("Stripe’s hosted payment page", inner, 30, 36),
              para("Stripe shows the payee, the amount with VAT, and the payment methods on its own page. This placeholder only "
                   "lets the prototype continue.", inner, 15, 23),
              gap(8), L(button("Simulate a successful payment", sh="fill"), "pay_confirming" + sfx), gap(4),
              L(button("Simulate a failed payment", "secondary", sh="fill"), "pay_failed" + sfx),
              L(link("Cancel and return to the vault", size=15), "pay_failed" + sfx),
              gap=14, w=inner, pad=28 if not mobile else 0, stroke=BORDER if not mobile else None, fill="#F1EFEA" if not mobile else None)
    return Vt(banner("Design preview · not part of the vault"), Vt(card, w=w, pad=[96 if not mobile else 48, (w - inner) / 2, 120, (w - inner) / 2]),
              w=w, fill="#E9E7E2", name="Stripe (stand-in) — " + ("mobile" if mobile else "desktop"))


# ======================================================= 20 Paid → submitted ==
def tva_q2():
    hero_ = hero("Accounting · TVA · Q2 2026", "Your Q2 TVA return was accepted.", "1 April – 30 June 2026 · accepted 2 August",
                 "Reviewed by J. Weber and submitted on eCDF under your mandate. You paid the TVA to the AED on 21 July.", IN)
    sw = (IN - 3 * 24) / 4
    steps = H(hstep("Prepared", "Prepared", "18 July · package v2", "done", sw), hstep("Review", "Approved", "J. Weber · 24 July", "done", sw),
              hstep("Review fee", "Paid", "€180.00 excl. VAT · 21 July", "done", sw), hstep("Submitted", "Accepted", "AED receipt · 2 August", "done", sw),
              gap=24, sh="fill", pad=[0, 0, 40, 0])
    ev = section("Evidence", None,
                 doc_row("AED acknowledgement — TVA_DECT Q2 2026", "eCDF receipt · 2 Aug 2026", "Download"),
                 doc_row("Submitted file — TVA_DECT_2026_Q2.xml", "Exactly as filed · 13 KB", "Download"),
                 doc_row("Reviewer’s note", "J. Weber · 24 Jul 2026 · no changes needed", "Download"),
                 doc_row("Invoice EIS-2026-0151", "Review and submission · Stripe", "Download"), w=IN)
    hist = section("History", None, table([("When", 160, "left"), ("What happened", None, "left")],
                   [[body(d, 14, MUTED), body(e, 15, FG)] for d, e in [
                       ("2 Aug 09:14", "AED accepted the return"), ("24 Jul 16:40", "Submitted on eCDF by J. Weber"),
                       ("24 Jul 11:02", "Review approved"), ("21 Jul 18:22", "Review fee confirmed by Stripe"),
                       ("18 Jul 20:05", "Package v2 prepared")]], header_rule=BORDER), w=IN)
    return shell("TVA Q2 submitted — desktop", [hero_, steps, ev, hist], sub_active="TVA")


def tva_q2_m():
    return m_shell("TVA Q2 submitted — mobile", ["TVA", "Q2 2026"], [
        m_hero("Accepted 2 August 2026", "Your Q2 TVA return was accepted.", "Reviewed by J. Weber and submitted on eCDF."),
        Vt(*[H(mono(k, 10, MUTED), spacer(), mono(v, 10, SUCCESS, "Bold"), sh="fill", pad=[10, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0])
             for k, v in [("Prepared", "18 Jul"), ("Review", "Approved 24 Jul"), ("Review fee", "Paid 21 Jul"), ("Submitted", "Accepted 2 Aug")]],
           sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]), gap(20),
        m_section("Evidence", doc_row("AED acknowledgement", "eCDF · 2 Aug", "Get"), doc_row("Submitted XML", "As filed", "Get"),
                  doc_row("Invoice EIS-2026-0151", "Stripe", "Get"), gap(12))])


# ======================================================= 21 Documents ==
DOCS = [("Facture 2026/0044 — Café Um Bock", "Invoice issued", "30 Sep 2026", "€3,420.00", "Recorded"),
        ("Hornbach receipt 17 Aug", "Receipt", "17 Aug 2026", "€463.90", "Being matched"),
        ("BCEE statement — August 2026", "Bank statement", "1 Sep 2026", "—", "Imported"),
        ("Facture 2026/0041 — Brasserie Kirchberg", "Invoice issued", "28 Jul 2026", "€5,400.00", "Recorded"),
        ("Cabinet Muller M-2026-112", "Supplier bill", "24 Jul 2026", "€1,170.00", "Recorded"),
        ("AED — notice of assessment 2024", "Letter", "2 Oct 2026", "—", "Filed"),
        ("Contract amendment — Léa Martin", "Payroll", "—", "—", "Waiting for you")]
TYPES = [("All", 412), ("Invoices issued", 88), ("Supplier bills", 131), ("Receipts", 64), ("Bank statements", 18),
         ("Payroll", 52), ("Tax", 21), ("Letters", 14), ("Company", 24)]


def documents():
    hero_ = hero("Documents · 2026", "Documents", "412 documents for 2026",
                 "Everything you sent us and everything Eisledger prepared, with what each document became in your books.", IN)
    search = H(H(body("Search by name, supplier, amount or date", 15, MUTED), sh="fill", h=48, pad=[0, 16], cross="center", stroke=FG, fill=SURF),
               sh="fill", pad=[0, 0, 20, 0])
    types = H(*[H(body(n, 14, FG if i == 0 else MUTED, "Medium" if i == 0 else "Regular"), body(str(c), 13, MUTED), gap=6) for i, (n, c) in enumerate(TYPES)],
              gap=24, sh="fill", pad=[0, 0, 16, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0], wrap=True)
    rows = [[doc_icon(), Vt(body(n, 15, FG, "Medium"), body(t, 13, MUTED), gap=2), body(d, 14, MUTED), body(a, 15, FG, tnum=True),
             mono(s, 10.5, ACCENT if s == "Waiting for you" else (MUTED if s == "Being matched" else SUCCESS), "Bold")] for n, t, d, a, s in DOCS]
    tbl = table([("", 34, "left"), ("Document", None, "left"), ("Date", 120, "left"), ("Amount", 120, "right"), ("Status", 160, "left")], rows)
    L(tbl.children[4], "document_d")
    return shell("Documents — desktop", [hero_, search, types, gap(8), tbl, gap(18),
                                         H(body("Showing 7 of 412", 13, MUTED), spacer(), link("Show more", size=14), sh="fill"),
                                         gap(32), H(body("Letters from authorities are in", 15, MUTED), L(link("Correspondence", size=15), "correspondence_d"), gap=6),
                                         gap(72)], primary="Documents")


def documents_m():
    return m_shell("Documents — mobile", ["Documents"], [
        m_hero("2026 · 412 documents", "Documents", "Everything you sent and everything we prepared."),
        H(body("Search", 15, MUTED), sh="fill", h=46, pad=[0, 14], cross="center", stroke=FG, fill=SURF), gap(14),
        para("All 412 · Invoices 88 · Bills 131 · Receipts 64 · Statements 18 · Payroll 52 · Letters 14", MIN, 13, 20), gap(8),
        Vt(*[L(m_row(n, f"{t} · {d}", body(a, 14, FG, tnum=True)), "document_m") if "0041" in n else m_row(n, f"{t} · {d}", body(a, 14, FG, tnum=True))
             for n, t, d, a, s in DOCS], sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]),
        gap(16), L(link("Correspondence", size=15), "correspondence_m"), gap(16)])


def preview_sheet(w, h, head="FACTURE", ref="2026/0041", total="€5,400.00"):
    lines = [R(w * f, 6, "#E6E3DD") for f in (0.4, 0.25, 0.0)] + [R(w * f, 5, "#ECE9E4") for f in (0.7, 0.62, 0.66, 0.5, 0.7, 0.58, 0.64, 0.3)]
    lines = [l for l in lines if l.kw["w"] > 0]
    return Vt(H(disp(head, 18, "SemiBold"), spacer(), body(ref, 13, MUTED), sh="fill"), gap(18), *lines,
              gap(24), H(spacer(), disp(total, 20, "SemiBold"), sh="fill"),
              gap=10, w=w, h=h, pad=40, fill=SURF, stroke=BORDER, name="document preview")


def document():
    hero_ = hero("Documents · Invoice issued", "Facture 2026/0041 — Brasserie Kirchberg", "Issued 28 July 2026 · €5,400.00 incl. TVA",
                 "The original file, what Eisledger read from it, and where it is in your books.", IN, 52)
    meta = [kv("Type", "Invoice issued"), kv("Customer", "Brasserie Kirchberg"), kv("Excl. VAT", "€4,615.38"),
            kv("TVA 17%", "€784.62"), kv("Total", "€5,400.00", strong=True),
            gap(20), mono("In your books", 10.5), gap(6),
            L(m_row("Entry BNK1/2026/0812", "Paid 21 Aug · reconciled", chev()), "book_entry_d"),
            m_row("Invoice INV/2026/0041", "Sales journal · 28 Jul", chev()),
            gap(20), mono("Received", 10.5), gap(6),
            body("Prepared by Eisledger from your email of 28 Jul 2026", 14, FG),
            gap(20), H(link("Download original (PDF)", size=15), spacer(), body("Ask about this document", 15, FG, "Medium"), sh="fill")]
    return shell("Document — desktop", [hero_, cols2([preview_sheet(640, 820)], meta, 640, IN - 700), gap(72)], primary="Documents")


def document_m():
    return m_shell("Document — mobile", ["Documents", "0041"], [
        m_hero("Invoice issued · 28 Jul 2026", "Facture 2026/0041", "Brasserie Kirchberg · €5,400.00"),
        preview_sheet(MIN, 420), gap(20),
        kv("Excl. VAT", "€4,615.38"), kv("TVA 17%", "€784.62"), kv("Total", "€5,400.00", strong=True),
        L(m_row("Entry BNK1/2026/0812", "Paid 21 Aug · reconciled", chev()), "book_entry_m"),
        gap(16), link("Download original", size=15), gap(24)])


# ======================================================= 22 Correspondence ==
LETTERS = [("2 Oct 2026", "AED", "Notice of assessment 2024", "Filed · no action needed"),
           ("18 Sep 2026", "CCSS", "Change of contribution rates from 1 January 2027", "Filed"),
           ("3 Sep 2026", "LBR", "Reminder: annual accounts 2025 filing", "Linked to Year-end 2025"),
           ("12 Jul 2026", "ACD", "Advance payments of corporate tax 2026", "Ask your tax adviser")]


def correspondence():
    hero_ = hero("Documents · Correspondence", "Correspondence", "Letters from authorities and Eisledger’s emails",
                 "Official letters you forwarded, filed with what Eisledger understood from them. Ask about any letter by email.", IN)
    rows = [[body(d, 14, MUTED), mono(f, 11, FG, "Bold"), Vt(body(t, 15, FG, "Medium"), body(s, 13, MUTED), gap=2), body("›", 20, MUTED)] for d, f, t, s in LETTERS]
    tbl = table([("Received", 130, "left"), ("From", 80, "left"), ("Letter", None, "left"), ("", 20, "right")], rows)
    L(tbl.children[1], "letter_d")
    return shell("Correspondence — desktop", [hero_, tbl, gap(72)], primary="Documents")


def correspondence_m():
    return m_shell("Correspondence — mobile", ["Documents", "Letters"], [
        m_hero("Letters", "Correspondence", "Tap a letter to see what we understood."),
        Vt(*[L(m_row(t, f"{f} · {d}", chev()), "letter_m") if i == 0 else m_row(t, f"{f} · {d}", chev()) for i, (d, f, t, s) in enumerate(LETTERS)],
           sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]), gap(24)])


def letter():
    hero_ = hero("Correspondence · AED · 2 October 2026", "Notice of assessment 2024", "Administration de l’enregistrement, des domaines et de la TVA",
                 "What Eisledger understood from this letter. The original is attached; it is the reference if anything differs.", IN, 52)
    understood = [kv("Assessed TVA for 2024", "€18,204.11"), kv("Declared by you for 2024", "€18,204.11"),
                  kv("Difference", "None", strong=True), gap(18),
                  callout("No action needed", "The assessment matches the 2024 annual declaration. It is filed with your 2024 tax records.", 600, SUCCESS),
                  gap(24), H(button("Ask about this letter", "secondary"), link("Download original (PDF)", size=15), gap=28, cross="center")]
    return shell("Letter — desktop", [hero_, cols2(understood, [preview_sheet(IN - 760, 560, "BULLETIN D’IMPOSITION", "TVA 2024", "€18,204.11")], 700, IN - 760), gap(72)], primary="Documents")


def letter_m():
    return m_shell("Letter — mobile", ["Letters", "AED"], [
        m_hero("AED · 2 Oct 2026", "Notice of assessment 2024", "What Eisledger understood from it."),
        kv("Assessed TVA 2024", "€18,204.11"), kv("Declared by you", "€18,204.11"), kv("Difference", "None", strong=True), gap(18),
        callout("No action needed", "The assessment matches your 2024 declaration.", MIN - 22, SUCCESS), gap(20),
        button("Ask about this letter", "secondary", sh="fill"), gap(28)])


# ======================================================= 23 Settings: Company, Mandate ==
FACTS = [("Legal name", "Atelier Marie L. S.à r.l."), ("Legal form", "Société à responsabilité limitée"), ("RCS", "B 000001"),
         ("TVA number", "LU 12345678"), ("Registered office", "12, rue de l’Atelier, L-1234 Luxembourg"),
         ("Financial year", "1 January – 31 December"), ("Subscribed capital", "€12,000.00 · 100 shares"),
         ("Manager", "Marie Lefèvre"), ("Shareholder", "Marie Lefèvre · 100 shares")]
CONTRIB = [("info@theoffice.example", "Office scanning service", "Active", "11 Mar 2026", "9 Oct 2026"),
           ("factures@fiduciaire-example.lu", "Former accountant", "Suspended", "11 Mar 2026", "2 Apr 2026")]


def company():
    hero_ = hero("Settings · Company", "Company", "Not tied to a financial year",
                 "The facts Eisledger uses for your books and filings, and who may copy us on your company’s emails.", IN)
    facts = section("Company facts", "From your articles, the RCS and the documents you sent. To change one, email us the "
                    "supporting document.", *[kv(k, v) for k, v in FACTS], w=IN)
    contrib = section("Email contributors", "Allow a sender to copy Eisledger on emails to your company. They can contribute "
                      "documents, but cannot open your vault or receive confidential replies.",
                      table([("Sender", None, "left"), ("Status", 120, "left"), ("Added", 130, "left"), ("Last accepted mail", 170, "left"), ("", 90, "right")],
                            [[Vt(body(e, 15, FG, "Medium"), body(l, 13, MUTED), gap=2), mono(s, 10.5, SUCCESS if s == "Active" else ACCENT, "Bold"),
                              body(a, 14, MUTED), body(m, 14, MUTED), body("Remove", 14, FG, "Medium")] for e, l, s, a, m in CONTRIB]),
                      gap(18), button("Add contributor", "secondary"), w=IN, count="2 of 20")
    return shell("Company — desktop", [nav(SETTINGS, "Company", IN, h=48), hero_, facts, contrib], primary="Settings")


def company_m():
    return m_shell("Company — mobile", ["Settings", "Company"], [
        H(*[L(body(n, 14, FG if n == "Company" else MUTED, "Medium"), n.lower() + "_m") for n in SETTINGS], gap=20, sh="fill", pad=[16, 0, 0, 0]),
        m_hero("Not tied to a year", "Company", "Facts used for your books and filings."),
        *[Vt(mono(k, 10, MUTED), body(v, 15, FG), gap=4, sh="fill", pad=[11, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]) for k, v in FACTS],
        gap(12),
        m_section("Email contributors", *[m_row(e, l, body("Remove", 14, FG, "Medium"), mono(s, 10, SUCCESS if s == "Active" else ACCENT, "Bold")) for e, l, s, a, m in CONTRIB],
                  gap(16), button("Add contributor", "secondary", sh="fill"), gap(16), count="2")])


def mandate():
    hero_ = hero("Settings · Mandate", "Mandate", "Active since 3 March 2026",
                 "The mandate lets a named professional at Eisledger review and submit filings for your company. "
                 "Nothing is submitted without your approval of that filing.", IN)
    cover = section("What it covers", None,
                    kv("TVA returns", "Covered", "Quarterly and annual"), kv("Payroll declarations", "Covered", "CCSS monthly"),
                    kv("Annual accounts filing (LBR)", "Not covered", "Needed for the year-end review"),
                    kv("Corporate income tax", "Not offered", "Your tax adviser files it"), gap(20),
                    H(button("Extend to annual accounts"), body("You sign the extension online; it takes effect once signed.", 14, MUTED),
                      gap=24, cross="center"), w=IN)
    docs = section("Documents", None, doc_row("Mandate — signed 3 Mar 2026", "PDF · signed by Marie Lefèvre and Eisledger S.à r.l.", "Download"),
                   doc_row("Review terms v2026-10", "PDF", "Download"), gap(18),
                   H(body("Named professional: J. Weber, expert-comptable.", 14, MUTED), spacer(), body("End the mandate", 14, FG, "Medium"), sh="fill"), w=IN)
    return shell("Mandate — desktop", [nav(SETTINGS, "Mandate", IN, h=48), hero_, cover, docs], primary="Settings")


def mandate_m():
    return m_shell("Mandate — mobile", ["Settings", "Mandate"], [
        H(*[L(body(n, 14, FG if n == "Mandate" else MUTED, "Medium"), n.lower() + "_m") for n in SETTINGS], gap=20, sh="fill", pad=[16, 0, 0, 0]),
        m_hero("Active since 3 Mar 2026", "Mandate", "Nothing is submitted without your approval."),
        kv("TVA returns", "Covered"), kv("Payroll declarations", "Covered"), kv("Annual accounts", "Not covered"),
        gap(20), button("Extend to annual accounts", sh="fill"), gap(16),
        doc_row("Signed mandate", "PDF · 3 Mar 2026", "Get"), gap(24)])


def billing_nav_links(node):
    return node


# ======================================================= 24 Secure links ==
LINKS = {
    "signin": ("Open your vault", "We email you a secure link. It works once and expires after 15 minutes.", "field", "Email me a secure link"),
    "sent": ("Check your email", "If this address belongs to a client, a secure link is on its way. It expires in 15 minutes.", None, "Use a different address"),
    "expired": ("This link has expired", "Secure links work for 15 minutes. Ask for a new one; your records are safe.", None, "Email me a new link"),
    "invalid": ("This link is not valid", "It may be incomplete or mistyped. Copy the whole link from the email, or ask for a new one.", None, "Email me a new link"),
    "used": ("This link was already used", "Each secure link opens the vault once. If that was not you, tell us right away.", None, "Email me a new link"),
}


def link_page(kind, mobile=False):
    title, text, field, cta = LINKS[kind]
    w = MIN if mobile else 520
    kids = [H(disp("Eisledger", 30 if not mobile else 24, "SemiBold"), disp(".", 30 if not mobile else 24, "SemiBold", ACCENT)), gap(40),
            mono({"signin": "Secure access", "sent": "Link sent", "expired": "Expired", "invalid": "Not valid", "used": "Already used"}[kind], 11,
                 ACCENT if kind in ("expired", "invalid", "used") else MUTED, "Bold"),
            dpara(title, w, 40 if not mobile else 32, 46 if not mobile else 38), para(text, w, 16, 26), gap(12)]
    if field:
        kids += [mono("Your email address", 10.5), H(body("you@company.lu", 15, MUTED), w=w, h=48, pad=[0, 14], cross="center", stroke=FG, fill=SURF)]
    kids += [L(button(cta, "primary" if kind != "sent" else "secondary", w=w), ("link_signin" if kind == "sent" else "link_sent") + ("_m" if mobile else "_d")), gap(20),
             body("Questions: books@example.invalid", 13, MUTED)]
    if kind == "sent":
        kids.append(para("Prototype: opening the link from the email continues in a moment.", w, 13, 20))
    inner = Vt(*kids, gap=12, w=w, name="card")
    if mobile:
        f = Vt(banner("Design preview"), Vt(inner, pad=[48, MG, 64, MG], w=MW), w=MW, fill=BG, name=f"Secure link — {kind} — mobile")
    else:
        f = Vt(banner("Design preview · Synthetic example data"), Vt(inner, w=1440, pad=[120, 460, 160, 460]), w=1440, fill=BG,
               name=f"Secure link — {kind} — desktop")
    if kind == "sent":
        L(f, "overview" + ("_m" if mobile else "_d"), "delay")
    return f


# ======================================================= 25 Empty & unavailable ==
def new_client():
    hero_ = hero("Overview · Welcome", "Your vault is ready.", "Atelier Marie L. S.à r.l. · joined today",
                 "Nothing is recorded yet. Send your first documents by email and Eisledger starts on your books; this "
                 "page fills in as work is done.", IN)
    steps = section("To get started", None, *[m_row(t, s, body("", 14), st(l, tone)) for t, s, l, tone in [
        ("Forward your bank statements", "CSV, CAMT or PDF from each business account", "Waiting for you", "you"),
        ("Send invoices and receipts", "Any format; one email or many", "Waiting for you", "you"),
        ("Confirm your company facts", "We pre-filled them from the RCS", "Ready to check", "work"),
        ("Sign the mandate (optional)", "Only needed when you want reviews and submissions", "Not started", "idle")]],
        gap(18), H(link("Email your first documents", size=15), sh="fill"), w=IN)
    stand = section("Where you stand", None,
                    metrics([("Unavailable", "Income recorded", "No documents yet", False), ("Unavailable", "Expenses recorded", "No documents yet", False),
                             ("Unavailable", "Bank balance in the books", "No statement yet", False), ("Unavailable", "Payroll cost", "No employees on file", False)], IN),
                    gap(14), body("Figures appear once they can be calculated from your records; until then they show why they are unavailable, never zero.", 13, MUTED), w=IN)
    return shell("New client — desktop", [hero_, steps, stand], primary="Overview")


def new_client_m():
    return m_shell("New client — mobile", ["Overview"], [
        m_hero("Welcome", "Your vault is ready.", "Send your first documents by email; this page fills in as work is done."),
        m_section("To get started", m_row("Forward bank statements", "Each business account", body("", 14), st("Waiting for you", "you")),
                  m_row("Send invoices and receipts", "Any format", body("", 14), st("Waiting for you", "you")),
                  m_row("Confirm company facts", "Pre-filled from the RCS", body("", 14), st("Ready to check", "work")), gap(16),
                  button("Email your first documents", sh="fill"), gap(16)),
        m_section("Where you stand", m_row("Income recorded", "No documents yet", body("Unavailable", 14, MUTED)),
                  m_row("Bank balance", "No statement yet", body("Unavailable", 14, MUTED)), gap(12))])


def empty_year():
    hero_ = hero("Accounting · Bank transactions", "Bank statement", "1 January 2025 – 31 December 2025",
                 "Every line from your bank statements and what it became in your books.", IN)
    accounts = H(*[Vt(body(n, 15, FG if i == 1 else MUTED, "Medium" if i == 1 else "Regular"), body(s_, 13, MUTED), gap=2, pad=[0, 0, 12, 0],
                      stroke=FG if i == 1 else None, sw=2, strokeSides=[0, 0, 2, 0] if i == 1 else None) for i, (n, s_) in
                   enumerate([("BCEE current account", "2025 · 96 lines"), ("BGL business account", "2025 · no lines")])], gap=40,
                 sh="fill", stroke=BORDER, strokeSides=[0, 0, 1, 0])
    empty = Vt(accounts, gap(36), mono("Nothing recorded for 2025", 11, MUTED, "Bold"), dpara("No bank lines on this account for 2025.", 760, 32, 38),
               para("The BGL business account was opened on 2 February 2026, so it has no 2025 statements. The BCEE "
                    "current account has 96 lines for 2025.", 700, 16, 26), gap(8), L(link("Show 2026 for BGL", size=15), "bank_statement_d"),
               gap=12, sh="fill", pad=[0, 0, 96, 0])
    return shell("Empty year — desktop", [hero_, empty], sub_active="Bank transactions", year="2025")


def empty_year_m():
    return m_shell("Empty year — mobile", ["Accounting", "Bank"], [
        m_hero("BGL business account · 2025", "Bank statement", "No lines on this account for 2025: it was opened on 2 February 2026."),
        L(link("Show 2026 for BGL", size=15), "bank_statement_m"), gap(32)], year="2025")


def statement_open():
    hero_ = hero("Accounting · Bank transactions", "Bank statement", "Open lines · 35 of 200",
                 "Lines not reconciled yet, with what is happening to each.", IN)
    filters = H(mono("Show", 10.5), L(body("All lines", 14, MUTED), "bank_statement_d"), body("Open (35)", 14, FG, "Medium"), body("Reconciled (165)", 14, MUTED),
                spacer(), H(body("Search description or amount", 14, MUTED), spacer(), w=320, h=40, pad=[0, 14], cross="center", stroke=FG, fill=SURF),
                gap=22, sh="fill", cross="center", pad=[0, 0, 8, 0])
    t = statement_table(hover_idx=-1, rows=[r for r in STMT if r[1] is None or not r[6]])
    none = Vt(mono("No results", 11, MUTED, "Bold"), body("No open line matches “hornbach brico”.", 16, FG),
              L(link("Clear the search", size=15), "bank_statement_d"), gap=10, sh="fill", pad=[28, 0, 0, 0])
    return shell("Bank statement — open lines — desktop", [hero_, filters, t, gap(16),
                                                          H(body("Showing 4 of 35 open lines", 13, MUTED), spacer(), link("Load more", size=14), sh="fill"), gap(48),
                                                          section("Empty search", None, none, w=IN), gap(40)], sub_active="Bank transactions")


def statement_open_m():
    rows = [m_row(r[1], f"{r[0]} · {r[5][0]}", body(r[3], 15, FG, tnum=True)) for r in STMT if r[1] and not r[6]]
    return m_shell("Bank statement — open lines — mobile", ["Accounting", "Bank", "Open"], [
        m_hero("35 of 200 lines", "Open lines", "Not reconciled yet."),
        H(L(body("All", 14, MUTED), "bank_statement_m"), body("Open (35)", 14, FG, "Medium"), body("Reconciled", 14, MUTED), gap=18, sh="fill", pad=[0, 0, 8, 0]),
        Vt(*rows, sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0]), gap(24)])


# ======================================================= 26 Menu & year switch ==
MENU = [("Overview", "overview"), ("Documents", "documents"), ("Accounting", "accounting"), ("Books", "books"), ("TVA", "tva_list"),
        ("Payroll", "payroll"), ("Year-end", "yearend"), ("Bank transactions", "bank_statement"), ("Review", "review"), ("Settings", "company")]


def menu_m():
    items = []
    for n, k in MENU:
        sub = n in ("Books", "TVA", "Payroll", "Year-end", "Bank transactions")
        items.append(L(H(body(n, 17 if not sub else 15, FG if not sub else MUTED, "Medium" if not sub else "Regular"), spacer(), body("›", 18, MUTED),
                         sh="fill", pad=[13, 0, 13, 16 if sub else 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]), k + "_m"))
    year = H(mono("Financial year", 10.5), spacer(), mono("2026", 11, FG, "Bold"), mono("2025", 11), gap=18, sh="fill", pad=[16, 0], cross="center",
             stroke=FG, strokeSides=[0, 0, 1, 0])
    return Vt(banner("Design preview"),
              Vt(H(disp("Eisledger", 21, "SemiBold"), disp(".", 21, "SemiBold", ACCENT), spacer(), L(body("Close", 15, FG, "Medium"), "menu_m", "close"),
                   h=64, sh="fill", cross="center", stroke=FG, strokeSides=[0, 0, 1, 0]),
                 year, *items, gap(24), H(E(7, 7, SUCCESS), body("Secure session active", 13, MUTED), gap=9, cross="center"),
                 gap(14), link("Email Eisledger", size=15), gap(10), body("Sign out", 15, FG, "Medium"), gap(40),
                 w=MW, pad=[0, MG]), w=MW, fill=BG, name="Menu — mobile")


def year_popover(pop_only=True):
    rows = []
    for y, d, s_, t, act in [("2026", "1 Jan – 31 Dec 2026 · current", "Selected", "rev", ("year_pop_d", "close")),
                             ("2025", "1 Jan – 31 Dec 2025 · first year", "Year-end in progress", "you", ("yearend_d", "nav"))]:
        rows.append(L(H(Vt(body(y, 16, FG, "Medium"), body(d, 13, MUTED), gap=2), spacer(), mono(s_, 10.5, TONE[t], "Bold"), sh="fill",
                        pad=[12, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0]), act[0], act[1]))
    return Vt(mono("Financial year", 10.5), gap(6), *rows, w=360, pad=20, fill=SURF, stroke=FG, name="Year switcher popover")


def year_switch():
    pop = Vt(mono("Financial year", 10.5), gap(6),
             *[H(Vt(body(y, 16, FG, "Medium"), body(d, 13, MUTED), gap=2), spacer(), mono(s, 10.5, TONE[t], "Bold"), sh="fill", pad=[12, 0],
                 stroke=BORDER, strokeSides=[0, 0, 1, 0]) for y, d, s, t in
               [("2026", "1 Jan – 31 Dec 2026 · current", "Selected", "rev"), ("2025", "1 Jan – 31 Dec 2025 · first year", "Year-end in progress", "you")]],
             w=360, pad=20, fill=SURF, stroke=FG, name="year popover")
    hero_ = hero("Overview · Tuesday 13 October 2026", "Two things need you this week.", "Atelier Marie L. S.à r.l.",
                 "The year switcher changes every page to that financial year. Settings are not tied to a year.", IN)
    return shell("Year switcher open — desktop", [H(spacer(), pop, sh="fill"), hero_, gap(80)], primary="Overview")


# ======================================================= 27 Components ==
def components():
    sw = [("bg", BG, "Paper · background"), ("surface", SURF, "Surface"), ("fg", FG, "Ink · text and rules"), ("muted", MUTED, "Muted text"),
          ("border", BORDER, "Hairline"), ("accent", ACCENT, "Rust · orientation, primary action, waiting on you"),
          ("success", SUCCESS, "Evidence-backed complete")]
    swatches = H(*[Vt(R(150, 90, c, stroke=BORDER), mono(k, 10.5, FG, "Bold"), body(c, 13, MUTED), para(d, 150, 12, 17), gap=6, w=150) for k, c, d in sw], gap=18)
    type_ = Vt(disp("Display — Iowan Old Style / Charter (Charter here)", 48), disp("Section 40", 40), disp("Group 23", 23),
               body("Body 16 — system UI (Inter here). Plain, direct sentences.", 16), body("Meta 13 — muted secondary lines", 13, MUTED),
               mono("Mono label 11 — ui-monospace (JetBrains Mono here)", 11), gap=14, sh="fill")
    statuses = H(*[st(l, t, s) for l, t, s in [("Reconciled", "ok", "evidence-backed"), ("Asked you", "you", "waiting on the client"),
                                                ("Matching", "work", "Eisledger is working"), ("With reviewer", "rev", "human review"),
                                                ("Not started", "idle", "nothing yet")]], gap=48)
    buttons = H(button("Primary action"), button("Secondary action", "secondary"), link("Text link →"), checkbox(True), checkbox(False), gap=28, cross="center")
    rows = Vt(table([("Date", 100, "left"), ("Description", None, "left"), ("Amount", 140, "right"), ("Status", 260, "left")],
                    [[body("21 Aug", 14, MUTED), body("Table row", 15, FG, "Medium"), body("€5,400.00", 15, FG), st("Reconciled", "ok", "detail line")]]),
              gap(24), doc_row("Document row", "Type · date · size", "Download"), gap(24),
              kv("Key–value row", "€1,200.00", "with a sub line"), kv("Total row", "€25,500.00", strong=True), gap(24),
              callout("Callout", "Rust rule for what needs the client; green rule for a reassurance.", 700), sh="fill")
    return Vt(Vt(mono("Eisledger vault · design system", 12), disp("Tokens and components", 64), para(
        "Exact DESIGN.md tokens (oklch converted to sRGB). Production fonts: Iowan Old Style / Charter, the system UI stack and "
        "ui-monospace; stand-ins are noted. No gradients, shadows, rounded cards or decorative imagery.", 760, 16, 26), gap=14, sh="fill"),
              section("Colour", None, swatches, w=IN), section("Type", None, type_, w=IN), section("Status words", None, statuses, w=IN),
              section("Actions", None, buttons, w=IN), section("Rows and blocks", None, rows, w=IN), gap(80),
              w=1440, pad=[96, 130, 0, 130], fill=BG, name="Components")


# ======================================================= register ==
NEW = [
    ("10", "Accounting", [("accounting_d", accounting), ("accounting_m", accounting_m)]),
    ("11", "Books — trial balance", [("books_d", books), ("books_m", books_m)]),
    ("12", "Account detail — 4011 Customers", [("account_d", account), ("account_m", account_m)]),
    ("13", "TVA — all periods", [("tva_list_d", tva_list), ("tva_list_m", tva_list_m)]),
    ("14", "TVA Q2 — paid, submitted, accepted", [("tva_q2_d", tva_q2), ("tva_q2_m", tva_q2_m)]),
    ("15", "Payroll — team and months", [("payroll_d", payroll), ("payroll_m", payroll_m)]),
    ("16", "Payroll — September with a blocker", [("payroll_month_d", payroll_month), ("payroll_month_m", payroll_month_m)]),
    ("17", "Payslip", [("payslip_d", payslip), ("payslip_m", payslip_m)]),
    ("18", "Year-end 2025", [("yearend_d", yearend), ("yearend_m", yearend_m)]),
    ("19", "Review quotes — year-end and payroll", [("yearend_quote_d", review_quotes), ("yearend_quote_m", review_quotes_m)]),
    ("20", "Payment — every state", [(f"pay_{k}_{s}", (lambda k=k, s=s: pay_state(k, s == "m"))) for k in PAY_STATES for s in ("d", "m")]
     + [("stripe_d", stripe_page), ("stripe_m", lambda: stripe_page(True))]),
    ("21", "Documents", [("documents_d", documents), ("documents_m", documents_m)]),
    ("22", "Document detail", [("document_d", document), ("document_m", document_m)]),
    ("23", "Correspondence and a letter", [("correspondence_d", correspondence), ("correspondence_m", correspondence_m),
                                          ("letter_d", letter), ("letter_m", letter_m)]),
    ("24", "Settings · Company", [("company_d", company), ("company_m", company_m)]),
    ("25", "Settings · Mandate", [("mandate_d", mandate), ("mandate_m", mandate_m)]),
    ("26", "Secure links — sign in, sent, expired, invalid, used", [(f"link_{k}_{s}", (lambda k=k, s=s: link_page(k, s == "m"))) for k in LINKS for s in ("d", "m")]),
    ("27", "Empty and unavailable states", [("new_client_d", new_client), ("new_client_m", new_client_m), ("empty_year_d", empty_year),
                                           ("empty_year_m", empty_year_m)]),
    ("28", "Bank statement — open lines and empty search", [("statement_open_d", statement_open), ("statement_open_m", statement_open_m)]),
    ("29", "Menu and year switcher", [("year_switch_d", year_switch), ("year_pop_d", year_popover), ("menu_m", menu_m)]),
    ("30", "Design system — tokens and components", [("components", components)]),
]
