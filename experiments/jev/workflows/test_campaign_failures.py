import sqlite3
from campaign_failures import active_failed_ids


def test_only_a_later_successful_same_case_import_clears_active_failure():
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE domain_events (id,kind,bucket,case_id,content)')
        db.execute("INSERT INTO domain_events VALUES ('bad','email.evidence_import','failed','mail1','{\"error\":\"path\"}')")
        assert active_failed_ids(db)=={'bad'}
        db.execute("INSERT INTO domain_events VALUES ('other','email.evidence_import','finalized','mail2','{\"error\":null}')")
        assert active_failed_ids(db)=={'bad'}
        db.execute("INSERT INTO domain_events VALUES ('fixed','email.evidence_import','finalized','mail1','{\"error\":null}')")
        assert active_failed_ids(db)==set()
        db.execute("INSERT INTO domain_events VALUES ('again','email.evidence_import','failed','mail1','{\"error\":\"broken\"}')")
        assert active_failed_ids(db)=={'bad','again'}
        assert db.execute("SELECT bucket FROM domain_events WHERE id='bad'").fetchone()[0]=='failed'
