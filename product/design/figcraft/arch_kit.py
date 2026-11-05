"""Component kit for the Eisledger architecture FigCraft document.

Main components are drawn with fc.py on a "Components" page and turned into
FigCraft components by commands; flows are built from instances so that a change
to a main (an exception's colour, a step's layout) reaches every diagram.

  Exception  variant set, property Owner = who resolves it (the completion owners in
             workbench_decisions.OWNERS, plus Odoo-raised and orchestrator holds);
             text properties Code, Title, Effect, Source
  Step       variant set, property Actor = who acts (Orchestrator, Runner, Agent, Odoo, Human,
             Client); text properties Title, Detail, Source; labelled sections, each with a
             visibility toggle: Learns how from (slot Guided by: Instructions), Runs (slot Uses:
             Calls), Can raise (slot Raises: Exceptions)
  Instruction  variant set, property Delivery = Startup, Prompt, Tool output, On demand;
             text properties Name, Detail, Source
  Executable variant set, property Kind = CLI, Runtime; text properties Name, Description,
             Facts, Source; slot Commands takes Command chips
  Command    one command of an executable; variant set, property Effect = Read, Mutate,
             Complete, Local, Escape; text properties Command, Purpose, Source; slots Skill, Raises
  Command chip  compact Command for executable and skill cards; property Effect; text property Command
  Call       what a step runs: property Effect; text properties Executable, Command (with the flags
             the instructions give), Source (where they teach it)
  Skill reference  variant set, property Skill = each skill found in the repo, or Missing;
             text properties Path, Teaches, Source (a tool's Skill slot holds these)
  Skill      variant set, property Skill; text properties Description (the skill's own
             frontmatter), Covers, Files, Source; slot Tools takes Command chips
  Arrow      connector between steps; text property Label
"""
from fc import H, Vt, T, R
from vault import BG, SURF, FG, MUTED, BORDER, ACCENT, SUCCESS, DISP, SANS, MONO

STEP_W, EXC_W = 300, 272

# Actor → (rail colour, label)
ACTORS = {
    "Orchestrator": "#3E5A78",
    "Runner": "#2F6F6A",
    "Agent": ACCENT,
    "Odoo": "#6B4E8C",
    "Human": SUCCESS,
    "Client": "#8A6D2B",
}


def _t(text, size, font=SANS, style="Regular", color=FG, w=None, name=None, lh=None, ls=None, case=None):
    return T(text, size, font=font, style=style, color=color, w=w, name=name, lh=lh, ls=ls, case=case)


def exception_main(owner, label, fill, stroke, ink):
    return Vt(
        H(R(8, 8, fill=stroke, radius=4, name="dot"), _t(label, 10, MONO, "Medium", ink, name="owner", case="upper", ls=4),
          gap=6, cross="center", name="head"),
        _t("code", 12, MONO, "Medium", FG, w=EXC_W - 24, name="code"),
        _t("Exception title", 14, SANS, "Medium", FG, w=EXC_W - 24, name="title", lh=19),
        _t("What it blocks · what it does not block", 12, SANS, "Regular", MUTED, w=EXC_W - 24, name="effect", lh=17),
        _t("src/…:0", 10, MONO, "Regular", MUTED, w=EXC_W - 24, name="source"),
        gap=5, pad=[10, 12, 12, 12], w=EXC_W, fill=fill, stroke=stroke, radius=6, name=f"Owner={owner}")


# A step reads in a fixed order; each section is labelled and hidden when empty.
STEP_SECTIONS = {"Show guidance": "Guidance section", "Show commands": "Commands section",
                 "Show exceptions": "Exceptions section"}


def section(label, slot, name):
    return Vt(_t(label, 10, MONO, "Medium", FG, name=f"{name} label", ls=8), slot, gap=8, pad=[10, 0, 0, 0],
              w=STEP_W - 24, stroke=BORDER, strokeSides=[1, 0, 0, 0], name=name)


