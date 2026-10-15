"""Missing vault screens in the Eisledger DESIGN.md language (synthetic example data)."""
from fc import F, H, Vt, R, E, V
from vault import *

W, GUT = 1440, 130
IN = W - 2 * GUT
PREVIEW = "Design preview · Synthetic example data · 13 October 2026"


def shell(name, kids, w=W, gut=GUT, sub_active=None, year="2026", primary="Accounting"):
    inner = w - 2 * gut
    top = [site_header(inner), nav(PRIMARY, primary, inner, year=year)]
    if sub_active:
        top.append(nav(ACCOUNTING, sub_active, inner, h=48))
    return Vt(banner(PREVIEW), Vt(*top, *kids, footer(inner), w=w, pad=[0, gut], name="page"),
              w=w, fill=BG, name=name)


# ------------------------------------------------------------ bank questions --
def right(node, w):
    return H(node, w=w, main="max", name="right")


def line_row(date, desc, acct, amount, sub=None, w=IN):
    d = Vt(body(desc, 15, FG, "Medium"), gap=2, sh="fill")
    if sub:
        d.add(body(sub, 13, MUTED))
    return H(body(date, 13, MUTED, w=110), d, body(acct, 13, MUTED, w=80), right(body(amount, 15, FG, tnum=True), 120),
             gap=18, cross="center", sh="fill", pad=[14, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0], name="line")


def ask_group(title, sub, asked, lines, more, options):
    g = Vt(group_title(title, mono(asked, 11, ACCENT, "Bold"), sub), gap=0, sh="fill", name="group: " + title)
    for l in lines:
        g.add(line_row(*l))
    g.add(H(body(more, 14, FG, "Medium"), spacer(), mono("Reply with one of", 10.5),
            *[body(o, 14, FG) for o in options], gap=14, cross="center", sh="fill", pad=[14, 0]))
    return g


def answered_row(name, lines, classification, recorded, tone=SUCCESS):
    return H(Vt(body(name, 15, FG, "Medium"), body(lines, 13, MUTED), gap=2, w=360),
             Vt(mono(classification, 11, tone, "Bold"), gap=0, w=210),
             body(recorded, 14, MUTED, sh="fill"),
             gap=24, cross="center", sh="fill", pad=[16, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0],
             name="answered: " + name)


OPTIONS = ["Salary", "Dividend", "Personal withdrawal", "Business — send the receipt"]


