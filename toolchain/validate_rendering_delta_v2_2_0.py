#!/usr/bin/env python3
"""Prove that v2.2.0 changes presentation, not the Inter-Turkic corpus.

This validator is intentionally independent of TeX and Git.  It compares the
v2.2.0 release staging tree with the published v2.1.0 tree and its release
manifest, binds every semantic record back to the frozen English Open Logic
checkout, and independently replays the protected formula appendices from all
three script surfaces and their sparse lexical variants.

The emitted JSON is deterministic: it contains no clock time or machine-local
absolute paths.  PASS is possible only when every exact-identity condition in
this module succeeds.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


EXPECTED_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
EXPECTED_RECORDS = 722
EXPECTED_BASE_RECORDS = 642
EXPECTED_EXTENSION_RECORDS = 80
EXPECTED_SEMANTIC_UNITS = 6_443
EXPECTED_BASE_UNITS = 5_276
EXPECTED_EXTENSION_UNITS = 1_167
EXPECTED_FORMULAS = 40_123
EXPECTED_BASE_FORMULAS = 33_441
EXPECTED_EXTENSION_FORMULAS = 6_682
EXPECTED_VARIANT_RECORDS = 22
EXPECTED_SCRIPTS = ("Latn", "Cyrl", "Arab")
EXPECTED_PROFILES = ("IL-Latn-v0.3", "IL-Cyrl-v0.3", "IL-Arab-v0.3")
EXPECTED_CANONS = ("CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG")
FORMULA_HEADINGS = {
    "Latn": "Tam formula qayta-yazım:",
    "Cyrl": "Там формула қайта-йазым:",
    "Arab": "تام فورمۇلا قايتا-يازىم:",
}
BIDI_OPENERS = {"\u2066", "\u2067", "\u2068"}
BIDI_PDI = "\u2069"
SEMANTIC_CRITICAL_PREFIXES = ("catalog/", "corpus/", "register/")
ALLOWED_DELTA_PREFIXES = ("artifacts/", "docs/", "provenance/", "qa/", "toolchain/")
ALLOWED_DELTA_ROOTS = {
    "CITATION.cff",
    "EDITION_METADATA.json",
    "README.md",
    "RELEASE_MANIFEST.json",
    "RELEASE_NOTES.md",
    "SHA256SUMS",
    "ZENODO_DESCRIPTION_BILINGUAL.html",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256_bytes(payload)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def logical_file(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def file_row(path: Path, root: Path) -> dict[str, Any]:
    return {
        "path": logical_file(path, root),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def tree_rows(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or ".git" in path.relative_to(root).parts:
            continue
        rows.append(file_row(path, root))
    return rows


def tree_identity(rows: Iterable[dict[str, Any]]) -> str:
    normalized = [
        {"path": row["path"], "bytes": int(row["bytes"]), "sha256": row["sha256"]}
        for row in sorted(rows, key=lambda item: item["path"])
    ]
    return canonical_sha(normalized)


def strip_controls(value: str) -> str:
    return value.translate({ord(char): None for char in (*BIDI_OPENERS, BIDI_PDI)})


def formula_payloads(text: str, source_name: str) -> list[str]:
    """Extract complete top-level bidi-isolated literals exactly as the builder does."""
    rows: list[str] = []
    index = 0
    while index < len(text):
        if text[index] not in BIDI_OPENERS:
            index += 1
            continue
        start = index + 1
        depth = 1
        index += 1
        while index < len(text) and depth:
            if text[index] in BIDI_OPENERS:
                depth += 1
            elif text[index] == BIDI_PDI:
                depth -= 1
            index += 1
        if depth:
            raise ValueError(f"unclosed formula isolate in {source_name}")
        rows.append(strip_controls(text[start : index - 1]))

    residue = "".join(char for char in text if char not in (*BIDI_OPENERS, BIDI_PDI) and not char.isspace())
    for row in rows:
        compact = "".join(char for char in row if char not in (*BIDI_OPENERS, BIDI_PDI) and not char.isspace())
        residue = residue.replace(compact, "", 1)
    if residue:
        raise ValueError(f"unprotected formula-appendix text remains in {source_name}")
    return rows


def extract_surface_formulas(path: Path, script: str) -> list[str]:
    text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if script == "Arab":
        if not (text.startswith("\u2067") and text.endswith(BIDI_PDI)):
            raise ValueError(f"Arabic surface lacks one outer RTL isolate: {path.name}")
        text = text[1:-1]
    lines = text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        raise ValueError(f"empty surface: {path.name}")
    lines.pop(0)  # generated profile OLP identifier
    indices = [
        index
        for index, line in enumerate(lines)
        if strip_controls(line.strip()) == FORMULA_HEADINGS[script]
    ]
    if len(indices) > 1:
        raise ValueError(f"expected at most one formula appendix heading in {path.name}; found {len(indices)}")
    if not indices:
        return []
    return formula_payloads("\n".join(lines[indices[0] + 1 :]), path.name)


def ordered_formula_sha(literals: list[str]) -> str:
    payload = "\n".join(literals) + ("\n" if literals else "")
    return sha256_bytes(payload.encode("utf-8"))


class Receipt:
    def __init__(self) -> None:
        self.requirements: list[dict[str, Any]] = []

    def require(self, requirement_id: str, condition: bool, evidence: dict[str, Any]) -> None:
        self.requirements.append(
            {
                "id": requirement_id,
                "status": "PASS" if condition else "FAIL",
                "evidence": evidence,
            }
        )

    @property
    def failures(self) -> list[str]:
        return [row["id"] for row in self.requirements if row["status"] != "PASS"]


def mismatch_summary(items: list[str], limit: int = 12) -> dict[str, Any]:
    return {"count": len(items), "sample": items[:limit]}


def authority_validation(
    receipt: Receipt,
    authority_root: Path,
    script_manifest: dict[str, Any],
) -> tuple[list[dict[str, str]], dict[str, dict[str, Any]]]:
    authority_path = authority_root / "control" / "AUTHORITY.json"
    closure_path = authority_root / "control" / "CLOSURE_0722.csv"
    authority = load_json(authority_path)
    with closure_path.open("r", encoding="utf-8-sig", newline="") as stream:
        closure = list(csv.DictReader(stream))

    expected_ids = [f"OLP-{number:04d}" for number in range(1, EXPECTED_RECORDS + 1)]
    identity_errors: list[str] = []
    source_errors: list[str] = []
    for index, row in enumerate(closure, 1):
        expected_id = expected_ids[index - 1] if index <= len(expected_ids) else "OUT-OF-RANGE"
        if row.get("closure_id") != expected_id or row.get("stable_order") != str(index):
            identity_errors.append(f"row {index}: {row.get('closure_id')}/{row.get('stable_order')}")
        if row.get("source_commit") != EXPECTED_COMMIT:
            identity_errors.append(f"{row.get('closure_id')}: source_commit")
        source_file = authority_root / "repo" / row["source_path"]
        if not source_file.is_file():
            source_errors.append(f"{row.get('closure_id')}: missing {row.get('source_path')}")
            continue
        actual_bytes = source_file.stat().st_size
        actual_sha = sha256_file(source_file)
        if actual_bytes != int(row["source_bytes"]) or actual_sha != row["source_sha256"]:
            source_errors.append(f"{row.get('closure_id')}: byte/hash mismatch")

    closure_binding = script_manifest["authority"]["closure"]
    closure_bytes = closure_path.stat().st_size
    closure_sha = sha256_file(closure_path)
    commit_values = sorted({row.get("source_commit", "") for row in closure})
    receipt.require(
        "frozen_authority_commit_and_722_row_closure",
        authority["upstream"]["commit"] == EXPECTED_COMMIT
        and len(closure) == EXPECTED_RECORDS
        and not identity_errors
        and commit_values == [EXPECTED_COMMIT],
        {
            "authority_json_sha256": sha256_file(authority_path),
            "authority_commit": authority["upstream"]["commit"],
            "closure_rows": len(closure),
            "closure_commit_values": commit_values,
            "identity_errors": mismatch_summary(identity_errors),
        },
    )
    receipt.require(
        "frozen_authority_source_bytes_match_closure",
        not source_errors,
        {
            "source_files_checked": len(closure),
            "mismatches": mismatch_summary(source_errors),
            "ordered_source_binding_sha256": canonical_sha(
                [
                    {
                        "olp_id": row["closure_id"],
                        "path": row["source_path"],
                        "bytes": int(row["source_bytes"]),
                        "sha256": row["source_sha256"],
                    }
                    for row in closure
                ]
            ),
        },
    )
    receipt.require(
        "script_manifest_closure_binding_matches_frozen_authority",
        closure_binding.get("bytes") == closure_bytes and closure_binding.get("sha256") == closure_sha,
        {
            "closure_bytes": closure_bytes,
            "closure_sha256": closure_sha,
            "manifest_bytes": closure_binding.get("bytes"),
            "manifest_sha256": closure_binding.get("sha256"),
        },
    )
    return closure, {row["closure_id"]: row for row in closure}


def public_tree_validation(
    receipt: Receipt,
    v02_repo: Path,
    v03_repo: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    release_manifest_path = v02_repo / "RELEASE_MANIFEST.json"
    release_manifest = load_json(release_manifest_path)
    published_rows = release_manifest["entries"]
    published_map = {row["path"]: row for row in published_rows}

    v02_rows = tree_rows(v02_repo)
    v03_rows = tree_rows(v03_repo)
    v02_map = {row["path"]: row for row in v02_rows}
    v03_map = {row["path"]: row for row in v03_rows}

    publication_errors: list[str] = []
    for rel, expected in published_map.items():
        actual = v02_map.get(rel)
        if actual is None:
            publication_errors.append(f"missing:{rel}")
        elif actual["bytes"] != int(expected["bytes"]) or actual["sha256"] != expected["sha256"]:
            publication_errors.append(f"mismatch:{rel}")
    receipt.require(
        "v2_1_0_public_tree_matches_release_manifest",
        release_manifest.get("version") == "2.1.0"
        and release_manifest.get("files") == len(published_rows)
        and not publication_errors,
        {
            "release_manifest_sha256": sha256_file(release_manifest_path),
            "manifest_entries": len(published_rows),
            "manifest_declared_files": release_manifest.get("files"),
            "checked_entries": len(published_map),
            "mismatches": mismatch_summary(publication_errors),
        },
    )

    controlled_expected = {
        rel: row for rel, row in published_map.items() if rel.startswith(SEMANTIC_CRITICAL_PREFIXES)
    }
    controlled_v02 = {
        rel: row for rel, row in v02_map.items() if rel.startswith(SEMANTIC_CRITICAL_PREFIXES)
    }
    controlled_v03 = {
        rel: row for rel, row in v03_map.items() if rel.startswith(SEMANTIC_CRITICAL_PREFIXES)
    }
    controlled_paths = sorted(set(controlled_expected) | set(controlled_v02) | set(controlled_v03))
    controlled_errors: list[str] = []
    for rel in controlled_paths:
        expected = controlled_expected.get(rel)
        old = controlled_v02.get(rel)
        new = controlled_v03.get(rel)
        if expected is None or old is None or new is None:
            controlled_errors.append(f"path-set:{rel}")
            continue
        if not (
            old["bytes"] == int(expected["bytes"]) == new["bytes"]
            and old["sha256"] == expected["sha256"] == new["sha256"]
        ):
            controlled_errors.append(f"identity:{rel}")
    prefix_counts = Counter(rel.split("/", 1)[0] for rel in controlled_expected)
    receipt.require(
        "semantic_critical_public_subtree_is_byte_identical_v2_1_to_v2_2",
        not controlled_errors
        and set(controlled_expected) == set(controlled_v02) == set(controlled_v03),
        {
            "prefixes": list(SEMANTIC_CRITICAL_PREFIXES),
            "files": len(controlled_expected),
            "files_by_prefix": dict(sorted(prefix_counts.items())),
            "v2_1_tree_sha256": tree_identity(controlled_v02.values()),
            "v2_2_tree_sha256": tree_identity(controlled_v03.values()),
            "published_manifest_tree_sha256": tree_identity(controlled_expected.values()),
            "mismatches": mismatch_summary(controlled_errors),
        },
    )

    all_paths = sorted(set(v02_map) | set(v03_map))
    delta_paths = [rel for rel in all_paths if v02_map.get(rel) != v03_map.get(rel)]
    unclassified = [
        rel
        for rel in delta_paths
        if rel not in ALLOWED_DELTA_ROOTS and not rel.startswith(ALLOWED_DELTA_PREFIXES)
    ]
    categories: Counter[str] = Counter()
    for rel in delta_paths:
        if "/" in rel:
            categories[rel.split("/", 1)[0]] += 1
        else:
            categories["root-presentation-metadata"] += 1
    receipt.require(
        "repository_deltas_are_only_rendering_presentation_qa_or_provenance",
        not unclassified and not any(rel.startswith(SEMANTIC_CRITICAL_PREFIXES) for rel in delta_paths),
        {
            "v2_1_files": len(v02_map),
            "v2_2_files": len(v03_map),
            "delta_files": len(delta_paths),
            "delta_categories": dict(sorted(categories.items())),
            "delta_path_set_sha256": canonical_sha(delta_paths),
            "delta_paths": delta_paths if len(delta_paths) <= 200 else delta_paths[:200],
            "delta_paths_truncated": len(delta_paths) > 200,
            "unclassified": mismatch_summary(unclassified),
        },
    )
    return v02_map, v03_map


def manifest_validation(
    receipt: Receipt,
    v02_repo: Path,
    v03_repo: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    names = (
        "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json",
        "OLP-0643-0722.extension.manifest.json",
        "INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json",
    )
    manifest_rows: list[dict[str, Any]] = []
    objects: list[dict[str, Any]] = []
    for name in names:
        old = v02_repo / "corpus" / name
        new = v03_repo / "corpus" / name
        old_bytes = old.read_bytes()
        new_bytes = new.read_bytes()
        manifest_rows.append(
            {
                "path": f"corpus/{name}",
                "bytes": len(new_bytes),
                "v2_1_sha256": sha256_bytes(old_bytes),
                "v2_2_sha256": sha256_bytes(new_bytes),
                "identical": old_bytes == new_bytes,
            }
        )
        objects.append(json.loads(new_bytes.decode("utf-8-sig")))
    receipt.require(
        "v2_2_corpus_manifests_are_exact_v2_1_public_bytes",
        all(row["identical"] for row in manifest_rows),
        {"manifests": manifest_rows},
    )

    base, extension, scripts = objects
    commit_values = sorted(
        set(base["semantic_inventory"]["source_commit_set"])
        | {extension["authority"]["source_commit"], scripts["authority"]["frozen_english_source_commit"]}
    )
    service_canons_ok = (
        tuple(extension["authority"]["service_canons"]) == EXPECTED_CANONS
        and tuple(scripts["authority"]["service_canons"]) == EXPECTED_CANONS
        and extension["authority"]["service_canon_weights"] == [1] * 6
        and scripts["authority"]["service_canon_weights"] == [1] * 6
        and "witness_only" in extension["authority"]["turkish_role"]
        and "witness_only" in scripts["authority"]["turkish_role"]
    )
    counts_ok = (
        base["counts"]["olp_records"] == EXPECTED_BASE_RECORDS
        and base["counts"]["semantic_units"] == EXPECTED_BASE_UNITS
        and extension["counts"]["olp_records"] == EXPECTED_EXTENSION_RECORDS
        and extension["counts"]["semantic_units"] == EXPECTED_EXTENSION_UNITS
        and scripts["counts"]["records"] == EXPECTED_RECORDS
        and scripts["counts"]["formula_replay_literals"] == EXPECTED_FORMULAS
        and tuple(scripts["profile_ids"]) == EXPECTED_PROFILES
    )
    receipt.require(
        "manifest_scope_authority_and_architecture_invariants",
        commit_values == [EXPECTED_COMMIT] and counts_ok and service_canons_ok,
        {
            "source_commit_values": commit_values,
            "base_records": base["counts"]["olp_records"],
            "extension_records": extension["counts"]["olp_records"],
            "total_records": base["counts"]["olp_records"] + extension["counts"]["olp_records"],
            "base_semantic_units": base["counts"]["semantic_units"],
            "extension_semantic_units": extension["counts"]["semantic_units"],
            "total_semantic_units": base["counts"]["semantic_units"] + extension["counts"]["semantic_units"],
            "formula_replay_literals_per_script": scripts["counts"]["formula_replay_literals"],
            "profiles": scripts["profile_ids"],
            "service_canons": scripts["authority"]["service_canons"],
            "service_canon_weights": scripts["authority"]["service_canon_weights"],
            "turkish_role": scripts["authority"]["turkish_role"],
        },
    )
    return base, extension, scripts


def semantic_unit_validation(
    receipt: Receipt,
    v03_repo: Path,
    closure_by_id: dict[str, dict[str, str]],
    base_manifest: dict[str, Any],
    extension_manifest: dict[str, Any],
) -> None:
    semantics = v03_repo / "corpus" / "semantics"
    expected_names = [f"OLP-{number:04d}.units.json" for number in range(1, EXPECTED_RECORDS + 1)]
    actual_names = sorted(path.name for path in semantics.glob("OLP-*.units.json") if path.is_file())
    manifest_rows = {
        row["olp_id"]: row for row in base_manifest["units"]
    } | {
        row["olp_id"]: row for row in extension_manifest["records"]
    }

    errors: list[str] = []
    unit_ids: list[str] = []
    per_record_counts: list[dict[str, Any]] = []
    source_binding_rows: list[dict[str, Any]] = []
    for number, name in enumerate(expected_names, 1):
        olp_id = f"OLP-{number:04d}"
        path = semantics / name
        if not path.is_file():
            errors.append(f"{olp_id}:missing semantic record")
            continue
        obj = load_json(path)
        units = obj.get("units", [])
        manifest_row = manifest_rows.get(olp_id)
        closure = closure_by_id.get(olp_id)
        if obj.get("olp_id") != olp_id or manifest_row is None or closure is None:
            errors.append(f"{olp_id}:identity/manifest/closure binding")
            continue
        expected_count = (
            manifest_row.get("semantic_unit_count")
            if number <= EXPECTED_BASE_RECORDS
            else manifest_row.get("unit_count")
        )
        semantic_ref = manifest_row["semantic_record"]
        actual_sha = sha256_file(path)
        authority = obj.get("authority", {})
        checks = (
            len(units) == expected_count
            and semantic_ref.get("bytes") == path.stat().st_size
            and semantic_ref.get("sha256") == actual_sha
            and authority.get("source_commit") == EXPECTED_COMMIT
            and authority.get("source_path") == closure["source_path"]
            and authority.get("source_sha256") == closure["source_sha256"]
            and int(authority.get("source_bytes", -1)) == int(closure["source_bytes"])
        )
        if not checks:
            errors.append(f"{olp_id}:count/hash/frozen-source binding")
        record_unit_ids = [unit.get("unit_id", "") for unit in units]
        if len(set(record_unit_ids)) != len(record_unit_ids) or any(not item for item in record_unit_ids):
            errors.append(f"{olp_id}:unit IDs")
        unit_ids.extend(record_unit_ids)
        per_record_counts.append({"olp_id": olp_id, "units": len(units)})
        source_binding_rows.append(
            {
                "olp_id": olp_id,
                "source_path": authority.get("source_path"),
                "source_sha256": authority.get("source_sha256"),
                "semantic_record_sha256": actual_sha,
            }
        )

    total_units = sum(row["units"] for row in per_record_counts)
    receipt.require(
        "exact_722_semantic_records_and_6443_unique_units",
        actual_names == expected_names
        and len(manifest_rows) == EXPECTED_RECORDS
        and len(per_record_counts) == EXPECTED_RECORDS
        and total_units == EXPECTED_SEMANTIC_UNITS
        and len(unit_ids) == len(set(unit_ids)) == EXPECTED_SEMANTIC_UNITS
        and not errors,
        {
            "records": len(per_record_counts),
            "semantic_units": total_units,
            "unique_unit_ids": len(set(unit_ids)),
            "first_record": per_record_counts[0] if per_record_counts else None,
            "last_record": per_record_counts[-1] if per_record_counts else None,
            "ordered_unit_id_sha256": canonical_sha(unit_ids),
            "record_count_stream_sha256": canonical_sha(per_record_counts),
            "source_semantic_binding_sha256": canonical_sha(source_binding_rows),
            "mismatches": mismatch_summary(errors),
        },
    )


def surface_formula_validation(
    receipt: Receipt,
    release_root: Path,
    v03_repo: Path,
    script_manifest: dict[str, Any],
    base_manifest: dict[str, Any],
    extension_manifest: dict[str, Any],
) -> dict[str, dict[str, list[str]]]:
    manifest_records = script_manifest["records"]
    expected_ids = [f"OLP-{number:04d}" for number in range(1, EXPECTED_RECORDS + 1)]
    manifest_errors: list[str] = []
    if [row.get("olp_id") for row in manifest_records] != expected_ids:
        manifest_errors.append("record identity/order")

    formulas_by_script: dict[str, dict[str, list[str]]] = {}
    script_evidence: list[dict[str, Any]] = []
    for script in EXPECTED_SCRIPTS:
        inventory_path = release_root / "qa" / f"FORMULA_LITERAL_INVENTORY_{script.upper()}.json"
        inventory = load_json(inventory_path)
        rows = inventory.get("records_inventory", [])
        row_by_id = {row.get("record"): row for row in rows}
        errors: list[str] = []
        extracted: dict[str, list[str]] = {}
        surface_rows: list[dict[str, Any]] = []
        for number, manifest_row in enumerate(manifest_records, 1):
            olp_id = f"OLP-{number:04d}"
            path = v03_repo / "corpus" / "scripts" / script / f"{olp_id}.txt"
            inventory_row = row_by_id.get(olp_id)
            surface_ref = next(
                (
                    ref
                    for ref in manifest_row.get("surfaces", [])
                    if f"/scripts/{script}/" in ref.get("path", "")
                ),
                None,
            )
            if not path.is_file() or inventory_row is None or surface_ref is None:
                errors.append(f"{olp_id}:missing surface/inventory/manifest row")
                continue
            try:
                literals = extract_surface_formulas(path, script)
            except Exception as exc:  # report all formula failures in one deterministic receipt
                errors.append(f"{olp_id}:parse:{type(exc).__name__}:{exc}")
                continue
            actual_sha = sha256_file(path)
            actual_bytes = path.stat().st_size
            ordered_sha = ordered_formula_sha(literals)
            checks = (
                inventory_row.get("script") == script
                and inventory_row.get("surface_sha256") == actual_sha
                and inventory_row.get("count") == len(literals)
                and inventory_row.get("ordered_sha256") == ordered_sha
                and inventory_row.get("literals") == literals
                and surface_ref.get("bytes") == actual_bytes
                and surface_ref.get("sha256") == actual_sha
                and manifest_row.get("formula_replay_literals") == len(literals)
            )
            if not checks:
                errors.append(f"{olp_id}:surface/inventory/manifest identity")
            extracted[olp_id] = literals
            surface_rows.append(
                {
                    "olp_id": olp_id,
                    "bytes": actual_bytes,
                    "sha256": actual_sha,
                    "formula_count": len(literals),
                    "ordered_formula_sha256": ordered_sha,
                }
            )

        all_literals = [literal for olp_id in expected_ids for literal in extracted.get(olp_id, [])]
        formulas_by_script[script] = extracted
        base_count = sum(len(extracted.get(olp_id, [])) for olp_id in expected_ids[:EXPECTED_BASE_RECORDS])
        extension_count = sum(len(extracted.get(olp_id, [])) for olp_id in expected_ids[EXPECTED_BASE_RECORDS:])
        metadata_ok = (
            inventory.get("schema") == "canon-first-interturkic.formula-literal-inventory.v1"
            and inventory.get("script") == script
            and inventory.get("source_commit") == EXPECTED_COMMIT
            and inventory.get("records") == EXPECTED_RECORDS
            and inventory.get("literal_count") == EXPECTED_FORMULAS
            and [row.get("record") for row in rows] == expected_ids
        )
        script_evidence.append(
            {
                "script": script,
                "inventory_sha256": sha256_file(inventory_path),
                "records": len(extracted),
                "surface_set_sha256": canonical_sha(surface_rows),
                "formula_literals": len(all_literals),
                "base_formula_literals": base_count,
                "extension_formula_literals": extension_count,
                "ordered_formula_stream_sha256": ordered_formula_sha(all_literals),
                "inventory_metadata_ok": metadata_ok,
                "mismatches": mismatch_summary(errors),
            }
        )

    cross_script_errors: list[str] = []
    for olp_id in expected_ids:
        latn = formulas_by_script.get("Latn", {}).get(olp_id)
        for script in ("Cyrl", "Arab"):
            if formulas_by_script.get(script, {}).get(olp_id) != latn:
                cross_script_errors.append(f"{olp_id}:{script}")
    evidence_ok = all(
        row["records"] == EXPECTED_RECORDS
        and row["formula_literals"] == EXPECTED_FORMULAS
        and row["base_formula_literals"] == EXPECTED_BASE_FORMULAS
        and row["extension_formula_literals"] == EXPECTED_EXTENSION_FORMULAS
        and row["inventory_metadata_ok"]
        and row["mismatches"]["count"] == 0
        for row in script_evidence
    )
    manifest_formula_counts_ok = (
        base_manifest["formula_preservation"]["source_formula_token_count"] == EXPECTED_BASE_FORMULAS
        and extension_manifest["counts"]["global_formula_replay_literals"] == EXPECTED_EXTENSION_FORMULAS
        and script_manifest["counts"]["formula_replay_literals"] == EXPECTED_FORMULAS
    )
    receipt.require(
        "script_surface_hashes_and_ordered_40123_formula_literals_per_script",
        not manifest_errors and evidence_ok and manifest_formula_counts_ok and not cross_script_errors,
        {
            "scripts": script_evidence,
            "manifest_formula_counts": {
                "base": base_manifest["formula_preservation"]["source_formula_token_count"],
                "extension": extension_manifest["counts"]["global_formula_replay_literals"],
                "total_per_script": script_manifest["counts"]["formula_replay_literals"],
            },
            "manifest_mismatches": mismatch_summary(manifest_errors),
            "cross_script_formula_mismatches": mismatch_summary(cross_script_errors),
        },
    )
    return formulas_by_script


def sparse_variant_validation(
    receipt: Receipt,
    v03_repo: Path,
    script_manifest: dict[str, Any],
    formulas_by_script: dict[str, dict[str, list[str]]],
) -> None:
    manifest_variants = script_manifest["variants"]
    manifest_pairs = [(row.get("variant_id"), row.get("olp_id")) for row in manifest_variants]
    expected_variant_id = "V02-SPARSE-LX.MATHEMATICS"
    errors: list[str] = []
    evidence: list[dict[str, Any]] = []
    script_name_sets: dict[str, list[str]] = {}
    for script in EXPECTED_SCRIPTS:
        root = v03_repo / "corpus" / "variants" / expected_variant_id / script
        names = sorted(path.name for path in root.glob("OLP-*.txt") if path.is_file())
        script_name_sets[script] = names
        checked_rows: list[dict[str, Any]] = []
        for manifest_row in manifest_variants:
            olp_id = manifest_row["olp_id"]
            path = root / f"{olp_id}.txt"
            surface_ref = next(
                (
                    ref
                    for ref in manifest_row.get("surfaces", [])
                    if f"/{script}/" in ref.get("path", "")
                ),
                None,
            )
            if manifest_row.get("variant_id") != expected_variant_id or not path.is_file() or surface_ref is None:
                errors.append(f"{script}/{olp_id}:missing variant/surface reference")
                continue
            try:
                variant_literals = extract_surface_formulas(path, script)
            except Exception as exc:
                errors.append(f"{script}/{olp_id}:parse:{type(exc).__name__}:{exc}")
                continue
            base_literals = formulas_by_script.get(script, {}).get(olp_id)
            actual_sha = sha256_file(path)
            actual_bytes = path.stat().st_size
            if not (
                variant_literals == base_literals
                and manifest_row.get("formula_replay_literals") == len(variant_literals)
                and surface_ref.get("bytes") == actual_bytes
                and surface_ref.get("sha256") == actual_sha
            ):
                errors.append(f"{script}/{olp_id}:formula/hash inequality")
            checked_rows.append(
                {
                    "olp_id": olp_id,
                    "bytes": actual_bytes,
                    "sha256": actual_sha,
                    "formula_count": len(variant_literals),
                    "ordered_formula_sha256": ordered_formula_sha(variant_literals),
                }
            )
        evidence.append(
            {
                "script": script,
                "variant_records": len(names),
                "variant_surface_set_sha256": canonical_sha(checked_rows),
                "formula_literals_checked": sum(row["formula_count"] for row in checked_rows),
            }
        )
    name_sets_equal = all(script_name_sets[script] == script_name_sets["Latn"] for script in EXPECTED_SCRIPTS)
    manifest_identity_ok = (
        len(manifest_pairs) == EXPECTED_VARIANT_RECORDS
        and len(set(manifest_pairs)) == EXPECTED_VARIANT_RECORDS
        and all(variant_id == expected_variant_id for variant_id, _ in manifest_pairs)
    )
    receipt.require(
        "sparse_variant_exact_formula_equality",
        manifest_identity_ok
        and name_sets_equal
        and all(len(names) == EXPECTED_VARIANT_RECORDS for names in script_name_sets.values())
        and not errors,
        {
            "variant_id": expected_variant_id,
            "manifest_records": len(manifest_pairs),
            "scripts": evidence,
            "record_name_set_sha256": canonical_sha(script_name_sets["Latn"]),
            "script_record_sets_equal": name_sets_equal,
            "mismatches": mismatch_summary(errors),
        },
    )


def parse_args() -> argparse.Namespace:
    script_path = Path(__file__).resolve()
    release_root = script_path.parent.parent
    project_root = release_root.parents[2]
    default_v02 = release_root.parent / "canon_first_interturkic_olp0722_v02" / "github_repo"
    default_v03 = release_root / "github_repo"
    default_authority = project_root.parent / "open_logic" / "olp_tr_9620cc7"
    default_output = release_root / "qa" / "RENDERING_DELTA_V2.2.0.json"

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v02-repo", type=Path, default=default_v02)
    parser.add_argument("--v03-repo", type=Path, default=default_v03)
    parser.add_argument("--authority-root", type=Path, default=default_authority)
    parser.add_argument("--output", type=Path, default=default_output)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    script_path = Path(__file__).resolve()
    release_root = script_path.parent.parent
    receipt = Receipt()

    required_inputs = [
        args.v02_repo,
        args.v03_repo,
        args.authority_root / "control" / "AUTHORITY.json",
        args.authority_root / "control" / "CLOSURE_0722.csv",
        args.authority_root / "repo",
    ]
    missing_inputs = [str(path.name) for path in required_inputs if not path.exists()]
    receipt.require(
        "required_bounded_inputs_exist",
        not missing_inputs,
        {"missing_logical_inputs": missing_inputs},
    )

    fatal_error: dict[str, str] | None = None
    if not missing_inputs:
        try:
            public_tree_validation(receipt, args.v02_repo, args.v03_repo)
            base_manifest, extension_manifest, script_manifest = manifest_validation(
                receipt, args.v02_repo, args.v03_repo
            )
            _, closure_by_id = authority_validation(receipt, args.authority_root, script_manifest)
            semantic_unit_validation(
                receipt,
                args.v03_repo,
                closure_by_id,
                base_manifest,
                extension_manifest,
            )
            formulas_by_script = surface_formula_validation(
                receipt,
                release_root,
                args.v03_repo,
                script_manifest,
                base_manifest,
                extension_manifest,
            )
            sparse_variant_validation(receipt, args.v03_repo, script_manifest, formulas_by_script)
        except Exception as exc:
            fatal_error = {"type": type(exc).__name__, "message": str(exc)}
            receipt.require("validator_completed_without_fatal_error", False, fatal_error)

    report = {
        "$schema": "canon-first-interturkic.rendering-delta-qa.v1",
        "release": "v2.2.0",
        "supersedes": "v2.1.0-reader-rendering",
        "status": "PASS" if not receipt.failures else "FAIL",
        "claim": (
            "The v2.2.0 semantic corpus, script surfaces, ordered protected formulas, "
            "and sparse lexical variant are unchanged exact v2.1.0 identities bound to the frozen "
            "English Open Logic authority; repository deltas are confined to rendering, "
            "presentation, QA, and provenance."
        ),
        "expected_invariants": {
            "frozen_english_source_commit": EXPECTED_COMMIT,
            "records": EXPECTED_RECORDS,
            "semantic_units": EXPECTED_SEMANTIC_UNITS,
            "formula_literals_per_script": EXPECTED_FORMULAS,
            "scripts": list(EXPECTED_SCRIPTS),
            "sparse_variant_records_per_script": EXPECTED_VARIANT_RECORDS,
            "service_canons": list(EXPECTED_CANONS),
            "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
        },
        "tool": {
            "path": "toolchain/validate_rendering_delta_v2_2_0.py",
            "sha256": sha256_file(script_path),
            "runtime": f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "uses_git": False,
            "uses_tex": False,
            "uses_network": False,
        },
        "requirements": receipt.requirements,
        "failure_count": len(receipt.failures),
        "failed_requirement_ids": receipt.failures,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    summary = {
        "status": report["status"],
        "failure_count": report["failure_count"],
        "output": args.output.name,
        "output_sha256": sha256_file(args.output),
        "tool_sha256": report["tool"]["sha256"],
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
