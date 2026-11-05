"""Staged accounting pipeline (design: FigCraft page "Staged pipeline · proposal").

One fixed prd.json per mail; a plain code loop runs each story. Code stories
call Odoo; model stories run in fresh Codex sessions. A story passes only when
code (check) says so, never on the model's word. Selected with
EISLEDGER_PIPELINE=staged; the single-session runner stays the default until
the staged pipeline has been replay-tested.
"""
