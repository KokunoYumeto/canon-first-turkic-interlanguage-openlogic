#!/usr/bin/env python3
"""Fail-closed validation for canon-cited interlanguage decisions and artifacts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import pathlib
import re
import subprocess
import sys
from collections import Counter, defaultdict, deque
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import jsonschema

from canon_normative_contract import (
    EXPECTED_SERVICE_CANON_IDS,
    MIN_DISTINCT_SERVICE_CANONS_BY_KIND,
    REQUIRED_UPSTREAM_KIND_COUNTS,
    requirements_roster_errors,
)


CONTROL = pathlib.Path(__file__).resolve().parent
PROJECT = CONTROL.parent
CANON = PROJECT / "01_authority" / "language_canons"
DEFAULT_DEPENDENCIES = CONTROL / "CANON_DEPENDENCIES.jsonl"
DEFAULT_SCHEMA = CONTROL / "CANON_DEPENDENCY.schema.json"
DEFAULT_DEPENDENCY_HEAD = CONTROL / "CANON_DEPENDENCY_HEAD.json"
DEFAULT_DEPENDENCY_HEAD_SCHEMA = CONTROL / "CANON_DEPENDENCY_HEAD.schema.json"
DEFAULT_SUBJECTS = CONTROL / "CANON_DEPENDENCY_SUBJECTS.jsonl"
DEFAULT_SUBJECT_SCHEMA = CONTROL / "CANON_DEPENDENCY_SUBJECT.schema.json"
DEFAULT_SUBJECT_RECEIPT = CONTROL / "CANON_DEPENDENCY_SUBJECTS_BUILD.json"
DEFAULT_HEADS = CANON / "GLOBAL_RECORD_HEADS.jsonl"
DEFAULT_HEAD_SCHEMA = CANON / "CANON_RECORD_HEAD.schema.json"
DEFAULT_REQUIREMENTS = CANON / "LANGUAGE_CANON_REQUIREMENTS.json"
DEFAULT_SOURCE_SCHEMA = CANON / "LANGUAGE_CANON.schema.json"
DEFAULT_ARCHIVE_SCHEMA = CANON / "ARCHIVE_MEMBER.schema.json"
DEFAULT_REVIEW_SCHEMA = CANON / "CANON_REVIEW.schema.json"
DEFAULT_GLOBAL_INDEX = CANON / "GLOBAL_INDEX.jsonl"
DEFAULT_RECORD_HEADS_RECEIPT = CANON / "GLOBAL_RECORD_HEADS_RECEIPT.json"
DEFAULT_FULL_VALIDATION_RECEIPT = CANON / "FULL_VALIDATION_RECEIPT.json"
DEFAULT_RECEIPT = CONTROL / "CANON_DEPENDENCY_VALIDATION.json"
DEFAULT_NORMATIVE_CONTRACT = CONTROL / "canon_normative_contract.py"
DEFAULT_REQUIRED_UNIVERSE = CONTROL / "REQUIRED_PRODUCT_UNIVERSE.jsonl"
DEFAULT_REQUIRED_UNIVERSE_RECEIPT = CONTROL / "REQUIRED_PRODUCT_UNIVERSE_BUILD.json"

GLOBAL_PUBLICATION_ARTIFACT_LABELS = {
    "global_record_heads": "GLOBAL_RECORD_HEADS.jsonl",
    "global_record_heads_receipt": "GLOBAL_RECORD_HEADS_RECEIPT.json",
    "global_index": "GLOBAL_INDEX.jsonl",
    "global_index_build_receipt": "BUILD_RECEIPT.json",
    "full_validation_receipt": "FULL_VALIDATION_RECEIPT.json",
    "global_validation_receipt": "VALIDATION_RECEIPT.json",
}

EXPECTED_REQUIRED_UNIVERSE_BYTES = 9401889
EXPECTED_REQUIRED_UNIVERSE_SHA256 = "d593958f4c92253946db3e145e73b17fc0b0a2a3ac44fe829edd44a395d92efa"
EXPECTED_REQUIRED_UNIVERSE_RECEIPT_BYTES = 4716
EXPECTED_REQUIRED_UNIVERSE_RECEIPT_SHA256 = "20283adc1f9fd5c44d72c9e2118220d008568eb53ad4f73dd216b1b001e83bea"
EXPECTED_PRODUCT_REQUIREMENTS_SHA256 = "3e84e9cab3961c3d435dea02203aa51e069bb4289886ee428fb6d7d6f2fd2dfe"
EXPECTED_PRODUCT_SUBJECT_KIND_COUNTS = {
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
EXPECTED_PRODUCT_FAMILY_COUNTS = {
    "canonical_realization": 722,
    "script_surface_latn": 722,
    "script_surface_cyrl": 722,
    "script_surface_arab": 722,
    "contrast_access": 722,
    "semantic_structure_qa": 722,
    "access_qa": 722,
    "pre_admission_nondominance": 722,
    "admission": 722,
    "active_decision": 17,
    "selected_register_entry": 607,
    "selected_morpheme": 15,
    "global_script_profile": 3,
    "final_cumulative_qa": 1,
    "final_nondominance": 1,
    "final_reader": 1,
    "final_edition": 1,
    "final_linguistics_note_pdf": 1,
    "final_release": 1,
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_payload_sha256(value: Any) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return sha256_bytes(payload)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON object key: {key}")
        value[key] = item
    return value


def local_source_aggregate_sha256(lane_records: list[dict]) -> str:
    """Reproduce the review contract's complete source-record aggregate."""
    entries: list[dict[str, Any]] = []
    for record in lane_records:
        if record.get("record_type") != "source":
            continue
        entries.append(
            {
                "canon_record_id": record.get("canon_record_id"),
                "materialized_path": record.get("materialized_path"),
                "bytes": record.get("bytes"),
                "source_sha256": record.get("sha256"),
                "record_payload_sha256": canonical_payload_sha256(record),
            }
        )
    entries.sort(
        key=lambda row: (
            str(row.get("canon_record_id", "")),
            str(row.get("materialized_path", "")),
            str(row.get("source_sha256", "")),
        )
    )
    return canonical_payload_sha256(entries)


def audit_live_lane_sources(
    manifest_path: pathlib.Path,
    lane_records: list[dict],
    fingerprint_cache: dict[pathlib.Path, tuple[int, str] | str],
    *,
    canon_root: pathlib.Path,
) -> tuple[str, list[str]]:
    """Rehash every source in a cited lane and reject paths outside canon."""
    errors: list[str] = []
    for record in lane_records:
        if record.get("record_type") != "source":
            continue
        record_id = str(record.get("canon_record_id", "<blank>"))
        materialized = pathlib.Path(str(record.get("materialized_path", "")))
        if not materialized.is_absolute():
            materialized = manifest_path.parent / materialized
        materialized = materialized.resolve()
        try:
            materialized.relative_to(canon_root.resolve())
        except ValueError:
            errors.append(f"{record_id}: materialized source escapes canon root")
            continue
        fingerprint = fingerprint_cache.get(materialized)
        if fingerprint is None:
            try:
                if not materialized.is_file():
                    raise ValueError("source is absent")
                fingerprint = (materialized.stat().st_size, sha256_file(materialized))
            except (OSError, ValueError) as exc:
                fingerprint = str(exc)
            fingerprint_cache[materialized] = fingerprint
        if isinstance(fingerprint, str):
            errors.append(f"{record_id}: {fingerprint}")
            continue
        actual_bytes, actual_sha = fingerprint
        if actual_bytes != record.get("bytes") or actual_sha != record.get("sha256"):
            errors.append(f"{record_id}: source bytes changed after lane review")
    return local_source_aggregate_sha256(lane_records), errors


def parse_jsonl_bytes(data: bytes, path: pathlib.Path) -> list[dict]:
    rows: list[dict] = []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: invalid UTF-8 JSONL: {exc}") from exc
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line, object_pairs_hook=_unique_object)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"{path}:{line_number}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_number}: JSONL row is not an object")
        rows.append(value)
    return rows


def read_jsonl(path: pathlib.Path) -> list[dict]:
    return parse_jsonl_bytes(path.read_bytes(), path)


def read_json(path: pathlib.Path) -> dict:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object
        )
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path}: JSON value is not an object")
    return value


def validate_required_product_universe(
    universe_path: pathlib.Path,
    receipt_path: pathlib.Path,
) -> tuple[dict[str, dict[str, Any]], list[str], int]:
    """Replay the exact sealed 7,146-row product universe without trusting scope."""
    errors: list[str] = []
    checks = 0
    try:
        universe_raw = universe_path.read_bytes()
        receipt_raw = receipt_path.read_bytes()
    except OSError as exc:
        return {}, [f"required product universe cannot be read: {exc}"], 1
    checks += 2
    if (
        len(universe_raw) != EXPECTED_REQUIRED_UNIVERSE_BYTES
        or sha256_bytes(universe_raw) != EXPECTED_REQUIRED_UNIVERSE_SHA256
    ):
        errors.append("required product universe differs from the code-pinned sealed bytes")
    if (
        len(receipt_raw) != EXPECTED_REQUIRED_UNIVERSE_RECEIPT_BYTES
        or sha256_bytes(receipt_raw) != EXPECTED_REQUIRED_UNIVERSE_RECEIPT_SHA256
    ):
        errors.append("required product universe receipt differs from the code-pinned sealed bytes")
    try:
        rows = parse_jsonl_bytes(universe_raw, universe_path)
        receipt = json.loads(
            receipt_raw.decode("utf-8-sig"), object_pairs_hook=_unique_object
        )
        if not isinstance(receipt, dict):
            raise ValueError("receipt is not an object")
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return {}, errors + [f"required product universe parse failure: {exc}"], checks + 1
    checks += len(rows) + 1
    universe_sha = sha256_bytes(universe_raw)
    universe_binding = receipt.get("output", {})
    if (
        receipt.get("status") != "PASS"
        or receipt.get("nine_kind_complete") is not True
        or receipt.get("expected_rows") != 7146
        or receipt.get("actual_rows") != 7146
        or universe_binding.get("rows") != 7146
        or universe_binding.get("bytes") != len(universe_raw)
        or universe_binding.get("sha256") != universe_sha
    ):
        errors.append("required product universe receipt does not bind an exact PASS 7,146-row output")
    if receipt.get("requirements", {}).get("sha256") != EXPECTED_PRODUCT_REQUIREMENTS_SHA256:
        errors.append("required product universe receipt has a stale product-requirements hash")
    seal = receipt.get("requirements_seal", {})
    if (
        seal.get("state") != "SEALED"
        or seal.get("requirements_sha256") != EXPECTED_PRODUCT_REQUIREMENTS_SHA256
        or seal.get("proof") != "exact-nine-kind-current-universe-equality-v1"
    ):
        errors.append("required product universe receipt lacks the exact nine-kind seal")
    if receipt.get("subject_kind_counts") != EXPECTED_PRODUCT_SUBJECT_KIND_COUNTS:
        errors.append("required product universe receipt has wrong subject-kind counts")
    if receipt.get("family_counts") != dict(sorted(EXPECTED_PRODUCT_FAMILY_COUNTS.items())):
        errors.append("required product universe receipt has wrong product-family counts")

    by_id: dict[str, dict[str, Any]] = {}
    kind_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    fixed_count = 0
    dynamic_count = 0
    final_count = 0
    for ordinal, row in enumerate(rows, 1):
        product_id = str(row.get("product_id", ""))
        if row.get("ordinal") != ordinal:
            errors.append(f"required product row {ordinal}: ordinal mismatch")
        declared_payload_sha = row.get("row_payload_sha256")
        payload = dict(row)
        payload.pop("row_payload_sha256", None)
        if declared_payload_sha != canonical_payload_sha256(payload):
            errors.append(f"required product row {ordinal}: stale row_payload_sha256")
        identity = {
            "requirements_id": "FTI-PRODUCT-REQUIREMENTS-0722-v1",
            **{
                key: row.get(key)
                for key in (
                    "product_scope",
                    "binding_class",
                    "expected_binding_mode",
                    "family",
                    "subject_kind",
                    "subject_identifier",
                    "olp_id",
                    "stable_order",
                    "script",
                    "artifact_path",
                    "source_locator",
                )
            },
        }
        identity_sha = canonical_payload_sha256(identity)
        if (
            row.get("product_identity_sha256") != identity_sha
            or product_id != f"FTI-REQUIRED-{identity_sha}"
        ):
            errors.append(f"required product row {ordinal}: deterministic product identity mismatch")
        if row.get("requirements_sha256") != EXPECTED_PRODUCT_REQUIREMENTS_SHA256:
            errors.append(f"required product row {ordinal}: stale requirements_sha256")
        if product_id in by_id:
            errors.append(f"required product universe has duplicate product_id {product_id}")
        by_id[product_id] = row
        kind_counts[str(row.get("subject_kind", ""))] += 1
        family_counts[str(row.get("family", ""))] += 1
        scope = row.get("product_scope")
        binding_class = row.get("binding_class")
        binding_mode = row.get("expected_binding_mode")
        if scope == "unit":
            fixed_count += 1
            if (
                binding_class != "future_artifact"
                or binding_mode != "whole_file"
                or not re.fullmatch(r"OLP-[0-9]{4}", str(row.get("olp_id", "")))
                or row.get("source_locator") is not None
            ):
                errors.append(f"required product row {ordinal}: invalid fixed-unit binding class")
        elif scope == "global_definition":
            dynamic_count += 1
            if (
                binding_class != "existing_source_row"
                or binding_mode not in {"jsonl_row", "tsv_row"}
                or row.get("olp_id") is not None
                or not isinstance(row.get("source_locator"), dict)
            ):
                errors.append(f"required product row {ordinal}: invalid dynamic-row binding class")
        elif scope == "final":
            final_count += 1
            if (
                binding_class != "future_artifact"
                or binding_mode != "whole_file"
                or row.get("olp_id") is not None
                or row.get("source_locator") is not None
            ):
                errors.append(f"required product row {ordinal}: invalid final binding class")
        else:
            errors.append(f"required product row {ordinal}: unknown product scope")
    if len(rows) != 7146 or len(by_id) != 7146:
        errors.append("required product universe is not exactly 7,146 unique rows")
    if (fixed_count, dynamic_count, final_count) != (6498, 642, 6):
        errors.append("required product universe fixed/dynamic/final partition is not 6498/642/6")
    if dict(kind_counts) != EXPECTED_PRODUCT_SUBJECT_KIND_COUNTS:
        errors.append("required product universe does not contain the exact nine-kind census")
    if dict(family_counts) != EXPECTED_PRODUCT_FAMILY_COUNTS:
        errors.append("required product universe does not contain the exact nineteen-family census")
    return by_id, errors, checks


