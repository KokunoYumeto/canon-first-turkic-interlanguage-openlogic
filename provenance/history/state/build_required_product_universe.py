#!/usr/bin/env python3
"""Build the scope-independent, complete 722-unit required-product universe."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import pathlib
import sys
import tempfile
from collections import Counter
from typing import Any

import jsonschema

from canon_normative_contract import live_status_allowed


CONTROL = pathlib.Path(__file__).resolve().parent
PROJECT = CONTROL.parent
DEFAULT_REQUIREMENTS = CONTROL / "PRODUCT_REQUIREMENTS.json"
DEFAULT_REQUIREMENTS_SCHEMA = CONTROL / "PRODUCT_REQUIREMENTS.schema.json"
DEFAULT_ROW_SCHEMA = CONTROL / "REQUIRED_PRODUCT_UNIVERSE_ROW.schema.json"
DEFAULT_RECEIPT_SCHEMA = CONTROL / "REQUIRED_PRODUCT_UNIVERSE_RECEIPT.schema.json"
DEFAULT_OUTPUT = CONTROL / "REQUIRED_PRODUCT_UNIVERSE.jsonl"
DEFAULT_RECEIPT = CONTROL / "REQUIRED_PRODUCT_UNIVERSE_BUILD.json"

EXACT_SERVICE_CANONS = ("CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG")
EXACT_COMMUNITY_BASELINES = (
    "BASELINE-CRH", "BASELINE-AHISKA", "BASELINE-GAG", "BASELINE-IRQ-TKM",
    "BASELINE-SYR-TKM", "BASELINE-SOUTH-AZ",
)
EXACT_FAMILIES = (
    ("canonical_realization", "canonical_unit", None),
    ("script_surface_latn", "script_profile", "Latn"),
    ("script_surface_cyrl", "script_profile", "Cyrl"),
    ("script_surface_arab", "script_profile", "Arab"),
    ("contrast_access", "contrast", None),
    ("semantic_structure_qa", "qa_receipt", None),
    ("access_qa", "qa_receipt", None),
    ("pre_admission_nondominance", "qa_receipt", None),
    ("admission", "admission_receipt", None),
)
EXACT_FINALS = (
    ("final_cumulative_qa", "FTI-FINAL-CUMULATIVE-QA"),
    ("final_nondominance", "FTI-FINAL-NONDOMINANCE"),
    ("final_reader", "FTI-FINAL-READER"),
    ("final_edition", "FTI-FINAL-EDITION"),
    ("final_linguistics_note_pdf", "FTI-FINAL-LINGUISTICS-NOTE-PDF"),
    ("final_release", "FTI-FINAL-RELEASE"),
)
EXACT_SUBJECT_KINDS = (
    "decision", "register_entry", "morpheme", "canonical_unit", "script_profile",
    "contrast", "qa_receipt", "admission_receipt", "artifact",
)
EXACT_DYNAMIC_SOURCES = (
    (
        "DYNAMIC-DECISIONS", "decisions", "active_decision", "decision", "jsonl", "jsonl_row",
        "decision_id", "status", 19, 17,
        "Preserve every current governing decision that constrains authority, derivation, access, non-dominance, QA, admission, or release.",
        ("governance", "authority", "workflow", "nondominance"),
        "EVIDENCE-ACTIVE-DECISION-CURRENT-v1", "UPSTREAM-DECISION-CANON-AUTHORITY-v1",
        "BIND-DYNAMIC-DECISION-ROW-v1", None,
    ),
    (
        "DYNAMIC-LEXICON", "lexicon", "selected_register_entry", "register_entry", "tsv", "tsv_row",
        "lexeme_id", "selection_status", 607, 607,
        "Require every currently selected controlled-register lexeme as an exact canon-dependent definition rather than an optional scope declaration.",
        ("register", "concept", "semantics", "service_language", "target_script"),
        "EVIDENCE-REGISTER-ALL-SERVICE-CANONS-v1", "UPSTREAM-REGISTER-CANON-DECISIONS-v1",
        "BIND-DYNAMIC-REGISTER-ROW-v1", None,
    ),
    (
        "DYNAMIC-MORPHEMES", "morphemes", "selected_morpheme", "morpheme", "tsv", "tsv_row",
        "morpheme_id", "selection_status", 15, 15,
        "Require every currently selected morphosyntactic marker as an exact canon-dependent definition across all synchronized script surfaces.",
        ("morphology", "feature", "attachment", "service_language", "target_script"),
        "EVIDENCE-MORPHEME-ALL-SERVICE-CANONS-v1", "UPSTREAM-MORPHEME-CANON-DECISIONS-v1",
        "BIND-DYNAMIC-MORPHEME-ROW-v1", None,
    ),
    (
        "DYNAMIC-SCRIPT-PROFILES", "script_profiles", "global_script_profile", "script_profile", "tsv", "tsv_row",
        "profile_id", "status", 3, 3,
        "Require the exact three current global script profiles, including direction, language-tag claim boundary, and formula-direction behavior.",
        ("target_script", "bidi", "formula_provenance", "service_language", "identity_claims"),
        "EVIDENCE-GLOBAL-SCRIPT-PROFILE-v1", "UPSTREAM-GLOBAL-SCRIPT-CANON-v1",
        "BIND-DYNAMIC-SCRIPT-PROFILE-ROW-v1",
        (
            ("IL-Latn-v0.2", "Latn", "ltr", "und-Latn-x-turkic-olp", "ltr"),
            ("IL-Cyrl-v0.2", "Cyrl", "ltr", "und-Cyrl-x-turkic-olp", "ltr"),
            ("IL-Arab-v0.2", "Arab", "rtl", "und-Arab-x-turkic-olp", "ltr_isolate"),
        ),
    ),
)
EXACT_EVIDENCE_POLICIES = {
    "EVIDENCE-ACTIVE-DECISION-CURRENT-v1", "EVIDENCE-REGISTER-ALL-SERVICE-CANONS-v1",
    "EVIDENCE-MORPHEME-ALL-SERVICE-CANONS-v1", "EVIDENCE-GLOBAL-SCRIPT-PROFILE-v1",
    "EVIDENCE-CANONICAL-ALL-SERVICE-CANONS-v1", "EVIDENCE-SCRIPT-CANONICAL-ATTESTATION-v1",
    "EVIDENCE-MARGINAL-ACCESS-COMMUNITY-BASELINES-v1", "EVIDENCE-SEMANTIC-STRUCTURE-CLOSURE-v1",
    "EVIDENCE-ACCESS-NAMED-COMMUNITIES-v1", "EVIDENCE-NONDOMINANCE-PREADMISSION-v1",
    "EVIDENCE-ADMISSION-COMPOSITE-v1", "EVIDENCE-CORPUS-CUMULATIVE-QA-v1",
    "EVIDENCE-FINAL-NONDOMINANCE-v1", "EVIDENCE-READER-BUILD-v1",
    "EVIDENCE-EDITION-CLOSURE-v1", "EVIDENCE-LINGUISTICS-NOTE-v1", "EVIDENCE-RELEASE-v1",
}
EXACT_UPSTREAM_POLICIES = {
    "UPSTREAM-DECISION-CANON-AUTHORITY-v1", "UPSTREAM-REGISTER-CANON-DECISIONS-v1",
    "UPSTREAM-MORPHEME-CANON-DECISIONS-v1", "UPSTREAM-GLOBAL-SCRIPT-CANON-v1",
    "UPSTREAM-CANONICAL-AUTHORITY-v1", "UPSTREAM-SCRIPT-CANONICAL-v1",
    "UPSTREAM-CONTRAST-CANONICAL-SCRIPTS-v1", "UPSTREAM-QA-CANONICAL-v1",
    "UPSTREAM-ACCESS-QA-CONTRAST-SCRIPTS-v1", "UPSTREAM-NONDOMINANCE-CONTRAST-ACCESS-v1",
    "UPSTREAM-ADMISSION-EIGHT-UNIT-PRODUCTS-v1", "UPSTREAM-FINAL-QA-ALL-ADMISSIONS-v1",
    "UPSTREAM-FINAL-NONDOMINANCE-ALL-UNITS-QA-v1", "UPSTREAM-FINAL-READER-CLOSED-CORPUS-v1",
    "UPSTREAM-FINAL-EDITION-READER-QA-v1", "UPSTREAM-FINAL-NOTE-FROZEN-EVIDENCE-v1",
    "UPSTREAM-RELEASE-EXACT-FINAL-FIVE-v1",
}
EXACT_BINDING_POLICIES = {
    "BIND-DYNAMIC-DECISION-ROW-v1", "BIND-DYNAMIC-REGISTER-ROW-v1",
    "BIND-DYNAMIC-MORPHEME-ROW-v1", "BIND-DYNAMIC-SCRIPT-PROFILE-ROW-v1",
    "BIND-UNIT-SOURCE-CANON-HEADS-v1", "BIND-UNIT-SCRIPT-SURFACE-v1",
    "BIND-UNIT-CONTRAST-ALL-LANES-v1", "BIND-UNIT-QA-EXACT-PAYLOADS-v1",
    "BIND-UNIT-ADMISSION-COMPLETE-v1", "BIND-FINAL-CORPUS-HEAD-v1",
    "BIND-RELEASE-EXACT-FINALS-v1",
}
IDENTITY_FIELDS = (
    "olp_id", "stable_order", "source_path", "source_sha256", "source_bytes",
    "source_role", "reader_reachable",
)
MATCH_FIELDS = ("olp_id", "stable_order", "source_path", "source_sha256", "source_bytes")


class UniverseBuildError(ValueError):
    """An authority, completeness, or deterministic-identity condition failed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise UniverseBuildError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def parse_json(data: bytes, label: str) -> Any:
    try:
        text = data.decode("utf-8-sig")
        return json.loads(text, object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError, UniverseBuildError) as exc:
        raise UniverseBuildError(f"{label}: invalid unique-key UTF-8 JSON: {exc}") from exc


