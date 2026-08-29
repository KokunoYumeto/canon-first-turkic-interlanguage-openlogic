#!/usr/bin/env python3
"""Isolated adversarial tests for the canon-dependency freeze head.

The fixture is deliberately tiny but exercises the complete replay chain: two
requirements lanes, local source bytes, lane manifests, empty exact archive
inventories, two independent reviews per lane, record heads and receipt, the
global index and both validation receipts, and a non-empty dependency-subject
registry.  Nothing in the live project is written by these tests.
"""

from __future__ import annotations

import copy
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from typing import Any

import build_canon_dependency_head as head
import build_canon_dependency_subjects as subject_builder
import canon_normative_contract as normative


HERE = pathlib.Path(__file__).resolve().parent
CANONICALIZATION = "json-sort-keys-utf8-no-ascii-escapes-v1"
STAMP = "2026-08-18T00:00:00+00:00"


def write_json(path: pathlib.Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "/n",
        encoding="utf-8",
        newline="/n",
    )


def write_jsonl(path: pathlib.Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = b"".join(head.canonical_json_bytes(row) + b"/n" for row in rows)
    path.write_bytes(payload)


def binding(path: pathlib.Path) -> dict[str, Any]:
    return {"sha256": head.sha256_file(path), "bytes": path.stat().st_size}


class MiniProject:
    """A valid, independently replayable dependency-head project."""

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root.resolve()
        self.control = self.root / "00_control"
        self.canon = self.root / "01_authority" / "language_canons"
        self.control.mkdir(parents=True)
        self.canon.mkdir(parents=True)
        self._install_controls()
        self._install_requirements_and_lanes()
        self._install_reviews_heads_and_index()
        self._install_full_validation_receipts()
        self._install_subject_registry()

    def _copy_control(self, filename: str) -> None:
        shutil.copy2(HERE / filename, self.control / filename)

    def _install_controls(self) -> None:
        for filename in (
            "CANON_DEPENDENCY_HEAD.schema.json",
            "build_canon_dependency_head.py",
            "canon_normative_contract.py",
            "CANON_DEPENDENCY_SCOPE.schema.json",
            "CANON_DEPENDENCY_SUBJECT.schema.json",
            "build_canon_dependency_subjects.py",
        ):
            self._copy_control(filename)

        (self.control / "ACTIVE_GOAL_4000.md").write_text(
            "Fixture goal: canon-first reconstruction./n", encoding="utf-8", newline="/n"
        )
        write_json(self.control / "CANON_DEPENDENCY.schema.json", {"type": "object"})
        (self.control / "validate_canon_dependency_dag.py").write_text(
            "# fixture dependency validator/n", encoding="utf-8", newline="/n"
        )
        (self.canon / "build_global_index.ps1").write_text(
            "# fixture global-index builder/n", encoding="utf-8", newline="/n"
        )
        for name in (
            "LANGUAGE_CANON.schema.json",
            "ARCHIVE_MEMBER.schema.json",
            "CANON_REVIEW.schema.json",
            "CANON_RECORD_HEAD.schema.json",
        ):
            write_json(
                self.canon / name,
                {
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "type": "object",
                },
            )

        # These scripts intentionally echo their stored receipts.  The freeze
        # builder must still reject forged receipts through independent replay.
        (self.canon / "build_canon_record_heads.py").write_text(
            "from pathlib import Path/n"
            "print(Path(__file__).with_name('GLOBAL_RECORD_HEADS_RECEIPT.json')"
            ".read_text(encoding='utf-8'))/n",
            encoding="utf-8",
            newline="/n",
        )
        (self.canon / "validate_full_language_canon.py").write_text(
            "from pathlib import Path/n"
            "print(Path(__file__).with_name('FULL_VALIDATION_RECEIPT.json')"
            ".read_text(encoding='utf-8'))/n",
            encoding="utf-8",
            newline="/n",
        )
        evidence = self.root / "evidence" / "subject.txt"
        evidence.parent.mkdir(parents=True)
        evidence.write_text("current downstream artifact/n", encoding="utf-8", newline="/n")
        self.subject_evidence = evidence

    def _install_requirements_and_lanes(self) -> None:
        goal = self.control / "ACTIVE_GOAL_4000.md"
        self.requirements: dict[str, Any] = {
            "schema_version": "turkic-language-canon-requirements-v3",
            "goal_revision_sha256": head.sha256_file(goal),
            "policy": {
                "safe_archive_extraction_required": True,
                "archive_path_traversal_rejected": True,
                "precanon_realizations_provisional": True,
                "no_prestige_or_state_majority_priority": True,
                "canon_is_continuous_dependency": True,
                "two_independent_reviews_required": True,
                "source_decision_artifact_dag_required": True,
                "transitive_invalidation_required": True,
                "model_knowledge_is_evidence": False,
            },
            "seal_rules": {
                "service_language_tag_required_for_role_source": True,
                "downstream_ready_requires_sources_not_gaps": True,
                "standard_turkish_may_not_fill_service_roles": True,
                "decision_evidence_policy": {
                    "second_review_must_adversely_inspect_exact_local_bytes": True,
                    "downstream_ready_false_until_rederived": True,
                    "historical_pass_is_not_current_credit": True,
                },
            },
            "required_roles": list(normative.EXPECTED_REQUIRED_ROLES),
            "service_canons": [
                {
                    "canon_id": item["canon_id"],
                    "shelf": item["shelf"],
                    "primary_tags": list(item["primary_tags"]),
                    "required_additional_scripts": list(
                        item["required_additional_scripts"]
                    ),
                    "service_status": item["service_status"],
                }
                for item in normative.EXPECTED_SERVICE_CANONS
            ],
            "mandatory_community_baselines": [
                {
                    "baseline_id": item["baseline_id"],
                    "shelf": item["shelf"],
                    "language_tags": list(item["language_tags"]),
                    "coverage_claim": item["coverage_claim"],
                }
                for item in normative.EXPECTED_COMMUNITY_BASELINES
            ],
        }
        self.requirements_path = self.canon / "LANGUAGE_CANON_REQUIREMENTS.json"
        write_json(self.requirements_path, self.requirements)

        self.lanes = [
            {
                "canon_id": lane["canon_id"],
                "lane_type": "service_canon",
                "shelf": lane["shelf"],
                "record_id": f"SRC-{lane['canon_id'].removeprefix('CANON-')}-1",
                "source_role": normative.EXPECTED_REQUIRED_ROLES[0],
            }
            for lane in self.requirements["service_canons"]
        ] + [
            {
                "canon_id": lane["baseline_id"],
                "lane_type": "community_baseline",
                "shelf": lane["shelf"],
                "record_id": f"SRC-{lane['baseline_id'].removeprefix('BASELINE-')}-1",
                "source_role": "community_access",
            }
            for lane in self.requirements["mandatory_community_baselines"]
        ]
        self.service_lane_dir = self.canon / self.lanes[0]["shelf"]
        self.records: dict[str, dict[str, Any]] = {}
        for lane in self.lanes:
            lane_dir = self.canon / lane["shelf"]
            lane_dir.mkdir(parents=True)
            source = lane_dir / "source.txt"
            source.write_text(
                f"canonical fixture bytes for {lane['canon_id']}/n",
                encoding="utf-8",
                newline="/n",
            )
            record = {
                "record_type": "source",
                "canon_record_id": lane["record_id"],
                "canon_id": lane["canon_id"],
                "source_role": lane["source_role"],
                "materialized_path": "source.txt",
                "bytes": source.stat().st_size,
                "sha256": head.sha256_file(source),
                "retrieved_at": STAMP,
                "extraction": {"state": "standalone"},
            }
            self.records[lane["record_id"]] = record
            write_jsonl(lane_dir / "MANIFEST.jsonl", [record])
            write_jsonl(lane_dir / "ARCHIVE_MEMBERS.jsonl", [])

    def _review_artifacts(self) -> dict[str, dict[str, Any]]:
        paths = {
            "archive_member_schema": self.canon / "ARCHIVE_MEMBER.schema.json",
            "language_canon_schema": self.canon / "LANGUAGE_CANON.schema.json",
            "canon_review_schema": self.canon / "CANON_REVIEW.schema.json",
            "language_canon_requirements": self.requirements_path,
        }
        return {key: binding(path) for key, path in paths.items()}

    @staticmethod
    def _review_rows(
        lane: dict[str, str], expected: dict[str, Any]
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        check_names = (
            "exact_local_bytes",
            "content_language_classification",
            "role_assignment",
            "rights_and_access",
            "claim_limits",
            "target_specific_extent",
        )
        aggregate = expected["local_source_aggregate"]["aggregate_sha256"]
        for index, kind in enumerate(("content_provenance", "independent_adverse"), 1):
            row: dict[str, Any] = {
                "review_id": f"REVIEW-{lane['canon_id']}-{index}",
                "reviewer_id": f"fixture-reviewer-{index}",
                "review_kind": kind,
                "lane_id": lane["canon_id"],
                "lane_type": lane["lane_type"],
                "shelf": lane["shelf"],
                "verdict": "pass",
                "model_knowledge_used_as_evidence": False,
                "checks": {
                    name: {"status": "pass", "source_aggregate_sha256": aggregate}
                    for name in check_names
                },
                "findings": [],
            }
            row.update(copy.deepcopy(expected))
            rows.append(row)
        return rows

    def _install_reviews_heads_and_index(self) -> None:
        artifacts = self._review_artifacts()
        lane_evidence: dict[str, dict[str, Any]] = {}
        for lane in self.lanes:
            lane_dir = self.canon / lane["shelf"]
            manifest = lane_dir / "MANIFEST.jsonl"
            inventory = lane_dir / "ARCHIVE_MEMBERS.jsonl"
            records = [self.records[lane["record_id"]]]
            expected = head._review_bindings(manifest, records, inventory, [], artifacts)
            reviews = self._review_rows(lane, expected)
            reviews_path = lane_dir / "CANON_REVIEWS.jsonl"
            write_jsonl(reviews_path, reviews)
            ordered = sorted(reviews, key=lambda row: row["review_kind"])
            lane_evidence[lane["shelf"]] = {
                "lane": lane,
                "manifest_path": head.relative_posix(self.canon, manifest),
                "manifest_sha": head.sha256_file(manifest),
                "inventory_path": head.relative_posix(self.canon, inventory),
                "inventory_sha": head.sha256_file(inventory),
                "reviews_path": head.relative_posix(self.canon, reviews_path),
                "reviews_sha": head.sha256_file(reviews_path),
                "aggregate_sha": expected["local_source_aggregate"]["aggregate_sha256"],
                "review_ids": [row["review_id"] for row in ordered],
                "reviewer_ids": [row["reviewer_id"] for row in ordered],
                "review_kinds": [row["review_kind"] for row in ordered],
                "review_payload_sha256s": [head.canonical_sha256(row) for row in ordered],
            }

        record_heads: list[dict[str, Any]] = []
        for identity in sorted(self.records):
            record = self.records[identity]
            lane = next(row for row in self.lanes if row["canon_id"] == record["canon_id"])
            evidence = lane_evidence[lane["shelf"]]
            record_heads.append(
                {
                    "schema_version": "turkic-language-canon-record-head-v3",
                    "record_id": identity,
                    "record_type": record["record_type"],
                    "canon_id": record["canon_id"],
                    "lane_type": lane["lane_type"],
                    "shelf": lane["shelf"],
                    "manifest_path": evidence["manifest_path"],
                    "lane_manifest_sha256": evidence["manifest_sha"],
                    "archive_inventory_path": evidence["inventory_path"],
                    "archive_inventory_sha256": evidence["inventory_sha"],
                    "archive_inventory_member_count": 0,
                    "lane_reviews_path": evidence["reviews_path"],
                    "lane_reviews_sha256": evidence["reviews_sha"],
                    "local_source_aggregate_sha256": evidence["aggregate_sha"],
                    "review_ids": evidence["review_ids"],
                    "reviewer_ids": evidence["reviewer_ids"],
                    "review_kinds": evidence["review_kinds"],
                    "review_payload_sha256s": evidence["review_payload_sha256s"],
                    "lane_review_contract_status": "pass",
                    "record_payload_canonicalization": CANONICALIZATION,
                    "record_payload_sha256": head.canonical_sha256(record),
                    "source_role": record["source_role"],
                    "source_sha256": record["sha256"],
                    "source_bytes": record["bytes"],
                }
            )
        self.record_heads_path = self.canon / "GLOBAL_RECORD_HEADS.jsonl"
        write_jsonl(self.record_heads_path, record_heads)

        receipt = {
            "schema_version": "turkic-language-canon-record-heads-receipt-v3",
            "canonicalization": CANONICALIZATION,
            "builder_sha256": head.sha256_file(self.canon / "build_canon_record_heads.py"),
            "head_schema_sha256": head.sha256_file(self.canon / "CANON_RECORD_HEAD.schema.json"),
            "archive_inventory_schema_sha256": head.sha256_file(
                self.canon / "ARCHIVE_MEMBER.schema.json"
            ),
            "source_schema_sha256": head.sha256_file(self.canon / "LANGUAGE_CANON.schema.json"),
            "review_schema_sha256": head.sha256_file(self.canon / "CANON_REVIEW.schema.json"),
            "requirements_sha256": head.sha256_file(self.requirements_path),
            "two_review_gate_required": True,
            "records": len(self.records),
            "sources": len(self.records),
            "gaps": 0,
            "record_heads_sha256": head.sha256_file(self.record_heads_path),
            "manifest_sha256_by_shelf": {
                shelf: lane_evidence[shelf]["manifest_sha"] for shelf in sorted(lane_evidence)
            },
            "archive_inventory_sha256_by_shelf": {
                shelf: lane_evidence[shelf]["inventory_sha"] for shelf in sorted(lane_evidence)
            },
            "reviews_sha256_by_shelf": {
                shelf: lane_evidence[shelf]["reviews_sha"] for shelf in sorted(lane_evidence)
            },
            "local_source_aggregate_sha256_by_shelf": {
                shelf: lane_evidence[shelf]["aggregate_sha"] for shelf in sorted(lane_evidence)
            },
        }
        self.record_receipt_path = self.canon / "GLOBAL_RECORD_HEADS_RECEIPT.json"
        write_json(self.record_receipt_path, receipt)

        self.global_index_path = self.canon / "GLOBAL_INDEX.jsonl"
        write_jsonl(
            self.global_index_path,
            [self.records[identity] for identity in sorted(self.records)],
        )

    def _install_full_validation_receipts(self) -> None:
        validator = self.canon / "validate_full_language_canon.py"
        role_accounting = [
            {
                "canon_id": lane["canon_id"],
                "source_role": role,
                "sources": 1,
                "eligible_sources": 1,
                "eligible_source_ids": [lane["record_id"]],
                "verified_gap_ids": [],
                "status": "source",
            }
            for lane in self.lanes
            if lane["lane_type"] == "service_canon"
            for role in self.requirements["required_roles"]
        ]
        script_accounting = [
            {
                "canon_id": lane["canon_id"],
                "language_tag": tag,
                "status": "source",
            }
            for lane in self.requirements["service_canons"]
            for tag in lane["required_additional_scripts"]
        ]
        community_baseline_accounting = [
            {
                "baseline_id": lane["baseline_id"],
                "language_tag": tag,
                "status": "source",
            }
            for lane in self.requirements["mandatory_community_baselines"]
            for tag in lane["language_tags"]
        ]
        review_accounting = [
            {
                "lane_id": lane["canon_id"],
                "lane_type": lane["lane_type"],
                "shelf": lane["shelf"],
                "status": "pass",
                "review_records": 2,
            }
            for lane in self.lanes
        ]
        full = {
            "schema_version": "turkic-language-canon-full-validation-v3",
            "validation_mode": "full",
            "global_index_checked": True,
            "records": len(self.records),
            "sources": len(self.records),
            "gaps": 0,
            "archive_members": 0,
            "checks": 37,
            "errors": 0,
            "pass": True,
            "accounted_complete": True,
            "source_complete": True,
            "review_complete": True,
            "downstream_rederivation_ready": True,
            "lane_counts": {
                "community_baseline": sum(
                    lane["lane_type"] == "community_baseline" for lane in self.lanes
                ),
                "service_canon": sum(
                    lane["lane_type"] == "service_canon" for lane in self.lanes
                ),
            },
            "role_accounting": role_accounting,
            "script_accounting": script_accounting,
            "community_baseline_accounting": community_baseline_accounting,
            "review_accounting": review_accounting,
            "evidence_hashes": {
                "validator_sha256": head.sha256_file(validator),
                "schema_sha256": head.sha256_file(self.canon / "LANGUAGE_CANON.schema.json"),
                "archive_inventory_schema_sha256": head.sha256_file(
                    self.canon / "ARCHIVE_MEMBER.schema.json"
                ),
                "review_schema_sha256": head.sha256_file(self.canon / "CANON_REVIEW.schema.json"),
                "requirements_sha256": head.sha256_file(self.requirements_path),
                "global_index_sha256": head.sha256_file(self.global_index_path),
            },
            "error_messages": [],
            "validated_at": STAMP,
            "root": str(self.canon.resolve()),
        }
        self.full_receipt_path = self.canon / "FULL_VALIDATION_RECEIPT.json"
        write_json(self.full_receipt_path, full)

        expected_role_rows = [
            {
                "canon_id": row["canon_id"],
                "source_role": row["source_role"],
                "source_count": row["sources"],
                "eligible_source_count": row["eligible_sources"],
                "eligible_source_ids": row["eligible_source_ids"],
                "verified_gap_ids": row["verified_gap_ids"],
                "status": row["status"],
                "accounted": True,
                "satisfied_by_source": True,
            }
            for row in role_accounting
        ]
        build_receipt = {
            "schema_version": "turkic-language-canon-build-receipt-v1",
            "generated_at": STAMP,
            "manifests": [f"{lane['shelf']}/MANIFEST.jsonl" for lane in self.lanes],
            "check_only": False,
            "records": len(self.records),
            "sources": len(self.records),
            "gaps": 0,
            "index_sha256": head.sha256_file(self.global_index_path),
            "all_required_roles_accounted": True,
            "all_required_roles_source_satisfied": True,
            "role_accounting": expected_role_rows,
            "pre_index_validation": {
                "schema_version": "turkic-language-canon-full-validation-v3",
                "errors": 0,
                "source_complete": True,
                "review_complete": True,
                "validator_sha256": head.sha256_file(validator),
                "requirements_sha256": head.sha256_file(self.requirements_path),
            },
            "full_validation": {
                "checks": full["checks"],
                "errors": 0,
                "downstream_rederivation_ready": True,
                "global_index_sha256": head.sha256_file(self.global_index_path),
            },
        }
        self.build_receipt_path = self.canon / "BUILD_RECEIPT.json"
        write_json(self.build_receipt_path, build_receipt)

    def _install_subject_registry(self) -> None:
        scope = {
            "schema_version": "turkic-canon-dependency-scope-v1",
            "scope_id": "FTI-SCOPE-TEST",
            "content_binding": "sha256-and-byte-count-pinned",
            "inputs": [
                {
                    "input_id": "FTI-SCOPE-IN-TEST",
                    "path": "evidence/subject.txt",
                    "format": "whole_file",
                    "kind": "artifact",
                    "file_sha256": head.sha256_file(self.subject_evidence),
                    "file_bytes": self.subject_evidence.stat().st_size,
                    "binding_mode": "whole_file",
                    "selection": {
                        "mode": "whole_file",
                        "identifier": "ARTIFACT-TEST-1",
                        "status": "current",
                    },
                }
            ],
        }
        self.scope_path = self.control / "CANON_DEPENDENCY_SCOPE.json"
        write_json(self.scope_path, scope)
        self.subjects_path = self.control / "CANON_DEPENDENCY_SUBJECTS.jsonl"
        self.subject_receipt_path = self.control / "CANON_DEPENDENCY_SUBJECTS_BUILD.json"
        subject_builder.build_dependency_subjects(
            project_root=self.root,
            scope_path=self.scope_path,
            scope_schema_path=self.control / "CANON_DEPENDENCY_SCOPE.schema.json",
            subject_schema_path=self.control / "CANON_DEPENDENCY_SUBJECT.schema.json",
            output_path=self.subjects_path,
            receipt_path=self.subject_receipt_path,
            builder_path=self.control / "build_canon_dependency_subjects.py",
        )

    def build_head(self) -> dict[str, Any]:
        return head.build_dependency_head(
            self.root,
            schema_path=self.control / "CANON_DEPENDENCY_HEAD.schema.json",
            isolated_test_mode=True,
        )

    def write_head(self) -> pathlib.Path:
        path = self.control / "CANON_DEPENDENCY_HEAD.json"
        path.write_bytes(head.head_bytes(self.build_head()))
        return path


class DependencyHeadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="dependency-head-test-")
        self.root = pathlib.Path(self.temporary.name) / "project"
        self.fixture = MiniProject(self.root)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def assert_build_rejected(self, fragment: str) -> str:
        with self.assertRaises(head.FreezeHeadError) as caught:
            self.fixture.build_head()
        rendered = str(caught.exception)
        self.assertIn(fragment.lower(), rendered.lower())
        return rendered

    def test_valid_build_and_existing_head_check_only_api_and_cli(self) -> None:
        built = self.fixture.build_head()
        self.assertEqual("FTI-SCOPE-TEST", built["verification"]["subject_registry"]["scope_id"])
        self.assertEqual(12, built["verification"]["record_heads"]["record_count"])
        self.assertFalse((self.fixture.control / "CANON_DEPENDENCY_HEAD.json").exists())

        head_path = self.fixture.write_head()
        result = head.validate_existing_head(
            self.fixture.root,
            head_path,
            self.fixture.control / "CANON_DEPENDENCY_HEAD.schema.json",
            isolated_test_mode=True,
        )
        self.assertTrue(result["pass"], result)
        self.assertEqual([], result["errors"])

        completed = subprocess.run(
            [
                sys.executable,
                str(self.fixture.control / "build_canon_dependency_head.py"),
                "--project-root",
                str(self.fixture.root),
                "--check-only",
                "--isolated-test-fixture",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(0, completed.returncode, completed.stderr)
        self.assertTrue(json.loads(completed.stdout)["pass"])

    def test_loose_globals_are_unavailable_without_isolated_test_gate(self) -> None:
        with self.assertRaises(head.FreezeHeadError) as caught:
            head.build_dependency_head(
                self.fixture.root,
                schema_path=self.fixture.control / "CANON_DEPENDENCY_HEAD.schema.json",
            )
        self.assertIn("global-publication resolver", str(caught.exception))

    def test_pointer_swap_during_build_invalidates_identical_artifact_bytes(self) -> None:
        artifacts, _fixture_publication = head.resolve_isolated_test_publication(
            self.fixture.root
        )
        publication = {
            "mode": "authoritative_pointer_bundle",
            "publication_id": "fixture-publication-v1",
            "pointer_sha256": "1" * 64,
            "pointer_bytes": 100,
            "bundle_directory": "01_authority/language_canons/global_publications/fixture-publication-v1",
            "bundle_manifest_sha256": "2" * 64,
            "bundle_manifest_bytes": 100,
            "content_set_sha256": "3" * 64,
            "artifact_names": list(head.BUNDLE_ARTIFACT_LABELS.values()),
            "counts": {"records": 12, "sources": 12, "gaps": 0},
        }
        successor = copy.deepcopy(publication)
        successor["pointer_sha256"] = "4" * 64
        with mock.patch.object(
            head,
            "resolve_authoritative_publication",
            side_effect=[(artifacts, publication), (artifacts, successor)],
        ):
            with self.assertRaises(head.FreezeHeadError) as caught:
                head.build_dependency_head(
                    self.fixture.root,
                    schema_path=self.fixture.control / "CANON_DEPENDENCY_HEAD.schema.json",
                )
        self.assertIn("pointer/bundle changed", str(caught.exception))

    def test_isolated_fixture_mode_cannot_write_a_head(self) -> None:
        head_path = self.fixture.control / "CANON_DEPENDENCY_HEAD.json"
        completed = subprocess.run(
            [
                sys.executable,
                str(self.fixture.control / "build_canon_dependency_head.py"),
                "--project-root",
                str(self.fixture.root),
                "--write",
                "--isolated-test-fixture",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertNotEqual(0, completed.returncode)
        self.assertFalse(head_path.exists())
        self.assertIn("read-only", completed.stderr)

    def test_prior_head_is_rejected_after_publication_identity_changes(self) -> None:
        head_path = self.fixture.write_head()
        current_artifacts, current_publication = head.resolve_isolated_test_publication(
            self.fixture.root
        )
        successor = copy.deepcopy(current_publication)
        successor["fixture_global_artifact_set_sha256"] = "f" * 64
        with mock.patch.object(
            head,
            "resolve_isolated_test_publication",
            return_value=(current_artifacts, successor),
        ):
            result = head.validate_existing_head(
                self.fixture.root,
                head_path,
                self.fixture.control / "CANON_DEPENDENCY_HEAD.schema.json",
                isolated_test_mode=True,
            )
        self.assertFalse(result["pass"])
        self.assertTrue(
            any("pointer/bundle/content-set identity is stale" in item for item in result["errors"]),
            result["errors"],
        )

    def test_missing_required_current_input_fails_closed(self) -> None:
        self.fixture.global_index_path.unlink()
        self.assert_build_rejected("required freeze artifact is absent")

    def test_requirements_policy_mutation_is_rejected(self) -> None:
        value = json.loads(self.fixture.requirements_path.read_text(encoding="utf-8"))
        value["policy"]["no_prestige_or_state_majority_priority"] = False
        write_json(self.fixture.requirements_path, value)
        self.assert_build_rejected("critical requirements policy is not true")

    def test_exact_requirements_roster_shrink_is_rejected(self) -> None:
        value = json.loads(self.fixture.requirements_path.read_text(encoding="utf-8"))
        removed = value["required_roles"].pop()
        write_json(self.fixture.requirements_path, value)
        rendered = self.assert_build_rejected("normative canon roster mismatch")
        self.assertIn("exact eight-role contract", rendered)
        self.assertNotIn(removed, value["required_roles"])

    def test_existing_head_rejects_any_requirements_byte_mutation(self) -> None:
        head_path = self.fixture.write_head()
        value = json.loads(self.fixture.requirements_path.read_text(encoding="utf-8"))
        value["fixture_note"] = "mutated after freeze"
        write_json(self.fixture.requirements_path, value)
        result = head.validate_existing_head(
            self.fixture.root,
            head_path,
            self.fixture.control / "CANON_DEPENDENCY_HEAD.schema.json",
            isolated_test_mode=True,
        )
        self.assertFalse(result["pass"])
        self.assertIn("pinned artifact", " ".join(result["errors"]).lower())

    def test_malformed_current_review_is_rejected(self) -> None:
        reviews = self.fixture.service_lane_dir / "CANON_REVIEWS.jsonl"
        rows = head.read_jsonl(reviews)
        del rows[0]["checks"]["rights_and_access"]
        write_jsonl(reviews, rows)
        self.assert_build_rejected("incomplete review checks")

    def test_malformed_archive_inventory_is_rejected(self) -> None:
        inventory = self.fixture.service_lane_dir / "ARCHIVE_MEMBERS.jsonl"
        write_jsonl(inventory, [{"canon_record_id": "FORGED-ARCHIVE-MEMBER"}])
        self.assert_build_rejected("orphan archive member")

    def test_stale_global_index_is_rejected_before_receipt_credit(self) -> None:
        rows = head.read_jsonl(self.fixture.global_index_path)
        rows[0]["source_role"] = "forged-role"
        write_jsonl(self.fixture.global_index_path, rows)
        self.assert_build_rejected("global_index payload differs from manifest")

    def test_forged_record_head_receipt_is_independently_rejected(self) -> None:
        receipt = json.loads(self.fixture.record_receipt_path.read_text(encoding="utf-8"))
        receipt["records"] = 999
        write_json(self.fixture.record_receipt_path, receipt)
        # The fixture builder echoes the forged receipt, so equality with the
        # builder process alone would pass.  Independent replay must reject it.
        self.assert_build_rejected("does not independently replay exactly")

    def test_forged_global_build_receipt_is_independently_rejected(self) -> None:
        receipt = json.loads(self.fixture.build_receipt_path.read_text(encoding="utf-8"))
        receipt["records"] = 999
        write_json(self.fixture.build_receipt_path, receipt)
        self.assert_build_rejected("stale records")

    def test_forged_full_validation_receipt_is_independently_rejected(self) -> None:
        receipt = json.loads(self.fixture.full_receipt_path.read_text(encoding="utf-8"))
        receipt["sources"] = 999
        write_json(self.fixture.full_receipt_path, receipt)
        # The fixture validator echoes this same forged receipt.  Independent
        # comparison to the replayed manifests must still fail.
        self.assert_build_rejected("record counts differ")

    def test_control_mutated_by_replay_subprocess_is_rejected(self) -> None:
        builder = self.fixture.canon / "build_canon_record_heads.py"
        builder.write_text(
            "from pathlib import Path/n"
            "here = Path(__file__)/n"
            "receipt = here.with_name('GLOBAL_RECORD_HEADS_RECEIPT.json').read_text(encoding='utf-8')/n"
            "(here.parents[2] / '00_control' / 'ACTIVE_GOAL_4000.md').write_text('mutated during replay//n', encoding='utf-8')/n"
            "print(receipt)/n",
            encoding="utf-8",
            newline="/n",
        )
        receipt = json.loads(self.fixture.record_receipt_path.read_text(encoding="utf-8"))
        receipt["builder_sha256"] = head.sha256_file(builder)
        write_json(self.fixture.record_receipt_path, receipt)
        self.assert_build_rejected("freeze artifacts changed during verification")

    def test_source_mutated_by_validator_is_rejected_by_final_rehash(self) -> None:
        validator = self.fixture.canon / "validate_full_language_canon.py"
        service_shelf = self.fixture.lanes[0]["shelf"]
        validator.write_text(
            "from pathlib import Path/n"
            "here = Path(__file__)/n"
            "receipt = here.with_name('FULL_VALIDATION_RECEIPT.json').read_text(encoding='utf-8')/n"
            f"(here.with_name({service_shelf!r}) / 'source.txt').write_text('mutated during validation//n', encoding='utf-8')/n"
            "print(receipt)/n",
            encoding="utf-8",
            newline="/n",
        )
        validator_sha = head.sha256_file(validator)
        full = json.loads(self.fixture.full_receipt_path.read_text(encoding="utf-8"))
        full["evidence_hashes"]["validator_sha256"] = validator_sha
        write_json(self.fixture.full_receipt_path, full)
        build = json.loads(self.fixture.build_receipt_path.read_text(encoding="utf-8"))
        build["pre_index_validation"]["validator_sha256"] = validator_sha
        write_json(self.fixture.build_receipt_path, build)
        self.assert_build_rejected("materialized source changed before final rehash")

    def test_lane_control_mutated_during_source_audit_is_rejected(self) -> None:
        validator = self.fixture.canon / "validate_full_language_canon.py"
        service_shelf = self.fixture.lanes[0]["shelf"]
        validator.write_text(
            "from pathlib import Path/n"
            "here = Path(__file__)/n"
            "receipt = here.with_name('FULL_VALIDATION_RECEIPT.json').read_text(encoding='utf-8')/n"
            f"reviews = here.with_name({service_shelf!r}) / 'CANON_REVIEWS.jsonl'/n"
            "reviews.write_bytes(reviews.read_bytes() + b'//n')/n"
            "print(receipt)/n",
            encoding="utf-8",
            newline="/n",
        )
        validator_sha = head.sha256_file(validator)
        full = json.loads(self.fixture.full_receipt_path.read_text(encoding="utf-8"))
        full["evidence_hashes"]["validator_sha256"] = validator_sha
        write_json(self.fixture.full_receipt_path, full)
        build = json.loads(self.fixture.build_receipt_path.read_text(encoding="utf-8"))
        build["pre_index_validation"]["validator_sha256"] = validator_sha
        write_json(self.fixture.build_receipt_path, build)
        self.assert_build_rejected("changed before final lane-control rehash")

    def test_subject_scope_path_escape_is_rejected(self) -> None:
        scope = json.loads(self.fixture.scope_path.read_text(encoding="utf-8"))
        scope["inputs"][0]["path"] = "../outside.txt"
        write_json(self.fixture.scope_path, scope)
        self.assert_build_rejected("subject scope/schema replay failed")

    def test_empty_subject_registry_is_rejected(self) -> None:
        self.fixture.subjects_path.write_bytes(b"")
        self.assert_build_rejected("required freeze artifact is empty")

    def test_scope_id_without_fti_scope_prefix_is_schema_rejected(self) -> None:
        scope = json.loads(self.fixture.scope_path.read_text(encoding="utf-8"))
        scope["scope_id"] = "TEST"
        write_json(self.fixture.scope_path, scope)
        self.assert_build_rejected("subject scope/schema replay failed")


class ProductionPublicationResolutionTests(unittest.TestCase):
    def test_default_resolution_binds_bundle_and_ignores_loose_global_views(self) -> None:
        artifacts, publication = head.resolve_authoritative_publication(
            head.PROJECT, include_static_artifacts=False
        )
        self.assertEqual("authoritative_pointer_bundle", publication["mode"])
        self.assertEqual(
            artifacts["global_publication_pointer"]["sha256"],
            publication["pointer_sha256"],
        )
        self.assertEqual(
            artifacts["global_publication_bundle_manifest"]["sha256"],
            publication["bundle_manifest_sha256"],
        )
        bundle_prefix = publication["bundle_directory"] + "/"
        for label in head.BUNDLE_ARTIFACT_LABELS:
            self.assertTrue(artifacts[label]["path"].startswith(bundle_prefix))
            self.assertNotEqual(
                f"01_authority/language_canons/{head.BUNDLE_ARTIFACT_LABELS[label]}",
                artifacts[label]["path"],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