def bank_questions():
    hero_ = hero("Accounting · Bank transactions", "Bank lines we asked you about", "1 January 2026 – 31 December 2026",
                 "These payments have no invoice or receipt on file. We asked about them by email, grouped by "
                 "who was paid, largest first. Your answer tells us whether each one is a salary, a dividend or a "
                 "personal withdrawal. Reply to that email; nothing is changed on this page.", IN)
    summary = strip([("47", "bank lines without a document", None),
                      ("22", "waiting for your answer", "accent"),
                      ("21", "answered and recorded", "success"),
                      ("4", "with your reviewer", None)], IN)
    fresh = H(body("Asked 2 October · Reminder sent 9 October · Updated 13 October 2026", 13, MUTED),
              spacer(), L(link("See all bank transactions", size=14), "bank_statement_d"), sh="fill", pad=[14, 0, 0, 0], cross="center")

    waiting = section(
        "Waiting for your answer", "Each group is one question in our email of 2 October. Until you answer, these "
        "lines stay in a temporary account and the year-end cannot be finalised.",
        ask_group("Transfers to Marie Lefèvre", "BCEE current account → LU28 0019 ···· 4410 · 12 lines · 6 Jan – 28 Aug",
                  "Asked 2 Oct · reminded 9 Oct",
                  [("06 Jan 2026", "Virement — Marie", "BCEE", "−€1,500.00"),
                   ("05 Feb 2026", "Virement — Marie", "BCEE", "−€1,500.00"),
                   ("05 Mar 2026", "Virement — Marie", "BCEE", "−€1,500.00")],
                  "Show all 12 lines", OPTIONS),
        F("gap", w=1, h=44),
        ask_group("Card payments at supermarkets", "BGL business account · Delhaize, Cactus, Auchan · 7 lines · 14 Jan – 22 Aug",
                  "Asked 2 Oct · reminded 9 Oct",
                  [("14 Jan 2026", "Card payment — Cactus Bereldange", "BGL", "−€186.40"),
                   ("03 Mar 2026", "Card payment — Delhaize Strassen", "BGL", "−€142.15")],
                  "Show all 7 lines", OPTIONS),
        F("gap", w=1, h=44),
        ask_group("Cash withdrawals", "BCEE current account · ATM · 3 lines · 2 Feb – 30 Jul",
                  "Asked 2 Oct · reminded 9 Oct",
                  [("02 Feb 2026", "ATM withdrawal — Luxembourg Gare", "BCEE", "−€400.00")],
                  "Show all 3 lines", ["Personal withdrawal", "Business — send the receipt"]),
        w=IN, count="22 lines in 3 groups")

    answered = section(
        "Answered and recorded", "Recorded from your replies. A standing answer, such as a monthly salary transfer, "
        "is applied to later lines from the same payee.",
        group_title("From your reply of 4 October", body("21 lines", 13, MUTED)),
        answered_row("Transfer “Salaire Marie”", "8 lines · monthly", "Salary", "Matched to net pay in payroll, January – August"),
        answered_row("Amazon EU — personal orders", "9 lines", "Personal withdrawal", "Shareholder current account"),
        answered_row("Netflix, Spotify", "3 lines", "Personal withdrawal", "Shareholder current account"),
        L(answered_row("Transfer “Dividende 2025”", "1 line · 20 May", "Dividend",
                       "Waits for the signed 2025 dividend decision — see Year-end", ACCENT), "dividend_d"),
        w=IN, count="21 lines")

    reviewer = section(
        "With your reviewer", "No answer after the reminder of 9 October. Your reviewer will classify these lines, "
        "or ask you once more before deciding. You will see the outcome here.",
        group_title("Assigned 12 October", body("4 lines", 13, MUTED)),
        answered_row("Transfer to J. Becker", "2 lines · −€750.00 each", "With reviewer", "Reviewer may ask you who J. Becker is", FG),
        answered_row("Cash deposits", "2 lines · €300.00, €450.00", "With reviewer", "Reviewer may ask where the cash came from", FG),
        w=IN, count="4 lines")

    return shell("Bank · questions about bank lines",
                 [hero_, summary, fresh, F("gap", w=1, h=72), waiting, answered, reviewer],
                 sub_active="Bank transactions")


# ------------------------------------------------------------ dividend ---------
def step(n, label, title, meta, state):
    col = {"done": SUCCESS, "current": ACCENT, "next": MUTED}[state]
    mark = {"done": "✓", "current": "●", "next": str(n)}[state]
    dot = H(body(mark, 12, SURF if state != "next" else MUTED, "SemiBold"), w=26, h=26, radius=13,
            fill=col if state != "next" else None, stroke=BORDER if state == "next" else None,
            main="center", cross="center", name="mark")
    return H(dot, Vt(mono(label, 11, col, "Bold"), body(title, 16, FG if state != "next" else MUTED, "Medium"),
                     body(meta, 13, MUTED), gap=3, sh="fill"),
             gap=18, sh="fill", pad=[16, 0], stroke=BORDER, strokeSides=[0, 0, 1, 0], name="step: " + label)


def metric(num, label, source, i, cols=3, w=IN, strong=False):
    cw = w / cols
    first = i % cols == 0
    return Vt(disp(num, 30, "SemiBold" if strong else "Medium"), body(label, 14, MUTED), mono(source, 10.5),
              gap=6, w=cw, pad=[24, 26, 22, 0 if first else 26],
              stroke=BORDER, strokeSides=[1 if i >= cols else 0, 0, 0, 0 if first else 1], name="metric: " + label)


