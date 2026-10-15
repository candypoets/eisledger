# As-is and to-be: designing changes in FigCraft

Status: 15 Oct 2026. The workflow below is agreed. The to-be profile exists: the FigCraft
file **"Eisledger architecture · dev"** on the FigCraft server, branched from the as-is file
"Eisledger architecture" at 15:29. The diff tool (`arch_diff.py`) is not built yet.

## The idea

"Eisledger architecture" describes the agentic accounting framework as the code runs it
today. We keep two profiles of that document:

| Profile | What it shows | Who writes it |
|---|---|---|
| **As-is** | The framework as the code implements it now | Only `build_arch.py`, from the repository. Never edited by hand. |
| **To-be** | The framework as we want it | People and agents, by editing the design |

The difference between the two is the work to do. After the code changes, rebuild as-is
and diff again: what remains is what is not done yet. An empty diff means the code matches
the design.

## Rules

1. **As-is is generated only.** Its content comes from the code through anchors
   (`path` + a literal from that file), so it cannot drift. A hand edit would be
   overwritten at the next build and would break the comparison.
2. **Design changes go on to-be.** Start to-be from the current as-is, then edit it.
3. **Edit through components.** Change a card's properties or variant, add or remove
   cards in a slot, add, remove or reorder steps. The diff reads components; free shapes,
   loose text and styling are not part of the model and are ignored.
4. **Keep names unique where they are keys.** Two steps in one flow must not share a
   title; two exceptions in one step must not share a code (see *Keys* below).
5. **Code stays the source of truth.** To-be is a proposal. Nothing reaches the as-is
   profile except through a code change and a rebuild.

## Why not FigCraft's own branch diff

FigCraft has branches (`branch.create`, `branch.review`, `branch.merge`). `branch.review`
returns a property-level diff, tested headlessly on 15 Oct 2026, for example
`component Owner=internal_helper → Owner=client`. It has two limits for this workflow:

- **It compares layer IDs.** The as-is document is rebuilt and re-imported, which gives
  every layer a new ID; after a rebuild a branch would see everything as removed and
  re-added.
- **It is noisy and has no context.** Next to the real change it lists every side effect
  (fills, widths, the text layers inside a card), and names layers by ID rather than by
  meaning.

So the diff compares **meaning, not layers**. FigCraft branches can still be used to
let people review a to-be edit in the app.

## The model

`arch_diff.py` reads a `.figcraft` file and extracts a model from component instances
only: their main component, variant and text properties, and the instances in their slots.

| Object | Key | Compared fields |
|---|---|---|
| Flow | flow title | order of steps |
| Step | flow + step title | actor (variant), detail, source |
| Instruction (Learns how from) | step + name | delivery (variant), detail, source |
| Call (Runs) | step + executable + command name | the full call (flags), source |
| Exception (Can raise) | step or command + code | owner (variant), title, effect, source |
| Executable | name | kind, description, facts |
| Command | executable + name | effect (variant), purpose, skills, exceptions |
| Skill | name | description, files, commands it teaches |

A changed key reads as one removal and one addition; that is intended (renaming a step is
a real change). A change of position is reported as a move.

## The diff

`python3 arch_diff.py AS_IS.figcraft TO_BE.figcraft` prints one entry per difference
(illustrative output; the first entry is the change tested on a scratch branch):

```text
changed  exception page_limit_exceeded  (flow "From an email to a finished job" › step "Extract documents")
         owner: internal_helper → client
         title: "Partial or unreadable extraction" → "Ask the client for a readable copy"
         code location: src/eisledger/document_extract.py:222
added    call eisledger-odoo › inspect --candidates purchase|sale --vat-check ID
         (flow "inspect" › step "Identify the counterparty and VAT ID")
         code location: none (new; no flag --vat-check in eisledger-odoo)
removed  instruction knowledge bookkeeping  (flow "main" › step "Classify and record in Odoo")
         code location: skills/luxembourg-accounting/SKILL.md:29
```

Each entry carries the card's **code location**: the `Source` of the as-is card for a
change or removal, which is where the work starts. New cards have no location yet; the
diff says what is missing instead (for a call, which flag or command does not exist).

## Turning the diff into work

1. Read each entry as a task: *make the code do what to-be shows*. Changed exception owner →
   change who handles it; added call → the command or flag must exist and a skill must teach
   it; removed instruction → delete or move that guidance.
2. Change the code and the skills. Update `arch_content.py` where the content is
   hand-written (descriptions, anchors) so the next build describes the new code.
3. Rebuild as-is (`build_arch.py`), then diff as-is against to-be again. Done entries
   disappear; the rest is the remaining work.
4. When a change lands, nothing is merged back by hand: the rebuilt as-is already shows it.
   Restart to-be from the new as-is when the remaining diff is empty or no longer useful.

## Open points

- **Notes on to-be.** Design intent that is not a component change (for example "decide who
  owns professional_review") needs a place. Proposal: a Note component, extracted as a
  diff entry of its own.
- **Diagram-only groups.** The "Raised by Odoo" and "Orchestrator hold" exception groups are
  not real owner values; a to-be change from or to them must be read as a design question,
  not a field change.
- **Publishing to-be.** FigCraft branches stay in the session that created them and are not
  synced to the server, so to-be is published as its own server file ("Eisledger
  architecture · dev"). Its link to the as-is file is by meaning only, which is all the diff
  needs. Decide where the as-is base it started from is kept durably, for a three-way view
  (design changes versus code changes since branching).
