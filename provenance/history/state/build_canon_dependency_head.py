#!/usr/bin/env python3
"""Build and verify the fail-closed trust head for canon dependencies.

The head is deliberately downstream of the language-canon record-head build,
the full global-index validator, and the complete dependency-subject registry.
It does not accept those receipts as assertions: it replays their builders or
validators and independently checks their identities, payloads, and bindings.
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
from typing import Any, Iterable

import jsonschema

from canon_normative_contract import requirements_roster_errors


CONTROL = pathlib.Path(__file__).resolve().parent
PROJECT = CONTROL.parent
DEFAULT_HEAD = CONTROL / "CANON_DEPENDENCY_HEAD.json"
DEFAULT_SCHEMA = CONTROL / "CANON_DEPENDENCY_HEAD.schema.json"
CANON_REL = pathlib.PurePosixPath("01_authority/language_canons")
CANONICALIZATION = "json-sort-keys-utf8-no-ascii-escapes-v1"


STATIC_ARTIFACT_PATHS: dict[str, str] = {
    "active_goal": "00_control/ACTIVE_GOAL_4000.md",
    "canon_normative_contract": "00_control/canon_normative_contract.py",
    "language_canon_requirements": "01_authority/language_canons/LANGUAGE_CANON_REQUIREMENTS.json",
    "language_canon_schema": "01_authority/language_canons/LANGUAGE_CANON.schema.json",
    "archive_member_schema": "01_authority/language_canons/ARCHIVE_MEMBER.schema.json",
    "canon_review_schema": "01_authority/language_canons/CANON_REVIEW.schema.json",
    "canon_record_head_schema": "01_authority/language_canons/CANON_RECORD_HEAD.schema.json",
    "canon_record_head_builder": "01_authority/language_canons/build_canon_record_heads.py",
    "global_index_builder": "01_authority/language_canons/build_global_index.ps1",
    "full_language_canon_validator": "01_authority/language_canons/validate_full_language_canon.py",
    "canon_dependency_schema": "00_control/CANON_DEPENDENCY.schema.json",
    "canon_dependency_validator": "00_control/validate_canon_dependency_dag.py",
    "dependency_subject_scope": "00_control/CANON_DEPENDENCY_SCOPE.json",
    "dependency_subject_scope_schema": "00_control/CANON_DEPENDENCY_SCOPE.schema.json",
    "dependency_subject_schema": "00_control/CANON_DEPENDENCY_SUBJECT.schema.json",
    "dependency_subject_builder": "00_control/build_canon_dependency_subjects.py",
    "dependency_subjects": "00_control/CANON_DEPENDENCY_SUBJECTS.jsonl",
    "dependency_subjects_build_receipt": "00_control/CANON_DEPENDENCY_SUBJECTS_BUILD.json",
    "dependency_head_schema": "00_control/CANON_DEPENDENCY_HEAD.schema.json",
    "dependency_head_builder": "00_control/build_canon_dependency_head.py",
}

BUNDLE_ARTIFACT_LABELS: dict[str, str] = {
    "global_record_heads": "GLOBAL_RECORD_HEADS.jsonl",
    "global_record_heads_receipt": "GLOBAL_RECORD_HEADS_RECEIPT.json",
    "global_index": "GLOBAL_INDEX.jsonl",
    "global_index_build_receipt": "BUILD_RECEIPT.json",
    "full_validation_receipt": "FULL_VALIDATION_RECEIPT.json",
    "global_validation_receipt": "VALIDATION_RECEIPT.json",
}

PUBLICATION_CONTROL_PATHS: dict[str, str] = {
    "global_publication_resolver": "01_authority/language_canons/global_publication_resolver.py",
    "global_publication_transaction": "01_authority/language_canons/global_publication_transaction.py",
    "global_publication_pointer_schema": "01_authority/language_canons/GLOBAL_PUBLICATION_POINTER.schema.json",
    "global_publication_bundle_schema": "01_authority/language_canons/GLOBAL_PUBLICATION_BUNDLE.schema.json",
    "global_publication_quarantine_schema": "01_authority/language_canons/GLOBAL_PUBLICATION_QUARANTINE.schema.json",
    "global_publication_pointer": "01_authority/language_canons/GLOBAL_PUBLICATION_CURRENT.json",
}

# This legacy path set exists only for tiny, explicitly gated test fixtures.
# Production snapshots are always replaced by the resolver-selected immutable
# bundle paths below; callers cannot opt into these loose views accidentally.
ISOLATED_TEST_ARTIFACT_PATHS: dict[str, str] = {
    **STATIC_ARTIFACT_PATHS,
    "global_record_heads": "01_authority/language_canons/GLOBAL_RECORD_HEADS.jsonl",
    "global_record_heads_receipt": "01_authority/language_canons/GLOBAL_RECORD_HEADS_RECEIPT.json",
    "global_index": "01_authority/language_canons/GLOBAL_INDEX.jsonl",
    "global_index_build_receipt": "01_authority/language_canons/BUILD_RECEIPT.json",
    "full_validation_receipt": "01_authority/language_canons/FULL_VALIDATION_RECEIPT.json",
}

# Kept as a compatibility alias for isolated fixture constructors. It is never
# consulted by the default production path.
ARTIFACT_PATHS = ISOLATED_TEST_ARTIFACT_PATHS


class FreezeHeadError(ValueError):
    """A freeze prerequisite, replay, or binding failed."""


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FreezeHeadError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def parse_json_bytes(payload: bytes, label: str) -> Any:
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FreezeHeadError(f"{label}: not UTF-8: {exc}") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(
                FreezeHeadError(f"{label}: non-finite JSON number {value}")
            ),
        )
    except (json.JSONDecodeError, FreezeHeadError) as exc:
        raise FreezeHeadError(f"{label}: invalid JSON: {exc}") from exc


def read_json(path: pathlib.Path, label: str | None = None) -> Any:
    return parse_json_bytes(path.read_bytes(), label or str(path))


def read_jsonl(
    path: pathlib.Path,
    *,
    label: str | None = None,
    require_nonempty: bool = False,
    require_final_newline: bool = False,
    reject_blank_lines: bool = False,
) -> list[dict[str, Any]]:
    payload = path.read_bytes()
    rendered_label = label or str(path)
    if require_final_newline and payload and not payload.endswith(b"/n"):
        raise FreezeHeadError(f"{rendered_label}: JSONL lacks its final newline")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FreezeHeadError(f"{rendered_label}: not UTF-8: {exc}") from exc
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            if reject_blank_lines:
                raise FreezeHeadError(f"{rendered_label}:{line_number}: blank JSONL line")
            continue
        value = parse_json_bytes(line.encode("utf-8"), f"{rendered_label}:{line_number}")
        if not isinstance(value, dict):
            raise FreezeHeadError(f"{rendered_label}:{line_number}: row is not an object")
        rows.append(value)
    if require_nonempty and not rows:
        raise FreezeHeadError(f"{rendered_label}: JSONL is empty")
    return rows


def resolve_contained(project_root: pathlib.Path, value: pathlib.Path | str) -> pathlib.Path:
    candidate = pathlib.Path(value)
    if not candidate.is_absolute():
        candidate = project_root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(project_root.resolve())
    except ValueError as exc:
        raise FreezeHeadError(f"path escapes project root: {value}") from exc
    return resolved


def relative_posix(project_root: pathlib.Path, path: pathlib.Path) -> str:
    return path.resolve().relative_to(project_root.resolve()).as_posix()


def contained_lane_path(canon_root: pathlib.Path, shelf: str, filename: str) -> pathlib.Path:
    pure = pathlib.PurePosixPath(shelf)
    if pure.is_absolute() or any(part in {"", ".", ".."} for part in pure.parts):
        raise FreezeHeadError(f"unsafe canon shelf path: {shelf!r}")
    path = (canon_root / pathlib.Path(*pure.parts) / filename).resolve()
    try:
        path.relative_to(canon_root.resolve())
    except ValueError as exc:
        raise FreezeHeadError(f"canon shelf escapes canon root: {shelf!r}") from exc
    return path


def file_binding(project_root: pathlib.Path, relative_path: str) -> dict[str, Any]:
    path = resolve_contained(project_root, relative_path)
    if not path.is_file():
        raise FreezeHeadError(f"required freeze artifact is absent: {relative_path}")
    size = path.stat().st_size
    if size < 1:
        raise FreezeHeadError(f"required freeze artifact is empty: {relative_path}")
    return {"path": relative_path, "bytes": size, "sha256": sha256_file(path)}


def build_artifact_bindings(
    project_root: pathlib.Path,
    artifact_paths: dict[str, str],
) -> dict[str, dict[str, Any]]:
    return {
        label: file_binding(project_root, path)
        for label, path in sorted(artifact_paths.items())
    }


def assert_artifact_bindings_current(
    project_root: pathlib.Path,
    expected: dict[str, dict[str, Any]],
) -> None:
    """Reject a mixed snapshot if any pinned control changed during replay."""
    current: dict[str, dict[str, Any]] = {}
    for label, binding in sorted(expected.items()):
        if not isinstance(binding, dict) or not isinstance(binding.get("path"), str):
            raise FreezeHeadError(f"freeze artifact binding is malformed: {label}")
        current[label] = file_binding(project_root, binding["path"])
    if current != expected:
        changed = [
            label
            for label in sorted(set(current) | set(expected))
            if current.get(label) != expected.get(label)
        ]
        raise FreezeHeadError(
            "freeze artifacts changed during verification: " + ", ".join(changed)
        )


def load_schema(path: pathlib.Path, label: str) -> dict[str, Any]:
    schema = read_json(path, label)
    if not isinstance(schema, dict):
        raise FreezeHeadError(f"{label}: schema is not an object")
    try:
        jsonschema.Draft202012Validator.check_schema(schema)
    except jsonschema.SchemaError as exc:
        raise FreezeHeadError(f"{label}: invalid Draft 2020-12 schema: {exc.message}") from exc
    return schema


def schema_errors(instance: Any, schema: dict[str, Any]) -> list[str]:
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    )
    errors = sorted(
        validator.iter_errors(instance),
        key=lambda error: tuple(str(item) for item in error.absolute_path),
    )
    rendered: list[str] = []
    for error in errors[:20]:
        location = "/".join(str(item) for item in error.absolute_path) or "<root>"
        rendered.append(f"{location}: {error.message}")
    return rendered


def require_schema(instance: Any, schema: dict[str, Any], label: str) -> None:
    errors = schema_errors(instance, schema)
    if errors:
        raise FreezeHeadError(f"{label}: schema validation failed: {'; '.join(errors)}")


def fingerprint(path: pathlib.Path) -> dict[str, Any]:
    return {"sha256": sha256_file(path), "bytes": path.stat().st_size}


def record_id(record: dict[str, Any]) -> str:
    record_type = record.get("record_type")
    value = record.get("canon_record_id") if record_type == "source" else record.get("gap_id")
    if not isinstance(value, str) or not value:
        raise FreezeHeadError("manifest/index record has no usable record identity")
    return value


def validate_requirements(
    project_root: pathlib.Path,
    artifacts: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any]]:
    requirements_path = resolve_contained(
        project_root, artifacts["language_canon_requirements"]["path"]
    )
    requirements = read_json(requirements_path, "language-canon requirements")
    if not isinstance(requirements, dict):
        raise FreezeHeadError("language-canon requirements are not an object")
    if requirements.get("schema_version") != "turkic-language-canon-requirements-v3":
        raise FreezeHeadError("unexpected language-canon requirements schema_version")
    if requirements.get("goal_revision_sha256") != artifacts["active_goal"]["sha256"]:
        raise FreezeHeadError("requirements do not bind the exact active-goal bytes")

    policy = requirements.get("policy")
    seal = requirements.get("seal_rules")
    if not isinstance(policy, dict) or not isinstance(seal, dict):
        raise FreezeHeadError("requirements policy/seal_rules are absent")
    for key in (
        "safe_archive_extraction_required",
        "archive_path_traversal_rejected",
        "precanon_realizations_provisional",
        "no_prestige_or_state_majority_priority",
        "canon_is_continuous_dependency",
        "two_independent_reviews_required",
        "source_decision_artifact_dag_required",
        "transitive_invalidation_required",
    ):
        if policy.get(key) is not True:
            raise FreezeHeadError(f"critical requirements policy is not true: {key}")
    if policy.get("model_knowledge_is_evidence") is not False:
        raise FreezeHeadError("model knowledge may not be declared evidence")
    for key in (
        "service_language_tag_required_for_role_source",
        "downstream_ready_requires_sources_not_gaps",
        "standard_turkish_may_not_fill_service_roles",
    ):
        if seal.get(key) is not True:
            raise FreezeHeadError(f"critical canon seal rule is not true: {key}")
    decision_policy = seal.get("decision_evidence_policy", {})
    if (
        decision_policy.get("second_review_must_adversely_inspect_exact_local_bytes") is not True
        or decision_policy.get("downstream_ready_false_until_rederived") is not True
        or decision_policy.get("historical_pass_is_not_current_credit") is not True
    ):
        raise FreezeHeadError("decision-evidence replay/invalidation policy was weakened")

    required_roles = requirements.get("required_roles")
    services = requirements.get("service_canons")
    baselines = requirements.get("mandatory_community_baselines")
    if not isinstance(required_roles, list) or not required_roles:
        raise FreezeHeadError("required_roles is empty")
    if len(required_roles) != len(set(required_roles)) or not all(
        isinstance(role, str) and role for role in required_roles
    ):
        raise FreezeHeadError("required_roles contains a duplicate or invalid role")
    if not isinstance(services, list) or not services:
        raise FreezeHeadError("service_canons is empty")
    if not isinstance(baselines, list) or not baselines:
        raise FreezeHeadError("mandatory_community_baselines is empty")
    roster_errors = requirements_roster_errors(requirements)
    if roster_errors:
        raise FreezeHeadError("normative canon roster mismatch: " + "; ".join(roster_errors))

    lanes: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_shelves: set[str] = set()
    for lane in services:
        if not isinstance(lane, dict):
            raise FreezeHeadError("service-canon descriptor is not an object")
        lane_id, shelf = lane.get("canon_id"), lane.get("shelf")
        tags = lane.get("primary_tags")
        if (
            not isinstance(lane_id, str)
            or not lane_id.startswith("CANON-")
            or not isinstance(shelf, str)
            or not isinstance(tags, list)
            or not tags
            or not all(isinstance(tag, str) and tag for tag in tags)
        ):
            raise FreezeHeadError("invalid service-canon identity, shelf, or primary tags")
        lanes.append({"canon_id": lane_id, "shelf": shelf, "lane_type": "service_canon"})
        if lane.get("service_status") != "required_service_canon":
            raise FreezeHeadError(f"service canon {lane_id} is not required")
        if lane_id in seen_ids or shelf in seen_shelves:
            raise FreezeHeadError("duplicate canon identity or shelf")
        seen_ids.add(lane_id)
        seen_shelves.add(shelf)
    for lane in baselines:
        if not isinstance(lane, dict):
            raise FreezeHeadError("community-baseline descriptor is not an object")
        lane_id, shelf = lane.get("baseline_id"), lane.get("shelf")
        tags = lane.get("language_tags")
        if (
            not isinstance(lane_id, str)
            or not lane_id.startswith("BASELINE-")
            or not isinstance(shelf, str)
            or not isinstance(tags, list)
            or not tags
            or not all(isinstance(tag, str) and tag for tag in tags)
        ):
            raise FreezeHeadError("invalid baseline identity, shelf, or language tags")
        lanes.append(
            {"canon_id": lane_id, "shelf": shelf, "lane_type": "community_baseline"}
        )
        if lane.get("coverage_claim") != "separate_evidence_required":
            raise FreezeHeadError(f"baseline {lane_id} is not separately evidenced")
        if lane_id in seen_ids or shelf in seen_shelves:
            raise FreezeHeadError("duplicate canon identity or shelf")
        seen_ids.add(lane_id)
        seen_shelves.add(shelf)
    for lane in lanes:
        contained_lane_path(project_root / pathlib.Path(CANON_REL), lane["shelf"], "MANIFEST.jsonl")

    lane_payload = [
        {"canon_id": lane["canon_id"], "lane_type": lane["lane_type"], "shelf": lane["shelf"]}
        for lane in lanes
    ]
    verification = {
        "schema_version": requirements["schema_version"],
        "goal_hash_bound": True,
        "service_canon_count": len(services),
        "community_baseline_count": len(baselines),
        "required_role_count": len(required_roles),
        "lane_spec_sha256": canonical_sha256(lane_payload),
    }
    return requirements, lanes, verification


def local_source_aggregate(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for record in records:
        if record.get("record_type") != "source":
            continue
        entries.append(
            {
                "canon_record_id": record.get("canon_record_id"),
                "materialized_path": record.get("materialized_path"),
                "bytes": record.get("bytes"),
                "source_sha256": record.get("sha256"),
                "record_payload_sha256": canonical_sha256(record),
            }
        )
    entries.sort(
        key=lambda row: (
            str(row.get("canon_record_id", "")),
            str(row.get("materialized_path", "")),
            str(row.get("source_sha256", "")),
        )
    )
    return {
        "canonicalization": "sorted-json-source-record-fingerprints-v1",
        "aggregate_sha256": canonical_sha256(entries),
        "source_count": len(entries),
        "total_bytes": sum(int(row["bytes"]) for row in entries),
        "source_ids": [str(row["canon_record_id"]) for row in entries],
    }


def run_json_command(command: list[str], *, cwd: pathlib.Path, label: str) -> dict[str, Any]:
    try:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            check=False,
            capture_output=True,
            timeout=1800,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise FreezeHeadError(f"{label} could not run: {exc}") from exc
    stdout = result.stdout.decode("utf-8-sig", errors="replace")
    stderr = result.stderr.decode("utf-8-sig", errors="replace")
    if result.returncode != 0:
        detail = " ".join(stderr.strip().split())[:2000]
        raise FreezeHeadError(f"{label} failed with exit {result.returncode}: {detail}")
    value = parse_json_bytes(stdout.encode("utf-8"), f"{label} stdout")
    if not isinstance(value, dict):
        raise FreezeHeadError(f"{label} stdout is not one JSON object")
    return value


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def resolve_authoritative_publication(
    project_root: pathlib.Path,
    *,
    include_static_artifacts: bool = True,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Resolve and bind one stable authoritative publication snapshot.

    The resolver is executed as the authority boundary so its exact runtime
    imports come from the canon root. Loose ``GLOBAL_*`` compatibility views
    are never candidates in this production path.
    """
    canon_root = resolve_contained(project_root, str(CANON_REL))
    resolver_path = resolve_contained(
        project_root, PUBLICATION_CONTROL_PATHS["global_publication_resolver"]
    )
    resolved = run_json_command(
        [sys.executable, "-B", str(resolver_path), "--root", str(canon_root), "resolve"],
        cwd=canon_root,
        label="authoritative global-publication resolver",
    )
    expected_names = list(BUNDLE_ARTIFACT_LABELS.values())
    artifact_paths_raw = resolved.get("artifact_paths")
    if not isinstance(artifact_paths_raw, dict) or set(artifact_paths_raw) != set(
        expected_names
    ):
        raise FreezeHeadError("global-publication resolver did not return the exact six artifacts")
    publication_id = resolved.get("publication_id")
    if (
        not isinstance(publication_id, str)
        or not publication_id
        or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-" for character in publication_id)
    ):
        raise FreezeHeadError("global-publication resolver returned an unsafe publication_id")
    bundle_directory = pathlib.Path(str(resolved.get("bundle_directory", ""))).resolve()
    expected_bundle_directory = (
        canon_root / "global_publications" / publication_id
    ).resolve()
    if bundle_directory != expected_bundle_directory:
        raise FreezeHeadError("global-publication resolver returned the wrong bundle directory")

    artifact_paths = dict(STATIC_ARTIFACT_PATHS) if include_static_artifacts else {}
    artifact_paths.update(PUBLICATION_CONTROL_PATHS)
    for label, filename in BUNDLE_ARTIFACT_LABELS.items():
        candidate = pathlib.Path(str(artifact_paths_raw[filename])).resolve()
        if candidate != bundle_directory / filename:
            raise FreezeHeadError(
                f"global-publication resolver returned a noncanonical path for {filename}"
            )
        artifact_paths[label] = relative_posix(project_root, candidate)
    bundle_manifest = bundle_directory / "GLOBAL_PUBLICATION_BUNDLE.json"
    artifact_paths["global_publication_bundle_manifest"] = relative_posix(
        project_root, bundle_manifest
    )
    artifacts = build_artifact_bindings(project_root, artifact_paths)

    pointer_binding = artifacts["global_publication_pointer"]
    bundle_binding = artifacts["global_publication_bundle_manifest"]
    for field in ("pointer_sha256", "bundle_manifest_sha256", "content_set_sha256"):
        if not _is_sha256(resolved.get(field)):
            raise FreezeHeadError(f"global-publication resolver returned an invalid {field}")
    if (
        resolved["pointer_sha256"] != pointer_binding["sha256"]
        or resolved.get("pointer_bytes") != pointer_binding["bytes"]
    ):
        raise FreezeHeadError("resolver pointer identity differs from the bound pointer file")
    if resolved["bundle_manifest_sha256"] != bundle_binding["sha256"]:
        raise FreezeHeadError("resolver bundle identity differs from the bound bundle manifest")
    counts = resolved.get("counts")
    if (
        not isinstance(counts, dict)
        or set(counts) != {"records", "sources", "gaps"}
        or any(not isinstance(counts[key], int) or counts[key] < 0 for key in counts)
    ):
        raise FreezeHeadError("global-publication resolver returned invalid counts")
    publication = {
        "mode": "authoritative_pointer_bundle",
        "publication_id": publication_id,
        "pointer_sha256": resolved["pointer_sha256"],
        "pointer_bytes": resolved["pointer_bytes"],
        "bundle_directory": relative_posix(project_root, bundle_directory),
        "bundle_manifest_sha256": resolved["bundle_manifest_sha256"],
        "bundle_manifest_bytes": bundle_binding["bytes"],
        "content_set_sha256": resolved["content_set_sha256"],
        "artifact_names": expected_names,
        "counts": {key: counts[key] for key in ("records", "sources", "gaps")},
    }
    return artifacts, publication