def required_product_upstream_errors(
    dependency_id: str,
    row: dict[str, Any],
    product_by_dependency: dict[str, dict[str, Any]],
) -> list[str]:
    """Return purpose-universe upstream violations for one dependency row."""
    product = product_by_dependency.get(dependency_id)
    if product is None:
        return []
    errors: list[str] = []
    olp_id = product.get("olp_id")
    upstream_products: list[dict[str, Any]] = []
    for upstream_id_value in row.get("upstream_dependency_ids", []):
        upstream_id = str(upstream_id_value)
        upstream_product = product_by_dependency.get(upstream_id)
        if upstream_product is None:
            continue
        upstream_products.append(upstream_product)
        if (
            olp_id is not None
            and upstream_product.get("product_scope") == "unit"
            and upstream_product.get("olp_id") != olp_id
        ):
            errors.append(
                f"{dependency_id}: unit upstream {upstream_id} belongs to "
                f"{upstream_product.get('olp_id')}, not {olp_id}"
            )
    if product.get("family") == "admission":
        exact_admission_upstream_families = Counter(
            {
                "canonical_realization": 1,
                "script_surface_latn": 1,
                "script_surface_cyrl": 1,
                "script_surface_arab": 1,
                "contrast_access": 1,
                "semantic_structure_qa": 1,
                "access_qa": 1,
                "pre_admission_nondominance": 1,
            }
        )
        actual_families = Counter(
            str(upstream_product.get("family", ""))
            for upstream_product in upstream_products
        )
        if (
            len(row.get("upstream_dependency_ids", [])) != 8
            or len(upstream_products) != 8
            or actual_families != exact_admission_upstream_families
        ):
            errors.append(
                f"{dependency_id}: admission requires exactly the eight same-OLP upstream "
                "products canonical + Latn/Cyrl/Arab + contrast + semantic/structure QA "
                "+ access QA + pre-admission non-dominance"
            )
    return errors


def bound_payload_sha256(
    path: pathlib.Path,
    binding_mode: str,
    record_locator: dict | None,
    identifier: str,
) -> tuple[str, int]:
    """Recompute the exact payload selected by one dependency subject."""
    if binding_mode == "whole_file":
        if record_locator is not None:
            raise ValueError("whole_file binding must not have a record locator")
        return sha256_file(path), 1
    if not isinstance(record_locator, dict):
        raise ValueError(f"{binding_mode} binding requires a record locator")
    identifier_field = record_locator.get("identifier_field")
    status_field = record_locator.get("status_field")
    status = record_locator.get("status")
    line_number = record_locator.get("line_number")
    if not all(isinstance(item, str) and item for item in (identifier_field, status_field, status)):
        raise ValueError("record locator requires identifier/status fields and status")

    matches: list[dict] = []
    if binding_mode == "json_object":
        candidate = read_json(path)
        if (
            str(candidate.get(identifier_field, "")) == identifier
            and str(candidate.get(status_field, "")) == status
        ):
            matches.append(candidate)
    elif binding_mode == "jsonl_row":
        for number, line in enumerate(
            path.read_text(encoding="utf-8-sig").splitlines(), 1
        ):
            if not line.strip():
                continue
            try:
                row = json.loads(line, object_pairs_hook=_unique_object)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
            if (
                isinstance(row, dict)
                and number == line_number
                and str(row.get(identifier_field, "")) == identifier
                and str(row.get(status_field, "")) == status
            ):
                matches.append(row)
    elif binding_mode == "tsv_row":
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="/t")
            for row in reader:
                if (
                    reader.line_num == line_number
                    and str(row.get(identifier_field, "")) == identifier
                    and str(row.get(status_field, "")) == status
                ):
                    matches.append(dict(row))
    else:
        raise ValueError(f"unsupported binding mode: {binding_mode}")
    if len(matches) != 1:
        raise ValueError(
            f"record locator selected {len(matches)} records, expected 1"
        )
    return canonical_payload_sha256(matches[0]), 1


def resolve_within(root: pathlib.Path, value: str) -> pathlib.Path:
    candidate = pathlib.Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    root_resolved = root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"path escapes project root: {value}") from exc
    return resolved


def result_file_binding(project_root: pathlib.Path, path: pathlib.Path) -> dict:
    """Render receipt evidence without crashing if a concurrent writer removes it."""
    try:
        relative = path.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        relative = str(path.resolve())
    if not path.is_file():
        return {"path": relative, "present": False, "sha256": None, "bytes": None}
    try:
        raw = path.read_bytes()
    except OSError:
        return {"path": relative, "present": False, "sha256": None, "bytes": None}
    return {
        "path": relative,
        "present": True,
        "sha256": sha256_bytes(raw),
        "bytes": len(raw),
    }


def load_manifest_record(
    manifest_path: pathlib.Path,
    record_id: str,
    cache: dict[pathlib.Path, dict[str, dict]],
) -> dict | None:
    if manifest_path not in cache:
        index: dict[str, dict] = {}
        for row in read_jsonl(manifest_path):
            row_id = row.get("canon_record_id") or row.get("gap_id")
            if isinstance(row_id, str):
                index[row_id] = row
        cache[manifest_path] = index
    return cache[manifest_path].get(record_id)


def normalize_evidence_url(value: str) -> str | None:
    """Normalize a search URL so timestamps/metadata cannot fake independence."""
    try:
        parts = urlsplit(value.strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return None
    hostname = parts.hostname.lower()
    netloc = hostname
    if port and not (
        (parts.scheme.lower() == "http" and port == 80)
        or (parts.scheme.lower() == "https" and port == 443)
    ):
        netloc = f"{hostname}:{port}"
    ignored = {
        "retrieved_at",
        "timestamp",
        "time",
        "date",
        "utm_campaign",
        "utm_content",
        "utm_medium",
        "utm_source",
        "utm_term",
    }
    query = urlencode(
        sorted((key, item) for key, item in parse_qsl(parts.query, keep_blank_values=True)
               if key.lower() not in ignored),
        doseq=True,
    )
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))


def _search_urls(value: Any) -> set[str]:
    urls: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and any(
                marker in str(key).lower() for marker in ("url", "uri", "link")
            ):
                normalized = normalize_evidence_url(item)
                if normalized:
                    urls.add(normalized)
            elif isinstance(item, (dict, list)):
                urls.update(_search_urls(item))
    elif isinstance(value, list):
        for item in value:
            urls.update(_search_urls(item))
    return urls


def distinct_gap_searches(record: dict) -> int:
    fingerprints: set[str] = set()
    for item in record.get("searches", []):
        if not isinstance(item, dict) or not item:
            continue
        # One search object is one search, even when it records both the query
        # endpoint and a result. When an explicit search/query/catalog URL is
        # present, use it as the independence anchor so changing only the
        # returned result or timestamp cannot manufacture another search.
        anchor_urls: set[str] = set()
        for key, value in item.items():
            key_lower = str(key).lower()
            if (
                isinstance(value, str)
                and any(marker in key_lower for marker in ("url", "uri", "link"))
                and any(marker in key_lower for marker in ("search", "query", "catalog"))
            ):
                normalized = normalize_evidence_url(value)
                if normalized:
                    anchor_urls.add(normalized)
        urls = anchor_urls or _search_urls(item)
        if urls:
            fingerprints.add(
                "search-object:"
                + json.dumps(sorted(urls), ensure_ascii=False, separators=(",", ":"))
            )
    return len(fingerprints)


