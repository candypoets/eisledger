"""Eisledger vault: one page per primary route (Overview, Documents, Accounting, Review,
Settings) holding a FigCraft section per sub-route, detail view or state, then the design
system and two wired prototype pages. Built twice: the first pass measures the hugged frame
heights so the second can stack the sections without overlap."""
import json, subprocess, zipfile
from collections import defaultdict, deque
from fc import Doc
import screens2 as s2, screens3 as s3
CLI = "/root/figcraft-host/vendor/figcraft-cli"
ALIAS = {"dividend_decision": "dividend"}
pages = [(n, t, [(ALIAS.get(d.__name__, d.__name__) + "_d", d), (m.__name__, m)]) for n, t, d, m in s2.SCREENS] + s3.NEW
registry = {k: fn for _, _, items in pages for k, fn in items}

PAIR = lambda *keys: [f"{k}_{v}" for k in keys for v in ("d", "m")]
# page -> columns (one per area, read left to right) -> sections (read top to bottom: list, then detail, then states)
SECTIONS = [
    ("Overview", [
        [("Sign in and secure links", PAIR(*(f"link_{k}" for k in s3.LINKS)))],
        [("Overview", PAIR("overview")),
         ("Overview · first day (new client)", PAIR("new_client"))],
        [("Navigation · year switcher and mobile menu", ["year_switch_d", "year_pop_d", "menu_m"])],
    ]),
    ("Documents", [
        [("Documents", PAIR("documents")),
         ("Document detail · invoice issued", PAIR("document"))],
        [("Correspondence", PAIR("correspondence")),
         ("Letter · AED notice of assessment", PAIR("letter"))],
    ]),
    ("Accounting", [
        [("Accounting", PAIR("accounting"))],
        [("Bank statement", PAIR("bank_statement")),
         ("Bank statement · open lines and empty search", PAIR("statement_open")),
         ("Bank statement · year without lines", PAIR("empty_year")),
         ("Bank lines we asked you about", PAIR("bank_questions")),
         ("Book entry (from a reconciled bank line)", PAIR("book_entry"))],
        [("Books · trial balance", PAIR("books")),
         ("Account detail · 4011 Customers", PAIR("account"))],
        [("TVA · all periods", PAIR("tva_list")),
         ("TVA · Q3 prepared, review available", PAIR("tva_q3")),
         ("TVA · Q2 paid, submitted, accepted", PAIR("tva_q2"))],
        [("Payroll · team and months", PAIR("payroll")),
         ("Payroll · September with a blocker", PAIR("payroll_month")),
         ("Payroll · payslip", PAIR("payslip"))],
        [("Year-end 2025", PAIR("yearend")),
         ("Year-end · dividend decision", PAIR("dividend"))],
    ]),
    ("Review", [
        [("Returns and reviews", PAIR("review")),
         ("Review quotes · year-end and payroll", PAIR("yearend_quote"))],
        [("How payment works", PAIR("payment_handoff")),
         ("Stripe checkout (handoff)", PAIR("stripe")),
         ("Payment · every state", PAIR(*(f"pay_{k}" for k in s3.PAY_STATES)))],
    ]),
    ("Settings", [
        [("Company", PAIR("company"))],
        [("Mandate", PAIR("mandate"))],
        [("Billing", PAIR("billing"))],
    ]),
    ("Design system", [[("Tokens and components", ["components"])]]),
]
placed = [k for _, cols in SECTIONS for col in cols for _, keys in col for k in keys]
assert len(placed) == len(set(placed)), "screen placed twice"
assert set(placed) == set(registry), (set(registry) - set(placed), set(placed) - set(registry))
GAP_X, GAP_Y, GAP_COL = 160, 320, 480


def build(heights):
    doc, tops, wraps = Doc("Eisledger vault"), [], []
    for title, cols in SECTIONS:
        p = doc.page(title, bg="#E7E5E0")
        cx = 0
        for col in cols:
            y, col_w = 0, 0
            for name, keys in col:
                x, ids, row_h = cx, [], 0
                for key in keys:
                    n = registry[key](); doc.place(p, n, x, y); tops.append(n.id); ids.append(n.id)
                    x += n.kw["w"] + GAP_X
                    row_h = max(row_h, heights.get(key, 2400))
                wraps.append((p, ids, name))
                y += row_h + GAP_Y
                col_w = max(col_w, x - GAP_X - cx)
            cx += col_w + GAP_COL
    return doc, tops, wraps


def frame_heights(path, ids):
    with zipfile.ZipFile(path) as z:
        nodes = json.loads(z.read("document.json"))["nodes"]
    return {k: nodes[str(i)]["height"] for k, i in ids.items()}


def run(cmds, out):
    with open("proto.jsonl", "w") as f:
        f.writelines(json.dumps(c) + "\n" for c in cmds)
    r = subprocess.run([CLI, "run", "proto.jsonl", "--in", "proto.raw.figcraft", "--out", out], capture_output=True, text=True)
    errs = [l for l in r.stdout.splitlines() if '"ok":false' in l]
    print("run rc", r.returncode, "errors", len(errs), errs[:3], r.stderr[-300:])


def relayout(tops):
    base = json.load(open("proto.raw.figcraft.relayout.json"))
    return ([{"command": c["command"], "params": dict(c["params"], gap=c["params"]["gap"] + 0.25)} for c in base] + base
            + [{"command": "node.set", "params": {"ids": tops, "sizingV": "hug"}}])


