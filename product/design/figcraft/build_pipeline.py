"""The "Staged pipeline" page: the to-be job design (stages 0–5, Ralph loops, stage reports).

A proposal page for the dev (to-be) architecture file, built like the rest of the document:
mains drawn with fc.py become components (Stage by Kind, Observation by Audience, Handoff),
and every reference to existing code is a (path, anchor) pair resolved to path:line at build
time. An observation code that exists today must be a literal of its cited file.

    python3 build_pipeline.py [REPO_ROOT]     # writes pipeline.figcraft in the current directory

The file holds two pages: Components (the new mains only) and Staged pipeline. To publish, import
it into the dev file, move the three component sets to its Components page, and delete the
imported Components page.
"""
import json, subprocess, sys
from pathlib import Path
from fc import Doc, H, Vt, T
from vault import FG, MUTED, BORDER, DISP, MONO
import arch_kit as K
import pipeline_content as C

CLI = "/root/figcraft-host/vendor/figcraft-cli"
HERE = Path(__file__).resolve().parent
REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parents[2]


def where(src):
    path, anchor = src
    for i, line in enumerate((REPO / path).read_text().splitlines(), 1):
        if anchor in line:
            return f"{path}:{i}"
    raise SystemExit(f"anchor not found: {anchor!r} in {path}")


for st in C.STAGES:
    for o in st["observes"]:
        if o["src"] and o["code"] not in (REPO / o["src"][0]).read_text():
            raise SystemExit(f"observation code {o['code']!r} is not in {o['src'][0]}")


