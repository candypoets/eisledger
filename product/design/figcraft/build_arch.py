"""Eisledger architecture document: Components, Agent flow, Tools and skills, Exception catalog.

Mains are drawn with fc.py; a headless FigCraft MCP session turns them into components,
places Step instances in each flow with Tool chips in their Uses slot and Exceptions in
their Raises slot, places a Tool card per eisledger-odoo subcommand with the Skills that
teach it, and wires click-through links.

Nothing is copied by hand from the code: sources are (path, anchor) pairs resolved to the
current path:line, exception codes must be literals in their cited file, and a tool's
purpose is its own --help string from odoo_cli.py. Any miss stops the build.

    python3 build_arch.py [REPO_ROOT]     # writes arch.figcraft in the current directory
"""
import json, re, subprocess, sys
from pathlib import Path
from fc import Doc, H, Vt, T
from vault import FG, MUTED, BORDER, ACCENT as ACCENT_INK, DISP, MONO
import arch_kit as K
import arch_markdown
import arch_odoo
from arch_content import (OWNERS, FLOWS, EXTRA, TOOL_FAMILIES, TOOL_SRC, RECOMMENDED_SRC, USES, EXECUTABLES, FLAG_SOURCES,
                          GUIDED, AGENTS_MD, SKILL_BUDGET_SRC, DOC_BUDGET_SRC, EXC_LIFECYCLE,
                          EXCEPTION_IN_CODE, OWNER_IN_CODE)

CLI = "/root/figcraft-host/vendor/figcraft-cli"
HERE = Path(__file__).resolve().parent
REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parents[2]


# ---- sources
def where(src):
    path, anchor = src
    for i, line in enumerate((REPO / path).read_text().splitlines(), 1):
        if anchor in line:
            return f"{path}:{i}"
    raise SystemExit(f"anchor not found: {anchor!r} in {path}")


def check_code(x):
    text = (REPO / x["src"][0]).read_text()
    for part in x["code"].removeprefix("--owner ").split(" · "):
        if part not in text:
            raise SystemExit(f"code {part!r} is not in {x['src'][0]}")


cli_text = (REPO / TOOL_SRC).read_text()
HELP = {m.group(2): m.group(4) for m in re.finditer(
    r"add_parser\(\s*(['\"])([\w-]+)\1(?:,\s*aliases=\[[^\]]*\])?,\s*help=(['\"])(.*?)(?<!\\)\3", cli_text, re.S)}


def parser_line(name):
    """The line that names the subcommand: add_parser("name" ... or, when wrapped, "name", help=."""
    for q in ('"', "'"):
        for anchor in (f"add_parser({q}{name}{q}", f"{q}{name}{q}, help="):
            if anchor in cli_text:
                return where((TOOL_SRC, anchor))
    raise SystemExit(f"no parser line for {name!r}")


TOOLS = {}
for family, tools in TOOL_FAMILIES:
    for t in tools:
        if t["src"] is None:
            if t["exe"] != "eisledger-odoo" or t["name"] not in HELP:
                raise SystemExit(f"no eisledger-odoo subcommand {t['name']!r} in {TOOL_SRC}")
            t["purpose"], t["where"] = HELP[t["name"]], parser_line(t["name"])
        else:
            t["where"] = where(t["src"])
        for k in t["skills"]:
            k["where"] = where(k["src"])
        for x in t["raises"]:
            x["where"] = where(x["src"])
        TOOLS[t["key"]] = t
if set(HELP) - set(TOOLS):
    raise SystemExit(f"eisledger-odoo subcommands without a Command card: {sorted(set(HELP) - set(TOOLS))}")
guidance = {p: p.read_text() for p in [*REPO.glob("skills/**/*.md"), *REPO.glob("agent_context/*.md")]}
for t in TOOLS.values():
    if not t["skills"]:
        named = [str(p.relative_to(REPO)) for p, text in guidance.items()
                 if re.search(rf"{t['exe']} {re.escape(t['name'])}(?![\w-])|`{re.escape(t['name'])} (--|[A-Z])", text)]
        if named:
            raise SystemExit(f"{t['name']} is shown without a skill but is named in {named}")
recommended_where = where(RECOMMENDED_SRC)

# ---- executables
for exe in EXECUTABLES:
    commands = [t for t in TOOLS.values() if t["exe"] == exe["name"]]
    exe["commands"] = commands
    exe["where"] = where(exe["entry"])
    text, src = exe["description"]
    if src and text not in (REPO / src).read_text():
        raise SystemExit(f"{exe['name']} description is not a literal in {src}")
    exe["facts_text"] = "\n".join(
        "· " + fact.format(commands=len(commands)) + (f"  ({where(fsrc)})" if fsrc else "") for fact, fsrc in exe["facts"])