def is_turkish_language_tag(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    primary = value.strip().replace("_", "-").split("-", 1)[0].lower()
    return primary == "tr"


def source_role_eligible(
    record: dict,
    *,
    role: str,
    language_tags: set[str],
    seal_rules: dict,
    mode: str,
    inventory_row: dict | None = None,
    parent_record: dict | None = None,
) -> bool:
    if record.get("record_type") != "source" or record.get("source_role") != role:
        return False
    content_tags = set(record.get("content_language_tags", []))
    described_tags = set(record.get("described_language_tags", []))
    content_policy = seal_rules.get("content_language_policy", {})
    if mode == "script_evidence":
        tag_match = bool(content_tags & language_tags)
        if not tag_match and record.get("evidence_scope") == content_policy.get(
            "additional_script_described_tag_scope", "script_standard"
        ):
            tag_match = bool(described_tags & language_tags)
    else:
        tag_match = bool(content_tags & language_tags)
    if not tag_match:
        return False
    if record.get("origin") in set(seal_rules.get("disallowed_source_origins", [])):
        return False
    extraction = record.get("extraction", {})
    extraction_state = extraction.get("state") if isinstance(extraction, dict) else None
    if extraction_state in set(
        seal_rules.get("disallowed_extraction_states_for_role_credit", [])
    ):
        return False
    if extraction_state == "archive_member":
        archive_policy = seal_rules.get("archive_member_role_credit_policy", {})
        if inventory_row is None or parent_record is None:
            return False
        if archive_policy.get("safe_path_verified_required", True) and not (
            extraction.get("safe_path_verified")
            and inventory_row.get("safe_path_verified")
        ):
            return False
        if archive_policy.get("parent_record_required", True) and (
            not extraction.get("parent_canon_record_id")
            or extraction.get("parent_canon_record_id")
            != parent_record.get("canon_record_id")
        ):
            return False
        if parent_record.get("origin") in set(
            seal_rules.get("disallowed_source_origins", [])
        ):
            return False
        if parent_record.get("extraction", {}).get("state") != "original":
            return False
        if inventory_row.get("authority_status") != "manifest_bound_archive_member":
            return False
        if inventory_row.get("rights_scope") != "inherit_from_manifest_record_and_parent_archive":
            return False
        restricted_text = " ".join(
            str(value).lower()
            for value in (
                extraction.get("member_path", ""),
                record.get("materialized_path", ""),
            )
        )
        if any(
            str(marker).lower() in restricted_text
            for marker in archive_policy.get("restricted_path_markers", ["not-to-release"])
        ):
            return False
    grade = str(record.get("quality", {}).get("authority_grade", "")).lower()
    if grade in {
        str(item).lower() for item in seal_rules.get("disallowed_authority_grades", [])
    }:
        return False
    allowed = {
        str(item).lower()
        for item in seal_rules.get("allowed_authority_grades_by_role", {}).get(role, [])
    }
    if not allowed or grade not in allowed:
        return False
    inspection = str(record.get("quality", {}).get("human_inspection_status", "")).lower()
    if any(
        str(marker).lower() in inspection
        for marker in seal_rules.get("disallowed_human_inspection_markers", [])
    ):
        return False
    if mode == "service_role":
        role_policy = seal_rules.get("service_role_evidence_policy", {}).get(role, {})
        if record.get("evidence_scope") not in set(
            role_policy.get("allowed_evidence_scopes", [])
        ):
            return False
        if record.get("content_extent") not in set(
            role_policy.get("allowed_content_extents", [])
        ):
            return False
    if mode == "community_access":
        if role not in set(seal_rules.get("community_baseline_roles", [])):
            return False
        if record.get("evidence_scope") not in set(
            content_policy.get("community_access_evidence_scopes", [])
        ):
            return False
        if record.get("content_extent") not in set(
            content_policy.get("community_access_content_extents", [])
        ):
            return False
    if mode == "script_evidence" and role not in set(
        seal_rules.get("script_evidence_roles", [])
    ):
        return False
    return True


def archive_member_binding_errors(
    record: dict,
    *,
    inventory_row: dict | None,
    parent_record: dict | None,
    shelf: str,
) -> list[str]:
    errors: list[str] = []
    extraction = record.get("extraction", {})
    if extraction.get("state") != "archive_member":
        return errors
    if inventory_row is None:
        return ["archive member has no inventory row"]
    if parent_record is None or parent_record.get("record_type") != "source":
        errors.append("archive member parent record is absent")
    expected = {
        "schema_version": "turkic-language-canon-archive-member-v2",
        "lane": shelf,
        "canon_record_id": record.get("canon_record_id"),
        "parent_canon_record_id": extraction.get("parent_canon_record_id"),
        "member_path": extraction.get("member_path"),
        "materialized_path": record.get("materialized_path"),
        "bytes": record.get("bytes"),
        "sha256": record.get("sha256"),
        "safe_path_verified": True,
        "indexed_at": record.get("retrieved_at"),
    }
    for field, value in expected.items():
        if inventory_row.get(field) != value:
            errors.append(f"archive inventory {field} does not match manifest")
    if inventory_row.get("authority_status") != "manifest_bound_archive_member":
        errors.append("archive inventory does not grant manifest-bound authority")
    if inventory_row.get("rights_scope") != "inherit_from_manifest_record_and_parent_archive":
        errors.append("archive inventory rights prohibit role credit")
    return errors


def lane_policy_maps(requirements: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    services = {
        str(item["canon_id"]): item for item in requirements.get("service_canons", [])
    }
    baselines = {
        str(item["baseline_id"]): item
        for item in requirements.get("mandatory_community_baselines", [])
    }
    return services, baselines


def evidence_policy_errors(
    *,
    ref: dict,
    head: dict,
    record: dict,
    requirements: dict,
) -> list[str]:
    """Reject self-declared role/language scope that does not match its lane policy."""
    errors: list[str] = []
    canon_id = str(ref.get("canon_id", ""))
    mode = str(ref.get("evidence_mode", ""))
    role = str(ref.get("required_source_role", ""))
    tags = set(ref.get("required_language_tags", []))
    services, baselines = lane_policy_maps(requirements)

    if canon_id != head.get("canon_id") or canon_id != record.get("canon_id"):
        errors.append("canon_id does not match the current record lane")
        return errors
    if role != record.get("source_role"):
        errors.append("required source role does not match the manifest record")

    if mode == "service_role":
        lane = services.get(canon_id)
        if lane is None:
            errors.append("service_role evidence does not name a service canon")
        else:
            primary = set(lane.get("primary_tags", []))
            if not tags or not tags <= primary:
                errors.append("service_role tags are not confined to the service canon primary tags")
            if role not in set(requirements.get("required_roles", [])):
                errors.append("service_role does not name a required service role")
            if any(is_turkish_language_tag(tag) for tag in tags) or is_turkish_language_tag(
                record.get("language", {}).get("tag")
            ):
                errors.append("standard Turkish may not fill a service role")
    elif mode == "community_access":
        lane = baselines.get(canon_id)
        if lane is None:
            errors.append("community_access evidence does not name a community baseline")
        else:
            allowed = set(lane.get("language_tags", []))
            if not tags or not tags <= allowed:
                errors.append("community_access tags do not match the named baseline")
            if role not in set(
                requirements.get("seal_rules", {}).get("community_baseline_roles", [])
            ):
                errors.append("community_access uses a non-community-baseline role")
    elif mode == "script_evidence":
        lane = services.get(canon_id)
        if lane is None:
            errors.append("script_evidence does not name a service canon")
        else:
            allowed = set(lane.get("required_additional_scripts", []))
            if not tags or not tags <= allowed:
                errors.append("script_evidence tags are not required additional scripts for the lane")
            if role not in set(
                requirements.get("seal_rules", {}).get("script_evidence_roles", [])
            ):
                errors.append("script_evidence uses a non-script-evidence role")
    elif mode == "supporting_context":
        if not tags or not tags <= set(record.get("content_language_tags", [])):
            errors.append("supporting_context tags are not actual content tags")
    elif mode == "negative_gap":
        if head.get("record_type") != "gap":
            errors.append("negative_gap reference does not name a gap")
        if role != record.get("source_role"):
            errors.append("negative_gap role does not match the gap")
        if not tags or not tags <= set(record.get("language_tags", [])):
            errors.append("negative_gap tags do not match the gap's language scope")
        service_lane = services.get(canon_id)
        baseline_lane = baselines.get(canon_id)
        if service_lane is None and baseline_lane is None:
            errors.append("negative_gap does not name a required canon/baseline")
        elif service_lane is not None:
            primary = set(service_lane.get("primary_tags", []))
            additional = set(service_lane.get("required_additional_scripts", []))
            required_roles = set(requirements.get("required_roles", []))
            script_roles = set(
                requirements.get("seal_rules", {}).get("script_evidence_roles", [])
            )
            if role in required_roles:
                if not tags <= primary:
                    errors.append("service-role gap tags do not match the primary service tags")
            elif role in script_roles:
                if not tags <= additional:
                    errors.append("script gap tags do not match required additional scripts")
            else:
                errors.append("negative gap role is not applicable to the service canon")
        elif baseline_lane is not None:
            allowed = set(baseline_lane.get("language_tags", []))
            baseline_roles = set(
                requirements.get("seal_rules", {}).get("community_baseline_roles", [])
            )
            if role not in baseline_roles:
                errors.append("negative gap role is not applicable to the community baseline")
            if not tags <= allowed:
                errors.append("community gap tags do not match the named baseline")
    return errors


def _validate_dependency_dag_v2(
    *,
    project_root: pathlib.Path,
    dependency_path: pathlib.Path,
    dependency_schema_path: pathlib.Path,
    heads_path: pathlib.Path,
    head_schema_path: pathlib.Path,
    requirements_path: pathlib.Path,
) -> dict:
    errors: list[str] = []
    checks = 0
    invalidated: set[str] = set()

    required_files = {
        "dependencies": dependency_path,
        "canon_normative_contract": pathlib.Path(__file__).resolve().parent
        / "canon_normative_contract.py",
        "dependency_schema": dependency_schema_path,
        "record_heads": heads_path,
        "record_head_schema": head_schema_path,
        "requirements": requirements_path,
    }
    for label, path in required_files.items():
        checks += 1
        if not path.is_file():
            errors.append(f"{label} is absent: {path}")
    if errors:
        return {
            "schema_version": "turkic-canon-dependency-validation-v2",
            "pass": False,
            "checks": checks,
            "errors": errors,
            "invalidated_dependency_ids": [],
            "dependency_count": 0,
        }

    dependency_schema = json.loads(dependency_schema_path.read_text(encoding="utf-8"))
    head_schema = json.loads(head_schema_path.read_text(encoding="utf-8"))
    requirements = json.loads(requirements_path.read_text(encoding="utf-8"))
    dependency_validator = jsonschema.Draft202012Validator(
        dependency_schema, format_checker=jsonschema.FormatChecker()
    )
    head_validator = jsonschema.Draft202012Validator(head_schema)
    rows = read_jsonl(dependency_path)
    heads = read_jsonl(heads_path)
    head_file_sha = sha256_file(heads_path)
    head_by_id: dict[str, dict] = {}
    manifest_cache: dict[pathlib.Path, dict[str, dict]] = {}
    lane_live_audit_cache: dict[pathlib.Path, tuple[str, list[str]]] = {}
    source_fingerprint_cache: dict[pathlib.Path, tuple[int, str] | str] = {}

    for number, head in enumerate(heads, 1):
        for violation in head_validator.iter_errors(head):
            errors.append(
                f"record_heads:{number}:{'/'.join(map(str, violation.absolute_path))}: {violation.message}"
            )
        record_id = str(head.get("record_id", ""))
        if record_id in head_by_id:
            errors.append(f"duplicate record head: {record_id}")
        head_by_id[record_id] = head

    row_by_id: dict[str, dict] = {}
    for number, row in enumerate(rows, 1):
        label = f"dependencies:{number}"
        for violation in dependency_validator.iter_errors(row):
            errors.append(
                f"{label}:{'/'.join(map(str, violation.absolute_path))}: {violation.message}"
            )
        dep_id = str(row.get("dependency_id", ""))
        if dep_id in row_by_id:
            errors.append(f"duplicate dependency_id: {dep_id}")
        row_by_id[dep_id] = row
        if row.get("state") != "current" and row.get("invalidation") is None:
            errors.append(f"{dep_id}: non-current row requires explicit invalidation provenance")

    reverse: dict[str, set[str]] = defaultdict(set)
    for dep_id, row in row_by_id.items():
        for upstream in row.get("upstream_dependency_ids", []):
            reverse[str(upstream)].add(dep_id)

    # Cycle and missing-upstream audit.
    indegree = {dep_id: 0 for dep_id in row_by_id}
    for dep_id, row in row_by_id.items():
        for upstream in row.get("upstream_dependency_ids", []):
            checks += 1
            if upstream not in row_by_id:
                errors.append(f"{dep_id}: missing upstream dependency {upstream}")
                if row.get("state") == "current":
                    invalidated.add(dep_id)
            else:
                indegree[dep_id] += 1
                if row.get("state") == "current" and (
                    row_by_id[upstream].get("state") != "current"
                    or not row_by_id[upstream].get("downstream_ready")
                ):
                    errors.append(f"{dep_id}: current row depends on non-current {upstream}")
                    invalidated.add(dep_id)
    queue = deque(sorted(dep_id for dep_id, degree in indegree.items() if degree == 0))
    visited = 0
    while queue:
        upstream = queue.popleft()
        visited += 1
        for dependent in sorted(reverse.get(upstream, [])):
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                queue.append(dependent)
    if visited != len(row_by_id):
        errors.append("dependency graph contains a cycle")

    seal_rules = requirements.get("seal_rules", {})
    canon_root = heads_path.parent
    for dep_id, row in row_by_id.items():
        if row.get("state") != "current":
            continue
        checks += 1
        try:
            declared_head_path = resolve_within(project_root, row["canon_head"]["path"])
        except (KeyError, ValueError) as exc:
            errors.append(f"{dep_id}: invalid canon-head path: {exc}")
            invalidated.add(dep_id)
            continue
        if declared_head_path != heads_path.resolve():
            errors.append(f"{dep_id}: canon-head path does not select the validated head")
            invalidated.add(dep_id)
        if row["canon_head"].get("sha256") != head_file_sha:
            errors.append(f"{dep_id}: stale global record-head hash")
            invalidated.add(dep_id)

        dependent = row.get("dependent", {})
        dependent_path_value = dependent.get("path")
        if dependent_path_value is not None:
            checks += 1
            try:
                dependent_path = resolve_within(project_root, dependent_path_value)
                if not dependent_path.is_file():
                    raise ValueError("dependent file is absent")
                if sha256_file(dependent_path) != dependent.get("sha256"):
                    raise ValueError("dependent SHA-256 mismatch")
            except ValueError as exc:
                errors.append(f"{dep_id}: {exc}")
                invalidated.add(dep_id)
        elif dependent.get("sha256") is not None:
            errors.append(f"{dep_id}: dependent sha256 requires a dependent path")
            invalidated.add(dep_id)

        seen_refs: set[tuple[str, str]] = set()
        for ref_number, ref in enumerate(row.get("canon_refs", []), 1):
            checks += 1
            record_id = str(ref.get("canon_record_id", ""))
            key = (record_id, str(ref.get("evidence_mode", "")))
            if key in seen_refs:
                errors.append(f"{dep_id}: duplicate canon reference {key}")
            seen_refs.add(key)
            head = head_by_id.get(record_id)
            if head is None:
                errors.append(f"{dep_id}: canon ref {ref_number} has no current record head: {record_id}")
                invalidated.add(dep_id)
                continue
            exact_pairs = {
                "record_payload_sha256": "record_payload_sha256",
                "source_sha256": "source_sha256",
                "lane_manifest_sha256": "lane_manifest_sha256",
                "archive_inventory_sha256": "archive_inventory_sha256",
                "lane_reviews_sha256": "lane_reviews_sha256",
            }
            for ref_field, head_field in exact_pairs.items():
                if ref.get(ref_field) != head.get(head_field):
                    errors.append(f"{dep_id}: {record_id} stale {ref_field}")
                    invalidated.add(dep_id)
            if ref.get("record_head_payload_sha256") != canonical_payload_sha256(head):
                errors.append(f"{dep_id}: {record_id} stale record_head_payload_sha256")
                invalidated.add(dep_id)
            if head.get("lane_review_contract_status") != "pass":
                errors.append(f"{dep_id}: {record_id} lane review contract is not pass")
                invalidated.add(dep_id)
            try:
                manifest_path = resolve_within(
                    canon_root, str(head.get("manifest_path", ""))
                )
                archive_inventory_path = resolve_within(
                    canon_root, str(head.get("archive_inventory_path", ""))
                )
                reviews_path = resolve_within(
                    canon_root, str(head.get("lane_reviews_path", ""))
                )
                if not manifest_path.is_file():
                    raise ValueError("manifest is absent")
                if sha256_file(manifest_path) != head.get("lane_manifest_sha256"):
                    raise ValueError("manifest hash changed after record-head freeze")
                if not archive_inventory_path.is_file():
                    raise ValueError("archive inventory is absent")
                if sha256_file(archive_inventory_path) != head.get(
                    "archive_inventory_sha256"
                ):
                    raise ValueError("archive-inventory hash changed after record-head freeze")
                if len(read_jsonl(archive_inventory_path)) != head.get(
                    "archive_inventory_member_count"
                ):
                    raise ValueError(
                        "archive-inventory member count changed after record-head freeze"
                    )
                if not reviews_path.is_file():
                    raise ValueError("lane reviews are absent")
                if sha256_file(reviews_path) != head.get("lane_reviews_sha256"):
                    raise ValueError("lane review hash changed after record-head freeze")
            except ValueError as exc:
                errors.append(f"{dep_id}: {record_id}: {exc}")
                invalidated.add(dep_id)
                continue
            if manifest_path not in lane_live_audit_cache:
                lane_records = read_jsonl(manifest_path)
                manifest_cache[manifest_path] = {
                    str(item.get("canon_record_id") or item.get("gap_id")): item
                    for item in lane_records
                }
                lane_live_audit_cache[manifest_path] = audit_live_lane_sources(
                    manifest_path, lane_records, source_fingerprint_cache
                )
            live_aggregate_sha, live_source_errors = lane_live_audit_cache[manifest_path]
            if live_aggregate_sha != head.get("local_source_aggregate_sha256"):
                errors.append(
                    f"{dep_id}: {record_id}: local-source aggregate changed after record-head freeze"
                )
                invalidated.add(dep_id)
            if live_source_errors:
                errors.append(
                    f"{dep_id}: {record_id}: lane source bytes are not current: "
                    + "; ".join(live_source_errors[:8])
                )
                invalidated.add(dep_id)
            record = load_manifest_record(manifest_path, record_id, manifest_cache)
            if record is None:
                errors.append(f"{dep_id}: {record_id} absent from its manifest")
                invalidated.add(dep_id)
                continue
            if canonical_payload_sha256(record) != head.get("record_payload_sha256"):
                errors.append(f"{dep_id}: {record_id} manifest payload changed")
                invalidated.add(dep_id)
            mode = ref.get("evidence_mode")
            role = ref.get("required_source_role")
            language_tags = set(ref.get("required_language_tags", []))
            if mode == "negative_gap":
                if head.get("record_type") != "gap":
                    errors.append(f"{dep_id}: {record_id} positive source used as negative gap")
                    invalidated.add(dep_id)
                if record.get("status") != "verified_gap":
                    errors.append(f"{dep_id}: {record_id} gap is not verified")
                    invalidated.add(dep_id)
                if distinct_gap_searches(record) < 2:
                    errors.append(f"{dep_id}: {record_id} gap lacks two distinct searches")
                    invalidated.add(dep_id)
            else:
                if head.get("record_type") != "source":
                    errors.append(f"{dep_id}: {record_id} gap used for a positive claim")
                    invalidated.add(dep_id)
                    continue
                materialized = pathlib.Path(str(record.get("materialized_path", "")))
                if not materialized.is_absolute():
                    materialized = manifest_path.parent / materialized
                if (
                    not materialized.is_file()
                    or materialized.stat().st_size != record.get("bytes")
                    or sha256_file(materialized) != record.get("sha256")
                ):
                    errors.append(f"{dep_id}: {record_id} source bytes changed or are absent")
                    invalidated.add(dep_id)
                if role is not None and record.get("source_role") != role:
                    errors.append(f"{dep_id}: {record_id} does not have required role {role}")
                    invalidated.add(dep_id)
                if mode in {"service_role", "community_access", "script_evidence"}:
                    if not role or not language_tags:
                        errors.append(f"{dep_id}: {record_id} eligibility claim lacks role or language tags")
                        invalidated.add(dep_id)
                    elif not source_role_eligible(
                        record,
                        role=role,
                        language_tags=language_tags,
                        seal_rules=seal_rules,
                        mode=mode,
                    ):
                        errors.append(f"{dep_id}: {record_id} is ineligible for {mode}")
                        invalidated.add(dep_id)
                elif language_tags and not (
                    set(record.get("content_language_tags", [])) & language_tags
                ):
                    errors.append(f"{dep_id}: {record_id} supporting claim lacks required actual-content tag")
                    invalidated.add(dep_id)

    # Transitive closure: a stale direct dependency invalidates every descendant.
    queue = deque(sorted(invalidated))
    while queue:
        current = queue.popleft()
        for dependent in sorted(reverse.get(current, [])):
            if dependent not in invalidated:
                invalidated.add(dependent)
                queue.append(dependent)
    for dep_id in sorted(invalidated):
        row = row_by_id.get(dep_id)
        if row and row.get("state") == "current":
            errors.append(f"{dep_id}: affected dependency must be marked stale and rederived")

    result = {
        "schema_version": "turkic-canon-dependency-validation-v2",
        "pass": not errors,
        "checks": checks,
        "errors": errors,
        "dependency_count": len(rows),
        "current_dependency_count": sum(row.get("state") == "current" for row in rows),
        "record_head_count": len(heads),
        "record_heads_sha256": head_file_sha,
        "invalidated_dependency_ids": sorted(invalidated),
        "inputs": {
            label: {
                "path": path.resolve().relative_to(project_root.resolve()).as_posix(),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
            for label, path in required_files.items()
        },
    }
    return result


def resolve_authoritative_global_publication(
    project_root: pathlib.Path,
) -> tuple[dict[str, pathlib.Path], dict[str, Any]]:
    """Resolve the exact current immutable bundle; never inspect loose globals."""
    canon_root = (project_root / "01_authority" / "language_canons").resolve()
    resolver_path = canon_root / "global_publication_resolver.py"
    if not resolver_path.is_file():
        raise ValueError(f"global-publication resolver is absent: {resolver_path}")
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                str(resolver_path),
                "--root",
                str(canon_root),
                "resolve",
            ],
            cwd=str(canon_root),
            check=False,
            capture_output=True,
            timeout=1800,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"global-publication resolver could not run: {exc}") from exc
    stdout = completed.stdout.decode("utf-8-sig", errors="replace")
    stderr = completed.stderr.decode("utf-8-sig", errors="replace")
    if completed.returncode != 0:
        detail = " ".join((stderr or stdout).strip().split())[:2000]
        raise ValueError(
            f"global-publication resolver failed with exit {completed.returncode}: {detail}"
        )
    try:
        resolved = json.loads(stdout, object_pairs_hook=_unique_object)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"global-publication resolver returned invalid JSON: {exc}") from exc
    if not isinstance(resolved, dict):
        raise ValueError("global-publication resolver result is not an object")
    expected_names = list(GLOBAL_PUBLICATION_ARTIFACT_LABELS.values())
    raw_paths = resolved.get("artifact_paths")
    if not isinstance(raw_paths, dict) or set(raw_paths) != set(expected_names):
        raise ValueError("global-publication resolver did not return the exact six artifacts")
    publication_id = resolved.get("publication_id")
    if (
        not isinstance(publication_id, str)
        or not publication_id
        or not re.fullmatch(r"[A-Za-z0-9._-]+", publication_id)
    ):
        raise ValueError("global-publication resolver returned an unsafe publication_id")
    bundle_directory = pathlib.Path(str(resolved.get("bundle_directory", ""))).resolve()
    expected_directory = (canon_root / "global_publications" / publication_id).resolve()
    if bundle_directory != expected_directory:
        raise ValueError("global-publication resolver returned the wrong bundle directory")
    paths: dict[str, pathlib.Path] = {}
    for label, filename in GLOBAL_PUBLICATION_ARTIFACT_LABELS.items():
        path = pathlib.Path(str(raw_paths[filename])).resolve()
        if path != bundle_directory / filename:
            raise ValueError(f"resolver returned a noncanonical path for {filename}")
        paths[label] = path
    pointer_path = canon_root / "GLOBAL_PUBLICATION_CURRENT.json"
    bundle_manifest_path = bundle_directory / "GLOBAL_PUBLICATION_BUNDLE.json"
    for label, path in (
        ("global_publication_pointer", pointer_path),
        ("global_publication_bundle_manifest", bundle_manifest_path),
    ):
        if not path.is_file():
            raise ValueError(f"{label} is absent: {path}")
        paths[label] = path
    pointer_bytes = pointer_path.stat().st_size
    bundle_bytes = bundle_manifest_path.stat().st_size
    pointer_sha = sha256_file(pointer_path)
    bundle_sha = sha256_file(bundle_manifest_path)
    sha_pattern = re.compile(r"[0-9a-f]{64}")
    if (
        resolved.get("pointer_sha256") != pointer_sha
        or resolved.get("pointer_bytes") != pointer_bytes
    ):
        raise ValueError("resolver pointer identity differs from the pointer file")
    if resolved.get("bundle_manifest_sha256") != bundle_sha:
        raise ValueError("resolver bundle identity differs from the bundle manifest")
    if not sha_pattern.fullmatch(str(resolved.get("content_set_sha256", ""))):
        raise ValueError("resolver content-set identity is invalid")
    counts = resolved.get("counts")
    if (
        not isinstance(counts, dict)
        or set(counts) != {"records", "sources", "gaps"}
        or any(not isinstance(counts[key], int) or counts[key] < 0 for key in counts)
    ):
        raise ValueError("resolver publication counts are invalid")
    publication = {
        "mode": "authoritative_pointer_bundle",
        "publication_id": publication_id,
        "pointer_sha256": pointer_sha,
        "pointer_bytes": pointer_bytes,
        "bundle_directory": bundle_directory.relative_to(project_root.resolve()).as_posix(),
        "bundle_manifest_sha256": bundle_sha,
        "bundle_manifest_bytes": bundle_bytes,
        "content_set_sha256": resolved["content_set_sha256"],
        "artifact_names": expected_names,
        "counts": {key: counts[key] for key in ("records", "sources", "gaps")},
    }
    return paths, publication