def step_main(actor):
    rail = ACTORS[actor]
    return Vt(
        R(STEP_W, 4, fill=rail, name="rail"),
        Vt(
            _t(actor, 10, MONO, "Medium", rail, name="actor", case="upper", ls=6),
            _t("Step title", 18, DISP, "Regular", FG, w=STEP_W - 32, name="title", lh=23),
            _t("What happens here", 13, SANS, "Regular", MUTED, w=STEP_W - 32, name="detail", lh=19),
            _t("src/…:0", 10, MONO, "Regular", MUTED, w=STEP_W - 32, name="source"),
            section("LEARNS HOW FROM", Vt(name="Guided by", gap=6, w=STEP_W - 24), "Guidance section"),
            section("RUNS", Vt(name="Uses", gap=6, w=STEP_W - 24), "Commands section"),
            section("CAN RAISE", Vt(name="Raises", gap=8, w=STEP_W - 24), "Exceptions section"),
            gap=8, pad=[14, 12, 16, 16], w=STEP_W, name="body"),
        w=STEP_W, fill=SURF, stroke=BORDER, radius=6, clip=True, name=f"Actor={actor}")


# Tool effect → (rail colour, label)
EFFECTS = {
    "Read": ("#3E5A78", "reads · no mutation"),
    "Mutate": (ACCENT, "mutates Odoo"),
    "Complete": ("#255D34", "completes the job"),
    "Local": ("#625D56", "local files · no Odoo call"),
    "Escape": ("#1B150D", "escape hatch · raw RPC"),
}
TOOL_W = 340
SKILL_W = TOOL_W - 32


def tool_main(effect):
    rail, label = EFFECTS[effect]
    return Vt(
        H(_t("COMMAND", 10, MONO, "Medium", rail, name="kind", ls=6), _t(label, 10, MONO, "Regular", MUTED, name="effect"),
          gap=10, name="head"),
        _t("eisledger-odoo command", 15, MONO, "Medium", FG, w=TOOL_W - 32, name="command", lh=20),
        _t("What it does", 13, SANS, "Regular", FG, w=TOOL_W - 32, name="purpose", lh=19),
        _t("src/…:0", 10, MONO, "Regular", MUTED, w=TOOL_W - 32, name="source"),
        Vt(name="Skill", gap=8, w=TOOL_W - 32),
        Vt(name="Raises", gap=8, w=TOOL_W - 32),
        gap=8, pad=[14, 16, 16, 16], w=TOOL_W, fill=SURF, stroke=rail, sw=1.5, radius=8, name=f"Effect={effect}")


def chip_main(effect):
    rail, _ = EFFECTS[effect]
    return H(R(3, 14, fill=rail, name="rail"), _t("command", 11, MONO, "Medium", FG, name="command"),
             gap=6, pad=[4, 8, 4, 6], cross="center", fill="#F3F1EC", stroke=BORDER, radius=4, name=f"Effect={effect}")


# Skill colours by name (odoo-accounting shares Odoo's purple); a new skill takes the next spare one.
def call_main(effect):
    """One call a step runs: its executable, then the command as the instructions phrase it."""
    rail, label = EFFECTS[effect]
    return H(R(3, 10, fill=rail, name="rail", sv="fill"),
             Vt(_t("eisledger-odoo", 9, MONO, "Medium", MUTED, name="executable", ls=4),
                _t("command --flag VALUE", 11, MONO, "Medium", FG, w=STEP_W - 24 - 32, name="command", lh=16),
                _t("taught at skills/…:0", 9, MONO, "Regular", MUTED, w=STEP_W - 24 - 32, name="source"),
                gap=3, name="text"),
             gap=8, pad=[7, 10, 8, 8], w=STEP_W - 24, fill="#F3F1EC", stroke=BORDER, radius=4, name=f"Effect={effect}")


SKILL_COLOURS = {"accounting-workbench": (SUCCESS, "#EEF4EF"), "odoo-accounting": ("#6B4E8C", "#F1ECF6"),
                 "luxembourg-accounting": ("#8A6D2B", "#F7F1E3"), "agent_context": ("#3E5A78", "#EAF0F5")}