known_exes = {e["name"] for e in EXECUTABLES}
for t in TOOLS.values():
    if t["exe"] not in known_exes:
        raise SystemExit(f"{t['key']} belongs to unknown executable {t['exe']}")


# ---- skills: every skill directory, plus agent_context (the agent's standing instructions)
def skill_of(path):
    parts = Path(path).parts
    return parts[1] if parts[0] == "skills" else parts[0]


def within(path):
    parts = Path(path).parts
    return str(Path(*parts[2:])) if parts[0] == "skills" else str(Path(*parts[1:]))


SKILLS = {}
for skill_md in sorted(REPO.glob("skills/*/SKILL.md")):
    text, rel = skill_md.read_text(), str(skill_md.relative_to(REPO))
    front = dict(re.findall(r"^(name|description): (.+)$", text.split("---")[1], re.M))
    if front.get("name") != skill_md.parent.name:
        raise SystemExit(f"{rel}: frontmatter name {front.get('name')!r} differs from its directory")
    files = [str(p.relative_to(REPO)) for p in [skill_md, *sorted(skill_md.parent.glob("references/*.md"))]]
    SKILLS[front["name"]] = {"description": front["description"], "where": where((rel, "description:")), "files": files}
agents = REPO / "agent_context/AGENTS.md"
first_paragraph = agents.read_text().split("\n\n")[1].replace("\n", " ")
SKILLS["agent_context"] = {"description": first_paragraph, "where": where(("agent_context/AGENTS.md", first_paragraph.split(";")[0][:40])),
                           "files": [str(p.relative_to(REPO)) for p in sorted((REPO / "agent_context").glob("*.md"))]}
for t in TOOLS.values():
    for k in t["skills"]:
        if skill_of(k["src"][0]) not in SKILLS:
            raise SystemExit(f"{t['name']} cites {k['src'][0]}, which is in no known skill")
taught = {name: [] for name in SKILLS}
cited = {}
for t in TOOLS.values():
    for k in t["skills"]:
        if t["key"] not in taught[skill_of(k["src"][0])]:
            taught[skill_of(k["src"][0])].append(t["key"])
        cited.setdefault(k["src"][0], set()).add(t["key"])
steps_citing = {}  # file → flow steps citing it, as the step's source or one of its exceptions
for flow in FLOWS:
    for st in flow["steps"]:
        for path in {st["src"][0], *(x["src"][0] for x in st["raises"])}:
            steps_citing.setdefault(path, set()).add((flow["key"], st["title"]))


def count(n, word):
    return f"{n} {word}{'s' * (n != 1)}" if n else f"no {word}"


for name, sk in SKILLS.items():
    sk["covers_text"] = "\n".join(
        f"{e['name']}: {sum(1 for k in taught[name] if TOOLS[k]['exe'] == e['name'])} of {len(e['commands'])} commands"
        for e in EXECUTABLES if e["commands"])
    sk["files_text"] = "\n".join(
        f"{within(f)}  ·  {count(len(cited.get(f, ())), 'command')}  ·  {count(len(steps_citing.get(f, ())), 'step')}"
        for f in sk["files"])

flow_titles = {(f["key"], st["title"]) for f in FLOWS for st in f["steps"]}

# ---- instructions: sizes are measured, budgets are read from operator_guidance.py
def budget(src):
    where(src)
    return int(src[1].split("=")[1])


sizes = {"agents_bytes": f"{(REPO / AGENTS_MD).stat().st_size:,}", "doc_budget": f"{budget(DOC_BUDGET_SRC):,}",
         "skill_bytes": f"{(REPO / 'skills/accounting-workbench/SKILL.md').stat().st_size:,}",
         "skill_budget": f"{budget(SKILL_BUDGET_SRC):,}"}
for key, items in GUIDED.items():
    if key not in flow_titles:
        raise SystemExit(f"GUIDED names an unknown step: {key}")
    for ins in items:
        ins["where"] = where(ins["src"])
        ins["detail"] = ins["detail"].format(**sizes)
