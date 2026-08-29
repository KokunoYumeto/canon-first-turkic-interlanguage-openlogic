from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

import validate_canon_dependency_dag as dag


def write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "/n"
            for row in rows
        ),
        encoding="utf-8",
        newline="/n",
    )


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CanonDependencyDagV3Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.project = pathlib.Path(self.temp.name)
        self.control = self.project / "00_control"
        self.canon = self.project / "01_authority" / "language_canons"
        self.control.mkdir(parents=True)
        self.canon.mkdir(parents=True)

        schema_copies = {
            dag.DEFAULT_NORMATIVE_CONTRACT: self.control / "canon_normative_contract.py",
            dag.DEFAULT_SCHEMA: self.control / "CANON_DEPENDENCY.schema.json",
            dag.DEFAULT_DEPENDENCY_HEAD_SCHEMA: self.control
            / "CANON_DEPENDENCY_HEAD.schema.json",
            dag.DEFAULT_SUBJECT_SCHEMA: self.control / "CANON_DEPENDENCY_SUBJECT.schema.json",
            dag.DEFAULT_HEAD_SCHEMA: self.canon / "CANON_RECORD_HEAD.schema.json",
            dag.DEFAULT_SOURCE_SCHEMA: self.canon / "LANGUAGE_CANON.schema.json",
            dag.DEFAULT_ARCHIVE_SCHEMA: self.canon / "ARCHIVE_MEMBER.schema.json",
            dag.DEFAULT_REVIEW_SCHEMA: self.canon / "CANON_REVIEW.schema.json",
            dag.DEFAULT_REQUIREMENTS: self.canon / "LANGUAGE_CANON_REQUIREMENTS.json",
        }
        for source, target in schema_copies.items():
            shutil.copy2(source, target)

        self.source = self.canon / "uz-Latn" / "source.txt"
        self.source.parent.mkdir()
        self.source.write_text("matematika terminlari/n", encoding="utf-8")
        self.record = self._source_record(
            record_id="CANONREC-TEST-UZ-MATH",
            path=self.source,
            role="native_math_terminology",
            content_tags=["uz-Latn"],
        )
        self.manifest = self.source.parent / "MANIFEST.jsonl"
        self.reviews = self.source.parent / "CANON_REVIEWS.jsonl"
        self.inventory = self.source.parent / "ARCHIVE_MEMBERS.jsonl"
        self.reviews.write_text(
            '{"review_id":"content"}/n{"review_id":"adverse"}/n',
            encoding="utf-8",
        )
        self.inventory.write_bytes(b"")
        write_jsonl(self.manifest, [self.record])

        self.heads = self.canon / "GLOBAL_RECORD_HEADS.jsonl"
        self.record_heads_receipt = self.canon / "GLOBAL_RECORD_HEADS_RECEIPT.json"
        self.global_index = self.canon / "GLOBAL_INDEX.jsonl"
        self.full_receipt = self.canon / "FULL_VALIDATION_RECEIPT.json"
        self.record_heads_receipt.write_text('{"pass":true}/n', encoding="utf-8")
        self.full_receipt.write_text('{"pass":true}/n', encoding="utf-8")

        self.required_universe = self.control / "REQUIRED_PRODUCT_UNIVERSE.jsonl"
        self.required_universe_receipt = self.control / "REQUIRED_PRODUCT_UNIVERSE_BUILD.json"
        try:
            os.link(dag.DEFAULT_REQUIRED_UNIVERSE, self.required_universe)
        except OSError:
            shutil.copy2(dag.DEFAULT_REQUIRED_UNIVERSE, self.required_universe)
        shutil.copy2(dag.DEFAULT_REQUIRED_UNIVERSE_RECEIPT, self.required_universe_receipt)
        self.required_products = dag.read_jsonl(self.required_universe)
        self.decision_products = [
            row for row in self.required_products if row.get("family") == "active_decision"
        ]
        self.dependent = self.control / "DECISIONS.jsonl"
        shutil.copy2(dag.CONTROL / "DECISIONS.jsonl", self.dependent)
        self.subjects = self.control / "CANON_DEPENDENCY_SUBJECTS.jsonl"
        self.subject_receipt = self.control / "CANON_DEPENDENCY_SUBJECTS_BUILD.json"
        self.subject_receipt.write_text('{"pass":true}/n', encoding="utf-8")
        self.dependencies = self.control / "CANON_DEPENDENCIES.jsonl"
        self.dependency_head = self.control / "CANON_DEPENDENCY_HEAD.json"
        self.fixture_validator = self.control / "validate_canon_dependency_dag.py"
        self.fixture_head_builder = self.control / "build_canon_dependency_head.py"
        shutil.copy2(pathlib.Path(dag.__file__).resolve(), self.fixture_validator)
        self.fixture_head_builder.write_text("# fixture builder/n", encoding="utf-8")
        self.dummy = self.control / "pinned.bin"
        self.dummy.write_bytes(b"pinned/n")

        self._refresh_heads([self.record])
        self.subject = self._subject("A", self.dependent)
        write_jsonl(self.subjects, [self.subject])
        self._write_dependency_head(subject_count=1)
        self.row = self._row("A", self.subject, self.head)
        write_jsonl(self.dependencies, [self.row])

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _source_record(
        self,
        *,
        record_id: str,
        path: pathlib.Path,
        role: str,
        content_tags: list[str],
        canon_id: str = "CANON-UZ",
    ) -> dict:
        return {
            "schema_version": "turkic-language-canon-record-v1",
            "record_type": "source",
            "canon_record_id": record_id,
            "canon_id": canon_id,
            "source_role": role,
            "origin": "internet_download",
            "language": {
                "name": "Uzbek",
                "tag": content_tags[0],
                "variety": "standard",
                "script": "Latn",
                "direction": "ltr",
                "community_scope": "service canon",
            },
            "content_language_tags": content_tags,
            "described_language_tags": [],
            "evidence_scope": "target_language_native_content",
            "content_extent": "substantial_document",
            "title": "Test mathematical terminology source",
            "creators": ["Test Author"],
            "publisher_or_institution": "Test Institute",
            "publication_year": 2025,
            "source_url": "https://example.org/source",
            "retrieved_at": "2026-08-18T00:00:00Z",
            "original_path": str(path),
            "materialized_path": str(path),
            "sha256": sha(path),
            "bytes": path.stat().st_size,
            "format": "text/plain",
            "rights": {
                "license": "unknown",
                "access_status": "locally held",
                "redistribution_status": "internal evidence only",
                "rights_evidence": "Exact local test bytes.",
            },
            "extraction": {
                "state": "original",
                "parent_canon_record_id": None,
                "member_path": None,
                "safe_path_verified": False,
                "normalization": "none",
            },
            "deduplication": {
                "content_group_sha256": sha(path),
                "is_primary_materialization": True,
                "alias_paths": [],
            },
            "quality": {
                "authority_grade": "scholarly",
                "machine_readability": "native_text",
                "text_extraction_status": "exact text",
                "human_inspection_status": "Exact bytes and content inspected.",
            },
            "coverage": ["Native mathematical terminology."],
            "claim_limits": ["Test fixture only."],
            "source_stack_artifact_ids": [],
        }

    def _head_for(self, record: dict, lane_records: list[dict]) -> dict:
        return {
            "schema_version": "turkic-language-canon-record-head-v3",
            "record_id": record.get("canon_record_id") or record["gap_id"],
            "record_type": record["record_type"],
            "canon_id": record["canon_id"],
            "lane_type": "service_canon",
            "shelf": "uz-Latn",
            "manifest_path": "uz-Latn/MANIFEST.jsonl",
            "lane_manifest_sha256": sha(self.manifest),
            "archive_inventory_path": "uz-Latn/ARCHIVE_MEMBERS.jsonl",
            "archive_inventory_sha256": sha(self.inventory),
            "archive_inventory_member_count": len(dag.read_jsonl(self.inventory)),
            "lane_reviews_path": "uz-Latn/CANON_REVIEWS.jsonl",
            "lane_reviews_sha256": sha(self.reviews),
            "local_source_aggregate_sha256": dag.local_source_aggregate_sha256(lane_records),
            "review_ids": ["content", "adverse"],
            "reviewer_ids": ["reviewer-a", "reviewer-b"],
            "review_kinds": ["content_provenance", "independent_adverse"],
            "review_payload_sha256s": ["2" * 64, "3" * 64],
            "lane_review_contract_status": "pass",
            "record_payload_canonicalization": "json-sort-keys-utf8-no-ascii-escapes-v1",
            "record_payload_sha256": dag.canonical_payload_sha256(record),
            "source_role": record["source_role"],
            "source_sha256": record.get("sha256"),
            "source_bytes": record.get("bytes"),
        }

    def _refresh_heads(self, lane_records: list[dict], *, selected: int = 0) -> None:
        write_jsonl(self.manifest, lane_records)
        heads = [self._head_for(record, lane_records) for record in lane_records]
        write_jsonl(self.heads, heads)
        write_jsonl(self.global_index, lane_records)
        self.head = heads[selected]

    def _subject(self, identifier: str, path: pathlib.Path) -> dict:
        product_index = {"A": 0, "B": 1}.get(identifier, 2)
        product = self.decision_products[product_index]
        locator = product["source_locator"]
        identity = {
            "kind": product["subject_kind"],
            "identifier": product["subject_identifier"],
        }
        return {
            "schema_version": "turkic-canon-dependency-subject-v1",
            "subject_id": "FTI-SUBJECT-" + dag.canonical_payload_sha256(identity),
            "scope_id": "FTI-SCOPE-TEST",
            "input_id": f"FTI-SCOPE-IN-{identifier}",
            "kind": product["subject_kind"],
            "identifier": product["subject_identifier"],
            "path": product["artifact_path"],
            "file_sha256": locator["file_sha256"],
            "binding_mode": product["expected_binding_mode"],
            "record_locator": {
                "identifier_field": locator["identifier_field"],
                "status_field": locator["status_field"],
                "status": locator["status"],
                "line_number": locator["line_number"],
            },
            "dependent_payload_sha256": locator["source_payload_sha256"],
            "current": True,
            "in_scope": True,
        }

    def _write_dependency_head(self, *, subject_count: int) -> None:
        def binding(path: pathlib.Path) -> dict:
            return {
                "path": path.relative_to(self.project).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha(path),
            }

        artifact_names = [
            "active_goal",
            "canon_normative_contract",
            "language_canon_requirements",
            "language_canon_schema",
            "archive_member_schema",
            "canon_review_schema",
            "canon_record_head_schema",
            "canon_record_head_builder",
            "global_record_heads",
            "global_record_heads_receipt",
            "global_index",
            "global_index_builder",
            "global_index_build_receipt",
            "full_validation_receipt",
            "full_language_canon_validator",
            "canon_dependency_schema",
            "canon_dependency_validator",
            "dependency_subject_scope",
            "dependency_subject_scope_schema",
            "dependency_subject_schema",
            "dependency_subject_builder",
            "dependency_subjects",
            "dependency_subjects_build_receipt",
            "dependency_head_schema",
            "dependency_head_builder",
        ]
        value = {
            "schema_version": "turkic-canon-dependency-head-v2",
            "canonicalization": "json-sort-keys-utf8-no-ascii-escapes-v1",
            "path_contract": "project-relative-posix-contained-v1",
            "global_publication": {
                "mode": "isolated_explicit_test_fixture",
                "test_only": True,
                "fixture_global_artifact_set_sha256": "3" * 64,
            },
            "artifacts": {name: binding(self.dummy) for name in artifact_names},
            "artifact_set_sha256": "4" * 64,
            "verification": {
                "requirements": {
                    "schema_version": "turkic-language-canon-requirements-v3",
                    "goal_hash_bound": True,
                    "service_canon_count": 6,
                    "community_baseline_count": 6,
                    "required_role_count": 8,
                    "lane_spec_sha256": "5" * 64,
                },
                "record_heads": {
                    "builder_check_only_passed": True,
                    "receipt_schema_version": "turkic-language-canon-record-heads-receipt-v3",
                    "record_count": 1,
                    "source_count": 1,
                    "gap_count": 0,
                    "lane_count": 1,
                    "record_identity_set_sha256": "6" * 64,
                    "record_payload_set_sha256": "7" * 64,
                    "record_heads_sha256": sha(self.heads),
                    "two_review_gate_replayed": True,
                    "manifest_inventory_review_bindings_replayed": True,
                    "local_source_bytes_rehashed": True,
                    "final_local_source_rehash_passed": True,
                    "final_lane_control_rehash_passed": True,
                },
                "global_index": {
                    "full_validator_passed": True,
                    "full_validation_receipt_matched": True,
                    "build_receipt_matched": True,
                    "record_count": 1,
                    "source_count": 1,
                    "gap_count": 0,
                    "global_index_sha256": sha(self.global_index),
                    "record_identity_set_sha256": "8" * 64,
                    "record_payload_set_sha256": "9" * 64,
                    "exact_manifest_payload_match": True,
                    "strict_record_id_order": True,
                },
                "subject_registry": {
                    "scope_id": "FTI-SCOPE-TEST",
                    "subject_count": subject_count,
                    "unique_identity_count": subject_count,
                    "identity_set_sha256": "a" * 64,
                    "subjects_sha256": sha(self.subjects),
                    "exact_scope_match": True,
                    "receipt_replayed": True,
                },
                "artifact_snapshot_stability": True,
            },
        }
        exact_artifacts = {
            "canon_normative_contract": self.control / "canon_normative_contract.py",
            "language_canon_requirements": self.canon
            / "LANGUAGE_CANON_REQUIREMENTS.json",
            "language_canon_schema": self.canon / "LANGUAGE_CANON.schema.json",
            "archive_member_schema": self.canon / "ARCHIVE_MEMBER.schema.json",
            "canon_review_schema": self.canon / "CANON_REVIEW.schema.json",
            "canon_record_head_schema": self.canon / "CANON_RECORD_HEAD.schema.json",
            "global_record_heads": self.heads,
            "global_record_heads_receipt": self.record_heads_receipt,
            "global_index": self.global_index,
            "full_validation_receipt": self.full_receipt,
            "canon_dependency_schema": self.control / "CANON_DEPENDENCY.schema.json",
            "canon_dependency_validator": self.fixture_validator,
            "dependency_subject_schema": self.control
            / "CANON_DEPENDENCY_SUBJECT.schema.json",
            "dependency_subjects": self.subjects,
            "dependency_subjects_build_receipt": self.subject_receipt,
            "dependency_head_schema": self.control / "CANON_DEPENDENCY_HEAD.schema.json",
            "dependency_head_builder": self.fixture_head_builder,
        }
        for name, path in exact_artifacts.items():
            value["artifacts"][name] = binding(path)
        self.dependency_head.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "/n", encoding="utf-8"
        )

    def _row(
        self,
        identifier: str,
        subject: dict,
        head: dict,
        upstream: list[str] | None = None,
    ) -> dict:
        product = next(
            row
            for row in self.required_products
            if row["subject_kind"] == subject["kind"]
            and row["subject_identifier"] == subject["identifier"]
        )
        universe_binding = {
            "path": self.required_universe.relative_to(self.project).as_posix(),
            "bytes": self.required_universe.stat().st_size,
            "sha256": sha(self.required_universe),
        }
        receipt_binding = {
            "path": self.required_universe_receipt.relative_to(self.project).as_posix(),
            "bytes": self.required_universe_receipt.stat().st_size,
            "sha256": sha(self.required_universe_receipt),
        }
        return {
            "schema_version": "turkic-canon-dependency-v3",
            "dependency_id": f"FTI-DEP-{identifier}",
            "subject_ref": {
                "subject_id": subject["subject_id"],
                "subject_payload_sha256": dag.canonical_payload_sha256(subject),
            },
            "dependent": {
                key: subject[key]
                for key in (
                    "kind",
                    "identifier",
                    "path",
                    "file_sha256",
                    "binding_mode",
                    "record_locator",
                    "dependent_payload_sha256",
                )
            },
            "product_ref": {
                "product_id": product["product_id"],
                "row_payload_sha256": product["row_payload_sha256"],
                "product_scope": product["product_scope"],
                "binding_class": product["binding_class"],
                "expected_binding_mode": product["expected_binding_mode"],
                "family": product["family"],
                "olp_id": product["olp_id"],
                "script": product["script"],
                "purpose": product["purpose"],
                "dimensions": product["dimensions"],
                "evidence_policy_id": product["evidence_policy_id"],
                "upstream_policy_id": product["upstream_policy_id"],
                "binding_rule_id": product["binding_rule_id"],
                "requirements_sha256": product["requirements_sha256"],
                "universe": universe_binding,
                "build_receipt": receipt_binding,
            },
            "dependency_head": {
                "path": self.dependency_head.relative_to(self.project).as_posix(),
                "sha256": sha(self.dependency_head),
            },
            "canon_refs": [
                {
                    "canon_id": head["canon_id"],
                    "canon_record_id": head["record_id"],
                    "record_payload_sha256": head["record_payload_sha256"],
                    "source_sha256": head["source_sha256"],
                    "lane_manifest_sha256": head["lane_manifest_sha256"],
                    "archive_inventory_sha256": head["archive_inventory_sha256"],
                    "lane_reviews_sha256": head["lane_reviews_sha256"],
                    "record_head_payload_sha256": dag.canonical_payload_sha256(head),
                    "evidence_mode": "service_role",
                    "claim_polarity": "positive",
                    "claim": "Select a native Uzbek mathematical term.",
                    "required_source_role": "native_math_terminology",
                    "required_language_tags": ["uz-Latn"],
                }
            ],
            "upstream_dependency_ids": upstream or [],
            "state": "current",
            "downstream_ready": True,
            "invalidation": None,
        }

    def _validate(self, **overrides) -> dict:
        verifier = lambda **_kwargs: {"pass": True, "checks": 1, "errors": []}
        arguments = {
            "project_root": self.project,
            "dependency_path": self.dependencies,
            "dependency_schema_path": self.control / "CANON_DEPENDENCY.schema.json",
            "dependency_head_path": self.dependency_head,
            "dependency_head_schema_path": self.control
            / "CANON_DEPENDENCY_HEAD.schema.json",
            "subjects_path": self.subjects,
            "subject_schema_path": self.control / "CANON_DEPENDENCY_SUBJECT.schema.json",
            "subject_receipt_path": self.subject_receipt,
            "heads_path": self.heads,
            "head_schema_path": self.canon / "CANON_RECORD_HEAD.schema.json",
            "requirements_path": self.canon / "LANGUAGE_CANON_REQUIREMENTS.json",
            "source_schema_path": self.canon / "LANGUAGE_CANON.schema.json",
            "archive_schema_path": self.canon / "ARCHIVE_MEMBER.schema.json",
            "review_schema_path": self.canon / "CANON_REVIEW.schema.json",
            "global_index_path": self.global_index,
            "record_heads_receipt_path": self.record_heads_receipt,
            "full_validation_receipt_path": self.full_receipt,
            "required_universe_path": self.required_universe,
            "required_universe_receipt_path": self.required_universe_receipt,
            "isolated_test_mode": True,
        }
        arguments.update(overrides)
        with mock.patch.object(
            dag, "_load_dependency_head_verifier", return_value=verifier
        ), mock.patch.object(dag, "__file__", str(self.fixture_validator)):
            return dag.validate_dependency_dag(**arguments)

    def _add_subject_and_row(self, identifier: str, upstream: list[str]) -> tuple[dict, dict]:
        subject = self._subject(identifier, self.dependent)
        subjects = dag.read_jsonl(self.subjects) + [subject]
        write_jsonl(self.subjects, subjects)
        self._write_dependency_head(subject_count=len(subjects))
        first = self._row("A", self.subject, self.head)
        row = self._row(identifier, subject, self.head, upstream)
        first["dependency_head"]["sha256"] = sha(self.dependency_head)
        row["dependency_head"]["sha256"] = sha(self.dependency_head)
        write_jsonl(self.dependencies, [first, row])
        return subject, row

    def test_exact_complete_dependency_passes(self) -> None:
        result = self._validate()
        self.assertTrue(result["pass"], result["errors"])
        self.assertTrue(result["complete_subject_coverage"])

    def test_production_mode_rejects_explicit_loose_global_paths(self) -> None:
        result = self._validate(isolated_test_mode=False)
        self.assertFalse(result["pass"])
        self.assertTrue(
            any("explicit global paths" in item for item in result["errors"]),
            result["errors"],
        )

    def test_pointer_swap_at_final_cas_invalidates_entire_dag(self) -> None:
        pointer = self.canon / "GLOBAL_PUBLICATION_CURRENT.json"
        bundle = (
            self.canon
            / "global_publications"
            / "fixture-publication-v1"
            / "GLOBAL_PUBLICATION_BUNDLE.json"
        )
        validation_receipt = self.canon / "VALIDATION_RECEIPT.json"
        for path in (pointer, bundle, validation_receipt):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}/n", encoding="utf-8", newline="/n")
        publication_controls = {
            "global_publication_resolver": self.canon / "global_publication_resolver.py",
            "global_publication_transaction": self.canon
            / "global_publication_transaction.py",
            "global_publication_pointer_schema": self.canon
            / "GLOBAL_PUBLICATION_POINTER.schema.json",
            "global_publication_bundle_schema": self.canon
            / "GLOBAL_PUBLICATION_BUNDLE.schema.json",
            "global_publication_quarantine_schema": self.canon
            / "GLOBAL_PUBLICATION_QUARANTINE.schema.json",
        }
        for path in publication_controls.values():
            path.write_text("{}/n", encoding="utf-8", newline="/n")
        publication_paths = {
            "global_record_heads": self.heads,
            "global_record_heads_receipt": self.record_heads_receipt,
            "global_index": self.global_index,
            "global_index_build_receipt": self.dummy,
            "full_validation_receipt": self.full_receipt,
            "global_validation_receipt": validation_receipt,
            "global_publication_pointer": pointer,
            "global_publication_bundle_manifest": bundle,
        }
        publication = {
            "mode": "authoritative_pointer_bundle",
            "publication_id": "fixture-publication-v1",
            "pointer_sha256": sha(pointer),
            "pointer_bytes": pointer.stat().st_size,
            "bundle_directory": bundle.parent.relative_to(self.project).as_posix(),
            "bundle_manifest_sha256": sha(bundle),
            "bundle_manifest_bytes": bundle.stat().st_size,
            "content_set_sha256": "c" * 64,
            "artifact_names": list(dag.GLOBAL_PUBLICATION_ARTIFACT_LABELS.values()),
            "counts": {"records": 1, "sources": 1, "gaps": 0},
        }
        head_value = json.loads(self.dependency_head.read_text(encoding="utf-8"))
        head_value["global_publication"] = publication
        for label, path in {**publication_paths, **publication_controls}.items():
            head_value["artifacts"][label] = {
                "path": path.relative_to(self.project).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha(path),
            }
        self.dependency_head.write_text(
            json.dumps(head_value, ensure_ascii=False, indent=2) + "/n", encoding="utf-8"
        )
        rows = dag.read_jsonl(self.dependencies)
        rows[0]["dependency_head"]["sha256"] = sha(self.dependency_head)
        write_jsonl(self.dependencies, rows)
        successor = copy.deepcopy(publication)
        successor["pointer_sha256"] = "d" * 64
        with mock.patch.object(
            dag,
            "resolve_authoritative_global_publication",
            side_effect=[(publication_paths, publication), (publication_paths, successor)],
        ):
            result = self._validate(
                isolated_test_mode=False,
                heads_path=None,
                global_index_path=None,
                record_heads_receipt_path=None,
                full_validation_receipt_path=None,
            )
        self.assertFalse(result["pass"])
        self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])
        self.assertTrue(
            any("global publication changed" in item for item in result["errors"]),
            result["errors"],
        )

    def test_missing_product_ref_is_schema_rejected(self) -> None:
        row = copy.deepcopy(self.row)
        del row["product_ref"]
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("product_ref" in item for item in result["errors"]))

    def test_product_id_substitution_is_rejected(self) -> None:
        row = copy.deepcopy(self.row)
        row["product_ref"]["product_id"] = self.decision_products[1]["product_id"]
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("product_ref differs" in item for item in result["errors"]))

    def test_product_row_payload_or_purpose_substitution_is_rejected(self) -> None:
        for field, value in (
            ("row_payload_sha256", "0" * 64),
            ("purpose", "This hostile substituted purpose is schema-valid but not the sealed product purpose."),
            ("evidence_policy_id", "EVIDENCE-HOSTILE-SUBSTITUTION-v1"),
        ):
            with self.subTest(field=field):
                row = copy.deepcopy(self.row)
                row["product_ref"][field] = value
                write_jsonl(self.dependencies, [row])
                result = self._validate()
                self.assertFalse(result["pass"])
                self.assertTrue(any("product_ref differs" in item for item in result["errors"]))

    def test_universe_or_receipt_hash_substitution_is_rejected(self) -> None:
        for binding_name in ("universe", "build_receipt"):
            with self.subTest(binding=binding_name):
                row = copy.deepcopy(self.row)
                row["product_ref"][binding_name]["sha256"] = "0" * 64
                write_jsonl(self.dependencies, [row])
                result = self._validate()
                self.assertFalse(result["pass"])
                self.assertTrue(any("product_ref differs" in item for item in result["errors"]))

    def test_dynamic_source_locator_substitution_is_rejected(self) -> None:
        subject = copy.deepcopy(self.subject)
        subject["record_locator"]["line_number"] += 1
        write_jsonl(self.subjects, [subject])
        self._write_dependency_head(subject_count=1)
        write_jsonl(self.dependencies, [self._row("A", subject, self.head)])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(
            any("dynamic subject differs from exact source locator/payload" in item for item in result["errors"]),
            result["errors"],
        )

    def test_duplicate_required_product_ownership_is_rejected(self) -> None:
        self._add_subject_and_row("B", [])
        rows = dag.read_jsonl(self.dependencies)
        rows[1]["product_ref"] = copy.deepcopy(rows[0]["product_ref"])
        write_jsonl(self.dependencies, rows)
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("is already owned" in item for item in result["errors"]))

    def test_same_olp_and_exact_admission_upstream_contract(self) -> None:
        families = [
            "canonical_realization",
            "script_surface_latn",
            "script_surface_cyrl",
            "script_surface_arab",
            "contrast_access",
            "semantic_structure_qa",
            "access_qa",
            "pre_admission_nondominance",
        ]
        upstream_ids = [f"FTI-DEP-UP-{number}" for number in range(8)]
        products = {
            "FTI-DEP-ADMISSION": {
                "family": "admission",
                "product_scope": "unit",
                "olp_id": "OLP-0001",
            }
        }
        products.update(
            {
                dep_id: {
                    "family": family,
                    "product_scope": "unit",
                    "olp_id": "OLP-0001",
                }
                for dep_id, family in zip(upstream_ids, families)
            }
        )
        row = {"upstream_dependency_ids": upstream_ids}
        self.assertEqual(
            [],
            dag.required_product_upstream_errors("FTI-DEP-ADMISSION", row, products),
        )
        missing = {"upstream_dependency_ids": upstream_ids[:-1]}
        self.assertTrue(
            any(
                "admission requires exactly" in item
                for item in dag.required_product_upstream_errors(
                    "FTI-DEP-ADMISSION", missing, products
                )
            )
        )
        products[upstream_ids[0]]["olp_id"] = "OLP-0002"
        self.assertTrue(
            any(
                "belongs to OLP-0002, not OLP-0001" in item
                for item in dag.required_product_upstream_errors(
                    "FTI-DEP-ADMISSION", row, products
                )
            )
        )

    def test_empty_ledger_fails_completeness(self) -> None:
        self.dependencies.write_bytes(b"")
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertFalse(result["complete_subject_coverage"])
        self.assertTrue(any("ledger is empty" in item for item in result["errors"]))

    def test_unbound_dependent_is_schema_rejected(self) -> None:
        row = copy.deepcopy(self.row)
        del row["dependent"]["path"]
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("'path' is a required property" in item for item in result["errors"]))

    def test_subject_file_mutation_invalidates_dependency(self) -> None:
        self.dependent.write_text('{"decision":"mutated"}/n', encoding="utf-8")
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])

    def test_turkish_witness_cannot_fill_uzbek_service_role(self) -> None:
        changed = copy.deepcopy(self.record)
        changed["language"].update(name="Turkish", tag="tr-Latn")
        changed["content_language_tags"] = ["tr-Latn"]
        self._refresh_heads([changed])
        self._write_dependency_head(subject_count=1)
        row = self._row("A", self.subject, self.head)
        row["canon_refs"][0]["required_language_tags"] = ["tr-Latn"]
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("standard Turkish" in item for item in result["errors"]))

    def test_all_turkish_primary_tag_variants_are_witness_only(self) -> None:
        for tag in ("tr", "tr-TR", "tr-Latn-TR", "tr-Cyrl"):
            with self.subTest(tag=tag):
                changed = copy.deepcopy(self.record)
                changed["language"].update(
                    name="Turkish",
                    tag=tag,
                    script="Cyrl" if tag.endswith("Cyrl") else "Latn",
                )
                changed["content_language_tags"] = ["uz-Latn", tag]
                self._refresh_heads([changed])
                self._write_dependency_head(subject_count=1)
                write_jsonl(self.dependencies, [self._row("A", self.subject, self.head)])
                result = self._validate()
                self.assertFalse(result["pass"])
                self.assertTrue(
                    any("standard Turkish" in item for item in result["errors"]),
                    result["errors"],
                )

    def test_wrong_community_role_is_rejected(self) -> None:
        row = copy.deepcopy(self.row)
        row["canon_refs"][0]["evidence_mode"] = "community_access"
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("community_access" in item for item in result["errors"]))

    def test_wrong_script_role_is_rejected(self) -> None:
        changed = copy.deepcopy(self.record)
        changed["language"].update(tag="uz-Cyrl", script="Cyrl")
        changed["content_language_tags"] = ["uz-Cyrl"]
        self._refresh_heads([changed])
        self._write_dependency_head(subject_count=1)
        row = self._row("A", self.subject, self.head)
        row["canon_refs"][0].update(
            evidence_mode="script_evidence", required_language_tags=["uz-Cyrl"]
        )
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("non-script-evidence role" in item for item in result["errors"]))

    def test_same_gap_url_with_different_timestamps_is_not_independent(self) -> None:
        gap = {
            "schema_version": "turkic-language-canon-gap-v1",
            "record_type": "gap",
            "gap_id": "CANONGAP-TEST-UZ-MATH",
            "canon_id": "CANON-UZ",
            "source_role": "native_math_terminology",
            "language_tags": ["uz-Latn"],
            "searches": [
                {"url": "https://example.org/search", "retrieved_at": "2026-01-01T00:00:00Z"},
                {"url": "https://EXAMPLE.org/search", "retrieved_at": "2026-02-01T00:00:00Z"},
            ],
            "verified_at": "2026-08-18T00:00:00Z",
            "status": "verified_gap",
            "reason": "No eligible source was located.",
            "non_substitutes": ["Turkish witness"],
            "next_search": "Search libraries.",
        }
        self._refresh_heads([gap])
        self._write_dependency_head(subject_count=1)
        row = self._row("A", self.subject, self.head)
        row["canon_refs"] = [
            {
                "canon_id": "CANON-UZ",
                "canon_record_id": gap["gap_id"],
                "record_payload_sha256": self.head["record_payload_sha256"],
                "source_sha256": None,
                "lane_manifest_sha256": self.head["lane_manifest_sha256"],
                "archive_inventory_sha256": self.head["archive_inventory_sha256"],
                "lane_reviews_sha256": self.head["lane_reviews_sha256"],
                "record_head_payload_sha256": dag.canonical_payload_sha256(self.head),
                "evidence_mode": "negative_gap",
                "claim_polarity": "negative",
                "claim": "No eligible native source is held.",
                "required_source_role": "native_math_terminology",
                "required_language_tags": ["uz-Latn"],
            }
        ]
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("distinct search URLs" in item for item in result["errors"]))

    def test_one_search_object_with_two_urls_counts_once_and_notes_count_zero(self) -> None:
        self.assertEqual(
            dag.distinct_gap_searches(
                {
                    "searches": [
                        {
                            "search_url": "https://example.org/search?q=uzbek",
                            "result_url": "https://example.org/result/1",
                        }
                    ]
                }
            ),
            1,
        )
        self.assertEqual(
            dag.distinct_gap_searches(
                {
                    "searches": [
                        {
                            "search_url": "https://example.org/search?q=uzbek",
                            "result_url": "https://example.org/result/1",
                        },
                        {
                            "search_url": "https://EXAMPLE.org/search?q=uzbek",
                            "result_url": "https://example.org/result/2",
                        },
                    ]
                }
            ),
            1,
        )
        self.assertEqual(
            dag.distinct_gap_searches(
                {"searches": [{"method": "catalog", "note": "not found"}, {"note": "again"}]}
            ),
            0,
        )

    def test_gap_only_current_dependency_cannot_close(self) -> None:
        gap = {
            "schema_version": "turkic-language-canon-gap-v1",
            "record_type": "gap",
            "gap_id": "CANONGAP-TEST-UZ-MATH",
            "canon_id": "CANON-UZ",
            "source_role": "native_math_terminology",
            "language_tags": ["uz-Latn"],
            "searches": [
                {"url": "https://example.org/search-a"},
                {"url": "https://example.net/search-b"},
            ],
            "verified_at": "2026-08-18T00:00:00Z",
            "status": "verified_gap",
            "reason": "No eligible source was located.",
            "non_substitutes": ["Turkish witness"],
            "next_search": "Search libraries.",
        }
        self._refresh_heads([gap])
        self._write_dependency_head(subject_count=1)
        row = self._row("A", self.subject, self.head)
        row["canon_refs"] = [
            {
                "canon_id": "CANON-UZ",
                "canon_record_id": gap["gap_id"],
                "record_payload_sha256": self.head["record_payload_sha256"],
                "source_sha256": None,
                "lane_manifest_sha256": self.head["lane_manifest_sha256"],
                "archive_inventory_sha256": self.head["archive_inventory_sha256"],
                "lane_reviews_sha256": self.head["lane_reviews_sha256"],
                "record_head_payload_sha256": dag.canonical_payload_sha256(self.head),
                "evidence_mode": "negative_gap",
                "claim_polarity": "negative",
                "claim": "No eligible native source is held.",
                "required_source_role": "native_math_terminology",
                "required_language_tags": ["uz-Latn"],
            }
        ]
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])
        self.assertTrue(
            any("lacks a valid positive" in item for item in result["errors"]),
            result["errors"],
        )

    def test_supporting_context_only_cannot_close(self) -> None:
        row = copy.deepcopy(self.row)
        row["canon_refs"][0]["evidence_mode"] = "supporting_context"
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])
        self.assertTrue(
            any("lacks a valid positive" in item for item in result["errors"]),
            result["errors"],
        )

    def test_valid_positive_plus_gap_can_close(self) -> None:
        gap = {
            "schema_version": "turkic-language-canon-gap-v1",
            "record_type": "gap",
            "gap_id": "CANONGAP-TEST-UZ-SCRIPT",
            "canon_id": "CANON-UZ",
            "source_role": "parallel_cross_language",
            "language_tags": ["uz-Latn"],
            "searches": [
                {"url": "https://example.org/search-a"},
                {"url": "https://example.net/search-b"},
            ],
            "verified_at": "2026-08-18T00:00:00Z",
            "status": "verified_gap",
            "reason": "No second parallel source was located.",
            "non_substitutes": ["Turkish witness"],
            "next_search": "Search libraries.",
        }
        self._refresh_heads([self.record, gap])
        heads = dag.read_jsonl(self.heads)
        source_head, gap_head = heads
        self.head = source_head
        self._write_dependency_head(subject_count=1)
        row = self._row("A", self.subject, source_head)
        row["canon_refs"].append(
            {
                "canon_id": "CANON-UZ",
                "canon_record_id": gap["gap_id"],
                "record_payload_sha256": gap_head["record_payload_sha256"],
                "source_sha256": None,
                "lane_manifest_sha256": gap_head["lane_manifest_sha256"],
                "archive_inventory_sha256": gap_head["archive_inventory_sha256"],
                "lane_reviews_sha256": gap_head["lane_reviews_sha256"],
                "record_head_payload_sha256": dag.canonical_payload_sha256(gap_head),
                "evidence_mode": "negative_gap",
                "claim_polarity": "accounting",
                "claim": "A second parallel source remains absent.",
                "required_source_role": "parallel_cross_language",
                "required_language_tags": ["uz-Latn"],
            }
        )
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertTrue(result["pass"], result["errors"])

    def test_source_outside_canon_root_is_rejected(self) -> None:
        outside = self.project / "outside.txt"
        outside.write_text("outside/n", encoding="utf-8")
        changed = self._source_record(
            record_id="CANONREC-TEST-UZ-MATH",
            path=outside,
            role="native_math_terminology",
            content_tags=["uz-Latn"],
        )
        self._refresh_heads([changed])
        self._write_dependency_head(subject_count=1)
        write_jsonl(self.dependencies, [self._row("A", self.subject, self.head)])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("escapes canon root" in item for item in result["errors"]))

    def test_safe_bound_archive_member_can_supply_service_role(self) -> None:
        archive = self.source.with_name("archive.zip")
        member = self.source.with_name("member.txt")
        archive.write_bytes(b"archive parent/n")
        member.write_text("arxiv terminlari/n", encoding="utf-8")
        parent = self._source_record(
            record_id="CANONREC-TEST-UZ-ARCHIVE",
            path=archive,
            role="parallel_cross_language",
            content_tags=["uz-Latn"],
        )
        target = self._source_record(
            record_id="CANONREC-TEST-UZ-MEMBER",
            path=member,
            role="native_math_terminology",
            content_tags=["uz-Latn"],
        )
        target["origin"] = "archive_member"
        target["extraction"] = {
            "state": "archive_member",
            "parent_canon_record_id": parent["canon_record_id"],
            "member_path": "safe/member.txt",
            "safe_path_verified": True,
            "normalization": "exact member bytes",
        }
        inventory_row = {
            "schema_version": "turkic-language-canon-archive-member-v2",
            "lane": "uz-Latn",
            "canon_record_id": target["canon_record_id"],
            "parent_canon_record_id": parent["canon_record_id"],
            "member_path": "safe/member.txt",
            "materialized_path": str(member),
            "bytes": member.stat().st_size,
            "sha256": sha(member),
            "extension": ".txt",
            "safe_path_verified": True,
            "rights_scope": "inherit_from_manifest_record_and_parent_archive",
            "authority_status": "manifest_bound_archive_member",
            "indexed_at": target["retrieved_at"],
        }
        write_jsonl(self.inventory, [inventory_row])
        self._refresh_heads([parent, target], selected=1)
        self._write_dependency_head(subject_count=1)
        write_jsonl(self.dependencies, [self._row("A", self.subject, self.head)])
        result = self._validate()
        self.assertTrue(result["pass"], result["errors"])

    def test_restricted_archive_member_is_rejected_for_role_credit(self) -> None:
        archive = self.source.with_name("archive.zip")
        member = self.source.with_name("member.txt")
        archive.write_bytes(b"archive parent/n")
        member.write_text("restricted terminology/n", encoding="utf-8")
        parent = self._source_record(
            record_id="CANONREC-TEST-UZ-ARCHIVE",
            path=archive,
            role="parallel_cross_language",
            content_tags=["uz-Latn"],
        )
        target = self._source_record(
            record_id="CANONREC-TEST-UZ-MEMBER",
            path=member,
            role="native_math_terminology",
            content_tags=["uz-Latn"],
        )
        target["origin"] = "archive_member"
        target["extraction"] = {
            "state": "archive_member",
            "parent_canon_record_id": parent["canon_record_id"],
            "member_path": "not-to-release/member.txt",
            "safe_path_verified": True,
            "normalization": "exact member bytes",
        }
        write_jsonl(
            self.inventory,
            [
                {
                    "schema_version": "turkic-language-canon-archive-member-v2",
                    "lane": "uz-Latn",
                    "canon_record_id": target["canon_record_id"],
                    "parent_canon_record_id": parent["canon_record_id"],
                    "member_path": "not-to-release/member.txt",
                    "materialized_path": str(member),
                    "bytes": member.stat().st_size,
                    "sha256": sha(member),
                    "extension": ".txt",
                    "safe_path_verified": True,
                    "rights_scope": "explicit_not_to_release_internal_analysis_only",
                    "authority_status": "restricted_noncanonical_material",
                    "indexed_at": target["retrieved_at"],
                }
            ],
        )
        self._refresh_heads([parent, target], selected=1)
        self._write_dependency_head(subject_count=1)
        write_jsonl(self.dependencies, [self._row("A", self.subject, self.head)])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("rights prohibit role credit" in item for item in result["errors"]))

    def test_duplicate_subject_coverage_is_rejected(self) -> None:
        second = copy.deepcopy(self.row)
        second["dependency_id"] = "FTI-DEP-B"
        write_jsonl(self.dependencies, [self.row, second])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("has 2 dependency rows" in item for item in result["errors"]))

    def test_duplicate_json_key_in_dependency_is_structured_failure(self) -> None:
        raw = json.dumps(self.row, ensure_ascii=False, separators=(",", ":"))
        raw = raw.replace('"state":"current"', '"state":"stale","state":"current"', 1)
        self.dependencies.write_text(raw + "/n", encoding="utf-8")
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(
            any("duplicate JSON object key: state" in item for item in result["errors"]),
            result["errors"],
        )

    def test_duplicate_json_key_in_bound_subject_row_is_rejected(self) -> None:
        row_file = self.dependent.with_name("decision-row.jsonl")
        row_file.write_text(
            '{"identifier":"A","identifier":"A","status":"current"}/n',
            encoding="utf-8",
        )
        subject = copy.deepcopy(self.subject)
        subject.update(
            path=row_file.relative_to(self.project).as_posix(),
            file_sha256=sha(row_file),
            binding_mode="jsonl_row",
            record_locator={
                "identifier_field": "identifier",
                "status_field": "status",
                "status": "current",
                "line_number": 1,
            },
            dependent_payload_sha256="0" * 64,
        )
        write_jsonl(self.subjects, [subject])
        self._write_dependency_head(subject_count=1)
        write_jsonl(self.dependencies, [self._row("A", subject, self.head)])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])
        self.assertTrue(
            any("duplicate JSON object key: identifier" in item for item in result["errors"]),
            result["errors"],
        )

    def test_schema_invalid_upstream_dependency_invalidates_descendant(self) -> None:
        self._add_subject_and_row("B", ["FTI-DEP-A"])
        rows = dag.read_jsonl(self.dependencies)
        rows[0]["unexpected"] = True
        write_jsonl(self.dependencies, rows)
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])
        self.assertTrue(any("unexpected" in item.lower() for item in result["errors"]))

    def test_schema_invalid_inventory_invalidates_shared_lane_descendants(self) -> None:
        self.inventory.write_text("{}/n", encoding="utf-8")
        self._refresh_heads([self.record])
        self._add_subject_and_row("B", ["FTI-DEP-A"])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])
        self.assertTrue(any("archive inventory is schema-invalid" in item for item in result["errors"]))

    def test_duplicate_inventory_ids_invalidate_shared_lane_descendants(self) -> None:
        inventory_row = {
            "schema_version": "turkic-language-canon-archive-member-v2",
            "lane": "uz-Latn",
            "canon_record_id": self.record["canon_record_id"],
            "parent_canon_record_id": self.record["canon_record_id"],
            "member_path": "source.txt",
            "materialized_path": str(self.source),
            "bytes": self.source.stat().st_size,
            "sha256": sha(self.source),
            "extension": ".txt",
            "safe_path_verified": True,
            "rights_scope": "inherit_from_manifest_record_and_parent_archive",
            "authority_status": "manifest_bound_archive_member",
            "indexed_at": "2026-08-18T00:00:00Z",
        }
        write_jsonl(self.inventory, [inventory_row, inventory_row])
        self._refresh_heads([self.record])
        self._add_subject_and_row("B", ["FTI-DEP-A"])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])
        self.assertTrue(any("duplicate inventory ID" in item for item in result["errors"]))

    def test_schema_invalid_subject_invalidates_upstream_and_descendant(self) -> None:
        self._add_subject_and_row("B", ["FTI-DEP-A"])
        subjects = dag.read_jsonl(self.subjects)
        subjects[0]["unexpected"] = True
        write_jsonl(self.subjects, subjects)
        self._write_dependency_head(subject_count=2)
        rows = dag.read_jsonl(self.dependencies)
        for row in rows:
            row["dependency_head"]["sha256"] = sha(self.dependency_head)
        write_jsonl(self.dependencies, rows)
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])
        self.assertTrue(any("subject is schema-invalid" in item for item in result["errors"]))

    def test_schema_invalid_record_head_invalidates_every_consumer(self) -> None:
        self._add_subject_and_row("B", [])
        heads = dag.read_jsonl(self.heads)
        heads[0]["unexpected"] = True
        write_jsonl(self.heads, heads)
        self._write_dependency_head(subject_count=2)
        rows = dag.read_jsonl(self.dependencies)
        for row in rows:
            row["dependency_head"]["sha256"] = sha(self.dependency_head)
        write_jsonl(self.dependencies, rows)
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])
        self.assertTrue(any("record head is schema-invalid" in item for item in result["errors"]))

    def test_raw_lane_control_mutation_during_final_audit_is_detected(self) -> None:
        real_audit = dag.audit_live_lane_sources
        for control in (self.manifest, self.inventory, self.reviews):
            with self.subTest(control=control.name):
                original = control.read_bytes()
                calls = 0

                def mutating_audit(*args, **kwargs):
                    nonlocal calls
                    result = real_audit(*args, **kwargs)
                    calls += 1
                    if calls == 2:
                        control.write_bytes(control.read_bytes() + b" ")
                    return result

                try:
                    with mock.patch.object(
                        dag, "audit_live_lane_sources", side_effect=mutating_audit
                    ):
                        result = self._validate()
                    self.assertFalse(result["pass"])
                    self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])
                    self.assertTrue(
                        any("lane control changed" in item for item in result["errors"]),
                        result["errors"],
                    )
                finally:
                    control.write_bytes(original)

    def test_lane_control_mutation_invalidates_every_shared_lane_consumer(self) -> None:
        self._add_subject_and_row("B", [])
        real_audit = dag.audit_live_lane_sources
        calls = 0

        def mutating_audit(*args, **kwargs):
            nonlocal calls
            result = real_audit(*args, **kwargs)
            calls += 1
            if calls == 2:
                self.reviews.write_bytes(self.reviews.read_bytes() + b" ")
            return result

        with mock.patch.object(dag, "audit_live_lane_sources", side_effect=mutating_audit):
            result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])

    def test_cycle_enumerates_and_invalidates_participants(self) -> None:
        _subject, _row = self._add_subject_and_row("B", ["FTI-DEP-A"])
        rows = dag.read_jsonl(self.dependencies)
        rows[0]["upstream_dependency_ids"] = ["FTI-DEP-B"]
        write_jsonl(self.dependencies, rows)
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A", "FTI-DEP-B"])
        self.assertTrue(any("FTI-DEP-A, FTI-DEP-B" in item for item in result["errors"]))

    def test_stale_changed_record_ids_must_equal_actual_changes(self) -> None:
        row = copy.deepcopy(self.row)
        row["subject_ref"]["subject_payload_sha256"] = "0" * 64
        row["state"] = "stale"
        row["downstream_ready"] = False
        row["invalidation"] = {
            "reason": "Subject changed.",
            "invalidated_at": "2026-08-18T00:00:00Z",
            "changed_record_ids": ["WRONG"],
        }
        write_jsonl(self.dependencies, [row])
        result = self._validate()
        self.assertFalse(result["pass"])
        self.assertTrue(any("does not equal actual changes" in item for item in result["errors"]))

    def test_failed_dependency_head_replay_invalidates_every_row(self) -> None:
        verifier = lambda **_kwargs: {"pass": False, "checks": 1, "errors": ["forged"]}
        with mock.patch.object(
            dag, "_load_dependency_head_verifier", return_value=verifier
        ), mock.patch.object(dag, "__file__", str(self.fixture_validator)):
            result = dag.validate_dependency_dag(
                project_root=self.project,
                dependency_path=self.dependencies,
                dependency_schema_path=self.control / "CANON_DEPENDENCY.schema.json",
                dependency_head_path=self.dependency_head,
                dependency_head_schema_path=self.control
                / "CANON_DEPENDENCY_HEAD.schema.json",
                subjects_path=self.subjects,
                subject_schema_path=self.control / "CANON_DEPENDENCY_SUBJECT.schema.json",
                subject_receipt_path=self.subject_receipt,
                heads_path=self.heads,
                head_schema_path=self.canon / "CANON_RECORD_HEAD.schema.json",
                requirements_path=self.canon / "LANGUAGE_CANON_REQUIREMENTS.json",
                source_schema_path=self.canon / "LANGUAGE_CANON.schema.json",
                archive_schema_path=self.canon / "ARCHIVE_MEMBER.schema.json",
                review_schema_path=self.canon / "CANON_REVIEW.schema.json",
                global_index_path=self.global_index,
                record_heads_receipt_path=self.record_heads_receipt,
                full_validation_receipt_path=self.full_receipt,
                isolated_test_mode=True,
            )
        self.assertFalse(result["pass"])
        self.assertEqual(result["invalidated_dependency_ids"], ["FTI-DEP-A"])

    def test_cli_override_cannot_select_alternate_record_head_universe(self) -> None:
        alternate = self.canon / "ALTERNATE_RECORD_HEADS.jsonl"
        shutil.copy2(self.heads, alternate)
        result = self._validate(heads_path=alternate)
        self.assertFalse(result["pass"])
        self.assertIn("FTI-DEP-A", result["invalidated_dependency_ids"])
        self.assertTrue(
            any(
                "dependency_head_binding:global_record_heads" in item
                for item in result["errors"]
            )
        )


if __name__ == "__main__":
    unittest.main()
