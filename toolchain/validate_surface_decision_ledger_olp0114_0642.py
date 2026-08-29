#!/usr/bin/env python3
"""Validate the OLP-0114..0642 surface-decision ledger and exact rebuild."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import jsonschema


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILDER = HERE / "build_surface_decision_ledger_olp0114_0642.py"
LEDGER_DIR = ROOT / "provenance" / "decisions" / "OLP-0114-0642"
SCHEMA = LEDGER_DIR / "SURFACE_DECISION_LEDGER.schema.json"
MANIFEST = LEDGER_DIR / "SURFACE_DECISION_LEDGER.manifest.json"
RECEIPT = LEDGER_DIR / "SURFACE_DECISION_LEDGER_RECEIPT.json"
LEGACY_MONOLITH = LEDGER_DIR / "SURFACE_DECISION_LEDGER.jsonl"
SENSITIVE = re.compile(
    rb"(?:[A-Za-z]:[\\/]+Users[\\/]|/Users/|access[_-]?token|authorization\s*[:=]|bearer\s+[A-Za-z0-9._~-]+|jwt=|sig=|x-amz-|New\s+zenodo\s+token)",
    re.IGNORECASE,
)


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def payload(value: dict[str, Any], field: str) -> str:
    return sha(canonical({key: item for key, item in value.items() if key != field}))


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_builder() -> Any:
    spec = importlib.util.spec_from_file_location("surface_decision_ledger_builder", BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load deterministic builder")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_paths(value: Any, location: str = "$") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{location}.{key}"
            if key == "path" or key in {"builder", "validator"}:
                if not isinstance(item, str):
                    raise ValueError(f"non-string relative path at {child}")
                candidate = Path(item)
                if candidate.is_absolute() or "\\" in item or ".." in candidate.parts:
                    raise ValueError(f"unsafe or nonportable path at {child}: {item!r}")
            validate_paths(item, child)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            validate_paths(item, f"{location}[{index}]")


def validate_span(text: str, item: dict[str, Any], expected: str) -> None:
    start = item["char_start_0_based"]
    end = item["char_end_exclusive"]
    if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start or end > len(text):
        raise ValueError("invalid surface span")
    if text[start:end] != expected:
        raise ValueError("surface span does not reproduce its exact matched text")


def validate_row(row: dict[str, Any], expected_olp: str | None) -> tuple[str, dict[str, int]]:
    if row["row_payload_sha256"] != payload(row, "row_payload_sha256"):
        raise ValueError(f"row payload mismatch: {row.get('unit_id')}")
    unit_id = row["unit_id"]
    if row["olp_id"].replace("-", "") != unit_id.split("-U", 1)[0]:
        raise ValueError(f"OLP/unit mismatch: {unit_id}")
    if expected_olp is not None and row["olp_id"] < expected_olp:
        raise ValueError(f"record order regression at {unit_id}")
    semantic = row["semantic_binding"]
    if sha(semantic["semantic_core"].encode("utf-8")) != semantic["semantic_core_sha256"]:
        raise ValueError(f"semantic core hash mismatch: {unit_id}")
    surfaces = row["surface_decision"]["surfaces"]
    for script in ("Latn", "Cyrl", "Arab"):
        surface = surfaces[script]
        raw = surface["text"].encode("utf-8")
        if len(raw) != surface["utf8_bytes"] or sha(raw) != surface["sha256"]:
            raise ValueError(f"surface hash mismatch: {unit_id} {script}")
    latn = surfaces["Latn"]["text"]
    trace = row["register_trace"]
    for item in trace["exact_lexeme_occurrences"]:
        validate_span(latn, item, item["matched_surface"])
        if item["alternatives"]["per_choice_canon_attestation_claimed"]:
            raise ValueError(f"invented lexeme canon credit: {unit_id}")
    for item in trace["exact_morpheme_occurrences"]:
        validate_span(latn, item, item["matched_surface"])
        if item["alternatives"]["per_choice_canon_attestation_claimed"]:
            raise ValueError(f"invented morpheme canon credit: {unit_id}")
    residual_count = 0
    for group in trace["residual_lexical_occurrences"]:
        if not group["uncertainty_is_explicit_and_versioned"] or group["alternatives"] != "not_documented_do_not_infer":
            raise ValueError(f"unmarked residual uncertainty: {unit_id}")
        if group["count"] != len(group["occurrences"]):
            raise ValueError(f"residual count mismatch: {unit_id}")
        for occurrence in group["occurrences"]:
            validate_span(latn, occurrence, group["surface"])
        residual_count += group["count"]
    coverage = trace["coverage"]
    if residual_count != coverage["residual_lexical_occurrences"]:
        raise ValueError(f"residual aggregate mismatch: {unit_id}")
    if coverage["latin_lexical_occurrences"] != coverage["lexical_occurrences_fully_covered_by_exact_register_matches"] + residual_count:
        raise ValueError(f"lexical partition mismatch: {unit_id}")
    formulas = row["surface_decision"]["formula_inventory"]
    for formula in formulas:
        raw = formula["literal"].encode("utf-8")
        if len(raw) != formula["utf8_bytes"] or sha(raw) != formula["sha256"]:
            raise ValueError(f"formula hash mismatch: {unit_id} {formula['token_id']}")
    formula_set_hash = sha(canonical([{"token_id": item["token_id"], "sha256": item["sha256"]} for item in formulas]))
    if formula_set_hash != row["surface_decision"]["formula_inventory_sha256"]:
        raise ValueError(f"formula inventory hash mismatch: {unit_id}")
    authority = row["authority_architecture_and_precedent"]
    if authority["per_choice_six_canon_attestation_or_alternative_dossier_claimed"]:
        raise ValueError(f"invented per-choice closure: {unit_id}")
    if row["uncertainty_and_recoverability"]["final_per_choice_canon_closure_claimed"]:
        raise ValueError(f"invented final canon closure: {unit_id}")
    validate_paths(row)
    return unit_id, {
        "formula_tokens": len(formulas),
        "formula_utf8_bytes": sum(item["utf8_bytes"] for item in formulas),
        "latin_lexical_occurrences": coverage["latin_lexical_occurrences"],
        "latin_lexical_occurrences_fully_covered_by_exact_register_matches": coverage[
            "lexical_occurrences_fully_covered_by_exact_register_matches"
        ],
        "exact_lexeme_match_spans": len(trace["exact_lexeme_occurrences"]),
        "exact_morpheme_match_spans": len(trace["exact_morpheme_occurrences"]),
        "residual_lexical_occurrences_with_explicit_uncertainty": residual_count,
        "base_script_surfaces": 3,
    }


def validate() -> None:
    for required in (BUILDER, SCHEMA, MANIFEST, RECEIPT):
        if not required.is_file():
            raise FileNotFoundError(required)
    schema = json.loads(SCHEMA.read_bytes(), object_pairs_hook=unique_object)
    jsonschema.Draft202012Validator.check_schema(schema)
    schema_validator = jsonschema.Draft202012Validator(schema)
    manifest_raw = MANIFEST.read_bytes()
    if SENSITIVE.search(manifest_raw):
        raise ValueError("sensitive or private-path pattern in shard manifest")
    manifest = json.loads(manifest_raw, object_pairs_hook=unique_object)
    schema_validator.validate(manifest)
    if manifest["document_payload_sha256"] != payload(manifest, "document_payload_sha256"):
        raise ValueError("shard manifest payload hash mismatch")
    validate_paths(manifest)
    receipt_raw = RECEIPT.read_bytes()
    if SENSITIVE.search(receipt_raw):
        raise ValueError("sensitive or private-path pattern in receipt")
    receipt = json.loads(receipt_raw, object_pairs_hook=unique_object)
    schema_validator.validate(receipt)
    if receipt["document_payload_sha256"] != payload(receipt, "document_payload_sha256"):
        raise ValueError("receipt payload hash mismatch")

    if LEGACY_MONOLITH.exists():
        raise ValueError("oversized legacy monolith is still present")
    shard_items = manifest["ordered_shards"]
    shard_paths = [ROOT / item["path"] for item in shard_items]
    expected_shard_paths = {path.resolve() for path in shard_paths}
    actual_shard_paths = {path.resolve() for path in LEDGER_DIR.glob("SURFACE_DECISION_LEDGER.part-*.jsonl")}
    if actual_shard_paths != expected_shard_paths:
        raise ValueError("actual shard filename inventory differs from manifest")

    aggregate_digest = hashlib.sha256()
    aggregate_bytes = 0
    count = 0
    unit_ids: set[str] = set()
    olp_ids: list[str] = []
    totals: dict[str, int] = {
        "formula_tokens": 0,
        "formula_utf8_bytes": 0,
        "latin_lexical_occurrences": 0,
        "latin_lexical_occurrences_fully_covered_by_exact_register_matches": 0,
        "exact_lexeme_match_spans": 0,
        "exact_morpheme_match_spans": 0,
        "residual_lexical_occurrences_with_explicit_uncertainty": 0,
        "base_script_surfaces": 0,
    }
    for expected_index, (shard_item, shard_path) in enumerate(zip(shard_items, shard_paths), 1):
        if shard_item["index"] != expected_index or not shard_path.is_file():
            raise ValueError(f"missing or misordered shard {expected_index}")
        shard_digest = hashlib.sha256()
        shard_bytes = 0
        shard_records = 0
        first_row: dict[str, Any] | None = None
        last_row: dict[str, Any] | None = None
        olps_in_shard: set[str] = set()
        if shard_item["row_start_1_based"] != count + 1:
            raise ValueError(f"noncontiguous row start in shard {expected_index}")
        with shard_path.open("rb") as handle:
            for local_line_number, raw_line in enumerate(handle, 1):
                global_line_number = count + 1
                shard_digest.update(raw_line)
                aggregate_digest.update(raw_line)
                shard_bytes += len(raw_line)
                aggregate_bytes += len(raw_line)
                if SENSITIVE.search(raw_line):
                    raise ValueError(f"sensitive or private-path pattern at aggregate row {global_line_number}")
                logical = raw_line.rstrip(b"\r\n")
                row = json.loads(logical, object_pairs_hook=unique_object)
                if raw_line != canonical(row) + b"\n":
                    raise ValueError(f"noncanonical ledger row {global_line_number}")
                schema_validator.validate(row)
                unit_id, counts = validate_row(row, olp_ids[-1] if olp_ids else None)
                if unit_id in unit_ids:
                    raise ValueError(f"duplicate unit id: {unit_id}")
                unit_ids.add(unit_id)
                olp_ids.append(row["olp_id"])
                olps_in_shard.add(row["olp_id"])
                first_row = row if first_row is None else first_row
                last_row = row
                for key, value in counts.items():
                    totals[key] += value
                count += 1
                shard_records += 1
        if first_row is None or last_row is None:
            raise ValueError(f"empty shard {expected_index}")
        expected_shard_item = {
            "index": expected_index,
            "path": shard_item["path"],
            "row_start_1_based": count - shard_records + 1,
            "row_end_1_based": count,
            "records": shard_records,
            "olp_record_count": len(olps_in_shard),
            "first_olp_id": first_row["olp_id"],
            "last_olp_id": last_row["olp_id"],
            "first_unit_id": first_row["unit_id"],
            "last_unit_id": last_row["unit_id"],
            "bytes": shard_bytes,
            "sha256": shard_digest.hexdigest(),
        }
        if shard_item != expected_shard_item:
            raise ValueError(f"shard manifest binding mismatch: {expected_index}")
    if count != 4343 or len(unit_ids) != 4343:
        raise ValueError("ledger does not contain exactly 4,343 unique units")
    if len(set(olp_ids)) != 529 or sorted(set(olp_ids)) != [f"OLP-{number:04d}" for number in range(114, 643)]:
        raise ValueError("ledger does not contain the exact 529-record range")
    aggregate_identity = {
        "records": count,
        "bytes": aggregate_bytes,
        "sha256": aggregate_digest.hexdigest(),
        "first_olp_id": olp_ids[0],
        "last_olp_id": olp_ids[-1],
        "first_unit_id": shard_items[0]["first_unit_id"],
        "last_unit_id": shard_items[-1]["last_unit_id"],
    }
    if manifest["aggregate_identity"] != aggregate_identity:
        raise ValueError("manifest aggregate identity mismatch")
    expected_output = {
        "ledger_manifest": {
            "path": "provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json",
            "bytes": len(manifest_raw),
            "sha256": sha(manifest_raw),
        },
        "aggregate_identity": aggregate_identity,
        "shard_count": len(shard_items),
        "largest_shard_bytes": max(item["bytes"] for item in shard_items),
        "shard_limit_bytes": manifest["shard_limit_bytes"],
    }
    if receipt["output"] != expected_output:
        raise ValueError("receipt output binding mismatch")
    for key, value in totals.items():
        if receipt["counts"][key] != value:
            raise ValueError(f"receipt aggregate mismatch: {key}")

    builder = load_builder()
    expected_shards, expected_manifest, expected_receipt = builder.build_expected()
    if [(path.resolve(), len(raw), sha(raw)) for path, raw in expected_shards] != [
        (path.resolve(), item["bytes"], item["sha256"]) for path, item in zip(shard_paths, shard_items)
    ]:
        raise ValueError("shards differ from deterministic rebuild")
    if expected_manifest != manifest:
        raise ValueError("shard manifest differs from deterministic rebuild")
    if expected_receipt != receipt:
        raise ValueError("receipt differs from deterministic rebuild")
    print(
        "PASS validate "
        f"records=529 units={count} shards={len(shard_items)} bytes={aggregate_bytes} "
        f"sha256={aggregate_identity['sha256']} "
        f"residuals={totals['residual_lexical_occurrences_with_explicit_uncertainty']}"
    )


if __name__ == "__main__":
    validate()