# ---- calls: the command must exist, its first word must be the command (or an alias of it), and
# every --flag must be defined in that executable's parsers.
flag_text = {exe: "\n".join((REPO / p).read_text() for p in paths) for exe, paths in FLAG_SOURCES.items()}
ALIASES = {"decide": {"decide", "finish"}}
for (fk, title), calls in USES.items():
    if (fk, title) not in flow_titles:
        raise SystemExit(f"USES names an unknown step: {fk} › {title}")
    for c in calls:
        if c["command"] not in TOOLS:
            raise SystemExit(f"USES names an unknown command: {c['command']}")
        t = TOOLS[c["command"]]
        if c["call"].split()[0] not in ALIASES.get(t["name"], {t["name"]}):
            raise SystemExit(f"call {c['call']!r} does not start with {t['name']}")
        for flag in re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", c["call"]):
            if not re.search(rf"""['"]{flag}['"]""", flag_text[t["exe"]]):
                raise SystemExit(f"{t['exe']} defines no flag {flag} (in call {c['call']!r})")
        c["where"] = where(c["src"]) if c["src"] else None

for flow in FLOWS:
    for st in flow["steps"]:
        st["where"] = where(st["src"])
        for x in st["raises"]:
            x["where"] = where(x["src"])
for x in EXTRA:
    x["where"] = where(x["src"])
all_exceptions = ([x for f in FLOWS for st in f["steps"] for x in st["raises"]]
                  + [x for t in TOOLS.values() for x in t["raises"]] + EXTRA)
for x in all_exceptions:
    check_code(x)


# ---- headless session
class Session:
    def __init__(self):
        self.p = subprocess.Popen([CLI, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.n = 0
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "build_arch", "version": "1"}})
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


# ---- draw mains and empty containers
doc = Doc("Eisledger architecture")
comp_page = doc.page("Components", bg="#E7E5E0")
flow_page = doc.page("Agent flow", bg="#E7E5E0")
tools_page = doc.page("Tools", bg="#E7E5E0")
skills_page = doc.page("Skills", bg="#E7E5E0")
odoo_page = doc.page("Odoo", bg="#E7E5E0")
cat_page = doc.page("Exception catalog", bg="#E7E5E0")

AGENT_OWNERS = list(OWNERS)[:5]  # the real owner values; "odoo" and "orchestrator" are diagram-only groups
exc_mains = {o: K.exception_main(o, o if o in AGENT_OWNERS else spec[0], *spec[1:]) for o, spec in OWNERS.items()}
step_mains = {a: K.step_main(a) for a in K.ACTORS}
tool_mains = {e: K.tool_main(e) for e in K.EFFECTS}
chip_mains = {e: K.chip_main(e) for e in K.EFFECTS}
exe_mains = {k: K.executable_main(k) for k in K.EXE_KINDS}
ins_mains = {d: K.instruction_main(d) for d in K.DELIVERY}
module_mains = {o: K.module_main(o) for o in K.ORIGINS}
call_mains = {e: K.call_main(e) for e in K.EFFECTS}
spare = iter(K.SPARE_COLOURS)
colours = {name: K.SKILL_COLOURS.get(name) or next(spare) for name in SKILLS}
ref_mains = {name: K.reference_main(name, *colours[name]) for name in SKILLS}
ref_mains["Missing"] = K.reference_main("Missing", *K.MISSING)
skill_card_mains = {name: K.skill_card_main(name, *colours[name]) for name in SKILLS}
arrow = K.arrow_main()

doc.place(comp_page, K.heading("Components", "Exception varies by Owner (who should resolve it), Step by Actor (who acts), "
                               "Tool by Effect (what it may change), Skill by Status. Edit a main here and every page follows.",
                               w=2400), 0, 0)
DY = 160  # room for the two "in the code" notes
rows = [(list(exc_mains.values()), K.EXC_W, 330 + DY), (list(step_mains.values()), K.STEP_W, 560 + DY),
        (list(tool_mains.values()), K.TOOL_W, 900 + DY),
        (list(chip_mains.values()) + [arrow], 220, 1260 + DY), (list(ref_mains.values()), K.SKILL_W, 1360 + DY),
        (list(skill_card_mains.values()), K.SKILL_CARD_W, 1560 + DY), (list(exe_mains.values()), K.EXE_W, 2400 + DY),
        (list(ins_mains.values()), K.STEP_W, 3000 + DY), (list(call_mains.values()), K.STEP_W, 3400 + DY),
        (list(module_mains.values()), K.MODULE_W, 3600 + DY)]
for mains, w, y in rows:
    x = 0
    for m in mains:
        doc.place(comp_page, m, x, y); x += w + 40

KEY = [("LEARNS HOW FROM", "Where the agent gets the how-to for this step, and how it arrives: at startup, in the "
        "prompt, in a command's output, or only if it goes and reads a file."),
       ("RUNS", "The commands those instructions direct here. The expected path, not a limit: the agent can run anything."),
       ("CAN RAISE", "What this step can end with instead of success. Each says what it blocks and what continues.")]
