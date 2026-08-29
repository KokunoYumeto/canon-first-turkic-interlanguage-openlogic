import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

import jsonschema

import build_canon_dependency_subjects as subjects


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: pathlib.Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "/n",
        encoding="utf-8",
    )


def write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "/n"
            for row in rows
        ),
        encoding="utf-8",
    )


class CanonDependencySubjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.project = pathlib.Path(self.temporary.name)
        self.control = self.project / "00_control"
        self.data = self.project / "03_work"
        self.control.mkdir()
        self.data.mkdir()
        production = pathlib.Path(subjects.__file__).resolve().parent
        for name in (
            "CANON_DEPENDENCY_SUBJECT.schema.json",
            "CANON_DEPENDENCY_SCOPE.schema.json",
            "build_canon_dependency_subjects.py",
            "canon_normative_contract.py",
        ):
            shutil.copy2(production / name, self.control / name)

        self.jsonl = self.data / "decisions.jsonl"
        write_jsonl(
            self.jsonl,
            [
                {"decision_id": "FTI-DEC-TEST-A", "status": "active", "term": "san"},
                {"decision_id": "FTI-DEC-OLD", "status": "historical", "term": "eski"},
            ],
        )
        self.tsv = self.data / "register.tsv"
        self.tsv.write_text(
            "entry_id/tstatus/tform/nFTI-REG-TEST-A/tselected_v0.3/tbir/n"
            "FTI-REG-DRAFT/tdraft/tiki/n",
            encoding="utf-8",
        )
        self.whole = self.data / "release.txt"
        self.whole.write_text("frozen publication bytes/n", encoding="utf-8")
        self.json_object = self.data / "qa.json"
        write_json(
            self.json_object,
            {"receipt_id": "FTI-QA-TEST-A", "status": "pass", "checks": 17},
        )

        self.inputs = [
            self._record_input(
                input_id="FTI-SCOPE-IN-DECISIONS",
                path=self.jsonl,
                format_name="jsonl",
                binding_mode="jsonl_row",
                kind="decision",
                identifier_field="decision_id",
                expected=[{"identifier": "FTI-DEC-TEST-A", "status": "active"}],
            ),
            self._record_input(
                input_id="FTI-SCOPE-IN-REGISTER",
                path=self.tsv,
                format_name="tsv",
                binding_mode="tsv_row",
                kind="register_entry",
                identifier_field="entry_id",
                expected=[{"identifier": "FTI-REG-TEST-A", "status": "selected_v0.3"}],
            ),
            {
                "input_id": "FTI-SCOPE-IN-RELEASE",
                "path": self.whole.relative_to(self.project).as_posix(),
                "format": "whole_file",
                "kind": "artifact",
                "file_sha256": sha(self.whole),
                "file_bytes": self.whole.stat().st_size,
                "binding_mode": "whole_file",
                "selection": {
                    "mode": "whole_file",
                    "identifier": "FTI-ARTIFACT-TEST-A",
                    "status": "current",
                },
            },
            {
                "input_id": "FTI-SCOPE-IN-QA",
                "path": self.json_object.relative_to(self.project).as_posix(),
                "format": "json_object",
                "kind": "qa_receipt",
                "file_sha256": sha(self.json_object),
                "file_bytes": self.json_object.stat().st_size,
                "binding_mode": "json_object",
                "selection": {
                    "mode": "single_object",
                    "identifier_field": "receipt_id",
                    "status_field": "status",
                    "identifier": "FTI-QA-TEST-A",
                    "status": "pass",
                },
            },
        ]
        self.scope = self.control / "CANON_DEPENDENCY_SCOPE.json"
        self.output = self.control / "CANON_DEPENDENCY_SUBJECTS.jsonl"
        self.receipt = self.control / "CANON_DEPENDENCY_SUBJECTS_BUILD.json"
        self._write_scope()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _record_input(
        self,
        *,
        input_id: str,
        path: pathlib.Path,
        format_name: str,
        binding_mode: str,
        kind: str,
        identifier_field: str,
        expected: list[dict],
    ) -> dict:
        return {
            "input_id": input_id,
            "path": path.relative_to(self.project).as_posix(),
            "format": format_name,
            "kind": kind,
            "file_sha256": sha(path),
            "file_bytes": path.stat().st_size,
            "binding_mode": binding_mode,
            "selection": {
                "mode": "records",
                "identifier_field": identifier_field,
                "status_field": "status",
                "selected_statuses": sorted(
                    {record["status"] for record in expected}
                ),
                "expected_records": expected,
            },
        }

    def _write_scope(self, inputs: list[dict] | None = None) -> None:
        write_json(
            self.scope,
            {
                "schema_version": "turkic-canon-dependency-scope-v1",
                "scope_id": "FTI-SCOPE-TEST",
                "content_binding": "sha256-and-byte-count-pinned",
                "inputs": self.inputs if inputs is None else inputs,
            },
        )

    def _refresh_pin(self, descriptor: dict, path: pathlib.Path) -> None:
        descriptor["file_sha256"] = sha(path)
        descriptor["file_bytes"] = path.stat().st_size

    def _build(self) -> dict:
        return subjects.build_dependency_subjects(
            project_root=self.project,
            scope_path=self.scope,
            scope_schema_path=self.control / "CANON_DEPENDENCY_SCOPE.schema.json",
            subject_schema_path=self.control / "CANON_DEPENDENCY_SUBJECT.schema.json",
            output_path=self.output,
            receipt_path=self.receipt,
            builder_path=self.control / "build_canon_dependency_subjects.py",
        )

    def test_valid_scope_is_complete_deterministic_and_fully_pinned(self) -> None:
        first = self._build()
        first_output = self.output.read_bytes()
        first_receipt = self.receipt.read_bytes()
        second = self._build()
        self.assertEqual(first, second)
        self.assertEqual(first_output, self.output.read_bytes())
        self.assertEqual(first_receipt, self.receipt.read_bytes())
        self.assertTrue(first["pass"])
        self.assertEqual(first["output"]["subject_count"], 4)
        self.assertEqual(first["completeness"]["expected_subject_count"], 4)
        self.assertEqual(first["completeness"]["unique_identity_count"], 4)
        self.assertTrue(first["completeness"]["exact_scope_match"])
        self.assertEqual(len(first["inputs"]), 4)
        self.assertEqual(
            set(first["pinned_controls"]),
            {"builder", "scope", "scope_schema", "subject_schema"},
        )
        rows = [json.loads(line) for line in first_output.decode("utf-8").splitlines()]
        self.assertEqual(
            {row["binding_mode"] for row in rows},
            {"whole_file", "jsonl_row", "tsv_row", "json_object"},
        )
        for row in rows:
            self.assertIsInstance(row["path"], str)
            self.assertTrue(row["path"])
            self.assertRegex(row["subject_id"], r"^FTI-SUBJECT-[0-9a-f]{64}$")
            self.assertRegex(row["file_sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(row["dependent_payload_sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(row["current"])
            self.assertTrue(row["in_scope"])

    def test_empty_scope_is_rejected_without_outputs(self) -> None:
        self._write_scope([])
        with self.assertRaisesRegex(subjects.SubjectBuildError, "schema validation failed"):
            self._build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt.exists())

    def test_omitted_selected_identifier_is_rejected(self) -> None:
        rows = [
            {"decision_id": "FTI-DEC-TEST-A", "status": "active", "term": "san"},
            {"decision_id": "FTI-DEC-TEST-B", "status": "active", "term": "sanaq"},
        ]
        write_jsonl(self.jsonl, rows)
        self._refresh_pin(self.inputs[0], self.jsonl)
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "unscoped selected identities"):
            self._build()

    def test_duplicate_identifier_in_input_is_rejected(self) -> None:
        write_jsonl(
            self.jsonl,
            [
                {"decision_id": "FTI-DEC-TEST-A", "status": "active", "term": "san"},
                {"decision_id": "FTI-DEC-TEST-A", "status": "active", "term": "sanaq"},
            ],
        )
        self._refresh_pin(self.inputs[0], self.jsonl)
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "duplicate input identifier"):
            self._build()

    def test_duplicate_identity_across_inputs_is_rejected(self) -> None:
        self.inputs[2]["kind"] = "decision"
        self.inputs[2]["selection"]["identifier"] = "FTI-DEC-TEST-A"
        self.inputs[2]["selection"]["status"] = "active"
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "duplicate subject identity"):
            self._build()

    def test_changed_input_is_rejected_by_frozen_pin(self) -> None:
        original = self.jsonl.read_bytes()
        changed = original.replace(b'"san"', b'"qan"', 1)
        self.assertEqual(len(original), len(changed))
        self.assertNotEqual(original, changed)
        self.jsonl.write_bytes(changed)
        with self.assertRaisesRegex(subjects.SubjectBuildError, "SHA-256 changed"):
            self._build()

    def test_missing_input_is_rejected(self) -> None:
        self.inputs[0]["path"] = "03_work/missing.jsonl"
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "missing scoped input"):
            self._build()

    def test_project_path_escape_is_rejected(self) -> None:
        self.inputs[0]["path"] = "../outside.jsonl"
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "schema validation failed"):
            self._build()

    def test_selected_json_null_is_rejected(self) -> None:
        write_jsonl(
            self.jsonl,
            [
                {
                    "decision_id": "FTI-DEC-TEST-A",
                    "status": "active",
                    "term": None,
                }
            ],
        )
        self._refresh_pin(self.inputs[0], self.jsonl)
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "selected payload contains null"):
            self._build()

    def test_historical_record_status_cannot_be_emitted_as_current_subject(self) -> None:
        self.inputs[0]["selection"]["selected_statuses"] = ["historical"]
        self.inputs[0]["selection"]["expected_records"] = [
            {"identifier": "FTI-DEC-OLD", "status": "historical"}
        ]
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "is not live"):
            self._build()

    def test_draft_record_status_cannot_be_emitted_as_current_subject(self) -> None:
        self.inputs[1]["selection"]["selected_statuses"] = ["draft"]
        self.inputs[1]["selection"]["expected_records"] = [
            {"identifier": "FTI-REG-DRAFT", "status": "draft"}
        ]
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "is not live"):
            self._build()

    def test_archived_json_object_cannot_be_emitted_as_current_subject(self) -> None:
        write_json(
            self.json_object,
            {"receipt_id": "FTI-QA-TEST-A", "status": "archived", "checks": 17},
        )
        self._refresh_pin(self.inputs[3], self.json_object)
        self.inputs[3]["selection"]["status"] = "archived"
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "is not live"):
            self._build()

    def test_archived_whole_file_cannot_be_emitted_as_current_subject(self) -> None:
        self.inputs[2]["selection"]["status"] = "archived"
        self._write_scope()
        with self.assertRaisesRegex(subjects.SubjectBuildError, "is not live"):
            self._build()

    def test_schema_metaschemas_and_rejects_null_subject_binding(self) -> None:
        for name in (
            "CANON_DEPENDENCY_SCOPE.schema.json",
            "CANON_DEPENDENCY_SUBJECT.schema.json",
        ):
            schema = json.loads((self.control / name).read_text(encoding="utf-8"))
            jsonschema.Draft202012Validator.check_schema(schema)
        self._build()
        row = json.loads(self.output.read_text(encoding="utf-8").splitlines()[0])
        row["dependent_payload_sha256"] = None
        schema = json.loads(
            (self.control / "CANON_DEPENDENCY_SUBJECT.schema.json").read_text(encoding="utf-8")
        )
        self.assertTrue(list(jsonschema.Draft202012Validator(schema).iter_errors(row)))


if __name__ == "__main__":
    unittest.main()