SPARE_COLOURS = [("#2F6F6A", "#E8F2F1"), ("#7A4A6B", "#F4ECF1"), ("#5A6B2F", "#EFF2E6")]
MISSING = (ACCENT, "#F7ECE9")
SKILL_CARD_W = 640


def reference_main(skill, ink, fill):
    """A file of one skill, as cited by a tool. The header names the skill."""
    head = "§ NO SKILL" if skill == "Missing" else f"§ {skill}"
    return Vt(
        H(_t(head, 10, MONO, "Medium", ink, name="skill", ls=4), name="head"),
        _t("references/file.md", 12, MONO, "Medium", FG, w=SKILL_W - 24, name="path"),
        _t("What it teaches", 12, SANS, "Regular", MUTED, w=SKILL_W - 24, name="teaches", lh=17),
        _t("skills/…:0", 10, MONO, "Regular", MUTED, w=SKILL_W - 24, name="source"),
        gap=5, pad=[10, 12, 12, 12], w=SKILL_W, fill=fill, stroke=ink, radius=6, name=f"Skill={skill}")


def skill_card_main(skill, ink, fill):
    """A whole skill: its name and own description, its files, and the tools it teaches."""
    return Vt(
        R(SKILL_CARD_W, 6, fill=ink, name="rail"),
        Vt(
            _t("§ SKILL", 10, MONO, "Medium", ink, name="kind", ls=6),
            _t(skill, 24, DISP, "Regular", FG, w=SKILL_CARD_W - 40, name="name", lh=30),
            _t("Description", 13, SANS, "Regular", FG, w=SKILL_CARD_W - 40, name="description", lh=19),
            _t("skills/…:0", 10, MONO, "Regular", MUTED, w=SKILL_CARD_W - 40, name="source"),
            _t("COVERS", 10, MONO, "Medium", MUTED, name="covers label", ls=6),
            _t("eisledger-odoo: 0 of 0 commands", 12, MONO, "Medium", FG, w=SKILL_CARD_W - 40, name="covers", lh=18),
            _t("FILES", 10, MONO, "Medium", MUTED, name="files label", ls=6),
            _t("SKILL.md", 11, MONO, "Regular", FG, w=SKILL_CARD_W - 40, name="files", lh=18),
            _t("TEACHES COMMANDS", 10, MONO, "Medium", MUTED, name="tools label", ls=6),
            H(name="Tools", gap=6, wrap=True, cgap=6, w=SKILL_CARD_W - 40),
            gap=10, pad=[18, 20, 22, 20], w=SKILL_CARD_W, name="body"),
        w=SKILL_CARD_W, fill=fill, stroke=ink, radius=8, clip=True, name=f"Skill={skill}")


EXE_W = 560
EXE_KINDS = {"CLI": ("#1B150D", "EXECUTABLE · CLI"), "Runtime": (ACCENT, "AGENT RUNTIME")}


def executable_main(kind):
    """A program the agent can run: an Eisledger CLI, or the agent runtime itself."""
    ink, label = EXE_KINDS[kind]
    return Vt(
        R(EXE_W, 6, fill=ink, name="rail"),
        Vt(
            _t(label, 10, MONO, "Medium", ink, name="kind", ls=6),
            _t("executable", 26, MONO, "Medium", FG, w=EXE_W - 40, name="name"),
            _t("Description", 14, SANS, "Regular", FG, w=EXE_W - 40, name="description", lh=21),
            _t("Facts", 12, SANS, "Regular", MUTED, w=EXE_W - 40, name="facts", lh=19),
            _t("pyproject.toml:0", 10, MONO, "Regular", MUTED, w=EXE_W - 40, name="source"),
            H(name="Commands", gap=6, wrap=True, cgap=6, w=EXE_W - 40),
            gap=10, pad=[18, 20, 22, 20], w=EXE_W, name="body"),
        w=EXE_W, fill=SURF, stroke=ink, sw=1.5, radius=8, clip=True, name=f"Kind={kind}")


