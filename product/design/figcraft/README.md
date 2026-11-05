# Ledger vault design — FigCraft generators

Python that writes the "Eisledger vault" FigCraft document. Pages follow the primary
navigation — Overview, Documents, Accounting, Review, Settings — then Design system and two
wired prototypes (P1 desktop, P2 mobile). On each route page, every sub-route, detail view or
state is a named section holding its desktop and mobile frames. Columns are areas (e.g. Bank,
Books, TVA, Payroll, Year-end on Accounting); each column reads top to bottom from list to
detail to states. The layout lives in `SECTIONS` in `build_proto.py`, which asserts that every
screen is placed exactly once.
Design rules come from the Eisledger `DESIGN.md`; product scope from
[LEDGER_V3_DESIGN_BRIEF.md](../../LEDGER_V3_DESIGN_BRIEF.md).

| File | Contents |
|---|---|
| `fc.py` | Minimal `.figcraft` writer (frames, auto layout, text, rectangles) |
| `vault.py` | Tokens, fonts (Charter / Inter / JetBrains Mono), shared components, nav links |
| `vault_screens.py`, `screens2.py`, `screens3.py` | Screen functions; `screens2.SCREENS` and `screens3.NEW` register pages |
| `build_proto.py` | Builds the route pages (two passes: measure frame heights, then stack sections), the prototype pages with interactions and flows, and checks reachability |
| `export_all.py` | PNG export of every page |

```sh
python3 build_proto.py   # writes proto.figcraft (+ intermediate files) in the current directory
python3 export_all.py    # optional: shots/*.png
```

Run from a scratch directory (copy the scripts) so build outputs stay out of git.
Requires `figcraft-cli` at `/root/figcraft-host/vendor/figcraft-cli`, Charter TTF and
JetBrains Mono installed for rendering. Import the result into the existing
"Eisledger vault" project with `file.import` rather than creating a new project.

The review/purchase screens still show the earlier per-quote review model; update
them to the per-period service packages in the brief before relying on them.

## Architecture document

Designing changes: see [AS_IS_TO_BE.md](AS_IS_TO_BE.md) (as-is generated from code, to-be
edited, the difference is the work).

`build_arch.py` writes "Eisledger architecture":
- Components: Exception (by Owner), Step (by Actor; slots Guided by, Uses, Raises), Instruction
  (by Delivery), Executable
  (CLI or Runtime; slot Commands), Command (by Effect; slots Skill and Raises), Command
  chip, Skill reference (by Skill, or Missing), Skill (by Skill; slot Tools), Arrow. Below them, an
  Exception lifecycle panel: what an exception is, where it is stored, what each owner leads
  to, and what it cannot do.
- Agent flow: email → finished job, `finish`, PCN and tax grids, and the `inspect` account,
  tax and counterparty flow; steps marked ↘ click through to their detail flow. Each step reads top to
  bottom: who acts and what happens, then Learns how from (instructions), Runs (calls)
  and Can raise (exceptions), each section hidden when empty; a reading key heads the page.
  The Learns how from section shows the instructions behind the step and how they reach the agent: at startup
  (AGENTS.md), in the prompt (job prompt, embedded workbench skill), in tool output, or on
  demand. The sizes of AGENTS.md and the embedded skill are measured against their budgets.
- Tools: the three programs the agent runs (`eisledger-odoo`, `eisledger-company`, the
  `codex exec` runtime and its container limits), then every command grouped by family
  with the skill files that teach it; each reference names its skill.
- Skills: one column per skill directory plus `agent_context`. On top, the skill card: its own
  frontmatter name and description, how many of each executable's commands it covers, its
  files with how many commands each teaches and how many diagram steps cite it, and the
  commands it teaches. Below, every file of the skill in full (SKILL.md first), read from the
  repository at build time and rendered by `arch_markdown.py`.
- Odoo: how Luxembourg's PCN meets Odoo accounts (standard `l10n_lu` versus Eisledger's
  additions, with a labelled assessment), every addon under `odoo_addons/` as a Module card
  (manifest purpose and dependencies; measured code, tests, core models extended, raw SQL,
  `sudo`), and the local patch to the vendored OCA bank reconciliation. Built by `arch_odoo.py`;
  standard Odoo facts are read from the Odoo docker image and cached as `odoo-image-facts.json`
  in the build directory.
- Exception catalog: every exception, grouped by owner.

Content lives in `arch_content.py`, the visual kit in `arch_kit.py`.

Every step and exception cites a source as `(path, anchor)`; the build resolves it to the
current `path:line` and stops when an anchor disappears. An exception's code must be a
literal from its cited file, so the diagram cannot show identifiers the code does not have.
A call under Runs names its executable and the command with the flags the
instructions give, plus where they teach it; every flag must be defined in that executable's
parser. A tool's purpose is its own `--help` string; every subcommand must have a Tool card; a tool
shown without a skill fails the build if any skill or agent_context file invokes it.
The build drives `figcraft-cli mcp` over stdio because instance ids are only known as each
instance is created.

```sh
python3 /path/to/product/design/figcraft/build_arch.py   # from a scratch directory: arch.figcraft
```

### Staged pipeline (to-be)

`build_pipeline.py` writes `pipeline.figcraft`: the to-be job design agreed on 16 Oct 2026
(stages 0–5, each AI stage a Ralph loop, stage reports instead of exceptions). Content lives
in `pipeline_content.py`; the Stage (by Kind), Observation (by Audience) and Handoff mains are
in `arch_kit.py`. It is a proposal page, published only to the dev file "Eisledger
architecture · dev": import it, move the three component sets to dev's Components page, delete
the imported Components page. References to existing code are `(path, anchor)` pairs resolved
at build time, and an observation code that exists today must be a literal of its cited file;
everything new is marked as proposed.

```sh
python3 /path/to/product/design/figcraft/build_pipeline.py   # from a scratch directory: pipeline.figcraft
```