reading_key = Vt(T("How to read a step", 20, font=DISP, color=FG, name="title"),
                 T("Top to bottom: who acts and what happens, then three sections, each shown only when it has content. "
                   "Runner, Orchestrator and Odoo steps are code, so they have no guidance section.", 13, color=MUTED,
                   w=1100, lh=19, name="lede"),
                 *[Vt(T(label, 10, font=MONO, color=MUTED, name="label", ls=8), T(text, 13, color=FG, w=1100, lh=19, name="text"),
                      gap=4, name=label) for label, text in KEY],
                 gap=12, pad=32, fill="#FFFFFE", radius=10, w=1200, name="How to read a step")
doc.place(flow_page, reading_key, 0, 0)

# ---- what an exception is in the code, above its components
def in_code(label, note, name):
    text, sources = note
    return Vt(T(label, 10, font=MONO, color=FG, name="label", ls=8), T(text, 15, color=FG, w=1500, lh=22, name="text"),
              T("  ·  ".join(where(src) for src in sources), 10, font=MONO, color=MUTED, w=1500, name="sources"),
              gap=6, w=1500, name=name)


doc.place(comp_page, Vt(in_code("EXCEPTION · IN THE CODE", EXCEPTION_IN_CODE, "Exception in the code"),
                        in_code("EXCEPTION OWNER · IN THE CODE", OWNER_IN_CODE, "Owner in the code"),
                        gap=20, w=1500, name="In the code"), 0, 170)

# ---- exception lifecycle panel (Components page)
def lc_text(text, size=13, color=FG, w=300, font=None, lh=None, name="text"):
    return T(text, size, font=font or "Inter", color=color, w=w, lh=lh or round(size * 1.45), name=name)


def lc_src(src, w=300):
    return T(where(src), 10, font=MONO, color=MUTED, w=w, name="source")


def lc_label(text):
    return T(text, 10, font=MONO, color=FG, name="label", ls=8)


L = EXC_LIFECYCLE
stage_cards = [Vt(lc_text(title, 15, w=300, font=DISP, name="stage"), lc_text(text, 12, MUTED, 300), lc_src(src),
                  gap=8, pad=16, w=332, fill="#FFFFFE", stroke=BORDER, radius=6, name=title) for title, text, src in L["stages"]]
COLS = (250, 420, 520, 240)
owner_rows = [H(*[T(h, 10, font=MONO, color=MUTED, w=w, name="header", ls=8)
                  for h, w in zip(("OWNER", "MEANS (FROM THE SKILL)", "WHAT HAPPENS TO IT", "WHO ACTS NEXT"), COLS)],
                gap=24, name="header")]
for owner, label, meaning, msrc, happens, hsrc, nxt in L["owners"]:
    ink = OWNERS[owner][3]
    owner_rows.append(H(
        Vt(T(owner, 13, font=MONO, color=ink, w=COLS[0], name="owner"), lc_text(label, 12, MUTED, COLS[0]), gap=4, w=COLS[0], name="owner col"),
        Vt(lc_text(f"\u201c{meaning}\u201d" if meaning else "No definition in the skills. Intake only says internal "
                   "gaps \u201cremain internal\u201d.", 13, FG if meaning else MUTED, COLS[1]),
           lc_src(msrc, COLS[1]), gap=4, w=COLS[1], name="meaning"),
        Vt(lc_text(happens, 13, FG, COLS[2]), lc_src(hsrc, COLS[2]), gap=4, w=COLS[2], name="happens"),
        lc_text(nxt, 13, FG, COLS[3], name="next"),
        gap=24, pad=[14, 0, 14, 0], stroke=BORDER, strokeSides=[1, 0, 0, 0], name=f"row · {owner}"))
cannot_rows = [H(lc_text("✕", 13, ACCENT_INK, 16), Vt(lc_text(text, 13, FG, 900), lc_src(src, 900), gap=3), gap=10,
                 name="cannot") for text, src in L["cannot"]]
exception_panel = Vt(
    T("Exception: what it is and what it does", 32, font=DISP, color=FG, name="title"),
    Vt(lc_text(L["definition"][0], 17, FG, 1500, font=DISP, lh=26), lc_src(L["definition"][1], 1500), gap=6, name="definition"),
    lc_label("LIFECYCLE"), H(*stage_cards, gap=16, name="stages"),
    lc_label("BY OWNER"), Vt(*owner_rows, gap=0, name="owners"),
    lc_label("AN EXCEPTION CANNOT"), Vt(*cannot_rows, gap=10, name="cannot"),
    gap=20, pad=40, fill="#F6F5F1", stroke=BORDER, radius=10, w=1820, name="Exception lifecycle")