def _load_dependency_head_verifier(builder_path: pathlib.Path):
    if not builder_path.is_file():
        raise ValueError(f"dependency-head builder is absent: {builder_path}")
    spec = importlib.util.spec_from_file_location("fti_dependency_head_builder", builder_path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot import dependency-head builder: {builder_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    verifier = getattr(module, "validate_existing_head", None)
    if not callable(verifier):
        raise ValueError("dependency-head builder lacks validate_existing_head")
    return verifier


def validate_dependency_dag(
    *,
    project_root: pathlib.Path,
    dependency_path: pathlib.Path,
    dependency_schema_path: pathlib.Path,
    heads_path: pathlib.Path | None = None,
    head_schema_path: pathlib.Path = DEFAULT_HEAD_SCHEMA,
    requirements_path: pathlib.Path = DEFAULT_REQUIREMENTS,
    dependency_head_path: pathlib.Path = DEFAULT_DEPENDENCY_HEAD,
    dependency_head_schema_path: pathlib.Path = DEFAULT_DEPENDENCY_HEAD_SCHEMA,
    subjects_path: pathlib.Path = DEFAULT_SUBJECTS,
    subject_schema_path: pathlib.Path = DEFAULT_SUBJECT_SCHEMA,
    subject_receipt_path: pathlib.Path = DEFAULT_SUBJECT_RECEIPT,
    source_schema_path: pathlib.Path = DEFAULT_SOURCE_SCHEMA,
    archive_schema_path: pathlib.Path = DEFAULT_ARCHIVE_SCHEMA,
    review_schema_path: pathlib.Path = DEFAULT_REVIEW_SCHEMA,
    global_index_path: pathlib.Path | None = None,
    record_heads_receipt_path: pathlib.Path | None = None,
    full_validation_receipt_path: pathlib.Path | None = None,
    required_universe_path: pathlib.Path = DEFAULT_REQUIRED_UNIVERSE,
    required_universe_receipt_path: pathlib.Path = DEFAULT_REQUIRED_UNIVERSE_RECEIPT,
    isolated_test_mode: bool = False,
) -> dict:
    """Validate a complete frozen subject-to-canon dependency graph."""
    errors: list[str] = []
    checks = 0
    invalidated: set[str] = set()
    direct_changed: dict[str, set[str]] = defaultdict(set)
    project_root = project_root.resolve()
    canon_root = (project_root / "01_authority" / "language_canons").resolve()
    publication_paths: dict[str, pathlib.Path] = {}
    if isolated_test_mode:
        explicit_globals = {
            "record_heads": heads_path,
            "record_heads_receipt": record_heads_receipt_path,
            "global_index": global_index_path,
            "full_validation_receipt": full_validation_receipt_path,
        }
        missing = sorted(label for label, path in explicit_globals.items() if path is None)
        if missing:
            return {
                "schema_version": "turkic-canon-dependency-validation-v3",
                "pass": False,
                "checks": 0,
                "errors": [
                    "isolated-test mode requires explicit global paths: " + ", ".join(missing)
                ],
                "invalidated_dependency_ids": [],
                "dependency_count": 0,
                "subject_count": 0,
                "complete_subject_coverage": False,
            }
        publication: dict[str, Any] = {"mode": "isolated_explicit_test_fixture"}
    else:
        if any(
            path is not None
            for path in (
                heads_path,
                record_heads_receipt_path,
                global_index_path,
                full_validation_receipt_path,
            )
        ):
            return {
                "schema_version": "turkic-canon-dependency-validation-v3",
                "pass": False,
                "checks": 0,
                "errors": [
                    "explicit global paths are allowed only in isolated-test mode; production resolves GLOBAL_PUBLICATION_CURRENT.json"
                ],
                "invalidated_dependency_ids": [],
                "dependency_count": 0,
                "subject_count": 0,
                "complete_subject_coverage": False,
            }
        try:
            publication_paths, publication = resolve_authoritative_global_publication(
                project_root
            )
        except (OSError, ValueError) as exc:
            return {
                "schema_version": "turkic-canon-dependency-validation-v3",
                "pass": False,
                "checks": 1,
                "errors": [f"authoritative global-publication resolution failed: {exc}"],
                "invalidated_dependency_ids": [],
                "dependency_count": 0,
                "subject_count": 0,
                "complete_subject_coverage": False,
            }
        heads_path = publication_paths["global_record_heads"]
        record_heads_receipt_path = publication_paths["global_record_heads_receipt"]
        global_index_path = publication_paths["global_index"]
        full_validation_receipt_path = publication_paths["full_validation_receipt"]

    assert heads_path is not None
    assert record_heads_receipt_path is not None
    assert global_index_path is not None
    assert full_validation_receipt_path is not None

    required_files = {
        "dependencies": dependency_path,
        "dependency_schema": dependency_schema_path,
        "dependency_head": dependency_head_path,
        "dependency_head_schema": dependency_head_schema_path,
        "subjects": subjects_path,
        "subject_schema": subject_schema_path,
        "subject_receipt": subject_receipt_path,
        "record_heads": heads_path,
        "record_heads_receipt": record_heads_receipt_path,
        "record_head_schema": head_schema_path,
        "requirements": requirements_path,
        "source_schema": source_schema_path,
        "archive_schema": archive_schema_path,
        "review_schema": review_schema_path,
        "global_index": global_index_path,
        "full_validation_receipt": full_validation_receipt_path,
        "required_product_universe": required_universe_path,
        "required_product_universe_receipt": required_universe_receipt_path,
    }
    if not isolated_test_mode:
        required_files.update(
            {
                "global_index_build_receipt": publication_paths[
                    "global_index_build_receipt"
                ],
                "global_validation_receipt": publication_paths[
                    "global_validation_receipt"
                ],
                "global_publication_pointer": publication_paths[
                    "global_publication_pointer"
                ],
                "global_publication_bundle_manifest": publication_paths[
                    "global_publication_bundle_manifest"
                ],
                "global_publication_resolver": canon_root
                / "global_publication_resolver.py",
                "global_publication_transaction": canon_root
                / "global_publication_transaction.py",
                "global_publication_pointer_schema": canon_root
                / "GLOBAL_PUBLICATION_POINTER.schema.json",
                "global_publication_bundle_schema": canon_root
                / "GLOBAL_PUBLICATION_BUNDLE.schema.json",
                "global_publication_quarantine_schema": canon_root
                / "GLOBAL_PUBLICATION_QUARANTINE.schema.json",
            }
        )
    initial_required_fingerprints: dict[str, tuple[int, str]] = {}
    for label, path in required_files.items():
        checks += 1
        if not path.is_file():
            errors.append(f"{label} is absent: {path}")
        else:
            try:
                raw = path.read_bytes()
                initial_required_fingerprints[label] = (len(raw), sha256_bytes(raw))
            except OSError as exc:
                errors.append(f"{label} cannot be read atomically: {path}: {exc}")
    if errors:
        return {
            "schema_version": "turkic-canon-dependency-validation-v3",
            "pass": False,
            "checks": checks,
            "errors": errors,
            "invalidated_dependency_ids": [],
            "dependency_count": 0,
            "subject_count": 0,
            "complete_subject_coverage": False,
        }

    try:
        dependency_schema = read_json(dependency_schema_path)
        dependency_head_schema = read_json(dependency_head_schema_path)
        subject_schema = read_json(subject_schema_path)
        head_schema = read_json(head_schema_path)
        source_schema = read_json(source_schema_path)
        archive_schema = read_json(archive_schema_path)
        review_schema = read_json(review_schema_path)
        requirements = read_json(requirements_path)
        roster_errors = requirements_roster_errors(requirements)
        if roster_errors:
            raise ValueError("normative canon roster mismatch: " + "; ".join(roster_errors))
        for schema_name, schema_value in (
            ("dependency_schema", dependency_schema),
            ("dependency_head_schema", dependency_head_schema),
            ("subject_schema", subject_schema),
            ("record_head_schema", head_schema),
            ("source_schema", source_schema),
            ("archive_schema", archive_schema),
            ("review_schema", review_schema),
        ):
            try:
                jsonschema.Draft202012Validator.check_schema(schema_value)
            except jsonschema.SchemaError as exc:
                raise ValueError(f"{schema_name} is invalid: {exc.message}") from exc
        dependency_validator = jsonschema.Draft202012Validator(
            dependency_schema, format_checker=jsonschema.FormatChecker()
        )
        dependency_head_validator = jsonschema.Draft202012Validator(
            dependency_head_schema, format_checker=jsonschema.FormatChecker()
        )
        subject_validator = jsonschema.Draft202012Validator(subject_schema)
        head_validator = jsonschema.Draft202012Validator(head_schema)
        source_validator = jsonschema.Draft202012Validator(
            source_schema, format_checker=jsonschema.FormatChecker()
        )
        archive_validator = jsonschema.Draft202012Validator(
            archive_schema, format_checker=jsonschema.FormatChecker()
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {
            "schema_version": "turkic-canon-dependency-validation-v3",
            "pass": False,
            "checks": checks,
            "errors": [f"controlling contract parse/schema failure: {exc}"],
            "invalidated_dependency_ids": [],
            "dependency_count": 0,
            "subject_count": 0,
            "complete_subject_coverage": False,
        }

    dependency_head_failed = False
    try:
        dependency_head = read_json(dependency_head_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        dependency_head = {}
        dependency_head_failed = True
        errors.append(f"dependency_head: cannot parse exact JSON: {exc}")
    for violation in dependency_head_validator.iter_errors(dependency_head):
        dependency_head_failed = True
        errors.append(
            "dependency_head:"
            + "/".join(map(str, violation.absolute_path))
            + f": {violation.message}"
        )
    try:
        verifier = _load_dependency_head_verifier(
            dependency_head_path.parent / "build_canon_dependency_head.py"
        )
        head_replay = verifier(
            project_root=project_root,
            head_path=dependency_head_path,
            schema_path=dependency_head_schema_path,
            isolated_test_mode=isolated_test_mode,
        )
        checks += int(head_replay.get("checks", 1))
        if not head_replay.get("pass"):
            dependency_head_failed = True
            errors.extend(
                f"dependency_head_replay: {item}"
                for item in head_replay.get("errors", ["replay failed"])
            )
    except Exception as exc:
        dependency_head_failed = True
        errors.append(f"dependency_head_replay: {exc}")

    # The replayed head is the sole trust root. Caller-supplied paths may not
    # select an alternate, internally consistent evidence universe.
    head_artifact_expectations = {
        "language_canon_requirements": requirements_path,
        "canon_normative_contract": pathlib.Path(__file__).resolve().parent
        / "canon_normative_contract.py",
        "language_canon_schema": source_schema_path,
        "archive_member_schema": archive_schema_path,
        "canon_review_schema": review_schema_path,
        "canon_record_head_schema": head_schema_path,
        "global_record_heads": heads_path,
        "global_record_heads_receipt": record_heads_receipt_path,
        "global_index": global_index_path,
        "full_validation_receipt": full_validation_receipt_path,
        "canon_dependency_schema": dependency_schema_path,
        "canon_dependency_validator": pathlib.Path(__file__).resolve(),
        "dependency_subject_schema": subject_schema_path,
        "dependency_subjects": subjects_path,
        "dependency_subjects_build_receipt": subject_receipt_path,
        "dependency_head_schema": dependency_head_schema_path,
        "dependency_head_builder": dependency_head_path.parent
        / "build_canon_dependency_head.py",
    }
    artifacts = dependency_head.get("artifacts", {})
    head_publication = dependency_head.get("global_publication")
    if not isinstance(head_publication, dict):
        dependency_head_failed = True
        errors.append("dependency_head_binding:global_publication: binding is absent")
    elif isolated_test_mode:
        if (
            head_publication.get("mode") != "isolated_explicit_test_fixture"
            or head_publication.get("test_only") is not True
        ):
            dependency_head_failed = True
            errors.append(
                "dependency_head_binding:global_publication: isolated fixture marker is absent"
            )
    elif head_publication != publication:
        dependency_head_failed = True
        errors.append(
            "dependency_head_binding:global_publication: pointer/bundle/content-set identity is stale"
        )
    if not isolated_test_mode:
        publication_expectations = {
            **{
                label: publication_paths[label]
                for label in GLOBAL_PUBLICATION_ARTIFACT_LABELS
            },
            "global_publication_resolver": canon_root
            / "global_publication_resolver.py",
            "global_publication_transaction": canon_root
            / "global_publication_transaction.py",
            "global_publication_pointer_schema": canon_root
            / "GLOBAL_PUBLICATION_POINTER.schema.json",
            "global_publication_bundle_schema": canon_root
            / "GLOBAL_PUBLICATION_BUNDLE.schema.json",
            "global_publication_quarantine_schema": canon_root
            / "GLOBAL_PUBLICATION_QUARANTINE.schema.json",
            "global_publication_pointer": publication_paths[
                "global_publication_pointer"
            ],
            "global_publication_bundle_manifest": publication_paths[
                "global_publication_bundle_manifest"
            ],
        }
        head_artifact_expectations.update(publication_expectations)
    for artifact_label, supplied_path in head_artifact_expectations.items():
        binding = artifacts.get(artifact_label)
        try:
            if not isinstance(binding, dict):
                raise ValueError("binding is absent")
            bound_path = resolve_within(project_root, str(binding.get("path", "")))
            if bound_path != supplied_path.resolve():
                raise ValueError(
                    f"supplied path {supplied_path.resolve()} differs from head path {bound_path}"
                )
            if (
                not bound_path.is_file()
                or bound_path.stat().st_size != binding.get("bytes")
                or sha256_file(bound_path) != binding.get("sha256")
            ):
                raise ValueError("bound artifact bytes differ from dependency head")
        except (OSError, ValueError) as exc:
            dependency_head_failed = True
            errors.append(f"dependency_head_binding:{artifact_label}: {exc}")

    product_by_id, product_universe_errors, product_checks = validate_required_product_universe(
        required_universe_path, required_universe_receipt_path
    )
    checks += product_checks
    product_universe_failed = bool(product_universe_errors)
    errors.extend(f"required_product_universe: {item}" for item in product_universe_errors)
    required_universe_binding = {
        key: value
        for key, value in result_file_binding(project_root, required_universe_path).items()
        if key != "present"
    }
    required_universe_receipt_binding = {
        key: value
        for key, value in result_file_binding(
            project_root, required_universe_receipt_path
        ).items()
        if key != "present"
    }

    subjects: list[dict] = []
    rows: list[dict] = []
    heads: list[dict] = []
    try:
        subjects = read_jsonl(subjects_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"subject registry parse failure: {exc}")
    dependency_parse_failure: Exception | None = None
    try:
        rows = read_jsonl(dependency_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        dependency_parse_failure = exc
        errors.append(f"dependency ledger parse failure: {exc}")
    try:
        heads = read_jsonl(heads_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"record-head ledger parse failure: {exc}")
    if dependency_parse_failure is not None:
        return {
            "schema_version": "turkic-canon-dependency-validation-v3",
            "pass": False,
            "checks": checks,
            "errors": errors,
            "invalidated_dependency_ids": [],
            "dependency_count": 0,
            "subject_count": len(subjects),
            "complete_subject_coverage": False,
        }
    if not subjects:
        errors.append("dependency subject registry is empty")
    if not rows:
        errors.append("dependency ledger is empty")

    subject_by_id: dict[str, dict] = {}
    invalid_subject_ids: set[str] = set()
    subject_identity_owner: dict[tuple[str, str], str] = {}
    for number, subject in enumerate(subjects, 1):
        subject_violations = list(subject_validator.iter_errors(subject))
        for violation in subject_violations:
            errors.append(
                f"subjects:{number}:{'/'.join(map(str, violation.absolute_path))}: "
                f"{violation.message}"
            )
        subject_id = str(subject.get("subject_id", ""))
        if subject_violations:
            invalid_subject_ids.add(subject_id)
        if subject_id in subject_by_id:
            errors.append(f"duplicate subject_id: {subject_id}")
            invalid_subject_ids.add(subject_id)
        subject_by_id[subject_id] = subject
        identity = (str(subject.get("kind", "")), str(subject.get("identifier", "")))
        previous_subject_id = subject_identity_owner.get(identity)
        if previous_subject_id is not None:
            errors.append(f"duplicate subject identity: {identity}")
            invalid_subject_ids.update({previous_subject_id, subject_id})
        else:
            subject_identity_owner[identity] = subject_id
        try:
            path = resolve_within(project_root, str(subject["path"]))
            if not path.is_file():
                raise ValueError("subject file is absent")
            if sha256_file(path) != subject.get("file_sha256"):
                raise ValueError("subject file SHA-256 mismatch")
            payload_sha, _ = bound_payload_sha256(
                path,
                str(subject.get("binding_mode", "")),
                subject.get("record_locator"),
                str(subject.get("identifier", "")),
            )
            if payload_sha != subject.get("dependent_payload_sha256"):
                raise ValueError("subject payload SHA-256 mismatch")
        except (KeyError, OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{subject_id}: {exc}")
            invalid_subject_ids.add(subject_id)

    head_by_id: dict[str, dict] = {}
    invalid_head_ids: set[str] = set()
    for number, head in enumerate(heads, 1):
        head_violations = list(head_validator.iter_errors(head))
        for violation in head_violations:
            errors.append(
                f"record_heads:{number}:{'/'.join(map(str, violation.absolute_path))}: "
                f"{violation.message}"
            )
        record_id = str(head.get("record_id", ""))
        if head_violations:
            invalid_head_ids.add(record_id)
        if record_id in head_by_id:
            errors.append(f"duplicate record head: {record_id}")
            invalid_head_ids.add(record_id)
        head_by_id[record_id] = head

    row_by_id: dict[str, dict] = {}
    rows_by_subject: dict[str, list[str]] = defaultdict(list)
    product_by_dependency: dict[str, dict[str, Any]] = {}
    product_owner: dict[str, str] = {}
    dependent_identity_owner: dict[tuple[str, str, str], str] = {}
    unaddressable_dependency_schema_failure = False
    dependency_head_sha = sha256_file(dependency_head_path)
    dependency_head_resolved = dependency_head_path.resolve()
    for number, row in enumerate(rows, 1):
        label = f"dependencies:{number}"
        dep_id = str(row.get("dependency_id", ""))
        dependency_violations = list(dependency_validator.iter_errors(row))
        for violation in dependency_violations:
            errors.append(
                f"{label}:{'/'.join(map(str, violation.absolute_path))}: {violation.message}"
            )
        if dependency_violations:
            invalidated.add(dep_id)
            direct_changed[dep_id].add("DEPENDENCY_SCHEMA")
            if re.fullmatch(r"FTI-DEP-[A-Za-z0-9._-]+", dep_id) is None:
                unaddressable_dependency_schema_failure = True
        if dep_id in row_by_id:
            errors.append(f"duplicate dependency_id: {dep_id}")
            invalidated.add(dep_id)
            direct_changed[dep_id].add("DUPLICATE_DEPENDENCY_ID")
        row_by_id[dep_id] = row
        subject_id = str(row.get("subject_ref", {}).get("subject_id", ""))
        rows_by_subject[subject_id].append(dep_id)
        dependent = row.get("dependent", {})
        identity = (
            str(dependent.get("kind", "")),
            str(dependent.get("identifier", "")),
            json.dumps(dependent.get("record_locator"), sort_keys=True),
        )
        previous_dep_id = dependent_identity_owner.get(identity)
        if previous_dep_id is not None:
            errors.append(f"duplicate dependent identity: {identity}")
            invalidated.update({previous_dep_id, dep_id})
            direct_changed[previous_dep_id].add("DUPLICATE_DEPENDENT_IDENTITY")
            direct_changed[dep_id].add("DUPLICATE_DEPENDENT_IDENTITY")
        else:
            dependent_identity_owner[identity] = dep_id

        subject = subject_by_id.get(subject_id)
        if subject is None:
            errors.append(f"{dep_id}: subject does not exist: {subject_id}")
            invalidated.add(dep_id)
        else:
            if subject_id in invalid_subject_ids:
                errors.append(f"{dep_id}: subject is schema-invalid or byte-invalid: {subject_id}")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(subject_id)
            if row.get("subject_ref", {}).get(
                "subject_payload_sha256"
            ) != canonical_payload_sha256(subject):
                errors.append(f"{dep_id}: stale subject payload hash")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(subject_id)
            expected_dependent = {
                key: subject.get(key)
                for key in (
                    "kind",
                    "identifier",
                    "path",
                    "file_sha256",
                    "binding_mode",
                    "record_locator",
                    "dependent_payload_sha256",
                )
            }
            if dependent != expected_dependent:
                errors.append(f"{dep_id}: dependent binding differs from its subject")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(subject_id)

        product_ref = row.get("product_ref", {})
        product_id = str(product_ref.get("product_id", ""))
        product = product_by_id.get(product_id)
        if product is None:
            errors.append(f"{dep_id}: required product does not exist in the sealed universe: {product_id}")
            invalidated.add(dep_id)
            direct_changed[dep_id].add("REQUIRED_PRODUCT_UNIVERSE")
        else:
            product_by_dependency[dep_id] = product
            previous_product_owner = product_owner.get(product_id)
            if previous_product_owner is not None:
                errors.append(
                    f"{dep_id}: required product {product_id} is already owned by {previous_product_owner}"
                )
                invalidated.update({previous_product_owner, dep_id})
                direct_changed[previous_product_owner].add("DUPLICATE_REQUIRED_PRODUCT")
                direct_changed[dep_id].add("DUPLICATE_REQUIRED_PRODUCT")
            else:
                product_owner[product_id] = dep_id
            expected_product_ref = {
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
                "universe": required_universe_binding,
                "build_receipt": required_universe_receipt_binding,
            }
            if product_ref != expected_product_ref:
                errors.append(f"{dep_id}: product_ref differs from its exact sealed universe row")
                invalidated.add(dep_id)
                direct_changed[dep_id].add("REQUIRED_PRODUCT_ROW")
            if subject is not None:
                product_subject_projection = (
                    product.get("subject_kind"),
                    product.get("subject_identifier"),
                    product.get("artifact_path"),
                    product.get("expected_binding_mode"),
                )
                actual_subject_projection = (
                    subject.get("kind"),
                    subject.get("identifier"),
                    subject.get("path"),
                    subject.get("binding_mode"),
                )
                if actual_subject_projection != product_subject_projection:
                    errors.append(f"{dep_id}: subject identity/path/mode differs from required product")
                    invalidated.add(dep_id)
                    direct_changed[dep_id].add("REQUIRED_PRODUCT_SUBJECT_BINDING")
                if product.get("binding_class") == "existing_source_row":
                    locator = product.get("source_locator", {})
                    expected_locator = {
                        "identifier_field": locator.get("identifier_field"),
                        "status_field": locator.get("status_field"),
                        "status": locator.get("status"),
                        "line_number": locator.get("line_number"),
                    }
                    if (
                        subject.get("file_sha256") != locator.get("file_sha256")
                        or subject.get("dependent_payload_sha256")
                        != locator.get("source_payload_sha256")
                        or subject.get("record_locator") != expected_locator
                    ):
                        errors.append(f"{dep_id}: dynamic subject differs from exact source locator/payload")
                        invalidated.add(dep_id)
                        direct_changed[dep_id].add("REQUIRED_PRODUCT_SOURCE_LOCATOR")

        try:
            declared_head_path = resolve_within(
                project_root, str(row.get("dependency_head", {}).get("path", ""))
            )
            if declared_head_path != dependency_head_resolved:
                raise ValueError("dependency head path does not select the validated head")
            if row.get("dependency_head", {}).get("sha256") != dependency_head_sha:
                raise ValueError("dependency head SHA-256 is stale")
        except ValueError as exc:
            errors.append(f"{dep_id}: {exc}")
            invalidated.add(dep_id)
            direct_changed[dep_id].add("CANON_DEPENDENCY_HEAD")

        if row.get("state") != "current":
            invalidated.add(dep_id)
            errors.append(f"{dep_id}: stale dependency is not freeze-ready")

    if unaddressable_dependency_schema_failure:
        errors.append(
            "dependency ledger contains a schema-invalid row without a trustworthy dependency_id"
        )
        invalidated.update(row_by_id)
        for dep_id in row_by_id:
            direct_changed[dep_id].add("UNADDRESSABLE_DEPENDENCY_SCHEMA")

    if dependency_head_failed:
        invalidated.update(row_by_id)
        for dep_id in row_by_id:
            direct_changed[dep_id].add("CANON_DEPENDENCY_HEAD")
    if product_universe_failed:
        invalidated.update(row_by_id)
        for dep_id in row_by_id:
            direct_changed[dep_id].add("REQUIRED_PRODUCT_UNIVERSE")

    for subject_id in sorted(subject_by_id):
        matching = rows_by_subject.get(subject_id, [])
        if len(matching) != 1:
            errors.append(
                f"subject completeness failure: {subject_id} has {len(matching)} dependency rows"
            )
    for subject_id in sorted(set(rows_by_subject) - set(subject_by_id)):
        errors.append(f"dependency ledger contains unscoped subject: {subject_id}")
    complete_subject_coverage = (
        bool(subjects)
        and len(rows) == len(subjects)
        and set(rows_by_subject) == set(subject_by_id)
        and all(len(value) == 1 for value in rows_by_subject.values())
    )

    reverse: dict[str, set[str]] = defaultdict(set)
    indegree = {dep_id: 0 for dep_id in row_by_id}
    for dep_id, row in row_by_id.items():
        for upstream in row.get("upstream_dependency_ids", []):
            checks += 1
            upstream = str(upstream)
            reverse[upstream].add(dep_id)
            if upstream not in row_by_id:
                errors.append(f"{dep_id}: missing upstream dependency {upstream}")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(upstream)
            else:
                indegree[dep_id] += 1
                if row_by_id[upstream].get("state") != "current" or not row_by_id[
                    upstream
                ].get("downstream_ready"):
                    errors.append(f"{dep_id}: depends on non-current {upstream}")
                    invalidated.add(dep_id)

    queue = deque(sorted(dep_id for dep_id, degree in indegree.items() if degree == 0))
    topological: list[str] = []
    while queue:
        upstream = queue.popleft()
        topological.append(upstream)
        for dependent_id in sorted(reverse.get(upstream, [])):
            indegree[dependent_id] -= 1
            if indegree[dependent_id] == 0:
                queue.append(dependent_id)
    if len(topological) != len(row_by_id):
        cycle_nodes = sorted(dep_id for dep_id, degree in indegree.items() if degree > 0)
        errors.append("dependency graph contains a cycle: " + ", ".join(cycle_nodes))
        invalidated.update(cycle_nodes)

    for dep_id, row in row_by_id.items():
        for product_error in required_product_upstream_errors(
            dep_id, row, product_by_dependency
        ):
            errors.append(product_error)
            invalidated.add(dep_id)
            marker = (
                "EXACT_ADMISSION_UPSTREAMS"
                if "admission requires exactly" in product_error
                else "CROSS_OLP_UPSTREAM"
            )
            direct_changed[dep_id].add(marker)

    seal_rules = requirements.get("seal_rules", {})
    manifest_rows_cache: dict[pathlib.Path, list[dict]] = {}
    manifest_index_cache: dict[pathlib.Path, dict[str, dict]] = {}
    inventory_index_cache: dict[pathlib.Path, dict[str, dict]] = {}
    invalid_inventory_paths: set[pathlib.Path] = set()
    lane_live_audit_cache: dict[pathlib.Path, tuple[str, list[str]]] = {}
    source_fingerprint_cache: dict[pathlib.Path, tuple[int, str] | str] = {}
    dependencies_by_manifest: dict[pathlib.Path, set[str]] = defaultdict(set)
    dependencies_by_lane_control: dict[pathlib.Path, set[str]] = defaultdict(set)
    lane_control_initial: dict[pathlib.Path, tuple[int, str]] = {}
    positive_closure_by_dependency: set[str] = set()
    valid_positive_refs_by_dependency: dict[str, list[dict[str, Any]]] = defaultdict(list)

    exact_pairs = {
        "record_payload_sha256": "record_payload_sha256",
        "source_sha256": "source_sha256",
        "lane_manifest_sha256": "lane_manifest_sha256",
        "archive_inventory_sha256": "archive_inventory_sha256",
        "lane_reviews_sha256": "lane_reviews_sha256",
    }
    for dep_id, row in row_by_id.items():
        seen_refs: set[str] = set()
        for ref_number, ref in enumerate(row.get("canon_refs", []), 1):
            checks += 1
            ref_error_start = len(errors)
            record_id = str(ref.get("canon_record_id", ""))
            ref_fingerprint = canonical_payload_sha256(ref)
            if ref_fingerprint in seen_refs:
                errors.append(f"{dep_id}: duplicate exact canon reference {record_id}")
                invalidated.add(dep_id)
            seen_refs.add(ref_fingerprint)
            head = head_by_id.get(record_id)
            if head is None:
                errors.append(
                    f"{dep_id}: canon ref {ref_number} has no current record head: {record_id}"
                )
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
                continue
            if record_id in invalid_head_ids:
                errors.append(f"{dep_id}: {record_id} current record head is schema-invalid")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
            for ref_field, head_field in exact_pairs.items():
                if ref.get(ref_field) != head.get(head_field):
                    errors.append(f"{dep_id}: {record_id} stale {ref_field}")
                    invalidated.add(dep_id)
                    direct_changed[dep_id].add(record_id)
            if ref.get("record_head_payload_sha256") != canonical_payload_sha256(head):
                errors.append(f"{dep_id}: {record_id} stale record-head payload")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
            if ref.get("canon_id") != head.get("canon_id"):
                errors.append(f"{dep_id}: {record_id} stale or false canon_id")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
            if head.get("lane_review_contract_status") != "pass":
                errors.append(f"{dep_id}: {record_id} lane review contract is not pass")
                invalidated.add(dep_id)

            try:
                manifest_path = resolve_within(canon_root, str(head.get("manifest_path", "")))
                inventory_path = resolve_within(
                    canon_root, str(head.get("archive_inventory_path", ""))
                )
                reviews_path = resolve_within(
                    canon_root, str(head.get("lane_reviews_path", ""))
                )
                manifest_raw = manifest_path.read_bytes()
                manifest_fingerprint = (len(manifest_raw), sha256_bytes(manifest_raw))
                if manifest_fingerprint[1] != head.get("lane_manifest_sha256"):
                    raise ValueError("manifest changed after record-head freeze")
                lane_records_snapshot = parse_jsonl_bytes(manifest_raw, manifest_path)
                inventory_raw = inventory_path.read_bytes()
                inventory_fingerprint = (len(inventory_raw), sha256_bytes(inventory_raw))
                if inventory_fingerprint[1] != head.get("archive_inventory_sha256"):
                    raise ValueError("archive inventory changed after record-head freeze")
                inventory_rows = parse_jsonl_bytes(inventory_raw, inventory_path)
                if len(inventory_rows) != head.get("archive_inventory_member_count"):
                    raise ValueError("archive inventory count changed after record-head freeze")
                reviews_raw = reviews_path.read_bytes()
                reviews_fingerprint = (len(reviews_raw), sha256_bytes(reviews_raw))
                if reviews_fingerprint[1] != head.get("lane_reviews_sha256"):
                    raise ValueError("review set changed after record-head freeze")
            except (OSError, ValueError) as exc:
                errors.append(f"{dep_id}: {record_id}: {exc}")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
                continue

            dependencies_by_manifest[manifest_path].add(dep_id)
            for control_path, fingerprint in (
                (manifest_path, manifest_fingerprint),
                (inventory_path, inventory_fingerprint),
                (reviews_path, reviews_fingerprint),
            ):
                dependencies_by_lane_control[control_path].add(dep_id)
                previous = lane_control_initial.setdefault(control_path, fingerprint)
                if previous != fingerprint:
                    errors.append(
                        f"{dep_id}: lane control had inconsistent initial fingerprint: {control_path}"
                    )
                    invalidated.add(dep_id)
                    direct_changed[dep_id].add("CONCURRENT_LANE_CONTROL_MUTATION")
            if manifest_path not in manifest_rows_cache:
                lane_records = lane_records_snapshot
                manifest_rows_cache[manifest_path] = lane_records
                manifest_index_cache[manifest_path] = {
                    str(item.get("canon_record_id") or item.get("gap_id")): item
                    for item in lane_records
                }
                lane_live_audit_cache[manifest_path] = audit_live_lane_sources(
                    manifest_path,
                    lane_records,
                    source_fingerprint_cache,
                    canon_root=canon_root,
                )
            if inventory_path not in inventory_index_cache:
                inventory_index: dict[str, dict] = {}
                for inventory_number, inventory_row in enumerate(inventory_rows, 1):
                    inventory_violations = list(archive_validator.iter_errors(inventory_row))
                    for violation in inventory_violations:
                        errors.append(
                            f"{inventory_path}:{inventory_number}:"
                            f"{'/'.join(map(str, violation.absolute_path))}: {violation.message}"
                        )
                    if inventory_violations:
                        invalid_inventory_paths.add(inventory_path)
                    inventory_id = str(inventory_row.get("canon_record_id", ""))
                    if inventory_id in inventory_index:
                        errors.append(f"{inventory_path}: duplicate inventory ID {inventory_id}")
                        invalid_inventory_paths.add(inventory_path)
                    inventory_index[inventory_id] = inventory_row
                inventory_index_cache[inventory_path] = inventory_index
            if inventory_path in invalid_inventory_paths:
                errors.append(f"{dep_id}: archive inventory is schema-invalid")
                invalidated.add(dep_id)
                direct_changed[dep_id].add("ARCHIVE_INVENTORY_SCHEMA")

            live_aggregate, live_errors = lane_live_audit_cache[manifest_path]
            if live_aggregate != head.get("local_source_aggregate_sha256") or live_errors:
                errors.append(
                    f"{dep_id}: {record_id}: lane source bytes/aggregate are not current"
                )
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
            record = manifest_index_cache[manifest_path].get(record_id)
            if record is None:
                errors.append(f"{dep_id}: {record_id} absent from its manifest")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
                continue
            for violation in source_validator.iter_errors(record):
                errors.append(
                    f"{dep_id}: {record_id}: source schema "
                    f"{'/'.join(map(str, violation.absolute_path))}: {violation.message}"
                )
                invalidated.add(dep_id)
            if canonical_payload_sha256(record) != head.get("record_payload_sha256"):
                errors.append(f"{dep_id}: {record_id} manifest payload changed")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)

            for policy_error in evidence_policy_errors(
                ref=ref, head=head, record=record, requirements=requirements
            ):
                errors.append(f"{dep_id}: {record_id}: {policy_error}")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)

            mode = ref.get("evidence_mode")
            role = str(ref.get("required_source_role", ""))
            language_tags = set(ref.get("required_language_tags", []))
            if mode == "negative_gap":
                if record.get("record_type") != "gap":
                    errors.append(f"{dep_id}: {record_id} positive source used as negative gap")
                    invalidated.add(dep_id)
                if record.get("status") != "verified_gap":
                    errors.append(f"{dep_id}: {record_id} gap is not verified")
                    invalidated.add(dep_id)
                if distinct_gap_searches(record) < int(
                    seal_rules.get("verified_gap_policy", {}).get(
                        "minimum_independent_searches", 2
                    )
                ):
                    errors.append(
                        f"{dep_id}: {record_id} gap lacks independently distinct search URLs"
                    )
                    invalidated.add(dep_id)
                continue

            if record.get("record_type") != "source":
                errors.append(f"{dep_id}: {record_id} gap used for a positive claim")
                invalidated.add(dep_id)
                continue
            materialized = pathlib.Path(str(record.get("materialized_path", "")))
            if not materialized.is_absolute():
                materialized = manifest_path.parent / materialized
            materialized = materialized.resolve()
            try:
                materialized.relative_to(canon_root)
            except ValueError:
                errors.append(f"{dep_id}: {record_id} materialized source escapes canon root")
                invalidated.add(dep_id)
            if (
                not materialized.is_file()
                or materialized.stat().st_size != record.get("bytes")
                or sha256_file(materialized) != record.get("sha256")
            ):
                errors.append(f"{dep_id}: {record_id} source bytes changed or are absent")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)

            extraction = record.get("extraction", {})
            inventory_row = inventory_index_cache[inventory_path].get(record_id)
            parent_record = manifest_index_cache[manifest_path].get(
                str(extraction.get("parent_canon_record_id", ""))
            )
            binding_errors = archive_member_binding_errors(
                record,
                inventory_row=inventory_row,
                parent_record=parent_record,
                shelf=str(head.get("shelf", "")),
            )
            if binding_errors:
                errors.extend(
                    f"{dep_id}: {record_id}: {item}" for item in binding_errors
                )
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
            if not source_role_eligible(
                record,
                role=role,
                language_tags=language_tags,
                seal_rules=seal_rules,
                mode=str(mode),
                inventory_row=inventory_row,
                parent_record=parent_record,
            ):
                errors.append(f"{dep_id}: {record_id} is ineligible for {mode}")
                invalidated.add(dep_id)
                direct_changed[dep_id].add(record_id)
            if (
                len(errors) == ref_error_start
                and ref.get("claim_polarity") == "positive"
                and mode
                in {"service_role", "community_access", "script_evidence"}
            ):
                positive_closure_by_dependency.add(dep_id)
                valid_positive_refs_by_dependency[dep_id].append(ref)

    for dep_id, row in row_by_id.items():
        if (
            row.get("state") == "current"
            and row.get("downstream_ready") is True
            and dep_id not in positive_closure_by_dependency
        ):
            errors.append(
                f"{dep_id}: downstream-ready dependency lacks a valid positive "
                "service/community/script source"
            )
            invalidated.add(dep_id)
            direct_changed[dep_id].add("POSITIVE_CANON_SOURCE_REQUIRED")
            continue
        subject_id = str(row.get("subject_ref", {}).get("subject_id", ""))
        subject = subject_by_id.get(subject_id, {})
        kind = str(subject.get("kind", ""))
        valid_refs = valid_positive_refs_by_dependency.get(dep_id, [])
        minimum_service_canons = MIN_DISTINCT_SERVICE_CANONS_BY_KIND.get(kind)
        if minimum_service_canons is None:
            errors.append(f"{dep_id}: no normative evidence policy exists for subject kind {kind!r}")
            invalidated.add(dep_id)
            direct_changed[dep_id].add("MISSING_KIND_EVIDENCE_POLICY")
            continue
        if kind == "script_profile":
            satisfying_service_canons = {
                str(ref.get("canon_id"))
                for ref in valid_refs
                if ref.get("evidence_mode") in {"service_role", "script_evidence"}
                and ref.get("canon_id") in EXPECTED_SERVICE_CANON_IDS
            }
        elif kind == "contrast":
            satisfying_service_canons = {
                str(ref.get("canon_id")) for ref in valid_refs
            }
        else:
            satisfying_service_canons = {
                str(ref.get("canon_id"))
                for ref in valid_refs
                if ref.get("evidence_mode") == "service_role"
                and ref.get("canon_id") in EXPECTED_SERVICE_CANON_IDS
            }
        if len(satisfying_service_canons) < minimum_service_canons:
            errors.append(
                f"{dep_id}: {kind} requires {minimum_service_canons} distinct applicable "
                f"service canon(s), got {sorted(satisfying_service_canons)}"
            )
            invalidated.add(dep_id)
            direct_changed[dep_id].add("SUBJECT_KIND_EVIDENCE_APPLICABILITY")

        upstream_requirements = REQUIRED_UPSTREAM_KIND_COUNTS.get(kind, {})
        if upstream_requirements:
            upstream_kind_counts: dict[str, int] = defaultdict(int)
            for upstream_id in row.get("upstream_dependency_ids", []):
                upstream_id = str(upstream_id)
                upstream_row = row_by_id.get(upstream_id)
                if upstream_row is None or upstream_id in invalidated:
                    continue
                upstream_subject = subject_by_id.get(
                    str(upstream_row.get("subject_ref", {}).get("subject_id", "")), {}
                )
                upstream_kind_counts[str(upstream_subject.get("kind", ""))] += 1
            for required_kind, required_count in upstream_requirements.items():
                if upstream_kind_counts.get(required_kind, 0) < required_count:
                    errors.append(
                        f"{dep_id}: {kind} requires at least {required_count} current "
                        f"upstream {required_kind} subject(s)"
                    )
                    invalidated.add(dep_id)
                    direct_changed[dep_id].add("UPSTREAM_KIND_REQUIREMENT")

    # Final uncached rehash closes the cached-lane and subject TOCTOU window.
    for manifest_path, dependent_ids in dependencies_by_manifest.items():
        try:
            manifest_raw_now = manifest_path.read_bytes()
            lane_records_now = parse_jsonl_bytes(manifest_raw_now, manifest_path)
            _, lane_errors_now = audit_live_lane_sources(
                manifest_path, lane_records_now, {}, canon_root=canon_root
            )
            if lane_errors_now:
                raise ValueError("one or more lane source bytes changed")
            if (len(manifest_raw_now), sha256_bytes(manifest_raw_now)) != lane_control_initial[
                manifest_path
            ]:
                raise ValueError("manifest raw bytes changed")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{manifest_path}: lane changed during dependency validation")
            errors.append(f"{manifest_path}: final lane audit detail: {exc}")
            invalidated.update(dependent_ids)
            for dep_id in dependent_ids:
                direct_changed[dep_id].add("CONCURRENT_LANE_MUTATION")
    # Compare exact raw bytes after the uncached source audit. Canonical JSON
    # equality is insufficient because whitespace/key duplication can alter the
    # frozen control artifact without changing parsed payloads.
    for control_path, (initial_bytes, initial_sha) in lane_control_initial.items():
        try:
            current_fingerprint = (control_path.stat().st_size, sha256_file(control_path))
        except OSError:
            current_fingerprint = (-1, "")
        if current_fingerprint != (initial_bytes, initial_sha):
            errors.append(f"{control_path}: lane control changed during dependency validation")
            affected = dependencies_by_lane_control.get(control_path, set())
            invalidated.update(affected)
            for dep_id in affected:
                direct_changed[dep_id].add("CONCURRENT_LANE_CONTROL_MUTATION")
    for subject_id, subject in subject_by_id.items():
        try:
            path = resolve_within(project_root, str(subject["path"]))
            payload_sha, _ = bound_payload_sha256(
                path,
                str(subject["binding_mode"]),
                subject.get("record_locator"),
                str(subject["identifier"]),
            )
            if sha256_file(path) != subject.get("file_sha256") or payload_sha != subject.get(
                "dependent_payload_sha256"
            ):
                raise ValueError("subject changed during validation")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{subject_id}: {exc}")
            for dep_id in rows_by_subject.get(subject_id, []):
                invalidated.add(dep_id)
                direct_changed[dep_id].add(subject_id)

    queue = deque(sorted(invalidated))
    while queue:
        current = queue.popleft()
        for dependent_id in sorted(reverse.get(current, [])):
            if dependent_id not in invalidated:
                invalidated.add(dependent_id)
                queue.append(dependent_id)

    propagated_changes: dict[str, set[str]] = {
        dep_id: set(direct_changed.get(dep_id, set())) for dep_id in row_by_id
    }
    for dep_id in topological:
        for upstream in row_by_id[dep_id].get("upstream_dependency_ids", []):
            propagated_changes[dep_id].update(propagated_changes.get(str(upstream), set()))
    for dep_id, row in row_by_id.items():
        if row.get("state") == "stale":
            declared = set(row.get("invalidation", {}).get("changed_record_ids", []))
            actual = propagated_changes.get(dep_id, set())
            if declared != actual:
                errors.append(
                    f"{dep_id}: invalidation.changed_record_ids does not equal actual changes "
                    f"declared={sorted(declared)} actual={sorted(actual)}"
                )
        elif dep_id in invalidated:
            errors.append(f"{dep_id}: affected dependency must be marked stale and rederived")

    # Re-resolve after all evidence reads. A pointer switch invalidates even if
    # a successor publication happens to carry byte-identical payload files.
    if not isolated_test_mode:
        checks += 1
        try:
            final_publication_paths, final_publication = (
                resolve_authoritative_global_publication(project_root)
            )
            if (
                final_publication != publication
                or final_publication_paths != publication_paths
            ):
                raise ValueError("pointer/bundle/content-set identity changed")
        except (OSError, ValueError) as exc:
            errors.append(
                f"authoritative global publication changed during dependency validation: {exc}"
            )
            invalidated.update(row_by_id)

    # Any controlling input changing during the run invalidates the entire freeze.
    for label, (initial_bytes, initial_sha) in initial_required_fingerprints.items():
        path = required_files[label]
        try:
            raw = path.read_bytes()
            current_fingerprint = (len(raw), sha256_bytes(raw))
        except OSError:
            current_fingerprint = (-1, "")
        if current_fingerprint != (initial_bytes, initial_sha):
            errors.append(f"{label} changed during dependency validation")
            invalidated.update(row_by_id)

    result = {
        "schema_version": "turkic-canon-dependency-validation-v3",
        "pass": not errors,
        "checks": checks,
        "errors": errors,
        "dependency_count": len(rows),
        "current_dependency_count": sum(row.get("state") == "current" for row in rows),
        "subject_count": len(subjects),
        "complete_subject_coverage": complete_subject_coverage,
        "record_head_count": len(heads),
        "record_heads_sha256": initial_required_fingerprints["record_heads"][1],
        "dependency_head_sha256": dependency_head_sha,
        "global_publication": publication,
        "invalidated_dependency_ids": sorted(invalidated),
        "inputs": {
            label: result_file_binding(project_root, path)
            for label, path in required_files.items()
        },
    }
    return result


def atomic_write(path: pathlib.Path, data: bytes) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=pathlib.Path, default=PROJECT)
    parser.add_argument("--dependencies", type=pathlib.Path, default=DEFAULT_DEPENDENCIES)
    parser.add_argument("--schema", type=pathlib.Path, default=DEFAULT_SCHEMA)
    parser.add_argument(
        "--dependency-head", type=pathlib.Path, default=DEFAULT_DEPENDENCY_HEAD
    )
    parser.add_argument(
        "--dependency-head-schema",
        type=pathlib.Path,
        default=DEFAULT_DEPENDENCY_HEAD_SCHEMA,
    )
    parser.add_argument("--subjects", type=pathlib.Path, default=DEFAULT_SUBJECTS)
    parser.add_argument(
        "--subject-schema", type=pathlib.Path, default=DEFAULT_SUBJECT_SCHEMA
    )
    parser.add_argument(
        "--subject-receipt", type=pathlib.Path, default=DEFAULT_SUBJECT_RECEIPT
    )
    parser.add_argument("--heads", type=pathlib.Path, default=None)
    parser.add_argument("--head-schema", type=pathlib.Path, default=DEFAULT_HEAD_SCHEMA)
    parser.add_argument("--requirements", type=pathlib.Path, default=DEFAULT_REQUIREMENTS)
    parser.add_argument("--source-schema", type=pathlib.Path, default=DEFAULT_SOURCE_SCHEMA)
    parser.add_argument("--archive-schema", type=pathlib.Path, default=DEFAULT_ARCHIVE_SCHEMA)
    parser.add_argument("--review-schema", type=pathlib.Path, default=DEFAULT_REVIEW_SCHEMA)
    parser.add_argument("--global-index", type=pathlib.Path, default=None)
    parser.add_argument(
        "--record-heads-receipt",
        type=pathlib.Path,
        default=None,
    )
    parser.add_argument(
        "--full-validation-receipt",
        type=pathlib.Path,
        default=None,
    )
    parser.add_argument(
        "--required-universe", type=pathlib.Path, default=DEFAULT_REQUIRED_UNIVERSE
    )
    parser.add_argument(
        "--required-universe-receipt",
        type=pathlib.Path,
        default=DEFAULT_REQUIRED_UNIVERSE_RECEIPT,
    )
    parser.add_argument("--write-receipt", action="store_true")
    parser.add_argument("--receipt", type=pathlib.Path, default=DEFAULT_RECEIPT)
    args = parser.parse_args()
    result = validate_dependency_dag(
        project_root=args.project_root,
        dependency_path=args.dependencies,
        dependency_schema_path=args.schema,
        dependency_head_path=args.dependency_head,
        dependency_head_schema_path=args.dependency_head_schema,
        subjects_path=args.subjects,
        subject_schema_path=args.subject_schema,
        subject_receipt_path=args.subject_receipt,
        heads_path=args.heads,
        head_schema_path=args.head_schema,
        requirements_path=args.requirements,
        source_schema_path=args.source_schema,
        archive_schema_path=args.archive_schema,
        review_schema_path=args.review_schema,
        global_index_path=args.global_index,
        record_heads_receipt_path=args.record_heads_receipt,
        full_validation_receipt_path=args.full_validation_receipt,
        required_universe_path=args.required_universe,
        required_universe_receipt_path=args.required_universe_receipt,
    )
    payload = (json.dumps(result, ensure_ascii=False, indent=2) + "/n").encode("utf-8")
    if args.write_receipt:
        atomic_write(args.receipt, payload)
    sys.stdout.buffer.write(payload)
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