def file_bytes(path: pathlib.Path, label: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise UniverseBuildError(f"{label}: cannot read {path}: {exc}") from exc


def project_relative(project: pathlib.Path, path: pathlib.Path) -> str:
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return os.path.relpath(path.resolve(), project.resolve()).replace(os.sep, "/")


def resolve_binding(project: pathlib.Path, binding: dict[str, Any], label: str) -> pathlib.Path:
    raw = binding["path"]
    if pathlib.PurePath(raw).is_absolute() or "//" in raw:
        raise UniverseBuildError(f"{label}: path must be relative POSIX syntax")
    candidate = (project / raw).resolve()
    allowed = project.resolve() if binding["path_base"] == "project_root" else project.resolve().parent
    try:
        candidate.relative_to(allowed)
    except ValueError as exc:
        raise UniverseBuildError(f"{label}: path escapes its declared base: {raw}") from exc
    if binding["path_base"] == "project_root" and ".." in pathlib.PurePosixPath(raw).parts:
        raise UniverseBuildError(f"{label}: project-local path contains parent traversal")
    return candidate


def verify_binding(project: pathlib.Path, binding: dict[str, Any], label: str) -> tuple[pathlib.Path, bytes]:
    path = resolve_binding(project, binding, label)
    data = file_bytes(path, label)
    if len(data) != binding["bytes"]:
        raise UniverseBuildError(f"{label}: byte pin mismatch")
    if sha256_bytes(data) != binding["sha256"]:
        raise UniverseBuildError(f"{label}: SHA-256 pin mismatch")
    return path, data


def load_schema(path: pathlib.Path, label: str) -> tuple[dict[str, Any], bytes]:
    data = file_bytes(path, label)
    value = parse_json(data, label)
    if not isinstance(value, dict):
        raise UniverseBuildError(f"{label}: schema is not an object")
    try:
        jsonschema.Draft202012Validator.check_schema(value)
    except jsonschema.SchemaError as exc:
        raise UniverseBuildError(f"{label}: invalid Draft 2020-12 schema: {exc.message}") from exc
    return value, data


def validate_instance(instance: Any, schema: dict[str, Any], label: str) -> None:
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(instance), key=lambda e: list(e.absolute_path))
    if errors:
        error = errors[0]
        location = "/".join(str(item) for item in error.absolute_path) or "<root>"
        raise UniverseBuildError(f"{label}: schema error at {location}: {error.message}")


