#!/usr/bin/env python3
"""Build a complete, immutable registry of downstream canon-dependency subjects."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import pathlib
import sys
from collections import Counter
from typing import Any, Iterable

import jsonschema

from canon_normative_contract import live_status_allowed


CONTROL = pathlib.Path(__file__).resolve().parent
PROJECT = CONTROL.parent
DEFAULT_SCOPE = CONTROL / "CANON_DEPENDENCY_SCOPE.json"
DEFAULT_SCOPE_SCHEMA = CONTROL / "CANON_DEPENDENCY_SCOPE.schema.json"
DEFAULT_SUBJECT_SCHEMA = CONTROL / "CANON_DEPENDENCY_SUBJECT.schema.json"
DEFAULT_OUTPUT = CONTROL / "CANON_DEPENDENCY_SUBJECTS.jsonl"
DEFAULT_RECEIPT = CONTROL / "CANON_DEPENDENCY_SUBJECTS_BUILD.json"


class SubjectBuildError(ValueError):
    """A completeness or immutability condition failed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_payload_sha256(value: Any) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SubjectBuildError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def parse_json_bytes(data: bytes, label: str) -> Any:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SubjectBuildError(f"{label}: not UTF-8: {exc}") from exc
    try:
        return json.loads(text, object_pairs_hook=_unique_object)
    except (json.JSONDecodeError, SubjectBuildError) as exc:
        raise SubjectBuildError(f"{label}: invalid JSON: {exc}") from exc


def resolve_within(project_root: pathlib.Path, value: pathlib.Path | str) -> pathlib.Path:
    candidate = pathlib.Path(value)
    if not candidate.is_absolute():
        candidate = project_root / candidate
    resolved = candidate.resolve()
    root = project_root.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise SubjectBuildError(f"path escapes project root: {value}") from exc
    return resolved


def project_relative(project_root: pathlib.Path, path: pathlib.Path) -> str:
    return path.resolve().relative_to(project_root.resolve()).as_posix()


def contains_null(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, dict):
        return any(contains_null(key) or contains_null(item) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(contains_null(item) for item in value)
    return False


def load_schema(path: pathlib.Path, label: str) -> dict[str, Any]:
    value = parse_json_bytes(path.read_bytes(), label)
    if not isinstance(value, dict):
        raise SubjectBuildError(f"{label}: schema is not an object")
    try:
        jsonschema.Draft202012Validator.check_schema(value)
    except jsonschema.SchemaError as exc:
        raise SubjectBuildError(f"{label}: invalid Draft 2020-12 schema: {exc.message}") from exc
    return value


def validate_instance(instance: Any, schema: dict[str, Any], label: str) -> None:
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(instance),
        key=lambda error: tuple(str(item) for item in error.absolute_path),
    )
    if errors:
        rendered: list[str] = []
        for error in errors[:20]:
            location = "/".join(str(item) for item in error.absolute_path) or "<root>"
            rendered.append(f"{location}: {error.message}")
        raise SubjectBuildError(f"{label}: schema validation failed: {'; '.join(rendered)}")


def read_jsonl(path: pathlib.Path) -> list[tuple[int, dict[str, Any]]]:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SubjectBuildError(f"{path}: not UTF-8: {exc}") from exc
    rows: list[tuple[int, dict[str, Any]]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line, object_pairs_hook=_unique_object)
        except (json.JSONDecodeError, SubjectBuildError) as exc:
            raise SubjectBuildError(f"{path}:{line_number}: invalid JSON object: {exc}") from exc
        if not isinstance(value, dict):
            raise SubjectBuildError(f"{path}:{line_number}: JSONL row is not an object")
        rows.append((line_number, value))
    return rows


def read_tsv(path: pathlib.Path) -> list[tuple[int, dict[str, str]]]:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SubjectBuildError(f"{path}: not UTF-8: {exc}") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter="/t")
    fields = reader.fieldnames
    if not fields or any(field is None or not field for field in fields):
        raise SubjectBuildError(f"{path}: TSV requires a nonempty named header")
    if len(fields) != len(set(fields)):
        raise SubjectBuildError(f"{path}: TSV contains duplicate header names")
    rows: list[tuple[int, dict[str, str]]] = []
    for row in reader:
        line_number = reader.line_num
        if None in row or any(value is None for value in row.values()):
            raise SubjectBuildError(f"{path}:{line_number}: ragged TSV row")
        rows.append((line_number, dict(row)))
    return rows