def doc_row(name, sub, action):
    sheet = Vt(R(8, 1.2, MUTED), R(8, 1.2, MUTED), R(5, 1.2, MUTED), w=18, h=23, gap=4, pad=[7, 4],
               stroke=MUTED, sw=1.2, radius=[0, 5, 0, 0], name="page")
    icon = Vt(sheet, w=34, name="doc icon")
    return H(icon, Vt(body(name, 16, FG, "Medium"), body(sub, 13, MUTED), gap=2, sh="fill"),
             body(action, 15, FG if action != "Not received yet" else MUTED, "Medium"),
             gap=18, cross="center", sh="fill", h=76, stroke=BORDER, strokeSides=[0, 0, 1, 0], name="doc: " + name)


def dividend_decision():
    hero_ = hero("Accounting · Year-end 2025", "Dividend decision for 2025", "Financial year 1 January – 31 December 2025",
                 "You told us how much you want to distribute. Odoo checked that the amount is available, set aside "
                 "the legal reserve and the withholding tax, and Eisledger prepared the decision of the sole "
                 "shareholder in French. After review, you sign it; nothing is paid from here.", IN)

    steps = Vt(
        step(1, "Agreed", "You agreed a gross dividend of €30,000.00", "Your email of 6 October 2026", "done"),
        step(2, "Prepared", "Odoo checked the amount and Eisledger prepared the decision", "8 October 2026", "done"),
        step(3, "In review", "Your reviewer checks the decision with the 2025 accounts", "Started 9 October 2026", "current"),
        step(4, "Your signature", "Sign the decision and email it back", "After review", "next"),
        step(5, "Recorded", "The allocation is recorded in the books; the dividend can be paid", "After your signature", "next"),
        sh="fill", name="steps")
    progress = section("Where it stands", None, steps, w=IN, count="Step 3 of 5")

    src = "Calculated in Odoo · 8 Oct 2026"
    figs = [("€40,000.00", "Profit for 2025", src), ("€1,200.00", "To the legal reserve", "5% of profit · cap 10% of capital"),
            ("€38,800.00", "Available for distribution", src), ("€30,000.00", "Gross dividend", "Your email of 6 Oct 2026"),
            ("€4,500.00", "Withholding tax, 15%", src), ("€25,500.00", "Net dividend to Marie Lefèvre", src),
            ("€8,800.00", "Carried forward to 2026", src)]
    grid = Vt(sh="fill", stroke=BORDER, strokeSides=[1, 0, 1, 0], name="metrics grid")
    order = [figs[0], figs[1], figs[2], figs[6], figs[3], figs[4], figs[5]]
    for r, cols in ((0, 4), (4, 3)):
        row = H(sh="fill", name="metrics row")
        for i, f in enumerate(order[r:r + cols]):
            row.add(metric(*f, i=i + (cols if r else 0), cols=cols, strong=f[1].startswith("Net")))
        grid.add(row)
    numbers = section("What the decision says", "Every figure comes from Odoo and the validated 2025 accounts. "
                      "Eisledger does not compute them by hand.", grid, w=IN)

    docs = section(
        "Documents", None,
        group_title("Decision of the sole shareholder", body("3 documents", 13, MUTED)),
        doc_row("Décision de l’associé unique — exercice 2025", "French · draft for your reviewer · PDF · 8 Oct 2026", "Download"),
        doc_row("Signed copy", "Email it back after review; it is archived here", "Not received yet"),
        doc_row("Annual accounts 2025", "Validated · balance sheet, profit and loss, notes · PDF", "Download"),
        F("gap", w=1, h=36),
        Vt(mono("After you sign", 11, FG, "Bold"),
           para("Eisledger records the allocation in the books. You pay the net dividend of €25,500.00 from the "
                "company account, and the company pays the €4,500.00 withholding tax to the tax administration (ACD). "
                "Eisledger never moves money and does not take payment for these amounts.", 760, 15, 24, FG),
           gap=10, pad=[20, 0, 0, 22], stroke=ACCENT, strokeSides=[0, 0, 0, 2], name="after signing"),
        w=IN)

    return shell("Year-end · dividend decision", [hero_, progress, numbers, docs], sub_active="Year-end", year="2025")


