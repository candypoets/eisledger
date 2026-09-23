import sqlite3
from campaign_failures import active_failed_ids


def test_only_a_later_successful_same_case_import_clears_active_failure():
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE domain_events (id,kind,bucket,case_id,parent_id,content)')
        db.execute("INSERT INTO domain_events VALUES ('bad','email.evidence_import','failed','mail1',null,'{\"error\":\"path\"}')")
        assert active_failed_ids(db)=={'bad'}
        db.execute("INSERT INTO domain_events VALUES ('other','email.evidence_import','finalized','mail2',null,'{\"error\":null}')")
        assert active_failed_ids(db)=={'bad'}
        db.execute("INSERT INTO domain_events VALUES ('fixed','email.evidence_import','finalized','mail1',null,'{\"error\":null}')")
        assert active_failed_ids(db)==set()
        db.execute("INSERT INTO domain_events VALUES ('again','email.evidence_import','failed','mail1',null,'{\"error\":\"broken\"}')")
        assert active_failed_ids(db)=={'bad','again'}
        assert db.execute("SELECT bucket FROM domain_events WHERE id='bad'").fetchone()[0]=='failed'


def test_verified_new_classification_supersedes_old_extraction_review_without_erasing_it():
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE domain_events (id,kind,bucket,case_id,parent_id,content)')
        db.execute("INSERT INTO domain_events VALUES ('old-class','document.classified','finalized','doc1',null,'{\"classification\":{\"reason\":\"extraction_requires_review\"}}')")
        db.execute("INSERT INTO domain_events VALUES ('old-review','document.review_required','failed','doc1','old-class','{}')")
        assert active_failed_ids(db)=={'old-review'}
        db.execute("INSERT INTO domain_events VALUES ('new-class','document.classified','finalized','doc1',null,'{\"classification\":{\"reason\":null}}')")
        assert active_failed_ids(db)==set()
        assert db.execute("SELECT bucket FROM domain_events WHERE id='old-review'").fetchone()[0]=='failed'