# ---- pass 1: measure section frames
doc, tops, wraps = build({})
doc.save("proto.raw.figcraft")
run(relayout(tops), "proto.measure.figcraft")
key_ids = dict(zip(placed, [i for _, ids, _ in wraps for i in ids]))
heights = frame_heights("proto.measure.figcraft", key_ids)

# ---- pass 2: stacked sections, then prototype pages
doc, tops, wraps = build(heights)
# ---- prototype pages
proto = {}
for label, suffix in (("P1 Prototype — desktop", "_d"), ("P2 Prototype — mobile", "_m")):
    p = doc.page(label, bg="#2B2824")
    frames, nodes, x = {}, [], 0
    for key, fn in registry.items():
        if not key.endswith(suffix) or key in ("year_switch_d", "payment_handoff_m"):
            continue
        n = fn(); doc.place(p, n, x, 0); tops.append(n.id)
        frames[key], x = n.id, x + n.kw["w"] + (200 if suffix == "_d" else 120)
        nodes.append((key, n))
    proto[suffix] = (p, frames, nodes)

doc.save("proto.raw.figcraft")
cmds = relayout(tops)
for page, ids, name in wraps:
    cmds.append({"command": "page.select", "params": {"id": page}})
    cmds.append({"command": "object.wrapInSection", "params": {"ids": ids, "name": name}})

report = {}
for suffix, (page, frames, nodes) in proto.items():
    mobile = suffix == "_m"
    fwd = {"type": "push", "direction": "left"} if mobile else {"type": "dissolve"}
    bwd = {"type": "push", "direction": "right"} if mobile else {"type": "dissolve"}
    dur = 280 if mobile else 180
    edges, missing, counts = defaultdict(set), set(), defaultdict(int)

    def walk(n, owner):
        lk = getattr(n, "link", None)
        if lk:
            kind, key = lk
            text = n.kw.get("text", "") if n.type == "text" else ""
            back = text.startswith("←")
            if kind == "close":
                inter = {"trigger": {"type": "onClick"}, "action": {"type": "closeOverlay"}}
            elif key not in frames:
                missing.add(key); inter = None
            elif kind == "overlay":
                inter = {"trigger": {"type": "onClick"},
                         "action": {"type": "openOverlay", "dest": frames[key], "position": "topRight",
                                    "close_on_outside": True, "background": "#1B150D33"},
                         "transition": {"type": "moveIn", "direction": "left"} if mobile else {"type": "dissolve"},
                         "durationMs": dur, "easing": "easeOut"}
                edges[owner].add(key)
            elif kind == "delay":
                inter = {"trigger": {"type": "afterDelay", "ms": 2500}, "action": {"type": "navigate", "dest": frames[key]},
                         "transition": {"type": "dissolve"}, "durationMs": 300, "easing": "easeOut"}
                edges[owner].add(key)
            elif back:
                inter = {"trigger": {"type": "onClick"}, "action": {"type": "back"}, "transition": bwd,
                         "durationMs": dur, "easing": "easeOut"}
                edges[owner].add(key)
            else:
                inter = {"trigger": {"type": "onClick"}, "action": {"type": "navigate", "dest": frames[key]},
                         "transition": fwd, "durationMs": dur, "easing": "easeOut"}
                edges[owner].add(key)
            if inter:
                cmds.append({"command": "proto.interaction.add", "params": dict(inter, id=n.id)})
                counts[kind if not back else "back"] += 1
        for c in n.children:
            walk(c, owner)

    for key, n in nodes:
        walk(n, key)
    starts = {
        "_d": [("overview_d", "Overview"), ("bank_statement_d", "Bank statement → book entry"), ("tva_q3_d", "Review and pay Q3 TVA"),
               ("payroll_d", "Payroll"), ("yearend_d", "Year-end and dividend"), ("link_signin_d", "Sign in"),
               ("new_client_d", "State: new client"), ("empty_year_d", "State: empty year"), ("pay_expired_d", "State: quote expired"),
               ("pay_superseded_d", "State: package changed"), ("link_expired_d", "State: link expired"),
               ("link_invalid_d", "State: link not valid"), ("link_used_d", "State: link already used")],
        "_m": [("overview_m", "Overview"), ("bank_statement_m", "Bank statement → book entry"), ("tva_q3_m", "Review and pay Q3 TVA"),
               ("payroll_m", "Payroll"), ("yearend_m", "Year-end and dividend"), ("link_signin_m", "Sign in"),
               ("new_client_m", "State: new client"), ("empty_year_m", "State: empty year"), ("pay_expired_m", "State: quote expired"),
               ("pay_superseded_m", "State: package changed"), ("link_expired_m", "State: link expired"),
               ("link_invalid_m", "State: link not valid"), ("link_used_m", "State: link already used")]}[suffix]
    cmds.append({"command": "page.select", "params": {"id": page}})  # flows belong to the current page
    for k, nm in starts:
        cmds.append({"command": "proto.flow.add", "params": {"start": frames[k], "name": nm}})
    seen, q = set(), deque(k for k, _ in starts)
    while q:
        k = q.popleft()
        if k in seen: continue
        seen.add(k); q.extend(edges[k])
    report[suffix] = {"frames": len(frames), "interactions": dict(counts), "missing": sorted(missing),
                      "unreachable": sorted(set(frames) - seen)}

print(json.dumps(report, indent=1))
run(cmds, "proto.figcraft")
json.dump([t for t, _ in SECTIONS] + ["P1 Prototype — desktop", "P2 Prototype — mobile"], open("proto.pages.json", "w"))