doc.place(comp_page, exception_panel, 0, 3950 + DY)

lanes, flow_frames = {}, {}
for flow in FLOWS:
    lane = K.flow_frame(f"lane · {flow['key']}")
    frame = Vt(K.heading(flow["title"], flow["lede"], w=1400), lane, gap=32, pad=48, fill="#FFFFFE", radius=10,
               name=f"Flow · {flow['title']}")
    doc.place(flow_page, frame, 0, 0)
    lanes[flow["key"]], flow_frames[flow["key"]] = lane, frame

family_cols = {}
for family, tools in TOOL_FAMILIES:
    family_cols[family] = Vt(T(family, 20, font=DISP, color=FG, w=K.TOOL_W, lh=26, name="family"),
                             T(f"{len(tools)} commands", 12, font=MONO, color=MUTED, name="count"),
                             gap=16, w=K.TOOL_W, name=f"Family · {family}")
no_skill = sum(1 for t in TOOLS.values() if not t["skills"])
exe_row = H(gap=56, name="Executables")
tools_board = Vt(
    K.heading("Tools", f"The agent runs three programs: two Eisledger CLIs and the Codex runtime itself. Each command card "
              f"belongs to one executable; an eisledger-odoo card's purpose is its own --help. Recommended path: "
              f"inspect, work, finish ({recommended_where}). {no_skill} commands have no skill.",
              w=len(TOOL_FAMILIES) * (K.TOOL_W + 56)),
    exe_row,
    H(*family_cols.values(), gap=56, name="Commands by family"),
    gap=72, name="Tools board")
doc.place(tools_page, tools_board, 0, 0)

# ---- skills page columns: the skill card on top, then every file of the skill in full
skill_holders, skill_cols, cx = {}, {}, 0
for name, sk in SKILLS.items():
    holder = Vt(name="card holder", w=K.SKILL_CARD_W)
    sections = []
    for f in sk["files"]:
        text = (REPO / f).read_text()
        meta = (f"{len(text.splitlines())} lines · {len(text.encode()):,} bytes · teaches "
                f"{count(len(cited.get(f, ())), 'command')} · cited by {count(len(steps_citing.get(f, ())), 'diagram step')}")
        sections.append(Vt(T(within(f), 15, font=MONO, color=FG, w=K.SKILL_CARD_W - 48, name="path"),
                           T(meta, 10, font=MONO, color=MUTED, w=K.SKILL_CARD_W - 48, name="meta"),
                           *arch_markdown.render(text, K.SKILL_CARD_W - 48),
                           gap=12, pad=24, w=K.SKILL_CARD_W, fill="#FFFFFE", stroke=BORDER, radius=8, name=f))
    col = Vt(holder, T("THE SKILL IN FULL", 10, font=MONO, color=FG, name="label", ls=8), *sections,
             gap=24, w=K.SKILL_CARD_W, name=f"Skill column · {name}")
    doc.place(skills_page, col, cx, 200)
    skill_holders[name], skill_cols[name] = holder, col
    cx += K.SKILL_CARD_W + 80

doc.place(skills_page, K.heading(
    "Skills", "One column per skill. On top, the skill's card: its own name and description, how much of each "
    "executable it covers, and the commands it teaches. Below, every file of the skill in full, read from the "
    "repository at build time: SKILL.md first, then each reference.",
    w=len(SKILLS) * (K.SKILL_CARD_W + 80)), 0, 0)

seen, by_owner = set(), {o: [] for o in OWNERS}
for x in all_exceptions:
    if (x["owner"], x["code"]) not in seen:
        seen.add((x["owner"], x["code"])); by_owner[x["owner"]].append(x)
catalog, cx = {}, 0
for owner, (label, *_rest) in OWNERS.items():
    col = Vt(T(label, 20, font=DISP, color=FG, w=K.EXC_W, lh=26, name="owner"),
             T(f"{len(by_owner[owner])} exceptions", 12, font=MONO, color=MUTED, name="count"),
             gap=12, w=K.EXC_W, name=f"Owner · {owner}")
    doc.place(cat_page, col, cx, 160); catalog[owner] = col; cx += K.EXC_W + 48
