import hashlib
from datetime import datetime

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestAuthorityEvidence(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.employee = self.env["hr.employee"].create(
            {"name": "Evidence Employee", "company_id": self.company.id}
        )

    @staticmethod
    def _sha(value):
        return hashlib.sha256(value).hexdigest()

    def _payload(self, suffix="notice", **overrides):
        payload = {
            "name": "Synthetic CCSS notice",
            "company_id": self.company.id,
            "authority": "ccss",
            "document_type": "contribution_notice",
            "accounting_domain": "payroll_social",
            "source_message_id": "<authority-evidence@example.invalid>",
            "archive_path": "archive/correspondence/2026/%s.pdf" % suffix,
            "source_sha256": self._sha(("source:" + suffix).encode()),
            "source_filename": "%s.pdf" % suffix,
            "source_mimetype": "application/pdf",
            "received_at": "2026-09-04 09:00:00",
            "issued_date": "2026-09-01",
            "effective_from": "2026-09-01",
            "authority_reference": "CCSS-SYNTHETIC-1",
            "parser_name": "synthetic-test-parser",
            "parser_version": "1",
        }
        payload.update(overrides)
        return payload

    def test_rpc_ingestion_is_idempotent_by_archived_source(self):
        model = self.env["eisledger.authority.document"]
        payload = self._payload()
        document_id = model.ingest_document(payload)
        self.assertIsInstance(document_id, int)
        self.assertEqual(model.ingest_document(dict(payload)), document_id)

        document = model.browse(document_id)
        self.assertEqual(document.state, "draft")
        self.assertEqual(document.source_sha256, payload["source_sha256"])
        self.assertRegex(document.source_key, r"^email:[a-f0-9]{64}$")

        conflicting = dict(payload, source_sha256="f" * 64)
        with self.assertRaises(ValidationError):
            model.ingest_document(conflicting)

    def test_ingest_title_defaults_only_to_original_filename(self):
        model = self.env["eisledger.authority.document"]
        payload = self._payload()
        payload.pop("name")
        identity = model.ingest_document(payload)
        self.assertNotIn("name", payload)  # Do not mutate the caller's payload.
        self.assertEqual(model.browse(identity).name, payload["source_filename"])
        self.assertEqual(model.ingest_document(payload), identity)
        explicit = self._payload("explicit", name="Original descriptive title")
        self.assertEqual(model.browse(model.ingest_document(explicit)).name, explicit["name"])

    def test_mail_timestamp_normalizes_to_utc_and_retries_exactly(self):
        model = self.env["eisledger.authority.document"]
        payload = self._payload(received_at="2026-09-04T01:15:00.123456+02:00")
        identity = model.ingest_document(payload)
        self.assertEqual(model.browse(identity).received_at, datetime(2026, 9, 3, 23, 15))
        for equivalent in ("2026-09-03T23:15:00Z", "2026-09-03 23:15:00",
                           "2026-09-03T18:15:00-05:00"):
            self.assertEqual(model.ingest_document(dict(payload, received_at=equivalent)), identity)
        with self.assertRaises(ValidationError):
            model.ingest_document(dict(payload, received_at="2026-09-04T01:15:00Z"))

    def test_invalid_mail_timestamp_does_not_create_projection(self):
        model = self.env["eisledger.authority.document"]
        before = model.search_count([])
        for invalid in ("not-a-date", "2026-09-04T09:00:00+99:00", {}, True):
            with self.assertRaises(ValidationError):
                model.ingest_document(self._payload(received_at=invalid))
        self.assertEqual(model.search_count([]), before)

    def test_atomic_application_requires_existing_targets(self):
        model = self.env["eisledger.authority.document"]
        document = model.browse(model.ingest_document(self._payload()))
        for ids in ([], [True], [-1], [2147483647], "1"):
            with self.assertRaises(ValidationError):
                document.record_and_apply("res.partner", {"name": "Synthetic"}, ids)
            self.assertEqual(document.state, "draft")
        result = document.record_and_apply("res.partner", {"name": "Synthetic application"})
        self.assertEqual(result["operation"], "create")
        self.assertEqual(result["evidence_ids"], document.ids)
        self.assertEqual(result["model"], "res.partner")
        self.assertEqual(self.env[result["model"]].browse(result["ids"]).name,
                         "Synthetic application")
        self.assertEqual(document.state, "recorded")
        with self.assertRaises(UserError):
            document.write({"document_type": "different"})

    def test_atomic_application_does_not_elevate_consumer_access(self):
        model = self.env["eisledger.authority.document"]
        document = model.browse(model.ingest_document(self._payload()))
        user = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Evidence ordinary user", "login": "evidence-atomic-user",
            "company_id": self.company.id, "company_ids": [(6, 0, self.company.ids)],
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        # Catch without a surrounding test savepoint: the helper itself must undo
        # action_record, including its immutable digest and mail tracking changes.
        try:
            document.with_user(user).record_and_apply("ir.config_parameter", {
                "key": "eisledger.synthetic.atomic_acl", "value": "synthetic",
            })
        except AccessError:
            pass
        else:
            self.fail("Ordinary consumer ACL must remain effective")
        self.assertEqual(document.state, "draft")
        self.assertFalse(document.recorded_at)
        self.assertFalse(self.env["ir.config_parameter"].search([
            ("key", "=", "eisledger.synthetic.atomic_acl")]))
        document.write({"classification_notes": "Draft remains editable after refusal"})

    def test_rpc_ingestion_compares_complete_canonical_projection(self):
        model = self.env["eisledger.authority.document"]
        second_employee = self.env["hr.employee"].create(
            {"name": "Second Evidence Employee", "company_id": self.company.id}
        )
        third_employee = self.env["hr.employee"].create(
            {"name": "Third Evidence Employee", "company_id": self.company.id}
        )
        payload = self._payload(
            employee_ids=[second_employee.id, self.employee.id, second_employee.id],
            classification_notes="Classified from the scanned authority letter.",
            facts=[
                {
                    "employee_id": self.employee.id,
                    "fact_key": "rate.employee",
                    "value_type": "decimal",
                    "value_decimal": "01.4000",
                    "unit": "percent",
                    "valid_from": "2026-09-01",
                    "source_locator": "page 1",
                },
                {
                    "employee_id": second_employee.id,
                    "fact_key": "parameters.social",
                    "value_type": "json",
                    "value_json": '{"z": 1, "a": [true]}',
                    "source_locator": "page 2",
                },
            ],
        )
        document_id = model.ingest_document(payload)

        canonical_retry = dict(payload)
        canonical_retry["employee_ids"] = [self.employee.id, second_employee.id]
        canonical_retry["facts"] = list(reversed(payload["facts"]))
        canonical_retry["facts"][0] = dict(
            canonical_retry["facts"][0],
            value_json=' { "a" : [ true ], "z" : 1 } ',
        )
        canonical_retry["facts"][1] = dict(
            canonical_retry["facts"][1], value_decimal="1.4"
        )
        self.assertEqual(model.ingest_document(canonical_retry), document_id)

        divergent_payloads = [
            dict(payload, name="Another classified notice"),
            dict(payload, issued_date="2026-09-02"),
            dict(payload, classification_notes="A different classification."),
            dict(
                payload,
                employee_ids=[self.employee.id, second_employee.id, third_employee.id],
            ),
            dict(payload, source_filename="different.pdf"),
            dict(payload, facts=[]),
            dict(
                payload,
                facts=[
                    dict(payload["facts"][0], value_decimal="1.5"),
                    payload["facts"][1],
                ],
            ),
            dict(
                payload,
                facts=[
                    dict(payload["facts"][0], extraction_notes="Different extraction."),
                    payload["facts"][1],
                ],
            ),
        ]
        for divergent in divergent_payloads:
            with self.subTest(divergent=divergent):
                with self.assertRaises(ValidationError):
                    model.ingest_document(divergent)

    def test_exact_ingest_and_record_retry_after_recording_is_idempotent(self):
        model = self.env["eisledger.authority.document"]
        payload = self._payload(
            employee_ids=[],
            facts=[
                {
                    "employee_id": self.employee.id,
                    "fact_key": "affiliation.confirmed",
                    "value_type": "boolean",
                    "value_boolean": True,
                }
            ],
        )
        document_id = model.ingest_document(payload)
        document = model.browse(document_id)
        document.action_record()
        first_digest = document.document_digest
        first_recorded_at = document.recorded_at

        self.assertEqual(model.ingest_document(dict(payload)), document_id)
        self.assertTrue(document.action_record())
        self.assertEqual(document.document_digest, first_digest)
        self.assertEqual(document.recorded_at, first_recorded_at)
        self.assertEqual(document.employee_ids, self.employee)

    def test_retry_rejects_draft_facts_changed_after_ingestion(self):
        model = self.env["eisledger.authority.document"]
        payload = self._payload(
            facts=[
                {
                    "fact_key": "notice.reference",
                    "value_type": "reference",
                    "value_reference": "INITIAL",
                }
            ]
        )
        document = model.browse(model.ingest_document(payload))
        document.fact_ids.write({"value_reference": "CORRECTED-IN-DRAFT"})

        with self.assertRaises(ValidationError):
            model.ingest_document(payload)

    def test_rpc_ingestion_requires_email_received_timestamp(self):
        payload = self._payload()
        payload.pop("received_at")
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.document"].ingest_document(payload)
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.document"].ingest_document(
                self._payload(received_at=None)
            )
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.document"].ingest_document(
                self._payload(facts=None)
            )

    def test_projection_requires_safe_email_archive_identity(self):
        model = self.env["eisledger.authority.document"]
        with self.assertRaises(ValidationError):
            model.create(self._payload(source_message_id=""))
        with self.assertRaises(ValidationError):
            model.create(self._payload(archive_path="../outside.pdf"))
        with self.assertRaises(ValidationError):
            model.create(self._payload(archive_path="inbox/not-archived.pdf"))
        with self.assertRaises(ValidationError):
            model.create(self._payload(source_sha256="ABC"))
        with self.assertRaises(ValidationError):
            model.create(self._payload(document_type="Tax Card"))
        with self.assertRaises(ValidationError):
            model.create(self._payload(source_filename="subdirectory/notice.pdf"))
        with self.assertRaises(ValidationError):
            model.create(self._payload(source_mimetype="not a mimetype"))
        with self.assertRaises(UserError):
            model.with_context(authority_evidence_internal=True).create(
                dict(self._payload(), state="recorded")
            )
        with self.assertRaises(UserError):
            model.create(dict(self._payload(), source_key="caller-controlled"))

    def test_typed_facts_are_canonical_and_recorded_evidence_is_locked(self):
        document = self.env["eisledger.authority.document"].create(self._payload())
        fact = self.env["eisledger.authority.fact"].create(
            {
                "document_id": document.id,
                "employee_id": self.employee.id,
                "fact_key": "social.contribution_parameters",
                "value_type": "json",
                "value_json": '{"z": 1, "a": [true]}',
                "valid_from": "2026-09-01",
                "source_locator": "page 1, table 2",
            }
        )
        self.assertEqual(
            fact.canonical_value_json,
            '{"type":"json","value":{"a":[true],"z":1}}',
        )
        self.assertEqual(len(fact.fact_digest), 64)
        first_fact_digest = fact.fact_digest
        fact.write({"extraction_notes": "Parser found the value in a merged table cell."})
        self.assertNotEqual(fact.fact_digest, first_fact_digest)

        document.action_record()
        self.assertEqual(document.state, "recorded")
        self.assertEqual(document.employee_ids, self.employee)
        self.assertEqual(len(document.document_digest), 64)
        self.assertTrue(document.recorded_at)
        self.assertEqual(document.recorded_by_id, self.env.user)
        first_recorded_at = document.recorded_at
        first_document_digest = document.document_digest
        self.assertTrue(document.action_record())
        self.assertEqual(document.recorded_at, first_recorded_at)
        self.assertEqual(document.document_digest, first_document_digest)

        with self.assertRaises(UserError):
            document.with_context(authority_evidence_internal=True).write(
                {"authority_reference": "tampered"}
            )
        with self.assertRaises(UserError):
            document.with_context(authority_evidence_internal=True).unlink()
        with self.assertRaises(UserError):
            fact.with_context(authority_evidence_internal=True).write(
                {"value_json": '{"a": false}'}
            )
        with self.assertRaises(UserError):
            fact.with_context(authority_evidence_internal=True).unlink()
        with self.assertRaises(UserError):
            self.env["eisledger.authority.fact"].with_context(
                authority_evidence_internal=True
            ).create(
                {
                    "document_id": document.id,
                    "fact_key": "late.fact",
                    "value_type": "boolean",
                    "value_boolean": True,
                }
            )
        with self.assertRaises(UserError):
            self.employee.with_context(authority_evidence_internal=True).unlink()

    def test_json_and_exact_decimal_validation(self):
        document = self.env["eisledger.authority.document"].create(self._payload())
        fact_model = self.env["eisledger.authority.fact"]
        decimal_fact = fact_model.create(
            {
                "document_id": document.id,
                "fact_key": "rate.employee",
                "value_type": "decimal",
                "value_decimal": "01.4000",
                "unit": "percent",
            }
        )
        self.assertEqual(
            decimal_fact.canonical_value_json,
            '{"type":"decimal","value":"1.4"}',
        )
        with self.assertRaises(ValidationError):
            fact_model.create(
                {
                    "document_id": document.id,
                    "fact_key": "invalid.json",
                    "value_type": "json",
                    "value_json": '{"duplicate": 1, "duplicate": 2}',
                }
            )
        with self.assertRaises(ValidationError):
            decimal_fact.write({"value_text": "wrong typed field"})
        with self.assertRaises(ValidationError):
            fact_model.create(
                {
                    "document_id": document.id,
                    "fact_key": "omitted.boolean",
                    "value_type": "boolean",
                }
            )

    def test_correction_is_a_new_linked_record(self):
        original = self.env["eisledger.authority.document"].create(
            self._payload("original")
        )
        original.action_record()
        mismatch_target = self.env["eisledger.authority.document"].create(
            self._payload(
                "mismatch-target",
                source_message_id="<mismatch-target@example.invalid>",
            )
        )
        mismatch_target.action_record()
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.document"].create(
                self._payload(
                    "wrong-authority-correction",
                    source_message_id="<wrong-authority@example.invalid>",
                    authority="acd",
                    supersedes_id=mismatch_target.id,
                    supersession_reason="This incorrectly crosses authority classifications.",
                )
            )
        correction = self.env["eisledger.authority.document"].create(
            self._payload(
                "correction",
                name="Corrected CCSS notice",
                source_message_id="<authority-correction@example.invalid>",
                supersedes_id=original.id,
                supersession_reason="The authority issued corrected contribution parameters.",
            )
        )
        correction.action_record()
        self.assertEqual(correction.supersedes_id, original)
        self.assertEqual(original.superseded_by_ids, correction)
        self.assertNotEqual(correction.document_digest, original.document_digest)
        with self.assertRaises(UserError):
            original.write({"classification_notes": "silently changed"})

    def test_recorded_correction_is_the_active_effective_dated_version(self):
        original = self.env["eisledger.authority.document"].create(
            self._payload(
                "active-original",
                source_message_id="<active-original@example.invalid>",
                effective_from="2026-01-01",
                effective_to="2026-12-31",
            )
        )
        original.action_record()
        draft = self.env["eisledger.authority.document"].create(
            self._payload(
                "active-draft",
                source_message_id="<active-draft@example.invalid>",
                effective_from="2026-07-01",
                effective_to="2026-12-31",
                document_type="corrected_contribution_notice",
                supersedes_id=original.id,
                supersession_reason="The authority corrected the notice from July onward.",
            )
        )

        self.assertTrue(
            original._is_active_recorded_for_period("2026-07-01", "2026-07-31")
        )
        draft.action_record()

        self.assertTrue(
            original._is_active_recorded_for_period("2026-01-01", "2026-01-31")
        )
        self.assertFalse(
            original._is_active_recorded_for_period("2026-07-01", "2026-07-31")
        )
        self.assertTrue(
            draft._is_active_recorded_for_period("2026-07-01", "2026-07-31")
        )
        self.assertFalse(original._is_active_recorded_for_period())
        self.assertTrue(draft._is_active_recorded_for_period())

    def test_digest_payload_binds_notes_and_multi_identity_write_is_rejected(self):
        first = self.env["eisledger.authority.document"].create(
            self._payload(classification_notes="Classified from the subject and attachment.")
        )
        second = self.env["eisledger.authority.document"].create(
            self._payload(
                "second",
                source_message_id="<authority-second@example.invalid>",
            )
        )
        with self.assertRaises(UserError):
            (first | second).with_context(authority_evidence_internal=True).write(
                {"source_sha256": "e" * 64}
            )
        first.action_record()
        payload = first._record_payload(first.employee_ids.ids)
        self.assertEqual(
            payload["classification_notes"],
            "Classified from the subject and attachment.",
        )
        self.assertEqual(payload["name"], first.name)

    def test_company_links_and_global_record_rules_isolate_tenants(self):
        other_company = self.env["res.company"].create({"name": "Other Evidence Co"})
        other_employee = self.env["hr.employee"].create(
            {"name": "Other Evidence Employee", "company_id": other_company.id}
        )
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.document"].create(
                dict(self._payload(), employee_ids=[(6, 0, [other_employee.id])])
            )

        own_document = self.env["eisledger.authority.document"].create(self._payload())
        other_document = self.env["eisledger.authority.document"].with_company(
            other_company
        ).create(
            self._payload(
                "other-company",
                company_id=other_company.id,
                source_message_id="<other-company@example.invalid>",
            )
        )
        own_fact = self.env["eisledger.authority.fact"].create(
            {
                "document_id": own_document.id,
                "fact_key": "tenant.visible",
                "value_type": "boolean",
                "value_boolean": True,
            }
        )
        other_fact = self.env["eisledger.authority.fact"].sudo().create(
            {
                "document_id": other_document.id,
                "fact_key": "tenant.hidden",
                "value_type": "boolean",
                "value_boolean": True,
            }
        )
        internal_group = self.env.ref("base.group_user")
        user = self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "Evidence Tenant User",
                "login": "evidence-tenant-user@example.invalid",
                "company_id": self.company.id,
                "company_ids": [(6, 0, [self.company.id])],
                "groups_id": [(6, 0, [internal_group.id])],
            }
        )
        visible = self.env["eisledger.authority.document"].with_user(user).search(
            [("id", "in", [own_document.id, other_document.id])]
        )
        self.assertEqual(visible.ids, [own_document.id])
        visible_facts = self.env["eisledger.authority.fact"].with_user(user).search(
            [("id", "in", [own_fact.id, other_fact.id])]
        )
        self.assertEqual(visible_facts.ids, [own_fact.id])

    def test_fact_validity_and_employee_company_are_checked(self):
        document = self.env["eisledger.authority.document"].create(self._payload())
        other_company = self.env["res.company"].create({"name": "Fact Other Co"})
        other_employee = self.env["hr.employee"].create(
            {"name": "Foreign Fact Employee", "company_id": other_company.id}
        )
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.fact"].create(
                {
                    "document_id": document.id,
                    "employee_id": other_employee.id,
                    "fact_key": "foreign.employee.fact",
                    "value_type": "date",
                    "value_date": fields.Date.to_date("2026-09-01"),
                }
            )
        with self.assertRaises(ValidationError):
            self.env["eisledger.authority.fact"].create(
                {
                    "document_id": document.id,
                    "fact_key": "invalid.validity",
                    "value_type": "boolean",
                    "value_boolean": False,
                    "valid_from": "2026-10-01",
                    "valid_to": "2026-09-01",
                }
            )
