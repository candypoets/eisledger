from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _service_block(compose: str, service: str, next_service: str) -> str:
    start = compose.index(f"  {service}:\n")
    end = compose.index(f"\n  {next_service}:\n", start)
    return compose[start:end]


def test_orchestrator_can_publish_live_odoo_vault_projection() -> None:
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    orchestrator = _service_block(compose, "orchestrator", "agent-image")

    assert "EISLEDGER_ODOO_PROVISIONER" in orchestrator
    assert "EISLEDGER_VAULT_BASE_URL" in orchestrator
    assert "    networks:\n      - default\n" in orchestrator
    assert "      - odoo-api\n" in orchestrator
    assert "  odoo-api:\n    external: true\n" in compose
    assert "name: ${EISLEDGER_ODOO_API_NETWORK:-eisledger-odoo-api}" in compose