def parse_table(data: bytes, delimiter: str, label: str) -> list[dict[str, str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UniverseBuildError(f"{label}: not UTF-8: {exc}") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise UniverseBuildError(f"{label}: missing or duplicate header")
    rows = list(reader)
    if any(None in row for row in rows):
        raise UniverseBuildError(f"{label}: malformed row width")
    return rows


def integer(value: str, label: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise UniverseBuildError(f"{label}: not an integer") from exc
    if str(result) != value:
        raise UniverseBuildError(f"{label}: integer is not canonical decimal")
    return result


def validate_contract(requirements: dict[str, Any]) -> None:
    families = tuple((x["family"], x["subject_kind"], x["script"]) for x in requirements["unit_families"])
    finals = tuple((x["family"], x["subject_identifier"]) for x in requirements["final_artifacts"])
    if families != EXACT_FAMILIES:
        raise UniverseBuildError("unit family roster/order/kind/script differs from the exact nine-family contract")
    if finals != EXACT_FINALS:
        raise UniverseBuildError("final artifact roster/order/identifier differs from the exact six-artifact contract")
    if tuple(requirements["service_canon_ids"]) != EXACT_SERVICE_CANONS:
        raise UniverseBuildError("service canon roster differs from exact UZ/KK/KY/AZ/TK/UG contract")
    if tuple(requirements["community_baseline_ids"]) != EXACT_COMMUNITY_BASELINES:
        raise UniverseBuildError("community baseline roster differs from the exact six-lane contract")
    if tuple(requirements["unit_contract"]["manifest_identity_fields"]) != IDENTITY_FIELDS:
        raise UniverseBuildError("manifest identity field contract differs")
    if tuple(requirements["unit_contract"]["manifest_closure_match_fields"]) != MATCH_FIELDS:
        raise UniverseBuildError("manifest/closure match field contract differs")
    dynamic_projection = []
    for item in requirements["dynamic_sources"]:
        profiles = item["required_profile_contract"]
        profile_projection = None if profiles is None else tuple(
            (
                profile["profile_id"], profile["script"], profile["direction"],
                profile["language_tag"], profile["formula_direction"],
            )
            for profile in profiles
        )
        dynamic_projection.append((
            item["source_id"], item["binding_name"], item["family"], item["subject_kind"],
            item["format"], item["binding_mode"], item["identifier_field"], item["status_field"],
            item["expected_total_rows"], item["expected_current_rows"], item["purpose"],
            tuple(item["dimensions"]), item["evidence_policy_id"], item["upstream_policy_id"],
            item["binding_rule_id"], profile_projection,
        ))
        if item["live_status_policy_id"] != "CANON-NORMATIVE-LIVE-STATUS-v1":
            raise UniverseBuildError(f"{item['source_id']}: live-status policy is not the bound normative policy")
    if tuple(dynamic_projection) != EXACT_DYNAMIC_SOURCES:
        raise UniverseBuildError("dynamic source purpose/profile/locator/count contract differs from the exact four-source contract")
    if tuple(requirements["seal_contract"]["required_subject_kinds"]) != EXACT_SUBJECT_KINDS:
        raise UniverseBuildError("seal contract does not require the exact nine subject kinds")
    if requirements["expected_counts"] != {
        "per_unit_family": 722, "unit_rows": 6498, "dynamic_rows": 642,
        "final_rows": 6, "total_rows": 7146,
    }:
        raise UniverseBuildError("expected-count contract differs from exact 7,146-row universe")
    catalogs = requirements["policy_catalog"]
    expected = {
        "evidence": EXACT_EVIDENCE_POLICIES,
        "upstream": EXACT_UPSTREAM_POLICIES,
        "binding": EXACT_BINDING_POLICIES,
    }
    for kind, exact in expected.items():
        ids = [item["policy_id"] for item in catalogs[kind]]
        if len(ids) != len(set(ids)) or set(ids) != exact:
            raise UniverseBuildError(f"{kind} policy catalog is missing, duplicated, or substituted")
    for item in requirements["unit_families"] + requirements["final_artifacts"]:
        if item["evidence_policy_id"] not in EXACT_EVIDENCE_POLICIES:
            raise UniverseBuildError(f"{item['family']}: unknown evidence policy")
        if item["upstream_policy_id"] not in EXACT_UPSTREAM_POLICIES:
            raise UniverseBuildError(f"{item['family']}: unknown upstream policy")
        if item["binding_rule_id"] not in EXACT_BINDING_POLICIES:
            raise UniverseBuildError(f"{item['family']}: unknown binding rule")


def semantic_authority_checks(
    project: pathlib.Path,
    requirements: dict[str, Any],
    input_data: dict[str, tuple[pathlib.Path, bytes]],
) -> tuple[list[dict[str, Any]], str, str]:
    bindings = requirements["authority_bindings"]
    runtime_normative_path = pathlib.Path(live_status_allowed.__code__.co_filename).resolve()
    if input_data["canon_normative_contract"][1] != file_bytes(runtime_normative_path, "runtime normative contract"):
        raise UniverseBuildError("bound normative contract bytes differ from the executed live-status policy")
    goal_sha = bindings["active_goal"]["sha256"]
    canon = parse_json(input_data["language_canon_requirements"][1], "language canon requirements")
    if canon.get("schema_version") != "turkic-language-canon-requirements-v3":
        raise UniverseBuildError("language canon requirements schema version is not v3")
    if canon.get("goal_revision_sha256") != goal_sha:
        raise UniverseBuildError("language canon requirements do not bind the exact active goal")
    if tuple(x.get("canon_id") for x in canon.get("service_canons", [])) != EXACT_SERVICE_CANONS:
        raise UniverseBuildError("language canon requirements service roster is not exact")
    if tuple(x.get("baseline_id") for x in canon.get("mandatory_community_baselines", [])) != EXACT_COMMUNITY_BASELINES:
        raise UniverseBuildError("language canon requirements community roster is not exact")

    authority = parse_json(input_data["corpus_authority"][1], "corpus authority")
    closure_binding = bindings["frozen_closure"]
    if authority.get("schema") != "turkic-interlanguage-openlogic-authority-v1":
        raise UniverseBuildError("corpus authority schema is not v1")
    if authority.get("source_commit") != closure_binding["source_commit"]:
        raise UniverseBuildError("corpus authority source commit differs from frozen closure binding")
    authority_closure = authority.get("closure")
    if not isinstance(authority_closure, dict):
        raise UniverseBuildError("corpus authority has no closure binding")
    for key in ("rows", "bytes", "sha256"):
        if authority_closure.get(key) != closure_binding[key]:
            raise UniverseBuildError(f"corpus authority closure {key} differs from product requirements")
    authority_closure_path = (input_data["corpus_authority"][0].parent / authority_closure.get("path", "")).resolve()
    if authority_closure_path != input_data["frozen_closure"][0].resolve():
        raise UniverseBuildError("corpus authority closure path resolves to a different file")
    if authority.get("human_gate") is not False or "never semantic pivot" not in authority.get("turkish_role", ""):
        raise UniverseBuildError("corpus authority does not preserve autonomous production and Turkish witness-only role")

    manifest_rows = parse_table(input_data["corpus_manifest"][1], "/t", "corpus manifest")
    closure_rows = parse_table(input_data["frozen_closure"][1], ",", "frozen closure")
    if len(manifest_rows) != 722 or len(closure_rows) != 722:
        raise UniverseBuildError("manifest and closure must each contain exactly 722 data rows")
    expected_ids = [f"OLP-{number:04d}" for number in range(1, 723)]
    if [row.get("olp_id") for row in manifest_rows] != expected_ids:
        raise UniverseBuildError("manifest identities are not exactly ordered OLP-0001 through OLP-0722")
    if [row.get("closure_id") for row in closure_rows] != expected_ids:
        raise UniverseBuildError("closure identities are not exactly ordered OLP-0001 through OLP-0722")
    identities: list[dict[str, Any]] = []
    for index, (manifest, closure) in enumerate(zip(manifest_rows, closure_rows), 1):
        if integer(manifest.get("stable_order", ""), f"manifest row {index} stable_order") != index:
            raise UniverseBuildError(f"manifest row {index}: stable_order differs")
        if integer(closure.get("stable_order", ""), f"closure row {index} stable_order") != index:
            raise UniverseBuildError(f"closure row {index}: stable_order differs")
        if closure.get("source_commit") != closure_binding["source_commit"]:
            raise UniverseBuildError(f"closure row {index}: source commit differs")
        pairs = {
            "olp_id": closure.get("closure_id"),
            "stable_order": closure.get("stable_order"),
            "source_path": closure.get("source_path"),
            "source_sha256": closure.get("source_sha256"),
            "source_bytes": closure.get("source_bytes"),
        }
        for field in MATCH_FIELDS:
            if manifest.get(field) != pairs[field]:
                raise UniverseBuildError(f"{expected_ids[index - 1]}: manifest/closure {field} mismatch")
        if manifest.get("reader_reachable") not in {"true", "false"}:
            raise UniverseBuildError(f"{expected_ids[index - 1]}: invalid reader_reachable")
        if not manifest.get("source_role"):
            raise UniverseBuildError(f"{expected_ids[index - 1]}: missing source_role")
        identities.append({
            "olp_id": manifest["olp_id"],
            "stable_order": index,
            "source_path": manifest["source_path"],
            "source_sha256": manifest["source_sha256"],
            "source_bytes": integer(manifest["source_bytes"], f"manifest row {index} source_bytes"),
            "source_role": manifest["source_role"],
            "reader_reachable": manifest["reader_reachable"],
        })
    identity_sha = canonical_sha256(identities)
    if identity_sha != requirements["unit_contract"]["identity_set_sha256"]:
        raise UniverseBuildError("unit identity-set hash differs from product requirements")
    corpus_binding_sha = canonical_sha256({
        "requirements_id": requirements["requirements_id"],
        "authority_bindings": bindings,
        "unit_identity_set_sha256": identity_sha,
    })
    return identities, identity_sha, corpus_binding_sha


def subject_identifier(family: str, olp_id: str, script: str | None) -> str:
    if family == "canonical_realization":
        return olp_id
    if script:
        return f"{olp_id}:{script}"
    return f"{olp_id}:{family.replace('_', '-')}"


def make_row(
    ordinal: int,
    scope: str,
    definition: dict[str, Any],
    requirements: dict[str, Any],
    requirements_sha: str,
    authority_sha: str,
    olp_id: str | None,
    stable_order: int | None,
) -> dict[str, Any]:
    script = definition.get("script")
    if scope == "unit":
        identifier = subject_identifier(definition["family"], olp_id or "", script)
        artifact_path = definition["artifact_path_template"].format(olp_id=olp_id)
    else:
        identifier = definition["subject_identifier"]
        artifact_path = definition["artifact_path"]
    identity = {
        "requirements_id": requirements["requirements_id"],
        "product_scope": scope,
        "binding_class": "future_artifact",
        "expected_binding_mode": "whole_file",
        "family": definition["family"],
        "subject_kind": definition["subject_kind"],
        "subject_identifier": identifier,
        "olp_id": olp_id,
        "stable_order": stable_order,
        "script": script,
        "artifact_path": artifact_path,
        "source_locator": None,
    }
    identity_sha = canonical_sha256(identity)
    row = {
        "schema_version": "turkic-required-product-universe-row-v1",
        "ordinal": ordinal,
        "product_id": f"FTI-REQUIRED-{identity_sha}",
        "product_scope": scope,
        "binding_class": "future_artifact",
        "expected_binding_mode": "whole_file",
        "family": definition["family"],
        "subject_kind": definition["subject_kind"],
        "subject_identifier": identifier,
        "olp_id": olp_id,
        "stable_order": stable_order,
        "script": script,
        "artifact_path": artifact_path,
        "purpose": definition["purpose"],
        "dimensions": definition["dimensions"],
        "evidence_policy_id": definition["evidence_policy_id"],
        "upstream_policy_id": definition["upstream_policy_id"],
        "binding_rule_id": definition["binding_rule_id"],
        "authority_binding_sha256": authority_sha,
        "requirements_sha256": requirements_sha,
        "product_identity_sha256": identity_sha,
        "source_locator": None,
    }
    row["row_payload_sha256"] = canonical_sha256(row)
    return row


def parse_dynamic_source(
    specification: dict[str, Any],
    binding: dict[str, Any],
    data: bytes,
) -> list[tuple[int, dict[str, Any]]]:
    label = specification["source_id"]
    if specification["format"] == "jsonl":
        try:
            lines = data.decode("utf-8-sig").splitlines()
        except UnicodeDecodeError as exc:
            raise UniverseBuildError(f"{label}: not UTF-8: {exc}") from exc
        if not lines or any(not line.strip() for line in lines):
            raise UniverseBuildError(f"{label}: blank or absent JSONL row")
        located_rows = []
        for line_number, line in enumerate(lines, 1):
            row = parse_json(line.encode("utf-8"), f"{label} line {line_number}")
            if not isinstance(row, dict):
                raise UniverseBuildError(f"{label} line {line_number}: row is not an object")
            located_rows.append((line_number, row))
    else:
        rows = parse_table(data, "/t", label)
        located_rows = [(line_number, row) for line_number, row in enumerate(rows, 2)]
    if len(located_rows) != specification["expected_total_rows"]:
        raise UniverseBuildError(
            f"{label}: total row count {len(located_rows)} differs from exact {specification['expected_total_rows']}"
        )
    if binding.get("rows") != len(located_rows):
        raise UniverseBuildError(f"{label}: file-binding row count differs from parsed source")
    identifier_field = specification["identifier_field"]
    status_field = specification["status_field"]
    identifiers: list[str] = []
    current: list[tuple[int, dict[str, Any]]] = []
    for line_number, row in located_rows:
        identifier = row.get(identifier_field)
        status = row.get(status_field)
        if not isinstance(identifier, str) or not identifier:
            raise UniverseBuildError(f"{label} line {line_number}: absent/non-string identifier")
        if not isinstance(status, str) or not status:
            raise UniverseBuildError(f"{label} line {line_number}: absent/non-string status")
        identifiers.append(identifier)
        if live_status_allowed(specification["subject_kind"], status):
            current.append((line_number, row))
    if len(identifiers) != len(set(identifiers)):
        raise UniverseBuildError(f"{label}: duplicate source identifier")
    if len(current) != specification["expected_current_rows"]:
        raise UniverseBuildError(
            f"{label}: live row count {len(current)} differs from exact {specification['expected_current_rows']}"
        )
    if specification["binding_name"] == "script_profiles":
        actual_profiles = tuple(
            (
                row.get("profile_id"), row.get("script"), row.get("direction"),
                row.get("language_tag"), row.get("formula_direction"),
            )
            for _, row in current
        )
        expected_profiles = tuple(
            (
                profile["profile_id"], profile["script"], profile["direction"],
                profile["language_tag"], profile["formula_direction"],
            )
            for profile in specification["required_profile_contract"]
        )
        if actual_profiles != expected_profiles:
            raise UniverseBuildError("DYNAMIC-SCRIPT-PROFILES: selected profile contract differs")
    return current


def make_dynamic_row(
    ordinal: int,
    specification: dict[str, Any],
    source_row: dict[str, Any],
    line_number: int,
    source_binding: dict[str, Any],
    requirements: dict[str, Any],
    requirements_sha: str,
    corpus_binding_sha: str,
) -> dict[str, Any]:
    identifier = source_row[specification["identifier_field"]]
    status = source_row[specification["status_field"]]
    source_payload_sha = canonical_sha256(source_row)
    locator = {
        "path": source_binding["path"],
        "file_bytes": source_binding["bytes"],
        "file_sha256": source_binding["sha256"],
        "binding_mode": specification["binding_mode"],
        "line_number": line_number,
        "identifier_field": specification["identifier_field"],
        "identifier": identifier,
        "status_field": specification["status_field"],
        "status": status,
        "source_payload_sha256": source_payload_sha,
    }
    script = source_row.get("script") if specification["subject_kind"] == "script_profile" else None
    identity = {
        "requirements_id": requirements["requirements_id"],
        "product_scope": "global_definition",
        "binding_class": "existing_source_row",
        "expected_binding_mode": specification["binding_mode"],
        "family": specification["family"],
        "subject_kind": specification["subject_kind"],
        "subject_identifier": identifier,
        "olp_id": None,
        "stable_order": None,
        "script": script,
        "artifact_path": source_binding["path"],
        "source_locator": locator,
    }
    identity_sha = canonical_sha256(identity)
    authority_sha = canonical_sha256({
        "corpus_binding_sha256": corpus_binding_sha,
        "dynamic_source_id": specification["source_id"],
        "source_file": source_binding,
        "source_payload_sha256": source_payload_sha,
    })
    row = {
        "schema_version": "turkic-required-product-universe-row-v1",
        "ordinal": ordinal,
        "product_id": f"FTI-REQUIRED-{identity_sha}",
        "product_scope": "global_definition",
        "binding_class": "existing_source_row",
        "expected_binding_mode": specification["binding_mode"],
        "family": specification["family"],
        "subject_kind": specification["subject_kind"],
        "subject_identifier": identifier,
        "olp_id": None,
        "stable_order": None,
        "script": script,
        "artifact_path": source_binding["path"],
        "purpose": specification["purpose"],
        "dimensions": specification["dimensions"],
        "evidence_policy_id": specification["evidence_policy_id"],
        "upstream_policy_id": specification["upstream_policy_id"],
        "binding_rule_id": specification["binding_rule_id"],
        "authority_binding_sha256": authority_sha,
        "requirements_sha256": requirements_sha,
        "product_identity_sha256": identity_sha,
        "source_locator": locator,
    }
    row["row_payload_sha256"] = canonical_sha256(row)
    return row


def build_universe(
    project: pathlib.Path,
    requirements_path: pathlib.Path,
    requirements_schema_path: pathlib.Path,
    row_schema_path: pathlib.Path,
    receipt_schema_path: pathlib.Path,
    output_path: pathlib.Path,
) -> tuple[bytes, dict[str, Any]]:
    project = project.resolve()
    requirements_schema, requirements_schema_bytes = load_schema(requirements_schema_path, "product requirements schema")
    row_schema, row_schema_bytes = load_schema(row_schema_path, "required-universe row schema")
    receipt_schema, receipt_schema_bytes = load_schema(receipt_schema_path, "required-universe receipt schema")
    requirements_bytes = file_bytes(requirements_path, "product requirements")
    requirements = parse_json(requirements_bytes, "product requirements")
    validate_instance(requirements, requirements_schema, "product requirements")
    validate_contract(requirements)
    requirements_sha = sha256_bytes(requirements_bytes)

    inputs: dict[str, tuple[pathlib.Path, bytes]] = {}
    for name, binding in requirements["authority_bindings"].items():
        inputs[name] = verify_binding(project, binding, name)
    identities, identity_set_sha, corpus_binding_sha = semantic_authority_checks(project, requirements, inputs)

    rows: list[dict[str, Any]] = []
    for identity in identities:
        unit_authority_sha = canonical_sha256({
            "corpus_binding_sha256": corpus_binding_sha,
            "unit_identity": identity,
        })
        for definition in requirements["unit_families"]:
            rows.append(make_row(
                len(rows) + 1, "unit", definition, requirements, requirements_sha,
                unit_authority_sha, identity["olp_id"], identity["stable_order"],
            ))
    for specification in requirements["dynamic_sources"]:
        binding_name = specification["binding_name"]
        source_binding = requirements["authority_bindings"][binding_name]
        current_rows = parse_dynamic_source(specification, source_binding, inputs[binding_name][1])
        for line_number, source_row in current_rows:
            rows.append(make_dynamic_row(
                len(rows) + 1, specification, source_row, line_number, source_binding,
                requirements, requirements_sha, corpus_binding_sha,
            ))
    for definition in requirements["final_artifacts"]:
        rows.append(make_row(
            len(rows) + 1, "final", definition, requirements, requirements_sha,
            corpus_binding_sha, None, None,
        ))
    if len(rows) != 7146:
        raise UniverseBuildError(f"derived row count {len(rows)} differs from exact 7,146")
    ids = [row["product_id"] for row in rows]
    future_paths = [row["artifact_path"] for row in rows if row["binding_class"] == "future_artifact"]
    dynamic_locators = [
        (
            row["source_locator"]["path"], row["source_locator"]["line_number"],
            row["source_locator"]["identifier"],
        )
        for row in rows if row["binding_class"] == "existing_source_row"
    ]
    if len(ids) != len(set(ids)):
        raise UniverseBuildError("product identities are not unique")
    if len(future_paths) != len(set(future_paths)):
        raise UniverseBuildError("future-artifact paths are not unique")
    if len(dynamic_locators) != len(set(dynamic_locators)):
        raise UniverseBuildError("dynamic source-row locators are not unique")
    for row in rows:
        validate_instance(row, row_schema, f"required-universe row {row['ordinal']}")
    output_bytes = b"".join(canonical_json_bytes(row) + b"/n" for row in rows)
    counts = Counter(row["family"] for row in rows)
    expected_counts = {family: 722 for family, _, _ in EXACT_FAMILIES}
    expected_counts.update({
        "active_decision": 17,
        "selected_register_entry": 607,
        "selected_morpheme": 15,
        "global_script_profile": 3,
    })
    expected_counts.update({family: 1 for family, _ in EXACT_FINALS})
    if dict(counts) != expected_counts:
        raise UniverseBuildError("derived family counts differ from the exact complete universe")

    def binding_for(path: pathlib.Path, data: bytes) -> dict[str, Any]:
        return {"path": project_relative(project, path), "bytes": len(data), "sha256": sha256_bytes(data)}

    subject_kind_counts = dict(sorted(Counter(row["subject_kind"] for row in rows).items()))
    exact_subject_kind_counts = {
        "decision": 17,
        "register_entry": 607,
        "morpheme": 15,
        "canonical_unit": 722,
        "script_profile": 2169,
        "contrast": 722,
        "qa_receipt": 2166,
        "admission_receipt": 722,
        "artifact": 6,
    }
    if subject_kind_counts != dict(sorted(exact_subject_kind_counts.items())):
        raise UniverseBuildError("derived subject-kind counts do not prove exact nine-kind completeness")

    receipt = {
        "schema_version": "turkic-required-product-universe-build-v1",
        "status": "PASS",
        "canonicalization": "json-sort-keys-utf8-no-ascii-escapes-v1",
        "requirements": binding_for(requirements_path, requirements_bytes),
        "schemas": {
            "requirements": binding_for(requirements_schema_path, requirements_schema_bytes),
            "row": binding_for(row_schema_path, row_schema_bytes),
            "receipt": binding_for(receipt_schema_path, receipt_schema_bytes),
        },
        "authority_inputs": {
            name: binding_for(path, data) for name, (path, data) in sorted(inputs.items())
        },
        "unit_identity_set_sha256": identity_set_sha,
        "family_counts": dict(sorted(counts.items())),
        "required_subject_kinds": list(EXACT_SUBJECT_KINDS),
        "subject_kind_counts": exact_subject_kind_counts,
        "nine_kind_complete": True,
        "requirements_seal": {
            "state": "SEALED",
            "requirements_sha256": requirements_sha,
            "proof": "exact-nine-kind-current-universe-equality-v1",
        },
        "expected_rows": 7146,
        "actual_rows": len(rows),
        "output": {
            "path": project_relative(project, output_path),
            "bytes": len(output_bytes),
            "sha256": sha256_bytes(output_bytes),
            "rows": len(rows),
        },
        "downstream_artifacts_checked": False,
        "claim_boundary": "PASS proves the immutable requirements universe and authority-input bindings only. It does not claim that any enumerated downstream artifact exists or passes.",
    }
    validate_instance(receipt, receipt_schema, "required-universe receipt")
    return output_bytes, receipt


def atomic_write(path: pathlib.Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=pathlib.Path, default=PROJECT)
    parser.add_argument("--requirements", type=pathlib.Path, default=DEFAULT_REQUIREMENTS)
    parser.add_argument("--requirements-schema", type=pathlib.Path, default=DEFAULT_REQUIREMENTS_SCHEMA)
    parser.add_argument("--row-schema", type=pathlib.Path, default=DEFAULT_ROW_SCHEMA)
    parser.add_argument("--receipt-schema", type=pathlib.Path, default=DEFAULT_RECEIPT_SCHEMA)
    parser.add_argument("--output", type=pathlib.Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--receipt", type=pathlib.Path, default=DEFAULT_RECEIPT)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        output_bytes, receipt = build_universe(
            args.project_root, args.requirements, args.requirements_schema,
            args.row_schema, args.receipt_schema, args.output,
        )
        if not args.check_only:
            atomic_write(args.output, output_bytes)
            atomic_write(args.receipt, json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"/n")
        print(json.dumps({
            "status": "PASS", "check_only": args.check_only,
            "rows": receipt["actual_rows"], "sha256": receipt["output"]["sha256"],
            "output": receipt["output"]["path"],
        }, sort_keys=True, separators=(",", ":")))
        return 0
    except UniverseBuildError as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
