#!/usr/bin/env python3
"""Hostile completeness tests for the independent required-product universe."""

from __future__ import annotations

import csv
import io
import json
import pathlib
import shutil
import tempfile
import unittest

from build_required_product_universe import (
    CONTROL,
    UniverseBuildError,
    build_universe,
    canonical_sha256,
    sha256_bytes,
)


class RequiredProductUniverseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name) / "project"
        self.control = self.root / "00_control"
        self.authority = self.root / "01_authority"
        self.manifest_dir = self.root / "02_manifest"
        self.register = self.root / "03_register"
        self.closure = self.root.parent / "open_logic" / "olp_tr_9620cc7" / "control" / "CLOSURE_0722.csv"
        for path in (self.control, self.authority / "language_canons", self.manifest_dir, self.register, self.closure.parent):
            path.mkdir(parents=True, exist_ok=True)
        for name in (
            "PRODUCT_REQUIREMENTS.schema.json",
            "REQUIRED_PRODUCT_UNIVERSE_ROW.schema.json",
            "REQUIRED_PRODUCT_UNIVERSE_RECEIPT.schema.json",
        ):
            shutil.copyfile(CONTROL / name, self.control / name)
        shutil.copyfile(CONTROL / "canon_normative_contract.py", self.control / "canon_normative_contract.py")
        self.decisions = self.control / "DECISIONS.jsonl"
        self.lexicon = self.register / "LEXICON.tsv"
        self.morphemes = self.register / "MORPHEMES.tsv"
        self.script_profiles = self.register / "SCRIPT_PROFILES.tsv"
        shutil.copyfile(CONTROL / "DECISIONS.jsonl", self.decisions)
        shutil.copyfile(CONTROL.parent / "03_register/LEXICON.tsv", self.lexicon)
        shutil.copyfile(CONTROL.parent / "03_register/MORPHEMES.tsv", self.morphemes)
        shutil.copyfile(CONTROL.parent / "03_register/SCRIPT_PROFILES.tsv", self.script_profiles)

        self.goal = self.control / "ACTIVE_GOAL_4000.md"
        self.goal.write_bytes(b"# Isolated exact 722-unit goal/n")
        self.manifest = self.manifest_dir / "CORPUS_MANIFEST.tsv"
        self._write_manifest()
        self._write_closure()

        canon = json.loads((CONTROL.parent / "01_authority/language_canons/LANGUAGE_CANON_REQUIREMENTS.json").read_text(encoding="utf-8"))
        canon["goal_revision_sha256"] = sha256_bytes(self.goal.read_bytes())
        self.canon_requirements = self.authority / "language_canons" / "LANGUAGE_CANON_REQUIREMENTS.json"
        self._write_json(self.canon_requirements, canon)

        self.corpus_authority = self.authority / "CORPUS_AUTHORITY.json"
        self._write_corpus_authority()
        self.requirements = json.loads((CONTROL / "PRODUCT_REQUIREMENTS.json").read_text(encoding="utf-8"))
        self._refresh_all_bindings()
        self.requirements_path = self.control / "PRODUCT_REQUIREMENTS.json"
        self._write_requirements()
        # If the builder ever starts consulting the mutable scope, this poison file will break the success test.
        (self.control / "CANON_DEPENDENCY_SCOPE.json").write_text("{not-json", encoding="utf-8")

    @staticmethod
    def _write_json(path: pathlib.Path, value: object) -> None:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "/n", encoding="utf-8", newline="/n")

    def _manifest_rows(self) -> list[dict[str, str]]:
        return [
            {
                "olp_id": f"OLP-{number:04d}",
                "stable_order": str(number),
                "source_path": f"content/unit-{number:04d}.tex",
                "source_sha256": f"{number:064x}",
                "source_bytes": str(1000 + number),
                "source_role": "reader_unit",
                "reader_reachable": "true" if number <= 700 else "false",
            }
            for number in range(1, 723)
        ]

    def _write_manifest(self, rows: list[dict[str, str]] | None = None) -> None:
        rows = rows if rows is not None else self._manifest_rows()
        fields = ["olp_id", "stable_order", "source_path", "source_sha256", "source_bytes", "source_role", "reader_reachable"]
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields, delimiter="/t", lineterminator="/n")
        writer.writeheader()
        writer.writerows(rows)
        self.manifest.write_text(buffer.getvalue(), encoding="utf-8", newline="/n")

    def _write_closure(self, rows: list[dict[str, str]] | None = None) -> None:
        if rows is None:
            rows = [
                {
                    "closure_id": row["olp_id"],
                    "stable_order": row["stable_order"],
                    "source_commit": "9620cc73f9c8e0ad003c514a5d3748f29611c4c0",
                    "source_path": row["source_path"],
                    "source_sha256": row["source_sha256"],
                    "source_bytes": row["source_bytes"],
                }
                for row in self._manifest_rows()
            ]
        fields = ["closure_id", "stable_order", "source_commit", "source_path", "source_sha256", "source_bytes"]
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="/n")
        writer.writeheader()
        writer.writerows(rows)
        self.closure.write_text(buffer.getvalue(), encoding="utf-8", newline="/n")

    def _identity_hash(self) -> str:
        identities = [
            {
                "olp_id": row["olp_id"],
                "stable_order": int(row["stable_order"]),
                "source_path": row["source_path"],
                "source_sha256": row["source_sha256"],
                "source_bytes": int(row["source_bytes"]),
                "source_role": row["source_role"],
                "reader_reachable": row["reader_reachable"],
            }
            for row in self._read_manifest()
        ]
        return canonical_sha256(identities)

    def _read_manifest(self) -> list[dict[str, str]]:
        with self.manifest.open("r", encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream, delimiter="/t"))

    @staticmethod
    def _read_tsv(path: pathlib.Path) -> tuple[list[str], list[dict[str, str]]]:
        with path.open("r", encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="/t")
            return list(reader.fieldnames or []), list(reader)

    @staticmethod
    def _write_tsv(path: pathlib.Path, fields: list[str], rows: list[dict[str, str]]) -> None:
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields, delimiter="/t", lineterminator="/n")
        writer.writeheader()
        writer.writerows(rows)
        path.write_text(buffer.getvalue(), encoding="utf-8", newline="/n")

    def _write_corpus_authority(self) -> None:
        closure_data = self.closure.read_bytes()
        value = {
            "schema": "turkic-interlanguage-openlogic-authority-v1",
            "source_commit": "9620cc73f9c8e0ad003c514a5d3748f29611c4c0",
            "closure": {
                "path": "../../open_logic/olp_tr_9620cc7/control/CLOSURE_0722.csv",
                "rows": 722,
                "bytes": len(closure_data),
                "sha256": sha256_bytes(closure_data),
            },
            "turkish_role": "complete witness and terminology evidence; never semantic pivot",
            "human_gate": False,
        }
        self._write_json(self.corpus_authority, value)

    def _pin(self, key: str, path: pathlib.Path) -> None:
        data = path.read_bytes()
        binding = self.requirements["authority_bindings"][key]
        binding["bytes"] = len(data)
        binding["sha256"] = sha256_bytes(data)

    def _refresh_all_bindings(self) -> None:
        self._pin("active_goal", self.goal)
        self._pin("canon_normative_contract", self.control / "canon_normative_contract.py")
        self._pin("corpus_authority", self.corpus_authority)
        self._pin("corpus_manifest", self.manifest)
        self._pin("frozen_closure", self.closure)
        self._pin("language_canon_requirements", self.canon_requirements)
        self._pin("decisions", self.decisions)
        self._pin("lexicon", self.lexicon)
        self._pin("morphemes", self.morphemes)
        self._pin("script_profiles", self.script_profiles)
        self.requirements["unit_contract"]["identity_set_sha256"] = self._identity_hash()

    def _write_requirements(self) -> None:
        self._write_json(self.requirements_path, self.requirements)

    def _build(self) -> tuple[bytes, dict[str, object]]:
        return build_universe(
            self.root,
            self.requirements_path,
            self.control / "PRODUCT_REQUIREMENTS.schema.json",
            self.control / "REQUIRED_PRODUCT_UNIVERSE_ROW.schema.json",
            self.control / "REQUIRED_PRODUCT_UNIVERSE_RECEIPT.schema.json",
            self.control / "REQUIRED_PRODUCT_UNIVERSE.jsonl",
        )

    def test_complete_fixture_is_deterministic_and_scope_independent(self) -> None:
        first, receipt = self._build()
        second, second_receipt = self._build()
        self.assertEqual(first, second)
        self.assertEqual(receipt["output"]["sha256"], second_receipt["output"]["sha256"])
        self.assertEqual(7146, receipt["actual_rows"])
        self.assertEqual(722, receipt["family_counts"]["canonical_realization"])
        self.assertEqual(17, receipt["family_counts"]["active_decision"])
        self.assertEqual(607, receipt["family_counts"]["selected_register_entry"])
        self.assertTrue(receipt["nine_kind_complete"])
        self.assertEqual(1, receipt["family_counts"]["final_linguistics_note_pdf"])
        self.assertNotIn(b'"subject_identifier":"FTI-DEC-0002"', first)

    def test_missing_corpus_authority_fails_closed(self) -> None:
        self.corpus_authority.unlink()
        with self.assertRaisesRegex(UniverseBuildError, "cannot read"):
            self._build()

    def test_manifest_unit_omission_fails_closed_even_when_rehashed(self) -> None:
        self._write_manifest(self._manifest_rows()[:-1])
        self._pin("corpus_manifest", self.manifest)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "exactly 722"):
            self._build()

    def test_manifest_identity_substitution_fails_closed_even_when_rehashed(self) -> None:
        rows = self._manifest_rows()
        rows[99]["olp_id"] = "OLP-9999"
        self._write_manifest(rows)
        self._pin("corpus_manifest", self.manifest)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "OLP-0001 through OLP-0722"):
            self._build()

    def test_family_omission_is_rejected(self) -> None:
        self.requirements["unit_families"].pop()
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "schema error"):
            self._build()

    def test_family_substitution_is_rejected(self) -> None:
        self.requirements["unit_families"][4]["family"] = "contrast_similarity"
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "exact nine-family"):
            self._build()

    def test_stale_goal_binding_in_canon_requirements_is_rejected(self) -> None:
        canon = json.loads(self.canon_requirements.read_text(encoding="utf-8"))
        canon["goal_revision_sha256"] = "0" * 64
        self._write_json(self.canon_requirements, canon)
        self._pin("language_canon_requirements", self.canon_requirements)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "exact active goal"):
            self._build()

    def test_omitted_current_dynamic_decision_is_rejected_after_rehash(self) -> None:
        lines = self.decisions.read_text(encoding="utf-8").splitlines()
        self.decisions.write_text("/n".join(lines[:-1]) + "/n", encoding="utf-8", newline="/n")
        self._pin("decisions", self.decisions)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "total row count 18"):
            self._build()

    def test_unexpected_active_dynamic_decision_is_rejected_after_rehash(self) -> None:
        extra = {"decision_id": "FTI-DEC-9999", "status": "active", "kind": "hostile", "choice": "unexpected"}
        with self.decisions.open("a", encoding="utf-8", newline="/n") as stream:
            stream.write(json.dumps(extra, separators=(",", ":")) + "/n")
        self._pin("decisions", self.decisions)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "total row count 20"):
            self._build()

    def test_historical_or_draft_reclassification_cannot_enter_current_universe(self) -> None:
        lines = self.decisions.read_text(encoding="utf-8").splitlines()
        first = json.loads(lines[0])
        first["status"] = "draft"
        lines[0] = json.dumps(first, ensure_ascii=False, separators=(",", ":"))
        self.decisions.write_text("/n".join(lines) + "/n", encoding="utf-8", newline="/n")
        self._pin("decisions", self.decisions)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "live row count 16"):
            self._build()

    def test_selected_register_row_omission_is_rejected_after_rehash(self) -> None:
        fields, rows = self._read_tsv(self.lexicon)
        self._write_tsv(self.lexicon, fields, rows[:-1])
        self._pin("lexicon", self.lexicon)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "total row count 606"):
            self._build()

    def test_selected_morpheme_omission_is_rejected_after_rehash(self) -> None:
        fields, rows = self._read_tsv(self.morphemes)
        self._write_tsv(self.morphemes, fields, rows[:-1])
        self._pin("morphemes", self.morphemes)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "total row count 14"):
            self._build()

    def test_wrong_dynamic_purpose_is_rejected(self) -> None:
        self.requirements["dynamic_sources"][1]["purpose"] = "This substituted purpose is long enough for schema validation but changes the normative product meaning."
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "purpose/profile/locator/count contract differs"):
            self._build()

    def test_wrong_selected_script_profile_is_rejected_after_rehash(self) -> None:
        fields, rows = self._read_tsv(self.script_profiles)
        rows[0]["direction"] = "rtl"
        self._write_tsv(self.script_profiles, fields, rows)
        self._pin("script_profiles", self.script_profiles)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "selected profile contract differs"):
            self._build()

    def test_closure_source_substitution_is_rejected_after_all_outer_pins_change(self) -> None:
        closure_rows = []
        for row in self._manifest_rows():
            closure_rows.append({
                "closure_id": row["olp_id"], "stable_order": row["stable_order"],
                "source_commit": "9620cc73f9c8e0ad003c514a5d3748f29611c4c0",
                "source_path": row["source_path"], "source_sha256": row["source_sha256"],
                "source_bytes": row["source_bytes"],
            })
        closure_rows[10]["source_path"] = "content/substituted.tex"
        self._write_closure(closure_rows)
        self._write_corpus_authority()
        self._pin("frozen_closure", self.closure)
        self._pin("corpus_authority", self.corpus_authority)
        self._write_requirements()
        with self.assertRaisesRegex(UniverseBuildError, "manifest/closure source_path mismatch"):
            self._build()


if __name__ == "__main__":
    unittest.main(verbosity=2)