def resolve_isolated_test_publication(
    project_root: pathlib.Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Bind legacy-layout files only for an explicitly selected test fixture."""
    artifacts = build_artifact_bindings(project_root, ISOLATED_TEST_ARTIFACT_PATHS)
    fixture_globals = {
        label: artifacts[label]
        for label in (
            "global_record_heads",
            "global_record_heads_receipt",
            "global_index",
            "global_index_build_receipt",
            "full_validation_receipt",
        )
    }
    return artifacts, {
        "mode": "isolated_explicit_test_fixture",
        "test_only": True,
        "fixture_global_artifact_set_sha256": canonical_sha256(fixture_globals),
    }


def assert_publication_snapshot_current(
    project_root: pathlib.Path,
    expected_artifacts: dict[str, dict[str, Any]],
    expected_publication: dict[str, Any],
    *,
    isolated_test_mode: bool,
) -> None:
    assert_artifact_bindings_current(project_root, expected_artifacts)
    if isolated_test_mode:
        current_artifacts, current_publication = resolve_isolated_test_publication(project_root)
    else:
        current_artifacts, current_publication = resolve_authoritative_publication(project_root)
    if current_artifacts != expected_artifacts or current_publication != expected_publication:
        raise FreezeHeadError("authoritative global-publication pointer/bundle changed during replay")


def _resolve_materialized(canon_root: pathlib.Path, lane_dir: pathlib.Path, raw: Any) -> pathlib.Path:
    if not isinstance(raw, str) or not raw:
        raise FreezeHeadError("materialized_path is absent")
    candidate = pathlib.Path(raw)
    if not candidate.is_absolute():
        candidate = lane_dir / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(canon_root.resolve())
    except ValueError as exc:
        raise FreezeHeadError(f"materialized source escapes canon root: {raw}") from exc
    return resolved


def _review_bindings(
    manifest: pathlib.Path,
    records: list[dict[str, Any]],
    inventory: pathlib.Path,
    inventory_rows: list[dict[str, Any]],
    artifacts: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "manifest": {**fingerprint(manifest), "record_count": len(records)},
        "archive_inventory": {
            **fingerprint(inventory),
            "member_count": len(inventory_rows),
        },
        "archive_inventory_schema": {
            "sha256": artifacts["archive_member_schema"]["sha256"],
            "bytes": artifacts["archive_member_schema"]["bytes"],
        },
        "source_schema": {
            "sha256": artifacts["language_canon_schema"]["sha256"],
            "bytes": artifacts["language_canon_schema"]["bytes"],
        },
        "review_schema": {
            "sha256": artifacts["canon_review_schema"]["sha256"],
            "bytes": artifacts["canon_review_schema"]["bytes"],
        },
        "requirements": {
            "sha256": artifacts["language_canon_requirements"]["sha256"],
            "bytes": artifacts["language_canon_requirements"]["bytes"],
        },
        "local_source_aggregate": local_source_aggregate(records),
    }


def _validate_review_pair(
    rows: list[dict[str, Any]],
    *,
    schema: dict[str, Any],
    expected: dict[str, Any],
    lane: dict[str, str],
    label: str,
) -> None:
    if len(rows) != 2:
        raise FreezeHeadError(f"{label}: expected exactly two current reviews")
    kinds: list[str] = []
    ids: list[str] = []
    reviewers: list[str] = []
    expected_aggregate = expected["local_source_aggregate"]["aggregate_sha256"]
    for index, row in enumerate(rows, 1):
        require_schema(row, schema, f"{label}:{index}")
        for key, expected_value in (
            ("lane_id", lane["canon_id"]),
            ("lane_type", lane["lane_type"]),
            ("shelf", lane["shelf"]),
        ):
            if row.get(key) != expected_value:
                raise FreezeHeadError(f"{label}:{index}: stale {key} binding")
        for field, expected_value in expected.items():
            if row.get(field) != expected_value:
                raise FreezeHeadError(f"{label}:{index}: stale {field} binding")
        if row.get("verdict") != "pass" or row.get("model_knowledge_used_as_evidence") is not False:
            raise FreezeHeadError(f"{label}:{index}: review does not pass the evidence gate")
        checks = row.get("checks")
        required_checks = {
            "exact_local_bytes",
            "content_language_classification",
            "role_assignment",
            "rights_and_access",
            "claim_limits",
            "target_specific_extent",
        }
        if not isinstance(checks, dict) or set(checks) != required_checks:
            raise FreezeHeadError(f"{label}:{index}: incomplete review checks")
        for check_name, check in checks.items():
            if (
                not isinstance(check, dict)
                or check.get("status") != "pass"
                or check.get("source_aggregate_sha256") != expected_aggregate
            ):
                raise FreezeHeadError(f"{label}:{index}: failed/stale check {check_name}")
        for finding in row.get("findings", []):
            if (
                isinstance(finding, dict)
                and finding.get("severity") in {"major", "blocker"}
                and finding.get("status") == "unresolved"
            ):
                raise FreezeHeadError(f"{label}:{index}: unresolved major/blocker finding")
        kinds.append(str(row.get("review_kind", "")))
        ids.append(str(row.get("review_id", "")))
        reviewers.append(str(row.get("reviewer_id", "")))
    if collections.Counter(kinds) != {
        "content_provenance": 1,
        "independent_adverse": 1,
    }:
        raise FreezeHeadError(f"{label}: review kinds are not the required independent pair")
    if len(set(ids)) != 2 or len(set(reviewers)) != 2 or any(not value for value in ids + reviewers):
        raise FreezeHeadError(f"{label}: review/reviewer identities are not distinct")


def verify_record_heads(
    project_root: pathlib.Path,
    artifacts: dict[str, dict[str, Any]],
    lanes: list[dict[str, str]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    canon_root = resolve_contained(project_root, str(CANON_REL))
    source_schema = load_schema(
        resolve_contained(project_root, artifacts["language_canon_schema"]["path"]),
        "language-canon schema",
    )
    archive_schema = load_schema(
        resolve_contained(project_root, artifacts["archive_member_schema"]["path"]),
        "archive-member schema",
    )
    review_schema = load_schema(
        resolve_contained(project_root, artifacts["canon_review_schema"]["path"]),
        "canon-review schema",
    )
    head_schema = load_schema(
        resolve_contained(project_root, artifacts["canon_record_head_schema"]["path"]),
        "canon-record-head schema",
    )
    builder = resolve_contained(project_root, artifacts["canon_record_head_builder"]["path"])
    builder_receipt = run_json_command(
        [sys.executable, "-B", str(builder), "--check-only"],
        cwd=canon_root,
        label="canon record-head replay",
    )
    receipt_path = resolve_contained(
        project_root, artifacts["global_record_heads_receipt"]["path"]
    )
    receipt = read_json(receipt_path, "record-head receipt")
    if builder_receipt != receipt:
        raise FreezeHeadError("record-head builder replay does not equal the stored receipt")
    if not isinstance(receipt, dict) or receipt.get("schema_version") != "turkic-language-canon-record-heads-receipt-v3":
        raise FreezeHeadError("record-head receipt schema_version is not v3")

    all_records: dict[str, dict[str, Any]] = {}
    manifest_sha_by_shelf: dict[str, str] = {}
    inventory_sha_by_shelf: dict[str, str] = {}
    review_sha_by_shelf: dict[str, str] = {}
    aggregate_sha_by_shelf: dict[str, str] = {}
    lane_evidence: dict[str, dict[str, Any]] = {}
    for lane in lanes:
        manifest = contained_lane_path(canon_root, lane["shelf"], "MANIFEST.jsonl")
        inventory = contained_lane_path(canon_root, lane["shelf"], "ARCHIVE_MEMBERS.jsonl")
        reviews = contained_lane_path(canon_root, lane["shelf"], "CANON_REVIEWS.jsonl")
        for required in (manifest, inventory, reviews):
            if not required.is_file():
                raise FreezeHeadError(f"missing current lane control: {required}")
        records = read_jsonl(manifest, require_nonempty=True)
        inventory_rows = read_jsonl(inventory)
        review_rows = read_jsonl(reviews, require_nonempty=True)
        lane_dir = manifest.parent
        for row_number, record in enumerate(records, 1):
            require_schema(record, source_schema, f"{manifest}:{row_number}")
            identity = record_id(record)
            if identity in all_records:
                raise FreezeHeadError(f"duplicate global canon record identity: {identity}")
            if record.get("canon_id") != lane["canon_id"]:
                raise FreezeHeadError(f"{identity}: canon_id differs from its requirements lane")
            all_records[identity] = record
            if record.get("record_type") == "source":
                materialized = _resolve_materialized(
                    canon_root, lane_dir, record.get("materialized_path")
                )
                if not materialized.is_file():
                    raise FreezeHeadError(f"{identity}: materialized source is absent")
                if materialized.stat().st_size != record.get("bytes"):
                    raise FreezeHeadError(f"{identity}: materialized source byte mismatch")
                if sha256_file(materialized) != record.get("sha256"):
                    raise FreezeHeadError(f"{identity}: materialized source SHA-256 mismatch")

        archive_members = {
            str(record["canon_record_id"]): record
            for record in records
            if record.get("record_type") == "source"
            and record.get("extraction", {}).get("state") == "archive_member"
        }
        inventory_ids: list[str] = []
        for row_number, inventory_row in enumerate(inventory_rows, 1):
            require_schema(inventory_row, archive_schema, f"{inventory}:{row_number}")
            identity = str(inventory_row.get("canon_record_id", ""))
            inventory_ids.append(identity)
            manifest_row = archive_members.get(identity)
            if manifest_row is None:
                raise FreezeHeadError(f"{inventory}:{row_number}: orphan archive member")
            extraction = manifest_row.get("extraction", {})
            expected_values = {
                "schema_version": "turkic-language-canon-archive-member-v2",
                "lane": lane["shelf"],
                "canon_record_id": identity,
                "parent_canon_record_id": extraction.get("parent_canon_record_id"),
                "member_path": extraction.get("member_path"),
                "bytes": manifest_row.get("bytes"),
                "sha256": manifest_row.get("sha256"),
                "safe_path_verified": True,
                "indexed_at": manifest_row.get("retrieved_at", ""),
            }
            if any(inventory_row.get(key) != value for key, value in expected_values.items()):
                raise FreezeHeadError(f"{inventory}:{row_number}: stale archive-member binding")
            inventory_materialized = _resolve_materialized(
                canon_root, lane_dir, inventory_row.get("materialized_path")
            )
            manifest_materialized = _resolve_materialized(
                canon_root, lane_dir, manifest_row.get("materialized_path")
            )
            if inventory_materialized != manifest_materialized:
                raise FreezeHeadError(f"{inventory}:{row_number}: materialized path mismatch")
        if len(inventory_ids) != len(set(inventory_ids)) or set(inventory_ids) != set(archive_members):
            raise FreezeHeadError(f"{inventory}: archive-member inventory is not exact")

        expected_review_bindings = _review_bindings(
            manifest, records, inventory, inventory_rows, artifacts
        )
        _validate_review_pair(
            review_rows,
            schema=review_schema,
            expected=expected_review_bindings,
            lane=lane,
            label=relative_posix(project_root, reviews),
        )
        shelf = lane["shelf"]
        manifest_sha_by_shelf[shelf] = sha256_file(manifest)
        inventory_sha_by_shelf[shelf] = sha256_file(inventory)
        review_sha_by_shelf[shelf] = sha256_file(reviews)
        aggregate_sha_by_shelf[shelf] = expected_review_bindings["local_source_aggregate"][
            "aggregate_sha256"
        ]
        ordered_reviews = sorted(review_rows, key=lambda row: str(row["review_kind"]))
        lane_evidence[shelf] = {
            "lane": lane,
            "manifest_path": relative_posix(canon_root, manifest),
            "manifest_sha": manifest_sha_by_shelf[shelf],
            "inventory_path": relative_posix(canon_root, inventory),
            "inventory_sha": inventory_sha_by_shelf[shelf],
            "inventory_count": len(inventory_rows),
            "reviews_path": relative_posix(canon_root, reviews),
            "reviews_sha": review_sha_by_shelf[shelf],
            "aggregate_sha": aggregate_sha_by_shelf[shelf],
            "review_ids": [str(row["review_id"]) for row in ordered_reviews],
            "reviewer_ids": [str(row["reviewer_id"]) for row in ordered_reviews],
            "review_kinds": [str(row["review_kind"]) for row in ordered_reviews],
            "review_payload_sha256s": [canonical_sha256(row) for row in ordered_reviews],
        }

    heads_path = resolve_contained(project_root, artifacts["global_record_heads"]["path"])
    heads = read_jsonl(
        heads_path,
        require_nonempty=True,
        require_final_newline=True,
        reject_blank_lines=True,
    )
    head_ids: list[str] = []
    for row_number, head in enumerate(heads, 1):
        require_schema(head, head_schema, f"GLOBAL_RECORD_HEADS.jsonl:{row_number}")
        identity = str(head.get("record_id", ""))
        if identity not in all_records:
            raise FreezeHeadError(f"record head {identity!r} has no manifest record")
        head_ids.append(identity)
        record = all_records[identity]
        lane = lane_evidence.get(str(head.get("shelf", "")))
        if lane is None:
            raise FreezeHeadError(f"record head {identity}: unknown shelf")
        expected_head = {
            "schema_version": "turkic-language-canon-record-head-v3",
            "record_id": identity,
            "record_type": record["record_type"],
            "canon_id": record["canon_id"],
            "lane_type": lane["lane"]["lane_type"],
            "shelf": lane["lane"]["shelf"],
            "manifest_path": lane["manifest_path"],
            "lane_manifest_sha256": lane["manifest_sha"],
            "archive_inventory_path": lane["inventory_path"],
            "archive_inventory_sha256": lane["inventory_sha"],
            "archive_inventory_member_count": lane["inventory_count"],
            "lane_reviews_path": lane["reviews_path"],
            "lane_reviews_sha256": lane["reviews_sha"],
            "local_source_aggregate_sha256": lane["aggregate_sha"],
            "review_ids": lane["review_ids"],
            "reviewer_ids": lane["reviewer_ids"],
            "review_kinds": lane["review_kinds"],
            "review_payload_sha256s": lane["review_payload_sha256s"],
            "lane_review_contract_status": "pass",
            "record_payload_canonicalization": CANONICALIZATION,
            "record_payload_sha256": canonical_sha256(record),
            "source_role": record["source_role"],
            "source_sha256": record.get("sha256") if record["record_type"] == "source" else None,
            "source_bytes": record.get("bytes") if record["record_type"] == "source" else None,
        }
        if head != expected_head:
            raise FreezeHeadError(f"record head {identity}: payload does not replay exactly")
    expected_ids = sorted(all_records)
    if head_ids != expected_ids:
        raise FreezeHeadError("record heads are not a unique, complete, strictly sorted identity set")

    source_count = sum(row.get("record_type") == "source" for row in all_records.values())
    gap_count = len(all_records) - source_count
    expected_receipt_fields = {
        "schema_version": "turkic-language-canon-record-heads-receipt-v3",
        "canonicalization": CANONICALIZATION,
        "builder_sha256": artifacts["canon_record_head_builder"]["sha256"],
        "head_schema_sha256": artifacts["canon_record_head_schema"]["sha256"],
        "archive_inventory_schema_sha256": artifacts["archive_member_schema"]["sha256"],
        "source_schema_sha256": artifacts["language_canon_schema"]["sha256"],
        "review_schema_sha256": artifacts["canon_review_schema"]["sha256"],
        "requirements_sha256": artifacts["language_canon_requirements"]["sha256"],
        "two_review_gate_required": True,
        "records": len(all_records),
        "sources": source_count,
        "gaps": gap_count,
        "record_heads_sha256": artifacts["global_record_heads"]["sha256"],
        "manifest_sha256_by_shelf": dict(sorted(manifest_sha_by_shelf.items())),
        "archive_inventory_sha256_by_shelf": dict(sorted(inventory_sha_by_shelf.items())),
        "reviews_sha256_by_shelf": dict(sorted(review_sha_by_shelf.items())),
        "local_source_aggregate_sha256_by_shelf": dict(
            sorted(aggregate_sha_by_shelf.items())
        ),
    }
    if receipt != expected_receipt_fields:
        raise FreezeHeadError("record-head receipt does not independently replay exactly")

    identity_payload = expected_ids
    record_payloads = [
        {"record_id": identity, "record_payload_sha256": canonical_sha256(all_records[identity])}
        for identity in expected_ids
    ]
    verification = {
        "builder_check_only_passed": True,
        "receipt_schema_version": receipt["schema_version"],
        "record_count": len(all_records),
        "source_count": source_count,
        "gap_count": gap_count,
        "lane_count": len(lanes),
        "record_identity_set_sha256": canonical_sha256(identity_payload),
        "record_payload_set_sha256": canonical_sha256(record_payloads),
        "record_heads_sha256": artifacts["global_record_heads"]["sha256"],
        "two_review_gate_replayed": True,
        "manifest_inventory_review_bindings_replayed": True,
        "local_source_bytes_rehashed": True,
    }
    return verification, all_records


def final_rehash_local_sources(
    project_root: pathlib.Path,
    lanes: list[dict[str, str]],
    records: dict[str, dict[str, Any]],
) -> int:
    """Recheck source bytes after every subprocess and registry replay.

    The first source pass establishes the record heads.  This second pass is a
    TOCTOU gate: a builder, validator, or concurrent writer cannot change local
    source evidence during the remaining replay and still obtain a freeze head.
    """
    canon_root = resolve_contained(project_root, str(CANON_REL))
    shelves = {lane["canon_id"]: lane["shelf"] for lane in lanes}
    checked = 0
    for identity in sorted(records):
        record = records[identity]
        if record.get("record_type") != "source":
            continue
        shelf = shelves.get(str(record.get("canon_id", "")))
        if shelf is None:
            raise FreezeHeadError(f"{identity}: source lane vanished before final rehash")
        lane_dir = contained_lane_path(canon_root, shelf, "MANIFEST.jsonl").parent
        materialized = _resolve_materialized(
            canon_root, lane_dir, record.get("materialized_path")
        )
        if not materialized.is_file():
            raise FreezeHeadError(f"{identity}: materialized source vanished before final rehash")
        if materialized.stat().st_size != record.get("bytes"):
            raise FreezeHeadError(f"{identity}: materialized source changed before final rehash")
        if sha256_file(materialized) != record.get("sha256"):
            raise FreezeHeadError(f"{identity}: materialized source changed before final rehash")
        checked += 1
    return checked


def final_rehash_lane_controls(
    project_root: pathlib.Path,
    artifacts: dict[str, dict[str, Any]],
    lanes: list[dict[str, str]],
) -> int:
    """Rehash indirect lane controls after the final local-source pass.

    Lane manifests, inventories, and reviews are bound through the record-head
    receipt rather than through ``artifacts``.  Checking them *after* sources
    closes the deterministic race in which a replay subprocess changes a lane
    control while the final source audit is running.
    """
    canon_root = resolve_contained(project_root, str(CANON_REL))
    receipt = read_json(
        resolve_contained(project_root, artifacts["global_record_heads_receipt"]["path"]),
        "record-head receipt during final lane-control rehash",
    )
    if not isinstance(receipt, dict):
        raise FreezeHeadError("record-head receipt vanished before final lane-control rehash")
    expected_shelves = {lane["shelf"] for lane in lanes}
    specifications = (
        ("MANIFEST.jsonl", "manifest_sha256_by_shelf"),
        ("ARCHIVE_MEMBERS.jsonl", "archive_inventory_sha256_by_shelf"),
        ("CANON_REVIEWS.jsonl", "reviews_sha256_by_shelf"),
    )
    checked = 0
    for filename, receipt_key in specifications:
        expected = receipt.get(receipt_key)
        if not isinstance(expected, dict) or set(expected) != expected_shelves:
            raise FreezeHeadError(
                f"record-head receipt lost its exact {receipt_key} shelf set"
            )
        for shelf in sorted(expected_shelves):
            path = contained_lane_path(canon_root, shelf, filename)
            if not path.is_file() or sha256_file(path) != expected[shelf]:
                raise FreezeHeadError(
                    f"{shelf}/{filename} changed before final lane-control rehash"
                )
            checked += 1
    return checked


def _full_receipt_projection(value: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "schema_version",
        "validation_mode",
        "global_index_checked",
        "records",
        "sources",
        "gaps",
        "archive_members",
        "checks",
        "errors",
        "pass",
        "accounted_complete",
        "source_complete",
        "review_complete",
        "downstream_rederivation_ready",
        "lane_counts",
        "role_accounting",
        "script_accounting",
        "community_baseline_accounting",
        "review_accounting",
        "evidence_hashes",
        "error_messages",
    )
    return {key: value.get(key) for key in keys}


def _validate_iso_timestamp(value: Any, label: str) -> None:
    if not isinstance(value, str):
        raise FreezeHeadError(f"{label} is not a timestamp string")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise FreezeHeadError(f"{label} is not an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise FreezeHeadError(f"{label} has no timezone")


def verify_global_index(
    project_root: pathlib.Path,
    artifacts: dict[str, dict[str, Any]],
    requirements: dict[str, Any],
    lanes: list[dict[str, str]],
    manifest_records: dict[str, dict[str, Any]],
    record_verification: dict[str, Any],
) -> dict[str, Any]:
    canon_root = resolve_contained(project_root, str(CANON_REL))
    index_path = resolve_contained(project_root, artifacts["global_index"]["path"])
    index_rows = read_jsonl(
        index_path,
        require_nonempty=True,
        require_final_newline=True,
        reject_blank_lines=True,
    )
    index_ids = [record_id(row) for row in index_rows]
    expected_ids = sorted(manifest_records)
    if index_ids != expected_ids:
        raise FreezeHeadError("GLOBAL_INDEX is not the complete, strictly record-ID-sorted manifest set")
    for identity, row in zip(index_ids, index_rows):
        if canonical_json_bytes(row) != canonical_json_bytes(manifest_records[identity]):
            raise FreezeHeadError(f"GLOBAL_INDEX payload differs from manifest: {identity}")

    validator_path = resolve_contained(
        project_root, artifacts["full_language_canon_validator"]["path"]
    )
    full_result = run_json_command(
        [sys.executable, "-B", str(validator_path)],
        cwd=canon_root,
        label="full language-canon validator replay",
    )
    required_true = (
        "global_index_checked",
        "pass",
        "accounted_complete",
        "source_complete",
        "review_complete",
        "downstream_rederivation_ready",
    )
    if full_result.get("schema_version") != "turkic-language-canon-full-validation-v3":
        raise FreezeHeadError("full validator did not return its v3 contract")
    if full_result.get("validation_mode") != "full" or any(
        full_result.get(key) is not True for key in required_true
    ):
        raise FreezeHeadError("full validator did not certify a downstream-ready full index")
    if full_result.get("errors") != 0 or full_result.get("error_messages") != []:
        raise FreezeHeadError("full validator returned errors")
    _validate_iso_timestamp(full_result.get("validated_at"), "full validation timestamp")
    if pathlib.Path(str(full_result.get("root", ""))).resolve() != canon_root.resolve():
        raise FreezeHeadError("full validator reported the wrong canon root")
    if (
        full_result.get("records") != len(index_rows)
        or full_result.get("sources") != record_verification["source_count"]
        or full_result.get("gaps") != record_verification["gap_count"]
    ):
        raise FreezeHeadError("full validator record counts differ from the replayed index")
    evidence = full_result.get("evidence_hashes")
    if not isinstance(evidence, dict):
        raise FreezeHeadError("full validator omitted evidence hashes")
    expected_evidence = {
        "validator_sha256": artifacts["full_language_canon_validator"]["sha256"],
        "schema_sha256": artifacts["language_canon_schema"]["sha256"],
        "archive_inventory_schema_sha256": artifacts["archive_member_schema"]["sha256"],
        "review_schema_sha256": artifacts["canon_review_schema"]["sha256"],
        "requirements_sha256": artifacts["language_canon_requirements"]["sha256"],
        "global_index_sha256": artifacts["global_index"]["sha256"],
    }
    for key, expected in expected_evidence.items():
        if evidence.get(key) != expected:
            raise FreezeHeadError(f"full validator evidence hash is stale: {key}")

    expected_roles = {
        (str(lane["canon_id"]), str(role))
        for lane in requirements["service_canons"]
        for role in requirements["required_roles"]
    }
    role_rows = full_result.get("role_accounting")
    if not isinstance(role_rows, list):
        raise FreezeHeadError("full validator omitted role accounting")
    actual_roles = {
        (str(row.get("canon_id", "")), str(row.get("source_role", "")))
        for row in role_rows
        if isinstance(row, dict)
    }
    if actual_roles != expected_roles or len(role_rows) != len(expected_roles):
        raise FreezeHeadError("full validator role accounting is not complete and unique")
    for row in role_rows:
        if (
            row.get("status") != "source"
            or not isinstance(row.get("eligible_source_ids"), list)
            or not row["eligible_source_ids"]
            or int(row.get("eligible_sources", 0)) < 1
        ):
            raise FreezeHeadError("required service role is not source-satisfied")

    expected_scripts = {
        (str(lane["canon_id"]), str(tag))
        for lane in requirements["service_canons"]
        for tag in lane.get("required_additional_scripts", [])
    }
    script_rows = full_result.get("script_accounting")
    if not isinstance(script_rows, list):
        raise FreezeHeadError("full validator omitted script accounting")
    actual_scripts = {
        (str(row.get("canon_id", "")), str(row.get("language_tag", "")))
        for row in script_rows
        if isinstance(row, dict)
    }
    if actual_scripts != expected_scripts or len(script_rows) != len(expected_scripts):
        raise FreezeHeadError("full validator script accounting is not complete and unique")
    if any(row.get("status") != "source" for row in script_rows):
        raise FreezeHeadError("required additional script is not source-satisfied")

    expected_baselines = {
        (str(lane["baseline_id"]), str(tag))
        for lane in requirements["mandatory_community_baselines"]
        for tag in lane["language_tags"]
    }
    baseline_rows = full_result.get("community_baseline_accounting")
    if not isinstance(baseline_rows, list):
        raise FreezeHeadError("full validator omitted community-baseline accounting")
    actual_baselines = {
        (str(row.get("baseline_id", "")), str(row.get("language_tag", "")))
        for row in baseline_rows
        if isinstance(row, dict)
    }
    if actual_baselines != expected_baselines or len(baseline_rows) != len(expected_baselines):
        raise FreezeHeadError("full validator baseline accounting is not complete and unique")
    if any(row.get("status") != "source" for row in baseline_rows):
        raise FreezeHeadError("mandatory community baseline is not source-satisfied")

    review_rows = full_result.get("review_accounting")
    expected_review_ids = {(lane["canon_id"], lane["lane_type"], lane["shelf"]) for lane in lanes}
    if not isinstance(review_rows, list):
        raise FreezeHeadError("full validator omitted review accounting")
    actual_review_ids = {
        (str(row.get("lane_id", "")), str(row.get("lane_type", "")), str(row.get("shelf", "")))
        for row in review_rows
        if isinstance(row, dict)
    }
    if actual_review_ids != expected_review_ids or len(review_rows) != len(expected_review_ids):
        raise FreezeHeadError("full validator review accounting is not complete and unique")
    if any(row.get("status") != "pass" or row.get("review_records") != 2 for row in review_rows):
        raise FreezeHeadError("a lane review accounting row is not a two-review pass")

    stored_full = read_json(
        resolve_contained(project_root, artifacts["full_validation_receipt"]["path"]),
        "stored full-validation receipt",
    )
    if not isinstance(stored_full, dict):
        raise FreezeHeadError("stored full-validation receipt is not an object")
    if _full_receipt_projection(stored_full) != _full_receipt_projection(full_result):
        raise FreezeHeadError("stored full-validation receipt is stale against validator replay")
    if pathlib.Path(str(stored_full.get("root", ""))).resolve() != canon_root.resolve():
        raise FreezeHeadError("stored full-validation receipt names the wrong canon root")
    _validate_iso_timestamp(stored_full.get("validated_at"), "stored full validation timestamp")

    build_receipt = read_json(
        resolve_contained(project_root, artifacts["global_index_build_receipt"]["path"]),
        "global-index build receipt",
    )
    if not isinstance(build_receipt, dict) or build_receipt.get("schema_version") != "turkic-language-canon-build-receipt-v1":
        raise FreezeHeadError("global-index build receipt schema is not v1")
    _validate_iso_timestamp(build_receipt.get("generated_at"), "global-index build timestamp")
    expected_manifests = [
        str(pathlib.PurePosixPath(lane["shelf"]) / "MANIFEST.jsonl") for lane in lanes
    ]
    actual_manifests = [str(value).replace("//", "/") for value in build_receipt.get("manifests", [])]
    if actual_manifests != expected_manifests:
        raise FreezeHeadError("global-index build receipt manifest list is stale")
    for key, expected in (
        ("check_only", False),
        ("records", len(index_rows)),
        ("sources", record_verification["source_count"]),
        ("gaps", record_verification["gap_count"]),
        ("index_sha256", artifacts["global_index"]["sha256"]),
        ("all_required_roles_accounted", True),
        ("all_required_roles_source_satisfied", True),
    ):
        if build_receipt.get(key) != expected:
            raise FreezeHeadError(f"global-index build receipt has stale {key}")
    expected_role_rows = [
        {
            "canon_id": str(row["canon_id"]),
            "source_role": str(row["source_role"]),
            "source_count": int(row["sources"]),
            "eligible_source_count": int(row["eligible_sources"]),
            "eligible_source_ids": row["eligible_source_ids"],
            "verified_gap_ids": row["verified_gap_ids"],
            "status": str(row["status"]),
            "accounted": row["status"] in {"source", "verified_gap"},
            "satisfied_by_source": row["status"] == "source",
        }
        for row in role_rows
    ]
    if build_receipt.get("role_accounting") != expected_role_rows:
        raise FreezeHeadError("global-index build receipt role accounting is stale")
    pre = build_receipt.get("pre_index_validation")
    if not isinstance(pre, dict) or any(
        (
            pre.get("schema_version") != "turkic-language-canon-full-validation-v3",
            pre.get("errors") != 0,
            pre.get("source_complete") is not True,
            pre.get("review_complete") is not True,
            pre.get("validator_sha256") != artifacts["full_language_canon_validator"]["sha256"],
            pre.get("requirements_sha256") != artifacts["language_canon_requirements"]["sha256"],
        )
    ):
        raise FreezeHeadError("global-index pre-index receipt is absent or stale")
    full = build_receipt.get("full_validation")
    if not isinstance(full, dict) or any(
        (
            full.get("checks") != full_result.get("checks"),
            full.get("errors") != 0,
            full.get("downstream_rederivation_ready") is not True,
            full.get("global_index_sha256") != artifacts["global_index"]["sha256"],
        )
    ):
        raise FreezeHeadError("global-index full-validation build receipt is absent or stale")

    payload_set = [
        {"record_id": identity, "record_payload_sha256": canonical_sha256(manifest_records[identity])}
        for identity in expected_ids
    ]
    return {
        "full_validator_passed": True,
        "full_validation_receipt_matched": True,
        "build_receipt_matched": True,
        "record_count": len(index_rows),
        "source_count": record_verification["source_count"],
        "gap_count": record_verification["gap_count"],
        "global_index_sha256": artifacts["global_index"]["sha256"],
        "record_identity_set_sha256": canonical_sha256(expected_ids),
        "record_payload_set_sha256": canonical_sha256(payload_set),
        "exact_manifest_payload_match": True,
        "strict_record_id_order": True,
    }


def _import_module(path: pathlib.Path, purpose: str) -> Any:
    module_name = f"_canon_dependency_{purpose}_{sha256_file(path)[:16]}_{os.getpid()}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise FreezeHeadError(f"cannot import {purpose}: {path}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise FreezeHeadError(f"cannot import {purpose}: {exc}") from exc
    return module


def verify_subject_registry(
    project_root: pathlib.Path,
    artifacts: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    builder_path = resolve_contained(project_root, artifacts["dependency_subject_builder"]["path"])
    builder = _import_module(builder_path, "subject_builder")
    scope_path = resolve_contained(project_root, artifacts["dependency_subject_scope"]["path"])
    scope_schema_path = resolve_contained(
        project_root, artifacts["dependency_subject_scope_schema"]["path"]
    )
    subject_schema_path = resolve_contained(
        project_root, artifacts["dependency_subject_schema"]["path"]
    )
    output_path = resolve_contained(project_root, artifacts["dependency_subjects"]["path"])
    receipt_path = resolve_contained(
        project_root, artifacts["dependency_subjects_build_receipt"]["path"]
    )
    try:
        scope_schema = builder.load_schema(scope_schema_path, "scope schema")
        subject_schema = builder.load_schema(subject_schema_path, "subject schema")
        scope = builder.parse_json_bytes(scope_path.read_bytes(), "scope")
        builder.validate_instance(scope, scope_schema, "scope")
    except Exception as exc:
        raise FreezeHeadError(f"subject scope/schema replay failed: {exc}") from exc
    if not isinstance(scope, dict) or not isinstance(scope.get("inputs"), list) or not scope["inputs"]:
        raise FreezeHeadError("dependency subject scope is empty")

    subjects: list[dict[str, Any]] = []
    pins: list[dict[str, Any]] = []
    seen_input_ids: set[str] = set()
    seen_paths: set[str] = set()
    for descriptor in scope["inputs"]:
        input_id = descriptor.get("input_id")
        normalized_path = relative_posix(
            project_root, resolve_contained(project_root, descriptor.get("path", ""))
        )
        if input_id in seen_input_ids or normalized_path in seen_paths:
            raise FreezeHeadError("dependency subject scope duplicates an input ID/path")
        seen_input_ids.add(input_id)
        seen_paths.add(normalized_path)
        try:
            built, pin = builder.build_input_subjects(
                project_root=project_root,
                scope_id=scope["scope_id"],
                descriptor=descriptor,
            )
        except Exception as exc:
            raise FreezeHeadError(f"dependency subject input replay failed: {exc}") from exc
        subjects.extend(built)
        pins.append(pin)
    if not subjects:
        raise FreezeHeadError("dependency subject replay emitted no subjects")
    identities: set[tuple[str, str]] = set()
    subject_ids: set[str] = set()
    for subject in subjects:
        identity = (str(subject.get("kind", "")), str(subject.get("identifier", "")))
        if identity in identities or subject.get("subject_id") in subject_ids:
            raise FreezeHeadError("dependency subject identity/ID is duplicated")
        identities.add(identity)
        subject_ids.add(subject.get("subject_id"))
        try:
            builder.validate_instance(subject, subject_schema, f"subject {subject.get('subject_id')}")
        except Exception as exc:
            raise FreezeHeadError(f"dependency subject schema replay failed: {exc}") from exc
    subjects.sort(key=lambda row: (row["kind"], row["identifier"], row["subject_id"]))
    pins.sort(key=lambda row: row["input_id"])
    expected_payload = b"".join(canonical_json_bytes(row) + b"/n" for row in subjects)
    if output_path.read_bytes() != expected_payload:
        raise FreezeHeadError("dependency subject output does not replay exactly from its scope")
    identity_payload = [
        {"kind": row["kind"], "identifier": row["identifier"]} for row in subjects
    ]
    expected_count = sum(pin["expected_subject_count"] for pin in pins)
    required_controls = {
        "builder": builder_path,
        "scope": scope_path,
        "scope_schema": scope_schema_path,
        "subject_schema": subject_schema_path,
    }
    try:
        pinned_controls = {
            label: builder.pin_control_file(
                project_root=project_root, path=path, label=label
            )
            for label, path in sorted(required_controls.items())
        }
    except Exception as exc:
        raise FreezeHeadError(f"dependency subject control replay failed: {exc}") from exc
    counts = dict(sorted(collections.Counter(row["kind"] for row in subjects).items()))
    expected_receipt = {
        "schema_version": "turkic-canon-dependency-subject-build-v1",
        "pass": True,
        "scope_id": scope["scope_id"],
        "pinned_controls": pinned_controls,
        "inputs": pins,
        "completeness": {
            "expected_subject_count": expected_count,
            "emitted_subject_count": len(subjects),
            "unique_identity_count": len(identities),
            "identity_set_sha256": canonical_sha256(identity_payload),
            "exact_scope_match": expected_count == len(subjects) == len(identities),
        },
        "counts_by_kind": counts,
        "output": {
            "path": relative_posix(project_root, output_path),
            "sha256": sha256_bytes(expected_payload),
            "bytes": len(expected_payload),
            "subject_count": len(subjects),
        },
    }
    receipt = read_json(receipt_path, "dependency subject build receipt")
    if receipt != expected_receipt or expected_receipt["completeness"]["exact_scope_match"] is not True:
        raise FreezeHeadError("dependency subject build receipt does not replay exactly")
    return {
        "scope_id": scope["scope_id"],
        "subject_count": len(subjects),
        "unique_identity_count": len(identities),
        "identity_set_sha256": canonical_sha256(identity_payload),
        "subjects_sha256": sha256_bytes(expected_payload),
        "exact_scope_match": True,
        "receipt_replayed": True,
    }


def derive_verification(
    project_root: pathlib.Path,
    artifacts: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    requirements, lanes, requirements_check = validate_requirements(project_root, artifacts)
    record_check, records = verify_record_heads(project_root, artifacts, lanes)
    global_check = verify_global_index(
        project_root,
        artifacts,
        requirements,
        lanes,
        records,
        record_check,
    )
    if (
        global_check["record_identity_set_sha256"] != record_check["record_identity_set_sha256"]
        or global_check["record_payload_set_sha256"] != record_check["record_payload_set_sha256"]
    ):
        raise FreezeHeadError("record heads and GLOBAL_INDEX do not bind the same record set")
    subject_check = verify_subject_registry(project_root, artifacts)
    if final_rehash_local_sources(project_root, lanes, records) != record_check["source_count"]:
        raise FreezeHeadError("final local-source rehash count differs from the record-head set")
    record_check["final_local_source_rehash_passed"] = True
    if final_rehash_lane_controls(project_root, artifacts, lanes) != 3 * len(lanes):
        raise FreezeHeadError("final lane-control rehash count differs from the requirements lanes")
    record_check["final_lane_control_rehash_passed"] = True
    return {
        "requirements": requirements_check,
        "record_heads": record_check,
        "global_index": global_check,
        "subject_registry": subject_check,
    }


def build_dependency_head(
    project_root: pathlib.Path,
    *,
    schema_path: pathlib.Path | None = None,
    isolated_test_mode: bool = False,
) -> dict[str, Any]:
    project_root = project_root.resolve()
    if not project_root.is_dir():
        raise FreezeHeadError(f"project root is absent: {project_root}")
    schema_path = resolve_contained(
        project_root, schema_path or pathlib.Path(ARTIFACT_PATHS["dependency_head_schema"])
    )
    if relative_posix(project_root, schema_path) != ARTIFACT_PATHS["dependency_head_schema"]:
        raise FreezeHeadError("dependency-head schema must use its canonical project path")
    if isolated_test_mode:
        artifacts, publication = resolve_isolated_test_publication(project_root)
    else:
        artifacts, publication = resolve_authoritative_publication(project_root)
    verification = derive_verification(project_root, artifacts)
    assert_publication_snapshot_current(
        project_root,
        artifacts,
        publication,
        isolated_test_mode=isolated_test_mode,
    )
    verification["artifact_snapshot_stability"] = True
    head = {
        "schema_version": "turkic-canon-dependency-head-v2",
        "canonicalization": CANONICALIZATION,
        "path_contract": "project-relative-posix-contained-v1",
        "global_publication": publication,
        "artifacts": artifacts,
        "artifact_set_sha256": canonical_sha256(artifacts),
        "verification": verification,
    }
    schema = load_schema(schema_path, "dependency-head schema")
    require_schema(head, schema, "dependency head")
    assert_publication_snapshot_current(
        project_root,
        artifacts,
        publication,
        isolated_test_mode=isolated_test_mode,
    )
    return head


def head_bytes(head: dict[str, Any]) -> bytes:
    return (
        json.dumps(head, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "/n"
    ).encode("utf-8")


def atomic_write(path: pathlib.Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def validate_existing_head(
    project_root: pathlib.Path,
    head_path: pathlib.Path,
    schema_path: pathlib.Path,
    *,
    isolated_test_mode: bool = False,
) -> dict[str, Any]:
    """Validate an existing head and return a stable, non-throwing result."""
    errors: list[str] = []
    result: dict[str, Any] = {
        "schema_version": "turkic-canon-dependency-head-validation-v2",
        "pass": False,
        "errors": errors,
    }
    try:
        project_root = project_root.resolve()
        if not project_root.is_dir():
            raise FreezeHeadError(f"project root is absent: {project_root}")
        head_path = resolve_contained(project_root, head_path)
        schema_path = resolve_contained(project_root, schema_path)
        if relative_posix(project_root, head_path) != "00_control/CANON_DEPENDENCY_HEAD.json":
            raise FreezeHeadError("dependency head is not at its canonical project path")
        if relative_posix(project_root, schema_path) != ARTIFACT_PATHS["dependency_head_schema"]:
            raise FreezeHeadError("dependency-head schema is not at its canonical project path")
        if not head_path.is_file():
            raise FreezeHeadError(f"dependency head is absent: {head_path}")
        if not schema_path.is_file():
            raise FreezeHeadError(f"dependency-head schema is absent: {schema_path}")
        head = read_json(head_path, "dependency head")
        schema = load_schema(schema_path, "dependency-head schema")
        require_schema(head, schema, "dependency head")
        if not isinstance(head, dict):
            raise FreezeHeadError("dependency head is not an object")
        artifacts = head.get("artifacts")
        if not isinstance(artifacts, dict):
            raise FreezeHeadError("dependency head artifacts are absent")
        publication = head.get("global_publication")
        if not isinstance(publication, dict):
            raise FreezeHeadError("dependency head global-publication binding is absent")
        if isolated_test_mode:
            current_artifacts, current_publication = resolve_isolated_test_publication(
                project_root
            )
        else:
            current_artifacts, current_publication = resolve_authoritative_publication(
                project_root
            )
        if artifacts != current_artifacts:
            raise FreezeHeadError(
                "dependency head pinned artifacts differ from the current authoritative snapshot"
            )
        if publication != current_publication:
            raise FreezeHeadError(
                "dependency head pointer/bundle/content-set identity is stale"
            )
        if head.get("artifact_set_sha256") != canonical_sha256(artifacts):
            raise FreezeHeadError("dependency-head artifact-set digest is stale")
        verification = derive_verification(project_root, artifacts)
        assert_publication_snapshot_current(
            project_root,
            artifacts,
            publication,
            isolated_test_mode=isolated_test_mode,
        )
        verification["artifact_snapshot_stability"] = True
        if head.get("verification") != verification:
            raise FreezeHeadError("dependency-head replay summary differs from current evidence")
        assert_publication_snapshot_current(
            project_root,
            artifacts,
            publication,
            isolated_test_mode=isolated_test_mode,
        )
        result.update(
            {
                "pass": True,
                "errors": [],
                "head_path": relative_posix(project_root, head_path),
                "head_bytes": head_path.stat().st_size,
                "head_sha256": sha256_file(head_path),
                "artifact_count": len(artifacts),
                "record_count": verification["record_heads"]["record_count"],
                "subject_count": verification["subject_registry"]["subject_count"],
            }
        )
    except Exception as exc:
        errors.append(str(exc))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=pathlib.Path, default=PROJECT)
    parser.add_argument("--head", type=pathlib.Path, default=DEFAULT_HEAD)
    parser.add_argument("--schema", type=pathlib.Path, default=DEFAULT_SCHEMA)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check-only", action="store_true")
    parser.add_argument("--isolated-test-fixture", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        project_root = args.project_root.resolve()
        if args.isolated_test_fixture and args.write:
            raise FreezeHeadError(
                "isolated-test fixture mode is read-only and may never write a dependency head"
            )
        head_path = resolve_contained(project_root, args.head)
        schema_path = resolve_contained(project_root, args.schema)
        if args.check_only:
            result = validate_existing_head(
                project_root,
                head_path,
                schema_path,
                isolated_test_mode=args.isolated_test_fixture,
            )
            stream = sys.stdout if result["pass"] else sys.stderr
            stream.write(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "/n")
            return 0 if result["pass"] else 1
        head = build_dependency_head(
            project_root,
            schema_path=schema_path,
            isolated_test_mode=args.isolated_test_fixture,
        )
        payload = head_bytes(head)
        if args.write:
            if relative_posix(project_root, head_path) != "00_control/CANON_DEPENDENCY_HEAD.json":
                raise FreezeHeadError("dependency head must be written at its canonical project path")
            atomic_write(head_path, payload)
            if head_path.read_bytes() != payload:
                raise FreezeHeadError("dependency head failed post-write byte verification")
        output = {
            "schema_version": "turkic-canon-dependency-head-build-v2",
            "pass": True,
            "written": bool(args.write),
            "head_path": relative_posix(project_root, head_path),
            "head_bytes": len(payload),
            "head_sha256": sha256_bytes(payload),
            "artifact_count": len(head["artifacts"]),
            "record_count": head["verification"]["record_heads"]["record_count"],
            "subject_count": head["verification"]["subject_registry"]["subject_count"],
        }
        sys.stdout.write(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "/n")
        return 0
    except Exception as exc:
        failure = {
            "schema_version": "turkic-canon-dependency-head-build-v2",
            "pass": False,
            "error": str(exc),
        }
        sys.stderr.write(json.dumps(failure, ensure_ascii=False, sort_keys=True, indent=2) + "/n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
