"""Eisledger vault visual system (DESIGN.md / brand-spec.md) for the FigCraft generator.

Tokens are the DESIGN.md oklch values converted to sRGB hex. Display serif is
Charter (DESIGN.md's second choice; installed here and shipped with macOS).
Body is the system UI stack (Inter, built into FigCraft, stands in). Mono is
ui-monospace (JetBrains Mono stands in).
"""
import math
from fc import F, H, Vt, T, R, E

BG = "#F9F8F5"        # oklch(98% .004 95)
SURF = "#FFFFFE"      # oklch(100% .002 95)
FG = "#1B150D"        # oklch(20% .018 70)
MUTED = "#625D56"     # oklch(48% .012 70)
BORDER = "#DFDEDA"    # oklch(90% .006 95)
ACCENT = "#9A5048"    # oklch(52% .10 28)
SUCCESS = "#255D34"   # oklch(43% .09 150)

DISP = "Charter"
SANS = "Inter"
MONO = "JetBrains Mono"
DISP_STYLE = {"Regular": "Regular", "Medium": "Regular", "SemiBold": "Bold", "Semibold": "Bold", "Bold": "Bold"}
MONO_STYLE = {"Book": "Regular", "Regular": "Regular", "Bold": "Medium"}


NAVKEY = {"Overview": "overview", "Documents": "documents", "Accounting": "accounting", "Review": "review",
          "Settings": "company", "Books": "books", "TVA": "tva_list", "Payroll": "payroll", "Year-end": "yearend",
          "Bank transactions": "bank_statement", "Company": "company", "Mandate": "mandate", "Billing": "billing"}


def L(node, key, kind="nav"):
    """Mark a prototype hotspot. kind: nav (go to screen `key`), overlay (open `key` over this
    screen), close (close the overlay), delay (on this frame: go to `key` after a pause)."""
    node.link = (kind, key)
    return node


def spacer():
    return F("spacer", sh="fill", w=1, h=1)


def body(text, size=16, color=FG, style="Regular", **kw):
    return T(text, size=size, style=style, color=color, font=SANS, **kw)


def disp(text, size=44, style="Medium", color=FG, **kw):
    return T(text, size=size, style=DISP_STYLE[style], color=color, font=DISP, **kw)


def mono(text, size=11, color=MUTED, style="Book"):
    return T(text, size=size, style=MONO_STYLE[style], color=color, font=MONO, ls=5, case="upper")


def para(text, w, size=16, lh=26, color=MUTED, style="Regular"):
    """Wrapped paragraph in a fixed-height frame (FigCraft under-measures wrapped text)."""
    lines = max(1, math.ceil(len(text) * size * 0.56 / w))
    return F("para", body(text, size, color, style, lh=lh, w=w), w=w, h=lines * lh + 2)


def dpara(text, w, size=36, lh=40, style="Medium", color=FG):
    """Wrapped display heading in a fixed-height frame. Narrow columns waste more width per line."""
    lines = max(1, math.ceil(len(text) * size * (0.6 if w < 400 else 0.52) / w))
    return F("heading", disp(text, size, style, color, lh=lh, w=w), w=w, h=lines * lh + 2)


def rule(color=BORDER):
    return R(10, 1, color, sh="fill", name="rule")


def link(text, color=ACCENT, size=15):
    return body(text, size, color, "Medium", name="link: " + text)


def banner(text):
    return H(mono(text, 10.5), sh="fill", pad=[9, 0], main="center", fill="#F1EFEA", name="preview banner")


def site_header(w):
    mark = H(disp("Eisledger", 25, "SemiBold"), disp(".", 25, "SemiBold", ACCENT), name="wordmark")
    secure = H(E(7, 7, SUCCESS), body("Secure session active", 13, MUTED), gap=9, cross="center")
    L(mark, "overview_d")
    return H(mark, spacer(), secure, link("Email Eisledger"), gap=34, cross="center", h=92, w=w,
             stroke=FG, strokeSides=[0, 0, 1, 0], name="site header")


def nav(items, active, w, year=None, h=54):
    row = H(gap=24, cross="center", h=h, w=w, stroke=BORDER, strokeSides=[0, 0, 1, 0], name="nav")
    for i in items:
        n = mono(i, 11, FG if i == active else MUTED, "Bold" if i == active else "Book")
        if i in NAVKEY:
            L(n, NAVKEY[i] + "_d")
        row.add(n)
    if year:
        row.add(spacer(), mono("Year", 11), *[L(mono(y, 11, FG if y == year else MUTED, "Bold" if y == year else "Book"),
                                               "year_pop_d", "overlay") for y in ("2026", "2025")])
    return row


PRIMARY = ["Overview", "Documents", "Accounting", "Review", "Settings"]
ACCOUNTING = ["Books", "TVA", "Payroll", "Year-end", "Bank transactions"]