def validate_file_pin(path: pathlib.Path, descriptor: dict[str, Any]) -> tuple[int, str]:
    if not path.is_file():
        raise SubjectBuildError(f"missing scoped input: {path}")
    actual_bytes = path.stat().st_size
    actual_sha = sha256_file(path)
    if actual_bytes != descriptor["file_bytes"]:
        raise SubjectBuildError(
            f"{descriptor['input_id']}: byte count changed: "
            f"expected {descriptor['file_bytes']}, got {actual_bytes}"
        )
    if actual_sha != descriptor["file_sha256"]:
        raise SubjectBuildError(
            f"{descriptor['input_id']}: SHA-256 changed: "
            f"expected {descriptor['file_sha256']}, got {actual_sha}"
        )
    return actual_bytes, actual_sha


def make_subject(
    *,
    scope_id: str,
    descriptor: dict[str, Any],
    normalized_path: str,
    file_sha256: str,
    identifier: str,
    payload_sha256: str,
    record_locator: dict[str, Any] | None,
) -> dict[str, Any]:
    identity = {"kind": descriptor["kind"], "identifier": identifier}
    subject_id = "FTI-SUBJECT-" + canonical_payload_sha256(identity)
    return {
        "schema_version": "turkic-canon-dependency-subject-v1",
        "subject_id": subject_id,
        "scope_id": scope_id,
        "input_id": descriptor["input_id"],
        "kind": descriptor["kind"],
        "identifier": identifier,
        "path": normalized_path,
        "file_sha256": file_sha256,
        "binding_mode": descriptor["binding_mode"],
        "record_locator": record_locator,
        "dependent_payload_sha256": payload_sha256,
        "current": True,
        "in_scope": True,
    }


def build_record_subjects(
    *,
    scope_id: str,
    descriptor: dict[str, Any],
    normalized_path: str,
    file_sha256: str,
    rows: Iterable[tuple[int, dict[str, Any]]],
) -> list[dict[str, Any]]:
    selection = descriptor["selection"]
    identifier_field = selection["identifier_field"]
    status_field = selection["status_field"]
    selected_statuses = set(selection["selected_statuses"])

    expected: dict[str, str] = {}
    for record in selection["expected_records"]:
        identifier = record["identifier"]
        status = record["status"]
        if identifier in expected:
            raise SubjectBuildError(
                f"{descriptor['input_id']}: duplicate expected identifier: {identifier}"
            )
        if status not in selected_statuses:
            raise SubjectBuildError(
                f"{descriptor['input_id']}: expected status {status!r} for {identifier} "
                "is not a selected status"
            )
        if not live_status_allowed(descriptor["kind"], status):
            raise SubjectBuildError(
                f"{descriptor['input_id']}: selected status {status!r} for {identifier} "
                f"is not live for subject kind {descriptor['kind']!r}"
            )
        expected[identifier] = status

    seen_input_identifiers: set[str] = set()
    selected: dict[str, tuple[str, int, dict[str, Any]]] = {}
    for line_number, payload in rows:
        identifier = payload.get(identifier_field)
        status = payload.get(status_field)
        if not isinstance(identifier, str) or not identifier:
            raise SubjectBuildError(
                f"{descriptor['input_id']}:{line_number}: missing/non-string "
                f"identifier field {identifier_field}"
            )
        if not isinstance(status, str) or not status:
            raise SubjectBuildError(
                f"{descriptor['input_id']}:{line_number}: missing/non-string "
                f"status field {status_field}"
            )
        if identifier in seen_input_identifiers:
            raise SubjectBuildError(
                f"{descriptor['input_id']}: duplicate input identifier: {identifier}"
            )
        seen_input_identifiers.add(identifier)
        if status in selected_statuses:
            if not live_status_allowed(descriptor["kind"], status):
                raise SubjectBuildError(
                    f"{descriptor['input_id']}:{line_number}: selected status {status!r} "
                    f"is not live for subject kind {descriptor['kind']!r}"
                )
            if contains_null(payload):
                raise SubjectBuildError(
                    f"{descriptor['input_id']}:{line_number}: selected payload contains null"
                )
            selected[identifier] = (status, line_number, payload)

    expected_pairs = {(identifier, status) for identifier, status in expected.items()}
    selected_pairs = {
        (identifier, status)
        for identifier, (status, _line_number, _payload) in selected.items()
    }
    missing = sorted(expected_pairs - selected_pairs)
    unexpected = sorted(selected_pairs - expected_pairs)
    if missing or unexpected:
        details: list[str] = []
        if missing:
            details.append(f"missing selected identities {missing}")
        if unexpected:
            details.append(f"unscoped selected identities {unexpected}")
        raise SubjectBuildError(f"{descriptor['input_id']}: " + "; ".join(details))
    if not selected:
        raise SubjectBuildError(f"{descriptor['input_id']}: selected scope is empty")

    subjects: list[dict[str, Any]] = []
    for identifier in sorted(selected):
        status, line_number, payload = selected[identifier]
        subjects.append(
            make_subject(
                scope_id=scope_id,
                descriptor=descriptor,
                normalized_path=normalized_path,
                file_sha256=file_sha256,
                identifier=identifier,
                payload_sha256=canonical_payload_sha256(payload),
                record_locator={
                    "identifier_field": identifier_field,
                    "status_field": status_field,
                    "status": status,
                    "line_number": line_number,
                },
            )
        )
    return subjects


