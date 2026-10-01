from eisledger.vault_ui import _render_contributors


def test_retired_contributor_controls_are_hidden_even_for_existing_grants():
    for payload in (None, {"schema_version": 1, "csrf_token": "synthetic",
                           "contributors": [{"email": "old@example.com", "state": "active"}]}):
        assert _render_contributors(payload) == ""
