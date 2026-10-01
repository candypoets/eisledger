"""Operator-owned test profile selection, outside mail/job/workspace inputs."""
import json
import os
from pathlib import Path
import re
import stat

from .agent_runner import codex_execution_profile


def profile_for_job(job_path):
    default = codex_execution_profile()
    configured = os.getenv('EISLEDGER_ACCEPTANCE_PROFILE_ROOT')
    if not configured:
        return default
    if os.getenv('EISLEDGER_SIMULATION_MODE') != '1' or os.getenv('EISLEDGER_MAIL_MODE') != 'mock':
        raise ValueError('Per-job profiles require the mock-mail simulation deployment')
    root = Path(configured)
    if not root.is_absolute() or root.is_symlink():
        raise ValueError('Profile registry must be an absolute operator-controlled directory')
    job = json.loads(Path(job_path).read_text())
    tenant = job['tenant']
    identifier = tenant['id']
    if not re.fullmatch(r'tnt_[a-f0-9]{20}', identifier):
        raise ValueError('Invalid profile tenant identity')
    path = root / (identifier + '.json')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return default
    with os.fdopen(fd) as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > 4096:
            raise ValueError('Profile must be a private regular operator file')
        selection = json.load(source)
    if (set(selection) != {'tenant_id', 'database', 'message_id', 'model', 'effort'} or
            tenant.get('simulation_mode') is not True or selection['tenant_id'] != identifier or
            selection['database'] != 'acct_' + identifier or
            selection['database'] != tenant.get('odoo_database') or
            selection['message_id'] != job['message']['external_message_id']):
        raise ValueError('Operator profile does not match this simulation tenant and message')
    result = selection['model'], selection['effort']
    if result not in {('gpt-5.6-luna', 'low'), ('gpt-5.6-luna', 'max'), ('gpt-5.6-sol', 'low')}:
        raise ValueError('Unsupported acceptance profile')
    return result