doc.place(cat_page, K.heading("Exception catalog", "Every exception in the flows and on the tools, grouped by owner. The "
                              "owner decides where it surfaces: client email, the Ledger's Review, or internal work.", w=cx), 0, 0)

# ---- Odoo page: PCN and accounts, modules, the OCA patch
img = arch_odoo.odoo_image_facts(Path.cwd() / "odoo-image-facts.json")
MOD = arch_odoo.modules(REPO)
M = arch_odoo.MAPPING


def fact(text, src=None, w=520, image_src=None):
    label = where(src) if src else image_src
    kids = [T(text, 13, color=FG, w=w, lh=19, name="fact")]
    if label:
        kids.append(T(label, 10, font=MONO, color=MUTED, w=w, name="source"))
    return Vt(*kids, gap=3, w=w, name="fact")


def column(title, *kids, w=560, fill="#FFFFFE"):
    return Vt(T(title, 18, font=DISP, color=FG, w=w - 48, lh=24, name="title"), *kids, gap=14, pad=24, w=w, fill=fill,
              stroke=BORDER, radius=8, name=title)


rel = lambda p: p.split("/odoo/addons/")[-1]
standard = column(
    f"Standard Odoo {img['version']} · l10n_lu",
    fact(f"Chart template: {img['accounts']} accounts whose code is the PCN code. Example row: {img['sample']}",
         image_src=f"{img['image']} · {rel(img['dir'])}/data/template/account.account-lu.csv:{img['sample_line']}", w=512),
    fact(f"Codes are padded to six digits ({img['digits']}), so 61348 appears as 613480 in a company.",
         image_src=f"{img['image']} · {rel(img['dir'])}/models/template_lu.py:{img['digits_line']}", w=512),
    fact(f"{img['groups']} account groups by code prefix carry the PCN hierarchy.",
         image_src=f"{img['image']} · {rel(img['dir'])}/data/template/account.group-lu.csv", w=512),
    fact("An invoice line posts to the account id; the code carries the PCN meaning. This is the whole mapping in "
         "standard Odoo: there is no separate PCN table.", w=512))
eisl = column("Eisledger additions",
              *[Vt(T(title.upper(), 10, font=MONO, color=FG, name="label", ls=6), fact(text, src, w=512), gap=4, name=title)
                for title, text, src in M["eisledger"]])
assessment = column("Assessment · 15 Oct 2026", *[T(t, 13, color=FG, w=512, lh=19, name="assessment") for t in M["assessment"]],
                    fill="#F6F5F1")
mod_rows = {o: H(gap=20, wrap=True, cgap=20, w=4 * (K.MODULE_W + 20), name=f"{o} modules") for o in K.ORIGINS}
P = arch_odoo.PATCH
patch = column(P["title"], *[fact(t, s, w=712) for t, s in P["facts"]],
               Vt(T("ASSESSMENT", 10, font=MONO, color=FG, name="label", ls=6), T(P["assessment"], 13, color=FG, w=712, lh=19),
                  gap=4, name="assessment"), w=760)
counts = {o: sum(1 for m in MOD if m["origin"] == o) for o in K.ORIGINS}
odoo_board = Vt(
    K.heading("Odoo", "How Luxembourg's PCN meets Odoo accounts, and every addon in odoo_addons/. Repository facts cite "
              "their lines; standard Odoo facts are read from the Odoo image at build time; assessments are labelled.",
              w=1800),
    T("PCN AND ODOO ACCOUNTS", 10, font=MONO, color=FG, name="label", ls=8),
    T(M["lede"], 15, color=FG, w=1600, lh=22, name="lede"),
    H(standard, eisl, assessment, gap=24, name="mapping"),
    T(f"EISLEDGER MODULES · {counts['Eisledger']}", 10, font=MONO, color=FG, name="label", ls=8), mod_rows["Eisledger"],
    T(f"OCA MODULES, VENDORED · {counts['OCA']}", 10, font=MONO, color=FG, name="label", ls=8), mod_rows["OCA"],
    T("PATCHES AND CONFLICTS", 10, font=MONO, color=FG, name="label", ls=8), patch,
    gap=24, name="Odoo board")
doc.place(odoo_page, odoo_board, 0, 0)

raw = Path.cwd() / "arch.raw.figcraft"
doc.save(str(raw))
relayout = json.load(open(str(raw) + ".relayout.json"))

# ---- components
s = Session()
s.tool("open_file", path=str(raw))
wrapped_text = [n["id"] for n in doc.nodes.values() if n["type"] == "text" and n.get("auto_resize") == "height"]
relayout = ([{"command": "node.set", "params": {"ids": wrapped_text, "textAutoResize": "height"}}]  # measure wrapped text
            + [{"command": c["command"], "params": dict(c["params"], gap=c["params"]["gap"] + 0.25)} for c in relayout] + relayout)
