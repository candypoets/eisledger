from pathlib import Path
import subprocess


def test_bootstrap_supplies_addon_precedence_before_shell_discovery():
    root = Path(__file__).resolve().parents[1]
    path = root / 'docker/odoo-bootstrap/entrypoint.sh'
    subprocess.run(['sh', '-n', str(path)], check=True)
    block = path.read_text().split('odoo_shell() {', 1)[1].split('\n}', 1)[0]
    command = block.split('printf', 1)[1].replace('\\\n', ' ')
    assert command.index('--addons-path=/opt/eisledger-addons,') < command.index(' shell ')


def test_bootstrap_emits_bounded_stage_markers():
    root = Path(__file__).resolve().parents[1]
    script = (root / 'docker/odoo-bootstrap/entrypoint.sh').read_text()
    assert 'EISLEDGER_BOOTSTRAP_STAGE=%s' in script
    for stage in ('database_check', 'accounting_modules', 'agent_user',
                  'allocator_configuration', 'complete'):
        assert f'stage {stage}' in script


def test_bootstrap_diagnostic_redacts_credentials():
    from eisledger.odoo import sanitized_bootstrap_diagnostic
    stage, text = sanitized_bootstrap_diagnostic(
        b'EISLEDGER_BOOTSTRAP_STAGE=agent_user\npassword=hunter2 token: abc123\nboom')
    assert stage == 'agent_user'
    assert 'hunter2' not in text and 'abc123' not in text
    assert '<redacted>' in text