class Session:
    def __init__(self):
        self.p = subprocess.Popen([CLI, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.n = 0
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                 "clientInfo": {"name": "build_pipeline", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, m):
        self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()

    def _rpc(self, method, params):
        self.n += 1
        self._send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        while True:
            m = json.loads(self.p.stdout.readline())
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]

    def tool(self, name, **args):
        r = self._rpc("tools/call", {"name": name, "arguments": args})
        text = r["content"][0].get("text", "")
        if r.get("isError"):
            raise RuntimeError(f"{name} {args}: {text[:400]}")
        try:
            return json.loads(text)
        except ValueError:
            return text

    def cmd(self, command, **params):
        return self.tool("run_command", command=command, params=params)

    def close(self):
        self.p.terminate()


# ---- text helpers
def txt(text, size=13, color=FG, w=520, font="Inter", lh=None, name="text", ls=None):
    return T(text, size, font=font, color=color, w=w, lh=lh or round(size * 1.45), name=name, ls=ls)


def label(text, color=FG):
    return T(text, 10, font=MONO, color=color, name="label", ls=8)


def src_line(src, w):
    return T(where(src), 10, font=MONO, color=MUTED, w=w, name="source")


def item(entry, w):
    """A string, or (text, src) where src may be None."""
    if isinstance(entry, str):
        return txt(entry, 13, w=w)
    text, src = entry
    kids = [txt(text, 13, w=w)]
    if src:
        kids.append(src_line(src, w))
    return Vt(*kids, gap=3, w=w, name="fact")


def panel(title, *kids, w=900, fill="#FFFFFE", lede=None):
    head = [T(title, 24, font=DISP, color=FG, w=w - 64, lh=30, name="title")]
    if lede:
        head.append(txt(lede, 14, MUTED, w=w - 64))
    return Vt(*head, *kids, gap=18, pad=32, w=w, fill=fill, stroke=BORDER, radius=10, name=title)


def code_block(text, w):
    return Vt(T(text, 12, font=MONO, color=FG, w=w - 32, lh=18, name="code"),
              pad=16, w=w, fill="#F3F1EC", stroke=BORDER, radius=6, name="code block")


# ---- document
doc = Doc("Staged pipeline")
comp_page = doc.page("Components", bg="#E7E5E0")
page = doc.page("Staged pipeline", bg="#E7E5E0")

stage_mains = {k: K.stage_main(k) for k in K.STAGE_KINDS}
obs_mains = {a: K.observation_main(a) for a in K.AUDIENCES}
handoff = K.handoff_main()
x = 0
for m in stage_mains.values():
    doc.place(comp_page, m, x, 0); x += K.STAGE_W + 40
x = 0
for m in obs_mains.values():
    doc.place(comp_page, m, x, 900); x += K.OBS_W + 40
doc.place(comp_page, handoff, x, 900)

PITCH = K.STAGE_W + 104 + 24  # a stage, its handoff and the two gaps around it
WIDTH = 6 * K.STAGE_W + 5 * (104 + 24) + 64

heading = Vt(T("Staged pipeline", 44, font=DISP, color=FG, w=WIDTH, lh=50, name="title"),
             txt(C.LEDE, 17, MUTED, w=1300, lh=26, name="lede"),
             H(txt(C.STATUS, 13, "#8A6420", w=1300, lh=19, name="status"), pad=[10, 16], fill="#FBF6EC",
               stroke="#8A6420", radius=6, name="status"),
             gap=14, w=WIDTH, name="heading")

decision_cards = [Vt(T(t, 16, font=DISP, color=FG, w=300, lh=21, name="decision"), txt(d, 13, MUTED, w=300),
                     gap=8, pad=20, w=340, fill="#FFFFFE", stroke=BORDER, radius=8, name=t) for t, d in C.DECISIONS]
decisions = Vt(label("DECIDED · 16 OCT 2026"),
               H(*decision_cards, gap=16, wrap=True, cgap=16, w=4 * 340 + 3 * 16, name="decisions"),
               gap=12, name="Decisions")

lane = K.flow_frame("lane · stages")
skip = H(T("↺", 22, color="#8A6D2B", name="glyph"), txt(C.SKIP, 14, FG, w=1400, lh=20, name="skip"),
         gap=14, pad=[14, 20], cross="center", fill="#F7F1E3", stroke="#8A6D2B", radius=8, name="Skip to stage 5")


def detail_column(st):
    w = K.STAGE_W
    blocks = [Vt(label(s["label"], MUTED), *[item(e, w) for e in s["items"]], gap=8, w=w, name=s["label"])
              for s in st["details"]]
    return Vt(T(f"{st['number']} · {st['title']}", 15, font=DISP, color=FG, w=w, name="column title"), *blocks,
              gap=22, w=w, name=f"Detail · {st['key']}")


details = H(*[detail_column(st) for st in C.STAGES], gap=PITCH - K.STAGE_W, pad=[0, 32], name="Stage details")



def table(cols, header, rows, name):
    """rows: tuples of cells; a cell is a string, or (text, src)."""
    head = H(*[T(h, 10, font=MONO, color=MUTED, w=w, name="header", ls=8) for h, w in zip(header, cols)], gap=24,
             name="header")
    body = []
    for r in rows:
        cells = []
        for (cell, w), mono in zip(zip(r, cols), [True] + [False] * (len(cols) - 1)):
            if isinstance(cell, tuple):
                cells.append(item(cell, w))
            elif mono:
                cells.append(T(cell, 12, font=MONO, color=FG, w=w, lh=17, name="key"))
            else:
                cells.append(txt(cell, 13, w=w))
        body.append(H(*cells, gap=24, pad=[10, 0], stroke=BORDER, strokeSides=[1, 0, 0, 0], name=str(r[0])))
    return Vt(head, *body, gap=0, name=name)


where_rows = [H(T(kind.upper(), 10, font=MONO, color="#255D34" if kind == "stays" else "#8A6420", w=90, name="kind",
                  ls=6), item((text, src), 690), gap=24, pad=[8, 0], stroke=BORDER, strokeSides=[1, 0, 0, 0], name=text)
              for kind, text, src in C.RUNNER_WHERE]
runner = panel("The job runner", txt(C.RUNNER_LEDE, 15, FG, w=836, lh=22),
               label("WHERE IT SITS IN TODAY'S ORCHESTRATOR"), Vt(*where_rows, gap=0, name="where"),
               label("WHAT THE MODEL NEVER DECIDES"),
               *[H(T("✕", 13, color="#9A5048", name="glyph"), txt(n, 13, w=800), gap=10, name="never") for n in C.NEVER],
               w=900)
runner_code = panel("run_job, in code", code_block(C.RUNNER_CODE, 836), *[txt(n, 13, MUTED, w=836) for n in C.RUNNER_CODE_NOTES],
                    lede="The whole driver. Every stage, AI or code, goes through the same loop; a stage only "
                         "supplies the parts named below.", w=900)
outcomes = panel("What one iteration can end with", table((210, 600), ("OUTCOME", "WHAT THE RUNNER DOES"),
                                                         C.OUTCOMES, "outcomes"), w=900)
done_table = panel("When a stage is done, and what runs next",
                   table((150, 900, 300, 560), ("STAGE", "done(state) IS TRUE WHEN", "CAPS · PROPOSED", "next(state)"),
                         C.DONE, "done"),
                   lede="done() is a predicate over the stage's state file, written in code. The runner asks it before "
                        "every iteration; the model's output only changes the state it reads.", w=2050)
interface = panel("The stage interface", table((260, 540), ("PART", "WHAT IT IS"),
                                              [(r[0], (r[1], r[2] if len(r) > 2 else None)) for r in C.INTERFACE],
                                              "interface"),
                  lede="A stage is a small object with these parts. Stage 1 and stage 3 differ only here.", w=900)
run_json = panel("run.json: the job's progress", code_block(C.RUN_JSON, 836), *[txt(n, 13, w=836) for n in C.RUN_NOTES],
                 lede="Written by the runner next to the stage folders. It is how a restarted job knows where it was.",
                 w=900)
trace = panel("A trace of one job", table((120, 60, 460, 120), ("STAGE", "ITER.", "WHAT HAPPENS", "THEN"), C.TRACE,
                                         "trace"), txt(C.TRACE_NOTE, 12, MUTED, w=836), w=900, fill="#F6F5F1")
job = panel("One job, one set of loops", code_block(C.JOB_TREE, 836),
            *[Vt(T(t, 15, font=DISP, color=FG, w=836, name="rule"), item((d, s), 836), gap=4, w=836, name=t)
              for t, d, s in C.JOB_RULES], w=900)
treat_rows = [H(T(c, 12, font=MONO, color=FG, w=260, lh=17, name="treatment"), txt(d, 13, w=520), gap=24,
                pad=[8, 0], stroke=BORDER, strokeSides=[1, 0, 0, 0], name=c) for c, d in C.TREATMENTS]
record = panel("Stage 1 → stage 2: the record format",
               H(code_block(C.RECORD_EXAMPLE, 420),
                 Vt(*[txt(n, 13, w=380) for n in C.RECORD_NOTES], gap=10, w=380, name="notes"), gap=36, name="record"),
               label("VAT TREATMENT · DRAFT LIST, FROM THE RULE INVENTORY"), Vt(*treat_rows, gap=0, name="treatments"),
               lede="What stage 1 writes for each input, and the only thing stage 2 reads. Every field is a fact read "
                    "from the document or a choice from a closed list.", w=900)
state = panel("Every stage writes a report",
              code_block(C.STATE_EXAMPLE, 836),
              item(("items: what the stage did, one per input or record, with its status (done, skipped, failed).", None), 836),
              item(("observations: what someone must know. The audience decides where it goes: client → a question "
                    "in the reply, reviewer → staff only, info → a summary line.", None), 836),
              item(("This replaces the exception system: no owner-tagged exceptions, no decisions.json or audit.json. "
                    "Stage 5 reads the reports.", ("src/eisledger/workbench_decisions.py", "OWNERS =")), 836),
              w=900)
preamble = panel("The shared preamble · replaces AGENTS.md", code_block(C.PREAMBLE, 836),
                 *[item(n, 836) for n in C.PREAMBLE_NOTES],
                 lede="Code puts this at the top of every AI stage prompt. It is the whole of the standing instructions.",
                 w=900)
goes_rows = [H(txt(g, 14, FG, w=300, name="goes"), txt("→ " + b, 14, "#255D34", w=260, name="becomes"),
               T(where(s) if s else "", 10, font=MONO, color=MUTED, w=230, name="source"),
               gap=24, pad=[10, 0], stroke=BORDER, strokeSides=[1, 0, 0, 0], name=g) for g, b, s in C.GOES]
stays_rows = [H(txt(t, 14, FG, w=560, name="stays"), T(where(s), 10, font=MONO, color=MUTED, w=230, name="source"),
                gap=24, pad=[10, 0], stroke=BORDER, strokeSides=[1, 0, 0, 0], name=t) for t, s in C.STAYS]
change = panel("What goes and what stays", label("GOES"), Vt(*goes_rows, gap=0, name="goes"),
               label("STAYS"), Vt(*stays_rows, gap=0, name="stays"), w=900)
baseline = panel("The baseline to beat",
                 H(*[Vt(T(n, 34, font=DISP, color=FG, name="number"), txt(d, 13, MUTED, w=180), gap=4, w=190, name=n)
                     for n, d in C.BASELINE], gap=20, name="numbers"),
                 txt(C.BASELINE_NOTE, 13, MUTED, w=836), w=900, fill="#F6F5F1")
open_points = panel("Open points", *[H(T("○", 14, color="#8A6420", name="glyph"), txt(p, 14, FG, w=800), gap=10,
                                       name="open") for p in C.OPEN], w=900, fill="#F6F5F1")

board = Vt(
    heading, decisions,
    label("THE STAGES OF ONE JOB"), lane, skip,
    label("EACH STAGE IN DETAIL"), details,
    label("CODE DRIVES THE JOB · THE JOB RUNNER"), H(runner, runner_code, outcomes, gap=40, name="runner"),
    H(done_table, gap=40, name="done row"), H(interface, run_json, trace, gap=40, name="runner parts"),
    label("ONE JOB, ITS FILES"), H(job, state, gap=40, name="runs"),
    label("CONTRACTS"), H(record, preamble, change, gap=40, name="contracts"),
    label("BEFORE BUILDING"), H(baseline, open_points, gap=40, name="before"),
    gap=36, pad=64, fill="#FAF9F6", radius=12, name="Staged pipeline")
doc.place(page, board, 0, 0)

raw = Path.cwd() / "pipeline.raw.figcraft"
doc.save(str(raw))
relayout = json.load(open(str(raw) + ".relayout.json"))

s = Session()
s.tool("open_file", path=str(raw))
wrapped = [n["id"] for n in doc.nodes.values() if n["type"] == "text" and n.get("auto_resize") == "height"]
relayout = ([{"command": "node.set", "params": {"ids": wrapped, "textAutoResize": "height"}}]
            + [{"command": c["command"], "params": dict(c["params"], gap=c["params"]["gap"] + 0.25)} for c in relayout]
            + relayout)
for i in range(0, len(relayout), 400):
    s.tool("batch", commands=relayout[i:i + 400], label="relayout")


def variant_set(mains, set_name, props, slots=()):
    for m in mains:
        s.cmd("component.create", ids=[m.id])
    set_id = s.cmd("component.combineVariants", ids=[m.id for m in mains])["id"] if len(mains) > 1 else mains[0].id
    s.cmd("node.set", ids=[set_id], name=set_name)
    for prop, (layer, default) in props.items():
        s.cmd("component.addProperty", id=K._find(mains[0], layer).id, name=prop, type="text", default=default)
        for m in mains[1:]:
            s.cmd("component.bindProperty", layer=K._find(m, layer).id, property=prop, field="characters")
    for slot, preferred in slots:
        s.cmd("component.makeSlot", id=K._find(mains[0], slot).id, name=slot, preferred=preferred)
        for m in mains[1:]:
            s.cmd("component.bindProperty", layer=K._find(m, slot).id, property=slot, field="slot")


variant_set(list(obs_mains.values()), "Observation",
            {"Code": ("code", "code"), "Message": ("message", "Message"), "Effect": ("effect", "What it changes"),
             "Source": ("source", "proposed")})
variant_set(list(stage_mains.values()), "Stage",
            {"Number": ("number", "STAGE 0"), "Title": ("title", "Stage title"), "Goal": ("goal", "Goal"),
             "Model": ("model", "model"), **{p: (layer, head.lower()) for p, layer, head in K.STAGE_FIELDS},
             "Source": ("source", "src/…:0")},
            slots=[("Observes", [obs_mains["client"].id])])
variant_set([handoff], "Handoff", {"Label": ("label", "state.json")})


def place(main, props, *, slot_of=None, slot=None, parent=None):
    r = (s.cmd("instance.slotInsert", id=slot_of, slot=slot, component=main.id) if slot_of
         else s.cmd("instance.create", component=main.id, parent=parent))
    s.cmd("instance.setProperties", ids=[r["id"]], properties=props)
    return r["id"]


s.cmd("page.select", id=page)
for i, st in enumerate(C.STAGES):
    if i:
        place(handoff, {"Label": C.HANDOFFS[i - 1]}, parent=lane.id)
    sid = place(stage_mains[st["kind"]], {
        "Number": st["number"], "Title": st["title"], "Goal": st["goal"], "Model": st["model"], "Reads": st["reads"],
        "Writes": st["writes"], "Done when": st["done"], "Source": "code today: " + where(st["src"])}, parent=lane.id)
    for o in st["observes"]:
        place(obs_mains[o["audience"]], {"Code": o["code"], "Message": o["message"], "Effect": o["effect"],
                                        "Source": where(o["src"]) if o["src"] else C.PROPOSED}, slot_of=sid, slot="Observes")

out = Path.cwd() / "pipeline.figcraft"
s.tool("save_file", path=str(out))
print(json.dumps(s.tool("get_node", id=board.id, depth=0), indent=None)[:300])
s.close()
print("wrote", out, "·", len(C.STAGES), "stages,", sum(len(st["observes"]) for st in C.STAGES), "observations")