for i in range(0, len(relayout), 400):
    s.tool("batch", commands=relayout[i:i + 400], label="relayout")


def variant_set(mains, set_name, props, slots=(), toggles=()):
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
    for prop, layer in toggles:
        s.cmd("component.addProperty", id=K._find(mains[0], layer).id, name=prop, type="boolean", default=True)
        for m in mains[1:]:
            s.cmd("component.bindProperty", layer=K._find(m, layer).id, property=prop, field="visible")


variant_set(list(exc_mains.values()), "Exception",
            {"Code": ("code", "code"), "Title": ("title", "Exception title"),
             "Effect": ("effect", "What it blocks · what it does not block"), "Source": ("source", "src/…:0")})
variant_set(list(ref_mains.values()), "Skill reference",
            {"Path": ("path", "references/file.md"), "Teaches": ("teaches", "What it teaches"), "Source": ("source", "skills/…:0")})
variant_set(list(chip_mains.values()), "Command chip", {"Command": ("command", "command")})
variant_set(list(exe_mains.values()), "Executable",
            {"Name": ("name", "executable"), "Description": ("description", "Description"), "Facts": ("facts", "Facts"),
             "Source": ("source", "pyproject.toml:0")},
            slots=[("Commands", [chip_mains["Read"].id])])
variant_set(list(tool_mains.values()), "Command",
            {"Command": ("command", "eisledger-odoo command"), "Purpose": ("purpose", "What it does"), "Source": ("source", "src/…:0")},
            slots=[("Skill", [next(iter(ref_mains.values())).id]), ("Raises", [exc_mains["client"].id])])
variant_set(list(ins_mains.values()), "Instruction",
            {"Name": ("name", "file or output"), "Detail": ("detail", "What it tells the agent"), "Source": ("source", "src/…:0")})
variant_set(list(call_mains.values()), "Call",
            {"Executable": ("executable", "eisledger-odoo"), "Command": ("command", "command --flag VALUE"),
             "Source": ("source", "taught at skills/…:0")})
variant_set(list(step_mains.values()), "Step",
            {"Title": ("title", "Step title"), "Detail": ("detail", "What happens here"), "Source": ("source", "src/…:0")},
            slots=[("Guided by", [ins_mains["Prompt"].id]), ("Uses", [call_mains["Read"].id]), ("Raises", [exc_mains["client"].id])],
            toggles=list(K.STEP_SECTIONS.items()))
variant_set(list(skill_card_mains.values()), "Skill",
            {"Description": ("description", "Description"), "Covers": ("covers", "eisledger-odoo: 0 of 0 commands"),
             "Files": ("files", "SKILL.md"), "Source": ("source", "skills/…:0")},
            slots=[("Tools", [chip_mains["Read"].id])])
variant_set(list(module_mains.values()), "Module",
            {"Name": ("name", "module_name"), "Purpose": ("purpose", "Purpose"), "Depends": ("depends", "depends: …"),
             "Facts": ("facts", "Facts"), "Source": ("source", "odoo_addons/…/__manifest__.py")})
variant_set([arrow], "Arrow", {"Label": ("label", "label")})


def place(main, props, *, slot_of=None, slot=None, parent=None):
    if slot_of:
        r = s.cmd("instance.slotInsert", id=slot_of, slot=slot, component=main.id)
    else:
        r = s.cmd("instance.create", component=main.id, parent=parent)
    s.cmd("instance.setProperties", ids=[r["id"]], properties=props)
    return r["id"]


def exception(x, **at):
    return place(exc_mains[x["owner"]], {"Code": x["code"], "Title": x["title"], "Effect": x["effect"], "Source": x["where"]}, **at)


# ---- flows
for flow in FLOWS:
    lane = lanes[flow["key"]].id
    for i, st in enumerate(flow["steps"]):
        if i:
            place(arrow, {"Label": ""}, parent=lane)
        guided, uses = GUIDED.get((flow["key"], st["title"]), []), USES.get((flow["key"], st["title"]), [])
        sid = place(step_mains[st["actor"]], {"Title": st["title"], "Detail": st["detail"], "Source": st["where"],
                                             "Show guidance": bool(guided), "Show commands": bool(uses),
                                             "Show exceptions": bool(st["raises"])}, parent=lane)
        for ins in guided:
            place(ins_mains[ins["delivery"]], {"Name": ins["name"], "Detail": ins["detail"], "Source": ins["where"]},
                  slot_of=sid, slot="Guided by")
        for c in uses:
            t = TOOLS[c["command"]]
            place(call_mains[t["effect"]], {"Executable": t["exe"], "Command": c["call"],
                                           "Source": f"taught at {c['where']}" if c["where"] else "flags vary at this step"},
                  slot_of=sid, slot="Uses")
        for x in st["raises"]:
            exception(x, slot_of=sid, slot="Raises")
        if st["link"]:
            s.cmd("proto.interaction.add", id=sid, dest=flow_frames[st["link"]].id)
