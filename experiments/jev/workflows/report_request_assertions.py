"""Fixture intent assertions; these expectations are never supplied to handlers."""

def missing_requested_reports(events, required):
    requested = {
        event.get('content', {}).get('request', {}).get('kind')
        for event in events if event.get('kind') == 'vault.scope_requested'
    }
    return sorted(set(required) - requested)