def hero(kicker, title, period, lede, w, title_size=64):
    return Vt(mono(kicker, 12), dpara(title, w, title_size, title_size * 1.06),
              disp(period, 24, "Regular", lh=30), para(lede, min(w, 720), 16, 26),
              gap=14, pad=[72, 0, 48, 0], sh="fill", name="hero")


def strip(items, w):
    """Summary strip: number + label cells divided by hairlines."""
    cw = (w - 24 * (len(items) - 1) * 0) / len(items)
    row = H(sh="fill", stroke=BORDER, strokeSides=[1, 0, 1, 0], name="summary strip")
    for i, (num, label, tone) in enumerate(items):
        cell = Vt(disp(num, 30, color={"accent": ACCENT, "success": SUCCESS}.get(tone, FG)),
                  body(label, 13, MUTED), gap=6, w=cw, pad=[22, 24, 20, 0 if i == 0 else 24],
                  stroke=BORDER if i else None, strokeSides=[0, 0, 0, 1] if i else None, name="summary: " + label)
        row.add(cell)
    return row


def section(title, lede, *kids, w, count=None, lede_w=640):
    head = H(disp(title, 40, lh=46), spacer(), body(count, 13, MUTED) if count else None, sh="fill", cross="max")
    v = Vt(head, gap=0, sh="fill", pad=[64, 0, 8, 0], stroke=FG, strokeSides=[1, 0, 0, 0], name="section: " + title)
    if lede:
        v.add(F("gap", w=1, h=12), para(lede, lede_w, 16, 26))
    v.add(F("gap", w=1, h=32), *kids)
    return v


def group_title(title, right=None, sub=None):
    left = Vt(disp(title, 23, lh=28), gap=4, sh="fill")
    if sub:
        left.add(body(sub, 13, MUTED))
    return H(left, right, sh="fill", cross="max", pad=[0, 0, 13, 0], stroke=FG, strokeSides=[0, 0, 1, 0],
             name="group title: " + title)


def footer(w, email="books@example.invalid"):
    return Vt(
        H(disp("A safe window", 23), sh="fill"),
        para("This is your read-only window. Questions are answered by email, and nothing here can be "
             "changed, signed or submitted. Your records stay stored after this session ends.", 640, 15, 24),
        H(body("Questions are always welcome at", 15, MUTED), body(email, 15, FG, "Medium"), gap=5),
        F("gap", w=1, h=24),
        H(disp("Eisledger", 18, "SemiBold"), disp(".", 18, "SemiBold", ACCENT),
          body("  ·  Secure access for Atelier Marie L. S.à r.l. · Demo", 13, MUTED), spacer(),
          body("Sign out", 13, FG, "Medium"), cross="center", sh="fill"),
        gap=12, pad=[56, 0, 56, 0], sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0], name="footer")


def page(name, w, gutter, *kids):
    inner = w - 2 * gutter
    return Vt(*kids, w=w, pad=[0, gutter, 0, gutter], fill=BG, name=name), inner


# ---- shared components (v2) ---------------------------------------------------
TONE = {"ok": SUCCESS, "you": ACCENT, "work": MUTED, "rev": FG, "idle": "#9A958E"}


def st(label, tone="work", sub=None, size=11):
    """Inline status: mono uppercase word in its tone, optional plain sub line."""
    v = Vt(mono(label, size, TONE[tone], "Bold" if tone != "idle" else "Book"), gap=3, name="status: " + label)
    if sub:
        v.add(body(sub, 13, MUTED))
    return v


def cell(node, w=None, align="left", fill=False):
    if fill:
        return H(node, sh="fill", main="max" if align == "right" else "min", name="cell")
    return H(node, w=w, main="max" if align == "right" else "min", name="cell")


def table(cols, rows, hover=None, header_rule=FG, pad=14, gap=20):
    """cols: [(label, width|None, align)]; rows: [[node,...]]. width None = fill."""
    def row(nodes, head=False, i=None):
        r = H(gap=gap, cross="center", sh="fill", pad=[10 if head else pad, 0],
              stroke=header_rule if head else BORDER, strokeSides=[0, 0, 1, 0],
              fill=SURF if i == hover and i is not None else None, name="header" if head else "row")
        for (label, w, al), n in zip(cols, nodes):
            r.add(cell(n, w, al, fill=w is None))
        return r
    t = Vt(row([mono(l, 10.5) for l, _, _ in cols], head=True), sh="fill", name="table")
    for i, nodes in enumerate(rows):
        t.add(row(nodes, i=i))
    return t


def kv(k, v, sub=None, strong=False, rule=True):
    left = Vt(body(k, 15, FG), gap=2, sh="fill")
    if sub:
        left.add(body(sub, 13, MUTED))
    return H(left, disp(v, 20 if strong else 17, "SemiBold" if strong else "Regular"), sh="fill", cross="center",
             pad=[12, 0], stroke=FG if strong else (BORDER if rule else None), strokeSides=[1, 0, 0, 0] if strong else [0, 0, 1, 0],
             name="kv: " + k)