for flow in FLOWS[1:]:
    title_node = flow_frames[flow["key"]].children[0].children[0]
    s.cmd("proto.interaction.add", id=title_node.id, action={"type": "back"},
          transition={"type": "dissolve"}, durationMs=180, easing="easeOut")

# ---- tools: executables, then their commands with the skills that teach them
for exe in EXECUTABLES:
    eid = place(exe_mains[exe["kind"]], {"Name": exe["name"], "Description": exe["description"][0],
                                        "Facts": exe["facts_text"], "Source": exe["where"]}, parent=exe_row.id)
    for t in exe["commands"]:
        place(chip_mains[t["effect"]], {"Command": t["name"]}, slot_of=eid, slot="Commands")
for family, tools in TOOL_FAMILIES:
    for t in tools:
        purpose = t["purpose"] + ("\n★ Recommended path" if t["recommended"] else "")
        command = f"{t['exe']} › {t['name']}"
        tid = place(tool_mains[t["effect"]], {"Command": command, "Purpose": purpose, "Source": t["where"]},
                    parent=family_cols[family].id)
        for k in t["skills"]:
            place(ref_mains[skill_of(k["src"][0])], {"Path": within(k["src"][0]), "Teaches": k["teaches"], "Source": k["where"]},
                  slot_of=tid, slot="Skill")
        if not t["skills"]:
            place(ref_mains["Missing"], {"Path": "No skill teaches this command", "Teaches": "The agent only has its --help string.",
                                           "Source": f"no skill invokes {t['name']}"}, slot_of=tid, slot="Skill")
        for x in t["raises"]:
            exception(x, slot_of=tid, slot="Raises")

# ---- skills page: one card per skill, with the tools it teaches
s.cmd("page.select", id=skills_page)
for name, sk in SKILLS.items():
    r = s.cmd("instance.create", component=skill_card_mains[name].id, parent=skill_holders[name].id)
    s.cmd("instance.setProperties", ids=[r["id"]], properties={
        "Description": sk["description"], "Covers": sk["covers_text"], "Files": sk["files_text"], "Source": sk["where"]})
    for tool in taught[name]:
        place(chip_mains[TOOLS[tool]["effect"]], {"Command": tool}, slot_of=r["id"], slot="Tools")

# ---- Odoo page modules
for m in sorted(MOD, key=lambda m: -m["code"]):
    core = f"extends {len(m['core'])} core models: " + ", ".join(m["core"]) if m["core"] else "extends no core model"
    scope = "own tests/" if m["origin"] == "OCA" else "own tests/ + repo tests naming it"
    facts = (f"{m['code']:,} lines of code · {m['tests']:,} lines of tests ({scope})\n{core}\n"
             f"raw SQL {m['sql']} · sudo() {m['sudo']}")
    place(module_mains[m["origin"]], {"Name": m["name"], "Purpose": m["purpose"], "Depends": "depends: " + ", ".join(m["depends"]),
                                      "Facts": facts, "Source": m["manifest"]}, parent=mod_rows[m["origin"]].id)

# ---- catalog
for owner, items in by_owner.items():
    for x in items:
        exception(x, parent=catalog[owner].id)

# ---- stack flows now that their sizes are known
s.cmd("page.select", id=flow_page)
y = s.tool("get_node", id=reading_key.id, depth=0)["height"] + 120
for flow in FLOWS:
    f = flow_frames[flow["key"]]
    s.cmd("node.set", ids=[f.id], x=0, y=y)
    y += s.tool("get_node", id=f.id, depth=0)["height"] + 160
s.cmd("proto.flow.add", start=flow_frames["main"].id, name="From an email to a finished job")

out = Path.cwd() / "arch.figcraft"
s.tool("save_file", path=str(out))
s.close()
print("wrote", out, "·", len(EXECUTABLES), "executables,", len(TOOLS), "commands,", no_skill, "without a skill,", len(seen), "exceptions")
