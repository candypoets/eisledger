"""Reuse immutable operator guidance without another model/tool round trip."""
import hashlib
from pathlib import Path

PROJECT_DOC_BYTES = 65536
SKILL_BYTES = 8192


def prepared_guidance(policy_path, skill_path):
    """Whole trusted files only; missing/oversized guidance keeps ordinary reads.

    Codex loads the copied workspace AGENTS.md at startup. The runner explicitly
    configures its document budget; only the skill is embedded in the task.
    No accounting source, tenant-writable evidence or model decision enters here.
    """
    try:
        policy_path, skill_path = Path(policy_path), Path(skill_path)
        if policy_path.is_symlink() or skill_path.is_symlink():
            return None
        with policy_path.open('rb') as stream:
            policy = stream.read(PROJECT_DOC_BYTES + 1)
        with skill_path.open('rb') as stream:
            skill = stream.read(SKILL_BYTES + 1)
        if not policy or len(policy) > PROJECT_DOC_BYTES or not skill or len(skill) > SKILL_BYTES:
            return None
        policy.decode('utf-8')
        skill_text = skill.decode('utf-8')
    except (OSError, UnicodeError):
        return None
    return {
        'policy': {'path': '/workspace/AGENTS.md', 'sha256': hashlib.sha256(policy).hexdigest(),
                   'bytes': len(policy), 'delivery': 'Codex project instructions at startup',
                   'project_doc_max_bytes': PROJECT_DOC_BYTES},
        'skill': {'path': str(skill_path), 'sha256': hashlib.sha256(skill).hexdigest(),
                  'bytes': len(skill), 'text': skill_text},
    }