# How an instruction reaches the agent → (ink, fill, label)
DELIVERY = {
    "Startup": ("#1B150D", "#ECEBE8", "◆ STARTUP · always loaded"),
    "Prompt": ("#55602A", "#F1F3E6", "◆ PROMPT · always in the task"),
    "Tool output": ("#3E5A78", "#EAF0F5", "◆ TOOL OUTPUT · returned when called"),
    "On demand": ("#625D56", "#F6F5F1", "◇ ON DEMAND · read only if the agent looks"),
}


def instruction_main(delivery):
    """What tells the agent how to do a step, and how it gets there."""
    ink, fill, label = DELIVERY[delivery]
    return Vt(
        _t(label, 9, MONO, "Medium", ink, name="delivery", ls=4),
        _t("file or output", 12, MONO, "Medium", FG, w=STEP_W - 48, name="name"),
        _t("What it tells the agent", 12, SANS, "Regular", MUTED, w=STEP_W - 48, name="detail", lh=17),
        _t("src/…:0", 10, MONO, "Regular", MUTED, w=STEP_W - 48, name="source"),
        gap=4, pad=[8, 12, 10, 12], w=STEP_W - 24, fill=fill, stroke=ink, radius=6, name=f"Delivery={delivery}")


MODULE_W = 360
ORIGINS = {"Eisledger": (ACCENT, "#FFFFFE", "EISLEDGER MODULE"), "OCA": ("#3E5A78", "#F6F7F9", "OCA MODULE · VENDORED")}


def module_main(origin):
    """An Odoo addon under odoo_addons/: its manifest purpose and dependencies, and measured facts."""
    ink, fill, label = ORIGINS[origin]
    return Vt(
        R(MODULE_W, 4, fill=ink, name="rail"),
        Vt(_t(label, 9, MONO, "Medium", ink, name="origin", ls=6),
           _t("module_name", 15, MONO, "Medium", FG, w=MODULE_W - 32, name="name"),
           _t("Purpose", 13, SANS, "Regular", FG, w=MODULE_W - 32, name="purpose", lh=19),
           _t("depends: …", 11, MONO, "Regular", MUTED, w=MODULE_W - 32, name="depends", lh=16),
           _t("Facts", 12, SANS, "Regular", MUTED, w=MODULE_W - 32, name="facts", lh=18),
           _t("odoo_addons/…/__manifest__.py", 10, MONO, "Regular", MUTED, w=MODULE_W - 32, name="source"),
           gap=7, pad=[12, 16, 16, 16], w=MODULE_W, name="body"),
        w=MODULE_W, fill=fill, stroke=BORDER, radius=6, clip=True, name=f"Origin={origin}")


def arrow_main():
    return Vt(_t("label", 10, MONO, "Regular", MUTED, name="label", w=64),
              _t("⟶", 22, SANS, "Regular", FG, name="glyph"),
              gap=2, w=64, pad=[40, 0, 0, 0], cross="center", name="Arrow")


def flow_frame(name):
    """Auto-layout lane that receives Step and Arrow instances."""
    return H(gap=12, pad=32, fill=BG, stroke=BORDER, radius=8, name=name)


def heading(title, lede, w=1400):
    return Vt(_t(title, 40, DISP, "Regular", FG, w=w, lh=46, name="title"),
              _t(lede, 16, SANS, "Regular", MUTED, w=min(w, 900), lh=25, name="lede"),
              gap=10, w=w, name="heading")


def _find(node, name):
    if node.name == name:
        return node
    for c in node.children:
        f = _find(c, name)
        if f:
            return f
    return None