# ------------------------------------------------------------ mobile -----------
MW, MG = 390, 16
MIN = MW - 2 * MG


def m_line(date, desc, amount):
    return H(Vt(body(desc, 15, FG, "Medium"), body(date, 13, MUTED), gap=2, sh="fill"), body(amount, 15, FG, tnum=True),
             gap=12, sh="fill", pad=[12, 0], cross="center", stroke=BORDER, strokeSides=[0, 0, 1, 0])


def m_group(title, sub, lines, more):
    g = Vt(Vt(disp(title, 21, lh=26), para(sub, MIN, 13, 19), mono("Asked 2 Oct · reminded 9 Oct", 10, ACCENT, "Bold"),
              gap=4, sh="fill", pad=[0, 0, 12, 0], stroke=FG, strokeSides=[0, 0, 1, 0]), sh="fill")
    for l in lines:
        g.add(m_line(*l))
    g.add(Vt(body(more, 14, FG, "Medium"), mono("Reply with one of", 10),
             para("Salary · Dividend · Personal withdrawal · Business — send the receipt", MIN, 14, 21, FG),
             gap=6, pad=[12, 0], sh="fill"))
    return g


def mobile_bank_questions():
    top = H(disp("Eisledger", 21, "SemiBold"), disp(".", 21, "SemiBold", ACCENT), spacer(), body("Menu", 14, FG, "Medium"),
            h=64, w=MIN, cross="center", stroke=FG, strokeSides=[0, 0, 1, 0])
    crumbs = H(mono("Accounting", 10.5), mono("/", 10.5), mono("Bank transactions", 10.5, FG, "Bold"), gap=8, h=44,
               w=MIN, cross="center", stroke=BORDER, strokeSides=[0, 0, 1, 0])
    hero_ = Vt(mono("2026 · 47 lines without a document", 11), dpara("Bank lines we asked you about", MIN, 36, 40),
               para("We asked by email on 2 October. Reply to that email to tell us what each group is; nothing changes here.",
                    MIN, 15, 23), gap=12, pad=[36, 0, 28, 0], sh="fill")
    counts = Vt(*[H(H(disp(n, 24, color=c), w=36), body(l, 14, MUTED), gap=12, cross="center", sh="fill", pad=[12, 0],
                    stroke=BORDER, strokeSides=[0, 0, 1, 0])
                  for n, l, c in [("22", "waiting for your answer", ACCENT), ("21", "answered and recorded", SUCCESS),
                                  ("4", "with your reviewer", FG)]],
                sh="fill", stroke=BORDER, strokeSides=[1, 0, 0, 0])
    cta = H(body("Open the email of 2 October", 15, SURF, "Medium"), sh="fill", h=48, main="center", cross="center",
            fill=ACCENT, name="button")
    waiting = Vt(disp("Waiting for your answer", 28, lh=32), F("gap", w=1, h=8),
                 m_group("Transfers to Marie Lefèvre", "BCEE → LU28 0019 ···· 4410 · 12 lines",
                         [("06 Jan 2026", "Virement — Marie", "−€1,500.00"), ("05 Feb 2026", "Virement — Marie", "−€1,500.00")],
                         "Show all 12 lines"),
                 F("gap", w=1, h=28),
                 m_group("Card payments at supermarkets", "BGL · Delhaize, Cactus, Auchan · 7 lines",
                         [("14 Jan 2026", "Cactus Bereldange", "−€186.40")], "Show all 7 lines"),
                 gap=0, sh="fill", pad=[40, 0, 40, 0], stroke=FG, strokeSides=[1, 0, 0, 0])
    page_ = Vt(top, crumbs, hero_, counts, F("gap", w=1, h=24), cta, F("gap", w=1, h=40), waiting,
               w=MW, pad=[0, MG], name="page")
    return Vt(banner("Design preview · Synthetic data"), page_, w=MW, fill=BG, name="Mobile · bank questions")