def build_input_subjects(
    *,
    project_root: pathlib.Path,
    scope_id: str,
    descriptor: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    input_path = resolve_within(project_root, descriptor["path"])
    normalized_path = project_relative(project_root, input_path)
    actual_bytes, actual_sha = validate_file_pin(input_path, descriptor)
    format_name = descriptor["format"]

    if format_name == "jsonl":
        subjects = build_record_subjects(
            scope_id=scope_id,
            descriptor=descriptor,
            normalized_path=normalized_path,
            file_sha256=actual_sha,
            rows=read_jsonl(input_path),
        )
    elif format_name == "tsv":
        subjects = build_record_subjects(
            scope_id=scope_id,
            descriptor=descriptor,
            normalized_path=normalized_path,
            file_sha256=actual_sha,
            rows=read_tsv(input_path),
        )
    elif format_name == "json_object":
        payload = parse_json_bytes(input_path.read_bytes(), str(input_path))
        if not isinstance(payload, dict):
            raise SubjectBuildError(f"{descriptor['input_id']}: JSON object input is not an object")
        if contains_null(payload):
            raise SubjectBuildError(f"{descriptor['input_id']}: selected payload contains null")
        selection = descriptor["selection"]
        identifier = payload.get(selection["identifier_field"])
        status = payload.get(selection["status_field"])
        if identifier != selection["identifier"] or status != selection["status"]:
            raise SubjectBuildError(
                f"{descriptor['input_id']}: JSON object identity/status does not match scope"
            )
        if not live_status_allowed(descriptor["kind"], status):
            raise SubjectBuildError(
                f"{descriptor['input_id']}: selected status {status!r} "
                f"is not live for subject kind {descriptor['kind']!r}"
            )
        subjects = [
            make_subject(
                scope_id=scope_id,
                descriptor=descriptor,
                normalized_path=normalized_path,
                file_sha256=actual_sha,
                identifier=selection["identifier"],
                payload_sha256=canonical_payload_sha256(payload),
                record_locator={
                    "identifier_field": selection["identifier_field"],
                    "status_field": selection["status_field"],
                    "status": selection["status"],
                    "line_number": None,
                },
            )
        ]
    elif format_name == "whole_file":
        if actual_bytes == 0:
            raise SubjectBuildError(f"{descriptor['input_id']}: whole-file payload is empty")
        selection = descriptor["selection"]
        if not live_status_allowed(descriptor["kind"], selection["status"]):
            raise SubjectBuildError(
                f"{descriptor['input_id']}: selected status {selection['status']!r} "
                f"is not live for subject kind {descriptor['kind']!r}"
            )
        subjects = [
            make_subject(
                scope_id=scope_id,
                descriptor=descriptor,
                normalized_path=normalized_path,
                file_sha256=actual_sha,
                identifier=selection["identifier"],
                payload_sha256=actual_sha,
                record_locator=None,
            )
        ]
    else:  # Guarded by the scope schema; kept fail-closed for direct callers.
        raise SubjectBuildError(f"{descriptor['input_id']}: unsupported format: {format_name}")

    pin = {
        "input_id": descriptor["input_id"],
        "path": normalized_path,
        "format": format_name,
        "sha256": actual_sha,
        "bytes": actual_bytes,
        "expected_subject_count": (
            len(descriptor["selection"].get("expected_records", []))
            if format_name in {"jsonl", "tsv"}
            else 1
        ),
        "emitted_subject_count": len(subjects),
    }
    return subjects, pin


def pin_control_file(
    *, project_root: pathlib.Path, path: pathlib.Path, label: str
) -> dict[str, Any]:
    resolved = resolve_within(project_root, path)
    if not resolved.is_file():
        raise SubjectBuildError(f"missing {label}: {resolved}")
    return {
        "path": project_relative(project_root, resolved),
        "sha256": sha256_file(resolved),
        "bytes": resolved.stat().st_size,
    }


def atomic_write(path: pathlib.Path, payload: bytes) -> None:
    if not path.parent.is_dir():
        raise SubjectBuildError(f"output parent directory is absent: {path.parent}")
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(payload)
    temporary.replace(path)


def build_dependency_subjects(
    *,
    project_root: pathlib.Path,
    scope_path: pathlib.Path,
    scope_schema_path: pathlib.Path,
    subject_schema_path: pathlib.Path,
    output_path: pathlib.Path,
    receipt_path: pathlib.Path,
    builder_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    project_root = project_root.resolve()
    if not project_root.is_dir():
        raise SubjectBuildError(f"project root is absent: {project_root}")
    scope_path = resolve_within(project_root, scope_path)
    scope_schema_path = resolve_within(project_root, scope_schema_path)
    subject_schema_path = resolve_within(project_root, subject_schema_path)
    output_path = resolve_within(project_root, output_path)
    receipt_path = resolve_within(project_root, receipt_path)
    builder_path = resolve_within(project_root, builder_path or pathlib.Path(__file__))
    if output_path == receipt_path:
        raise SubjectBuildError("subject output and receipt paths must differ")

    required = {
        "scope": scope_path,
        "scope_schema": scope_schema_path,
        "subject_schema": subject_schema_path,
        "builder": builder_path,
    }
    for label, path in required.items():
        if not path.is_file():
            raise SubjectBuildError(f"missing {label}: {path}")
    if output_path in set(required.values()) or receipt_path in set(required.values()):
        raise SubjectBuildError("output paths cannot overwrite a pinned control file")

    scope_schema = load_schema(scope_schema_path, "scope schema")
    subject_schema = load_schema(subject_schema_path, "subject schema")
    scope = parse_json_bytes(scope_path.read_bytes(), "scope")
    validate_instance(scope, scope_schema, "scope")

    seen_input_ids: set[str] = set()
    seen_input_paths: set[pathlib.Path] = set()
    subjects: list[dict[str, Any]] = []
    input_pins: list[dict[str, Any]] = []
    scoped_input_paths: set[pathlib.Path] = set()
    for descriptor in scope["inputs"]:
        input_id = descriptor["input_id"]
        if input_id in seen_input_ids:
            raise SubjectBuildError(f"duplicate scope input_id: {input_id}")
        seen_input_ids.add(input_id)
        resolved_input = resolve_within(project_root, descriptor["path"])
        if resolved_input in seen_input_paths:
            raise SubjectBuildError(f"duplicate scoped input path: {descriptor['path']}")
        seen_input_paths.add(resolved_input)
        scoped_input_paths.add(resolved_input)
        built, pin = build_input_subjects(
            project_root=project_root,
            scope_id=scope["scope_id"],
            descriptor=descriptor,
        )
        subjects.extend(built)
        input_pins.append(pin)

    if output_path in scoped_input_paths or receipt_path in scoped_input_paths:
        raise SubjectBuildError("output paths cannot overwrite a scoped input")
    if not subjects:
        raise SubjectBuildError("selected scope is empty")

    seen_identities: set[tuple[str, str]] = set()
    seen_subject_ids: set[str] = set()
    for subject in subjects:
        identity = (subject["kind"], subject["identifier"])
        if identity in seen_identities:
            raise SubjectBuildError(f"duplicate subject identity: {identity}")
        seen_identities.add(identity)
        if subject["subject_id"] in seen_subject_ids:
            raise SubjectBuildError(f"duplicate subject_id: {subject['subject_id']}")
        seen_subject_ids.add(subject["subject_id"])
        validate_instance(subject, subject_schema, f"subject {subject['subject_id']}")

    subjects.sort(key=lambda row: (row["kind"], row["identifier"], row["subject_id"]))
    input_pins.sort(key=lambda row: row["input_id"])
    output_payload = b"".join(canonical_json_bytes(row) + b"/n" for row in subjects)
    output_sha = sha256_bytes(output_payload)
    counts = dict(sorted(Counter(row["kind"] for row in subjects).items()))
    identity_payload = [
        {"kind": row["kind"], "identifier": row["identifier"]} for row in subjects
    ]
    expected_count = sum(pin["expected_subject_count"] for pin in input_pins)

    receipt: dict[str, Any] = {
        "schema_version": "turkic-canon-dependency-subject-build-v1",
        "pass": True,
        "scope_id": scope["scope_id"],
        "pinned_controls": {
            label: pin_control_file(project_root=project_root, path=path, label=label)
            for label, path in sorted(required.items())
        },
        "inputs": input_pins,
        "completeness": {
            "expected_subject_count": expected_count,
            "emitted_subject_count": len(subjects),
            "unique_identity_count": len(seen_identities),
            "identity_set_sha256": canonical_payload_sha256(identity_payload),
            "exact_scope_match": expected_count == len(subjects) == len(seen_identities),
        },
        "counts_by_kind": counts,
        "output": {
            "path": project_relative(project_root, output_path),
            "sha256": output_sha,
            "bytes": len(output_payload),
            "subject_count": len(subjects),
        },
    }
    if not receipt["completeness"]["exact_scope_match"]:
        raise SubjectBuildError("scope completeness count mismatch")
    receipt_payload = (
        json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "/n"
    ).encode("utf-8")

    atomic_write(output_path, output_payload)
    if sha256_file(output_path) != output_sha:
        raise SubjectBuildError("subject output failed post-write hash verification")
    atomic_write(receipt_path, receipt_payload)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=pathlib.Path, default=PROJECT)
    parser.add_argument("--scope", type=pathlib.Path, default=DEFAULT_SCOPE)
    parser.add_argument("--scope-schema", type=pathlib.Path, default=DEFAULT_SCOPE_SCHEMA)
    parser.add_argument("--subject-schema", type=pathlib.Path, default=DEFAULT_SUBJECT_SCHEMA)
    parser.add_argument("--output", type=pathlib.Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--receipt", type=pathlib.Path, default=DEFAULT_RECEIPT)
    args = parser.parse_args()
    try:
        receipt = build_dependency_subjects(
            project_root=args.project_root,
            scope_path=args.scope,
            scope_schema_path=args.scope_schema,
            subject_schema_path=args.subject_schema,
            output_path=args.output,
            receipt_path=args.receipt,
        )
    except (OSError, SubjectBuildError) as exc:
        failure = {
            "schema_version": "turkic-canon-dependency-subject-build-v1",
            "pass": False,
            "error": str(exc),
        }
        sys.stderr.write(json.dumps(failure, ensure_ascii=False, sort_keys=True) + "/n")
        return 1
    sys.stdout.write(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "/n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
