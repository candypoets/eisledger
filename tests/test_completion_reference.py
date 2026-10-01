"""Packaging checks, not a claim of behavioral compliance by a live model."""
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'skills/odoo-accounting/references/completing-work.md'


def test_both_skills_route_to_the_same_completion_reference():
    for name in ('odoo-accounting', 'luxembourg-accounting'):
        skill = ROOT / 'skills' / name / 'SKILL.md'
        targets = re.findall(r'\[[^\]]+\]\(([^)]+)\)', skill.read_text())
        assert REFERENCE.resolve() in [(skill.parent / t).resolve() for t in targets]
    assert REFERENCE.is_file()


def test_workspace_instructions_use_image_absolute_reference():
    # AGENTS.md is copied into /workspace: relative source-tree links would break.
    policy = (ROOT / 'agent_context/AGENTS.md').read_text()
    targets = re.findall(r'\[[^\]]+\]\(([^)]+)\)', policy)
    image_path = '/opt/eisledger/' + str(REFERENCE.relative_to(ROOT))
    assert image_path in targets
    dockerfile = (ROOT / 'Dockerfile.agent').read_text()
    assert 'COPY skills ./skills' in dockerfile


def test_runtime_image_reference_targets_exist():
    policy = (ROOT / 'agent_context/AGENTS.md').read_text()
    targets = re.findall(r'\[[^\]]+\]\(([^)]+)\)', policy)
    for target in targets:
        if target.startswith('/opt/eisledger/'):
            assert (ROOT / target.removeprefix('/opt/eisledger/')).is_file(), target


def test_company_research_procedure_is_reachable_from_skill_and_runtime():
    reference = ROOT / 'skills/luxembourg-accounting/references/company-research.md'
    skill = ROOT / 'skills/luxembourg-accounting/SKILL.md'
    targets = re.findall(r'\[[^\]]+\]\(([^)]+)\)', skill.read_text())
    assert reference.resolve() in [(skill.parent / target).resolve() for target in targets]
    policy = (ROOT / 'agent_context/AGENTS.md').read_text()
    assert '/opt/eisledger/' + str(reference.relative_to(ROOT)) in policy
    assert reference.is_file()