def button(label, kind="primary", w=None, sh=None, h=48):
    fill, col, stroke = {"primary": (ACCENT, SURF, None), "secondary": (None, FG, FG)}[kind]
    return H(body(label, 15, col, "Medium"), h=h, w=w, sh=sh, pad=[0, 22], main="center", cross="center",
             fill=fill, stroke=stroke, name="button: " + label)


def checkbox(on=True):
    return H(body("✓" if on else "", 12, SURF, "Bold"), w=20, h=20, fill=FG if on else SURF,
             stroke=None if on else FG, main="center", cross="center", name="checkbox")


def doc_icon():
    sheet = Vt(R(8, 1.2, MUTED), R(8, 1.2, MUTED), R(5, 1.2, MUTED), w=18, h=23, gap=4, pad=[7, 4],
               stroke=MUTED, sw=1.2, radius=[0, 5, 0, 0], name="page")
    return Vt(sheet, w=34, name="doc icon")


def doc_row(name, sub, action, muted_action=False, w=None):
    return H(doc_icon(), Vt(body(name, 16, FG, "Medium"), body(sub, 13, MUTED), gap=2, sh="fill"),
             body(action, 15, MUTED if muted_action else FG, "Medium"),
             gap=18, cross="center", sh="fill", h=76, stroke=BORDER, strokeSides=[0, 0, 1, 0], name="doc: " + name)


def callout(label, text, w, tone=ACCENT):
    return Vt(mono(label, 11, FG, "Bold"), para(text, w, 15, 24, FG), gap=10, pad=[18, 0, 18, 22],
              stroke=tone, strokeSides=[0, 0, 0, 2], sh="fill", name="callout: " + label)


# ---- mobile shell -------------------------------------------------------------------
MW, MG = 390, 20
MIN = MW - 2 * MG


def m_header(crumbs, year="2026"):
    top = H(L(H(disp("Eisledger", 21, "SemiBold"), disp(".", 21, "SemiBold", ACCENT)), "overview_m"), spacer(),
            L(mono(year, 11, FG, "Bold"), "menu_m", "overlay"), L(body("Menu", 15, FG, "Medium"), "menu_m", "overlay"), gap=16,
            h=64, w=MIN, cross="center", stroke=FG, strokeSides=[0, 0, 1, 0], name="top bar")
    cr = H(gap=8, h=44, w=MIN, cross="center", stroke=BORDER, strokeSides=[0, 0, 1, 0], name="crumbs")
    for i, c in enumerate(crumbs):
        if i:
            cr.add(mono("/", 10.5))
        cr.add(mono(c, 10.5, FG if i == len(crumbs) - 1 else MUTED, "Bold" if i == len(crumbs) - 1 else "Book"))
    return [top, cr]


def m_hero(kicker, title, lede, size=34):
    return Vt(mono(kicker, 10.5), dpara(title, MIN, size, size * 1.12), para(lede, MIN, 15, 23),
              gap=12, pad=[32, 0, 28, 0], sh="fill", name="hero")


def m_section(title, *kids, count=None):
    head = H(disp(title, 26, lh=30), spacer(), body(count, 13, MUTED) if count else None, sh="fill", cross="max")
    return Vt(head, F("gap", w=1, h=14), *kids, sh="fill", pad=[32, 0, 8, 0], stroke=FG, strokeSides=[1, 0, 0, 0],
              name="m section: " + title)


def m_footer():
    return Vt(para("Read-only window. Questions are answered by email; nothing here can be changed, signed or "
                   "submitted.", MIN, 13, 20),
              H(disp("Eisledger", 16, "SemiBold"), disp(".", 16, "SemiBold", ACCENT), spacer(), body("Sign out", 13, FG, "Medium"),
                sh="fill", cross="center"),
              gap=14, pad=[28, 0, 36, 0], sh="fill", stroke=FG, strokeSides=[1, 0, 0, 0], name="m footer")


def m_shell(name, crumbs, kids, year="2026"):
    return Vt(banner("Design preview · Synthetic data"),
              Vt(*m_header(crumbs, year), *kids, m_footer(), w=MW, pad=[0, MG], name="page"),
              w=MW, fill=BG, name=name)


def m_row(title, sub, right_node, status=None):
    t = para(title, MIN - 130, 15, 21, FG, "Medium") if len(title) > 26 else body(title, 15, FG, "Medium")
    left = Vt(t, body(sub, 13, MUTED), gap=2, sh="fill")
    if status is not None:
        left.add(status)
    return H(left, right_node, gap=12, sh="fill", pad=[13, 0], cross="min", stroke=BORDER, strokeSides=[0, 0, 1, 0],
             name="m row: " + title)