# ---- staged pipeline (to-be): Stage by Kind, Observation by Audience, Handoff between stages
STAGE_W, OBS_W = 380, 356
STAGE_KINDS = {
    "Ralph loop": ("#8A6420", "#FFFFFE", "RALPH LOOP · AI"),
    "Code": ("#3E5A78", "#FFFFFE", "CODE · NO MODEL"),
    "Code then Ralph loop": ("#2F6F6A", "#FFFFFE", "CODE, THEN RALPH LOOP"),
    "Odoo modules": ("#6B4E8C", "#FFFFFE", "ODOO MODULES · CODE ONLY"),
}
AUDIENCES = {
    "client": ("#8A6D2B", "#F7F1E3", "CLIENT · asked in the reply"),
    "reviewer": ("#3E5A78", "#EAF0F5", "REVIEWER · staff only"),
    "info": ("#625D56", "#F6F5F1", "INFO · summary line"),
}
STAGE_FIELDS = [("Reads", "reads", "READS"), ("Writes", "writes", "WRITES"), ("Done when", "done", "DONE WHEN")]


def stage_main(kind):
    """One stage of a job: what kind of actor runs it, its goal, its model, what it reads and writes, and when code
    considers it done. The Observes slot holds the observations it can write."""
    ink, fill, label = STAGE_KINDS[kind]
    w = STAGE_W - 32
    fields = [Vt(_t(head, 9, MONO, "Medium", MUTED, name=f"{layer} label", ls=6),
                 _t(head.lower(), 12, SANS, "Regular", FG, w=w, name=layer, lh=17), gap=3, w=w, name=f"{layer} field")
              for _, layer, head in STAGE_FIELDS]
    return Vt(
        R(STAGE_W, 6, fill=ink, name="rail"),
        Vt(
            H(_t(label, 10, MONO, "Medium", ink, name="kind", ls=6), name="head"),
            _t("STAGE 0", 11, MONO, "Medium", MUTED, name="number", ls=4),
            _t("Stage title", 22, DISP, "Regular", FG, w=w, name="title", lh=28),
            _t("Goal", 13, SANS, "Regular", FG, w=w, name="goal", lh=19),
            H(_t("MODEL", 9, MONO, "Medium", MUTED, name="model label", ls=6),
              _t("model", 12, MONO, "Medium", ink, name="model"), gap=8, cross="center", name="model row"),
            *fields,
            _t("src/…:0", 10, MONO, "Regular", MUTED, w=w, name="source"),
            Vt(_t("CAN OBSERVE", 10, MONO, "Medium", FG, name="observes label", ls=8),
               Vt(name="Observes", gap=8, w=STAGE_W - 24), gap=8, pad=[10, 0, 0, 0], w=STAGE_W - 24,
               stroke=BORDER, strokeSides=[1, 0, 0, 0], name="Observations section"),
            gap=10, pad=[14, 12, 16, 16], w=STAGE_W, name="body"),
        w=STAGE_W, fill=fill, stroke=ink, sw=1.5, radius=8, clip=True, name=f"Kind={kind}")


def observation_main(audience):
    """What a stage reports instead of raising an exception: who reads it, a code, the message, what it changes."""
    ink, fill, label = AUDIENCES[audience]
    w = OBS_W - 24
    return Vt(
        H(R(8, 8, fill=ink, radius=4, name="dot"), _t(label, 10, MONO, "Medium", ink, name="audience", ls=4),
          gap=6, cross="center", name="head"),
        _t("code", 12, MONO, "Medium", FG, w=w, name="code"),
        _t("Message", 13, SANS, "Regular", FG, w=w, name="message", lh=18),
        _t("What it changes", 11, SANS, "Regular", MUTED, w=w, name="effect", lh=16),
        _t("proposed", 10, MONO, "Regular", MUTED, w=w, name="source"),
        gap=5, pad=[10, 12, 12, 12], w=OBS_W, fill=fill, stroke=ink, radius=6, name=f"Audience={audience}")


def handoff_main():
    """What passes from one stage to the next: the state file it leaves on disk."""
    return Vt(T("state.json", 10, font=MONO, color=MUTED, name="label", w=104, align="center", lh=14),
              _t("⟶", 26, SANS, "Regular", FG, name="glyph"),
              gap=4, w=104, pad=[150, 0, 0, 0], cross="center", name="Handoff")
