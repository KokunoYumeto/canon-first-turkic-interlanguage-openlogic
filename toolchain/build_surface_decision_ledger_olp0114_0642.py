#!/usr/bin/env python3
"""Build the recoverable per-unit decision ledger for OLP-0114..OLP-0642.

The released V01 receipts describe this range only at record level.  This
builder does not manufacture missing deliberations.  It joins the exact
semantic unit, released surfaces, formula inventory, register rows, sparse
variant, precedent binding, and prior receipt.  Any reader-visible Latin
material that cannot be tied to an exact register row is retained as an
explicit residual with partial-history status.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SEMANTICS = ROOT / "corpus" / "semantics"
STRUCTURED = ROOT / "corpus" / "structured-units-v01"
RECEIPTS = ROOT / "corpus" / "receipts-v01"
SCRIPTS = ROOT / "corpus" / "scripts"
VARIANTS = ROOT / "corpus" / "variants" / "V02-SPARSE-LX.MATHEMATICS"
CATALOG = ROOT / "catalog" / "CANON_FIRST_CORPUS_DERIVATION_V01.latn.catalog.jsonl"
LEXICON = ROOT / "register" / "LEXICON.tsv"
MORPHEMES = ROOT / "register" / "MORPHEMES.tsv"
REGISTER_SPEC = ROOT / "register" / "REGISTER_SPEC.md"
SCRIPT_DECISIONS = ROOT / "register" / "SCRIPT_PROFILE_V03_DECISIONS.json"
PRECEDENT_POLICY = ROOT / "register" / "INTERLANGUAGE_PRECEDENT_BINDING_V02.json"
PRECEDENT_ROWS = ROOT / "provenance" / "decisions" / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.jsonl"
ARCHITECTURE = ROOT / "provenance" / "decisions" / "REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json"
OUTPUT_DIR = ROOT / "provenance" / "decisions" / "OLP-0114-0642"
MANIFEST = OUTPUT_DIR / "SURFACE_DECISION_LEDGER.manifest.json"
RECEIPT = OUTPUT_DIR / "SURFACE_DECISION_LEDGER_RECEIPT.json"
SCHEMA = OUTPUT_DIR / "SURFACE_DECISION_LEDGER.schema.json"
VALIDATOR = HERE / "validate_surface_decision_ledger_olp0114_0642.py"
LEGACY_MONOLITH = OUTPUT_DIR / "SURFACE_DECISION_LEDGER.jsonl"
SHARD_LIMIT_BYTES = 30_000_000

SERVICE_CANONS = ["CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG"]
SCRIPTS_IN_ORDER = ("Latn", "Cyrl", "Arab")
LEXICAL = re.compile(r"[^\W\d_]+(?:['\N{RIGHT SINGLE QUOTATION MARK}\N{MODIFIER LETTER TURNED COMMA}][^\W\d_]+)*", re.UNICODE)
SENSITIVE = re.compile(
    rb"(?:[A-Za-z]:[\\/]+Users[\\/]|/Users/|access[_-]?token|authorization\s*[:=]|bearer\s+[A-Za-z0-9._~-]+|jwt=|sig=|x-amz-|New\s+zenodo\s+token)",
    re.IGNORECASE,
)


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def emitted(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def payload(value: dict[str, Any], field: str) -> str:
    return sha(canonical({key: item for key, item in value.items() if key != field}))


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def binding(path: Path, role: str) -> dict[str, Any]:
    raw = path.read_bytes()
    return {"path": rel(path), "role": role, "bytes": len(raw), "sha256": sha(raw)}


def load_json(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f"not a JSON object: {rel(path)}")
    return value, raw


def load_jsonl_index(path: Path, key: str, wanted: set[str] | None = None) -> tuple[dict[str, dict[str, Any]], bytes]:
    raw = path.read_bytes()
    result: dict[str, dict[str, Any]] = {}
    byte_offset = 0
    for line_number, physical in enumerate(raw.splitlines(keepends=True), 1):
        logical = physical.rstrip(b"\r\n")
        if not logical:
            byte_offset += len(physical)
            continue
        value = json.loads(logical)
        identity = value[key]
        if wanted is None or identity in wanted:
            if identity in result:
                raise RuntimeError(f"duplicate {key} in {rel(path)}: {identity}")
            result[identity] = {
                "value": value,
                "line_number": line_number,
                "byte_start": byte_offset,
                "line_bytes": len(logical),
                "line_sha256": sha(logical),
            }
        byte_offset += len(physical)
    return result, raw


def load_tsv(path: Path, id_field: str) -> tuple[dict[str, dict[str, Any]], bytes]:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    physical = text.splitlines()
    if not physical or len(physical) != len(rows) + 1:
        raise RuntimeError(f"unexpected multiline TSV topology: {rel(path)}")
    result: dict[str, dict[str, Any]] = {}
    for line_number, (row, raw_line) in enumerate(zip(rows, physical[1:]), 2):
        identity = row[id_field]
        if identity in result:
            raise RuntimeError(f"duplicate {id_field}: {identity}")
        result[identity] = {
            "row": row,
            "line_number": line_number,
            "line_utf8_bytes": len(raw_line.encode("utf-8")),
            "line_sha256": sha(raw_line.encode("utf-8")),
            "row_canonical_sha256": sha(canonical(row)),
        }
    return result, raw


def numbered_surfaces(path: Path, expected: int) -> tuple[dict[int, dict[str, Any]], bytes]:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    result: dict[int, dict[str, Any]] = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        match = re.fullmatch(r"(\d+)\. (.*)", line)
        if not match:
            continue
        number = int(match.group(1))
        surface = match.group(2)
        if number in result:
            raise RuntimeError(f"duplicate numbered surface in {rel(path)}: {number}")
        surface_raw = surface.encode("utf-8")
        result[number] = {
            "text": surface,
            "utf8_bytes": len(surface_raw),
            "sha256": sha(surface_raw),
            "record_line_number": line_number,
        }
    if list(result) != list(range(1, expected + 1)):
        raise RuntimeError(f"numbered surface topology mismatch: {rel(path)}")
    return result, raw


def exact_formula_inventory(unit: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for segment_index, segment in enumerate(unit.get("segments", [])):
        for token_index, token in enumerate(segment.get("tokens", [])):
            if token.get("role") != "ordered_source_math_segment":
                continue
            literal = token["literal"]
            raw = literal.encode("utf-8")
            found.append({
                "token_id": token["token_id"],
                "role": token["role"],
                "literal": literal,
                "utf8_bytes": len(raw),
                "sha256": sha(raw),
                "semantic_json_pointer": f"/segments/{segment_index}/tokens/{token_index}",
            })
    return found


def source_text_bindings(unit: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for segment_index, segment in enumerate(unit.get("segments", [])):
        for token_index, token in enumerate(segment.get("tokens", [])):
            if token.get("role") != "ordered_reader_bearing_source_block":
                continue
            literal = token["literal"]
            raw = literal.encode("utf-8")
            found.append({
                "token_id": token["token_id"],
                "source_lines": token.get("features", {}).get("source_lines"),
                "utf8_bytes": len(raw),
                "sha256": sha(raw),
                "semantic_json_pointer": f"/segments/{segment_index}/tokens/{token_index}",
                "literal_is_recoverable_from_bound_semantic_record": True,
            })
    return found


def boundary_pattern(surface: str) -> re.Pattern[str]:
    before = r"(?<!\w)" if surface and (surface[0].isalnum() or surface[0] == "_") else ""
    after = r"(?!\w)" if surface and (surface[-1].isalnum() or surface[-1] == "_") else ""
    return re.compile(before + re.escape(surface) + after, re.IGNORECASE | re.UNICODE)


def nonoverlapping(matches: Iterable[tuple[int, int, str, str]]) -> list[tuple[int, int, str, str]]:
    selected: list[tuple[int, int, str, str]] = []
    for item in sorted(matches, key=lambda value: (value[0], -(value[1] - value[0]), value[2], value[3])):
        start, end, _, _ = item
        if any(start < prior_end and end > prior_start for prior_start, prior_end, _, _ in selected):
            continue
        selected.append(item)
    return sorted(selected)


def lexeme_matches(text: str, dependency_ids: list[str], lexemes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for lexeme_id in dependency_ids:
        source = lexemes[lexeme_id]
        row = source["row"]
        full = row["latn"]
        candidates = [(full, "full_registered_surface")]
        if "·" in full:
            candidates.extend((item, "registered_cue_component") for item in full.split("·") if item)
        candidates = sorted(set(candidates), key=lambda item: (-len(item[0]), item[0], item[1]))
        raw_matches: list[tuple[int, int, str, str]] = []
        for candidate, match_kind in candidates:
            for match in boundary_pattern(candidate).finditer(text):
                raw_matches.append((match.start(), match.end(), candidate, match_kind))
        for start, end, registered, match_kind in nonoverlapping(raw_matches):
            cue_components = [item for item in full.split("·") if item]
            result.append({
                "lexeme_id": lexeme_id,
                "concept_id": row["concept_id"],
                "part_of_speech": row["pos"],
                "matched_surface": text[start:end],
                "registered_latn_surface": full,
                "match_kind": match_kind,
                "char_start_0_based": start,
                "char_end_exclusive": end,
                "selection_status": row["selection_status"],
                "selection_rationale": row["note"],
                "evidence_binding": {
                    "path": rel(LEXICON),
                    "line_number": source["line_number"],
                    "line_utf8_bytes": source["line_utf8_bytes"],
                    "line_sha256": source["line_sha256"],
                    "row_canonical_sha256": source["row_canonical_sha256"],
                },
                "alternatives": {
                    "registered_cue_components": cue_components,
                    "cue_components_are_copresent_not_ranked_rejections": len(cue_components) > 1,
                    "rejected_candidate_dossier": None,
                    "per_choice_canon_attestation_claimed": False,
                },
            })
    return sorted(result, key=lambda item: (item["char_start_0_based"], item["char_end_exclusive"], item["lexeme_id"]))


def morpheme_matches(text: str, dependency_ids: list[str], morphemes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for morpheme_id in dependency_ids:
        source = morphemes[morpheme_id]
        row = source["row"]
        for match in boundary_pattern(row["latn"]).finditer(text):
            result.append({
                "morpheme_id": morpheme_id,
                "feature": row["feature"],
                "attachment": row["attachment"],
                "matched_surface": text[match.start():match.end()],
                "registered_latn_surface": row["latn"],
                "char_start_0_based": match.start(),
                "char_end_exclusive": match.end(),
                "selection_status": row["selection_status"],
                "selection_rationale": row["note"],
                "evidence_binding": {
                    "path": rel(MORPHEMES),
                    "line_number": source["line_number"],
                    "line_utf8_bytes": source["line_utf8_bytes"],
                    "line_sha256": source["line_sha256"],
                    "row_canonical_sha256": source["row_canonical_sha256"],
                },
                "alternatives": {
                    "rejected_candidate_dossier": None,
                    "per_choice_canon_attestation_claimed": False,
                },
            })
    return sorted(result, key=lambda item: (item["char_start_0_based"], item["char_end_exclusive"], item["morpheme_id"]))


def residual_inventory(text: str, occupied: list[tuple[int, int]]) -> tuple[list[dict[str, Any]], int, int]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    lexical_total = 0
    matched_total = 0
    for token in LEXICAL.finditer(text):
        lexical_total += 1
        start, end = token.span()
        covered = all(any(pos >= left and pos < right for left, right in occupied) for pos in range(start, end))
        if covered:
            matched_total += 1
            continue
        value = token.group(0)
        partial = any(start < right and end > left for left, right in occupied)
        groups[(value, value.casefold())].append({
            "char_start_0_based": start,
            "char_end_exclusive": end,
            "partially_overlaps_a_registry_match": partial,
        })
    result: list[dict[str, Any]] = []
    for (surface, normalized), occurrences in sorted(groups.items(), key=lambda item: (item[0][1], item[0][0])):
        result.append({
            "surface": surface,
            "unicode_casefold": normalized,
            "count": len(occurrences),
            "occurrences": occurrences,
            "status": "EXACT_RELEASED_SURFACE_ITEM_LEVEL_SELECTION_HISTORY_NOT_RECOVERABLE",
            "rationale": "No exact registered Latin lexeme or morpheme surface covers this lexical occurrence. The released wording and its semantic context are exact, but the durable inputs do not support an item-level six-canon rationale or a rejected-alternatives history for this occurrence.",
            "alternatives": "not_documented_do_not_infer",
            "uncertainty_is_explicit_and_versioned": True,
        })
    return result, lexical_total, matched_total


def register_row_context(ids: list[str], table: dict[str, dict[str, Any]], id_field: str, path: Path) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for identity in ids:
        source = table[identity]
        result.append({
            id_field: identity,
            "line_number": source["line_number"],
            "line_sha256": source["line_sha256"],
            "row_canonical_sha256": source["row_canonical_sha256"],
            "path": rel(path),
        })
    return result


def profile_surface(
    script: str,
    path: Path,
    record_raw: bytes,
    item: dict[str, Any],
    prior_structured_binding: dict[str, Any],
) -> dict[str, Any]:
    current_hash = sha(record_raw)
    return {
        "profile": script,
        "profile_is_not_a_separate_language_or_semantic_choice": True,
        "record_binding": {"path": rel(path), "bytes": len(record_raw), "sha256": current_hash},
        "prior_structured_record_binding": {
            "bytes": prior_structured_binding["bytes"],
            "sha256": prior_structured_binding["sha256"],
            "matches_current_file": prior_structured_binding["bytes"] == len(record_raw)
            and prior_structured_binding["sha256"] == current_hash,
        },
        **item,
    }


def build_expected() -> tuple[list[tuple[Path, bytes]], dict[str, Any], dict[str, Any]]:
    wanted_ids = {f"OLP{number:04d}-U{unit:02d}" for number in range(114, 643) for unit in range(1, 1000)}
    catalog_index, catalog_raw = load_jsonl_index(CATALOG, "unit_id")
    precedent_index, precedent_rows_raw = load_jsonl_index(PRECEDENT_ROWS, "unit_id", wanted_ids)
    lexemes, lexicon_raw = load_tsv(LEXICON, "lexeme_id")
    morphemes, morphemes_raw = load_tsv(MORPHEMES, "morpheme_id")
    architecture, architecture_raw = load_json(ARCHITECTURE)
    precedent_policy, precedent_policy_raw = load_json(PRECEDENT_POLICY)

    selected_architecture = architecture["selected_architecture"]
    if selected_architecture["hypothesis_id"] != "H4_SPARSE_ADAPTIVE_VARIANTS":
        raise RuntimeError("unexpected selected register architecture")
    if precedent_policy.get("binding_id") != "INTERTURKIC-PRECEDENT-BINDING-V02":
        raise RuntimeError("unexpected precedent policy")

    rows: list[dict[str, Any]] = []
    record_inventory: list[dict[str, Any]] = []
    total_lexeme_matches = total_morpheme_matches = total_residuals = 0
    total_formulas = total_formula_bytes = total_lexical = total_registry_covered_lexical = 0
    variant_records = variant_changed_units = 0
    prior_base_profile_binding_mismatches = prior_variant_profile_binding_mismatches = 0

    for number in range(114, 643):
        olp_id = f"OLP-{number:04d}"
        semantic_path = SEMANTICS / f"{olp_id}.units.json"
        structured_path = STRUCTURED / f"{olp_id}.json"
        receipt_path = RECEIPTS / f"{olp_id}.receipt.json"
        semantic, semantic_raw = load_json(semantic_path)
        structured, structured_raw = load_json(structured_path)
        receipt, receipt_raw = load_json(receipt_path)
        if semantic.get("olp_id") != olp_id or structured.get("olp_id") != olp_id or receipt.get("olp_id") != olp_id:
            raise RuntimeError(f"record identity mismatch: {olp_id}")
        semantic_units = semantic.get("units", [])
        derived_units = structured.get("semantic_units", [])
        if not semantic_units or [item["unit_id"] for item in semantic_units] != [item["unit_id"] for item in derived_units]:
            raise RuntimeError(f"semantic/derived topology mismatch: {olp_id}")

        script_maps: dict[str, dict[int, dict[str, Any]]] = {}
        script_raws: dict[str, bytes] = {}
        script_paths: dict[str, Path] = {}
        script_prior_bindings: dict[str, dict[str, Any]] = {}
        for script in SCRIPTS_IN_ORDER:
            script_path = SCRIPTS / script / f"{olp_id}.txt"
            script_map, script_raw = numbered_surfaces(script_path, len(semantic_units))
            script_maps[script] = script_map
            script_raws[script] = script_raw
            script_paths[script] = script_path
            expected_profile = structured["profile_surfaces"][script]
            script_prior_bindings[script] = expected_profile
            if expected_profile["bytes"] != len(script_raw) or expected_profile["sha256"] != sha(script_raw):
                prior_base_profile_binding_mismatches += 1

        variant_maps: dict[str, dict[int, dict[str, Any]]] = {}
        variant_raws: dict[str, bytes] = {}
        variant_prior_bindings: dict[str, dict[str, Any]] = {}
        sparse = structured["sparse_variant"]
        if sparse["applicable"]:
            variant_records += 1
            for script in SCRIPTS_IN_ORDER:
                variant_path = VARIANTS / script / f"{olp_id}.txt"
                variant_map, variant_raw = numbered_surfaces(variant_path, len(semantic_units))
                variant_maps[script] = variant_map
                variant_raws[script] = variant_raw
                overlay = next(item for item in sparse["overlays"] if item["profile_id"] == f"IL-{script}-v0.2")
                variant_prior_bindings[script] = overlay
                if overlay["bytes"] != len(variant_raw) or overlay["sha256"] != sha(variant_raw):
                    prior_variant_profile_binding_mismatches += 1

        lexeme_dependency_ids = structured["register_dependencies"]["lexeme_row_ids"]
        morpheme_dependency_ids = structured["register_dependencies"]["morpheme_row_ids"]
        if any(identity not in lexemes for identity in lexeme_dependency_ids):
            raise RuntimeError(f"unknown lexeme dependency: {olp_id}")
        if any(identity not in morphemes for identity in morpheme_dependency_ids):
            raise RuntimeError(f"unknown morpheme dependency: {olp_id}")

        record_inventory.append({
            "olp_id": olp_id,
            "semantic_record": {"path": rel(semantic_path), "bytes": len(semantic_raw), "sha256": sha(semantic_raw)},
            "structured_record": {"path": rel(structured_path), "bytes": len(structured_raw), "sha256": sha(structured_raw)},
            "prior_receipt": {"path": rel(receipt_path), "bytes": len(receipt_raw), "sha256": sha(receipt_raw)},
            "unit_count": len(semantic_units),
        })

        for unit_index, (unit, derived) in enumerate(zip(semantic_units, derived_units)):
            unit_id = unit["unit_id"]
            catalog_item = catalog_index.get(unit_id)
            precedent_item = precedent_index.get(unit_id)
            if catalog_item is None or precedent_item is None:
                raise RuntimeError(f"missing catalog or precedent binding: {unit_id}")
            catalog_row = catalog_item["value"]
            precedent_row = precedent_item["value"]
            if catalog_row["olp_id"] != olp_id or precedent_row["olp_id"] != olp_id:
                raise RuntimeError(f"cross-record unit binding: {unit_id}")
            latn = script_maps["Latn"][unit_index + 1]["text"]
            if latn != catalog_row["latn_prose"] or latn != derived["latn_prose"]:
                raise RuntimeError(f"Latin surface divergence: {unit_id}")
            formulas = exact_formula_inventory(unit)
            normalized_derived_formulas = [
                {key: item[key] for key in ("token_id", "role", "literal", "utf8_bytes", "sha256")}
                for item in formulas
            ]
            if normalized_derived_formulas != [
                {key: item[key] for key in ("token_id", "role", "literal", "utf8_bytes", "sha256")}
                for item in derived["formula_inventory"]
            ]:
                raise RuntimeError(f"formula inventory divergence: {unit_id}")
            for script in SCRIPTS_IN_ORDER:
                text = script_raws[script].decode("utf-8")
                if any(formula["literal"] not in text for formula in formulas):
                    raise RuntimeError(f"formula replay absent from {script} record: {unit_id}")

            exact_lexemes = lexeme_matches(latn, lexeme_dependency_ids, lexemes)
            exact_morphemes = morpheme_matches(latn, morpheme_dependency_ids, morphemes)
            occupied = [
                (item["char_start_0_based"], item["char_end_exclusive"])
                for item in exact_lexemes + exact_morphemes
            ]
            residuals, lexical_count, covered_lexical_count = residual_inventory(latn, occupied)
            residual_count = sum(item["count"] for item in residuals)

            surfaces = {
                script: profile_surface(
                    script,
                    script_paths[script],
                    script_raws[script],
                    script_maps[script][unit_index + 1],
                    script_prior_bindings[script],
                )
                for script in SCRIPTS_IN_ORDER
            }
            sparse_variant: dict[str, Any] | None = None
            if sparse["applicable"]:
                variant_surfaces: dict[str, Any] = {}
                changed = False
                for script in SCRIPTS_IN_ORDER:
                    variant_path = VARIANTS / script / f"{olp_id}.txt"
                    item = variant_maps[script][unit_index + 1]
                    script_changed = item["text"] != surfaces[script]["text"]
                    changed = changed or script_changed
                    variant_surfaces[script] = {
                        **profile_surface(
                            script,
                            variant_path,
                            variant_raws[script],
                            item,
                            variant_prior_bindings[script],
                        ),
                        "differs_from_base_surface": script_changed,
                    }
                variant_changed_units += int(changed)
                sparse_variant = {
                    "variant_id": sparse["variant_id"],
                    "subject_identifier": sparse["subject_identifier"],
                    "base_form": sparse["base_form"],
                    "variant_form": sparse["variant_form"],
                    "reversible": sparse["reversible"],
                    "changes_this_unit": changed,
                    "surfaces": variant_surfaces,
                }

            source_blocks = source_text_bindings(unit)
            semantic_core = unit["semantic_core"]
            prior_choice = receipt["choice_receipt"]
            row: dict[str, Any] = {
                "$schema": "SURFACE_DECISION_LEDGER.schema.json",
                "schema_version": "olp0114-0642-surface-decision-ledger-row-v1",
                "olp_id": olp_id,
                "unit_id": unit_id,
                "decision_scope": "recoverable_reader_visible_surface_and_derivation_facts",
                "semantic_binding": {
                    "record": {"path": rel(semantic_path), "bytes": len(semantic_raw), "sha256": sha(semantic_raw)},
                    "json_pointer": f"/units/{unit_index}",
                    "unit_canonical_sha256": sha(canonical(unit)),
                    "source_locator": unit["source_locator"],
                    "discourse_role": unit["discourse_role"],
                    "concepts": unit["concepts"],
                    "semantic_core": semantic_core,
                    "semantic_core_sha256": sha(semantic_core.encode("utf-8")),
                    "reader_bearing_source_blocks": source_blocks,
                    "frozen_english_is_sole_semantic_authority": True,
                },
                "surface_decision": {
                    "motivation": "Render this exact frozen semantic unit as the exact released shared-register line, preserve the source formula inventory byte-for-byte, and keep morphology visible. Exact register-row matches are credited below; other wording remains exact released text but is explicitly denied invented item-level canon closure.",
                    "status": "AUDITED_EXACT_SURFACE_WITH_PARTIAL_ITEM_LEVEL_HISTORY",
                    "surfaces": surfaces,
                    "sparse_mathematics_variant": sparse_variant,
                    "formula_inventory": formulas,
                    "formula_inventory_sha256": sha(canonical([{"token_id": item["token_id"], "sha256": item["sha256"]} for item in formulas])),
                    "formulas_are_source_replay_not_translated_lexical_choices": True,
                },
                "register_trace": {
                    "analysis_script": "Latn",
                    "other_scripts_are_deterministic_profiles_not_new_linguistic_decisions": True,
                    "exact_lexeme_occurrences": exact_lexemes,
                    "exact_morpheme_occurrences": exact_morphemes,
                    "residual_lexical_occurrences": residuals,
                    "coverage": {
                        "latin_lexical_occurrences": lexical_count,
                        "lexical_occurrences_fully_covered_by_exact_register_matches": covered_lexical_count,
                        "residual_lexical_occurrences": residual_count,
                        "exact_lexeme_match_spans": len(exact_lexemes),
                        "exact_morpheme_match_spans": len(exact_morphemes),
                        "all_residuals_have_explicit_uncertainty": True,
                    },
                    "record_level_dependency_context": {
                        "scope_warning": "These are record-level mechanical dependencies, not proof that every row occurs in this unit and not independent selection authority.",
                        "lexeme_rows": register_row_context(lexeme_dependency_ids, lexemes, "lexeme_id", LEXICON),
                        "morpheme_rows": register_row_context(morpheme_dependency_ids, morphemes, "morpheme_id", MORPHEMES),
                    },
                },
                "catalog_binding": {
                    "path": rel(CATALOG),
                    "file_bytes": len(catalog_raw),
                    "file_sha256": sha(catalog_raw),
                    "line_number": catalog_item["line_number"],
                    "byte_start": catalog_item["byte_start"],
                    "line_bytes": catalog_item["line_bytes"],
                    "line_sha256": catalog_item["line_sha256"],
                    "row_payload_sha256": catalog_row["row_payload_sha256"],
                },
                "prior_receipt_boundary": {
                    "path": rel(receipt_path),
                    "bytes": len(receipt_raw),
                    "sha256": sha(receipt_raw),
                    "decision_state": prior_choice["decision_state"],
                    "generic_motivation": prior_choice["motivation"],
                    "recorded_uncertainty": prior_choice["uncertainty"],
                    "global_ledger_scope_covered": prior_choice["global_ledger_scope_covered"],
                    "source_body_overlay_bound": prior_choice["source_body_overlay_bound"],
                    "final_canon_closure_claimed": prior_choice["final_canon_closure_claimed"],
                    "this_ledger_is_additive_and_does_not_rewrite_prior_bytes": True,
                },
                "authority_architecture_and_precedent": {
                    "service_canons": SERVICE_CANONS,
                    "service_canon_weights": [1, 1, 1, 1, 1, 1],
                    "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
                    "selected_architecture": {
                        "hypothesis_id": selected_architecture["hypothesis_id"],
                        "semantic_core_count": selected_architecture["semantic_core_count"],
                        "linguistic_register_count": selected_architecture["linguistic_register_count"],
                        "script_profile_count": selected_architecture["script_profile_count"],
                        "reversible": selected_architecture["reversible"],
                        "architecture_credit": selected_architecture["architecture_credit"],
                    },
                    "precedent_unit_binding": {
                        "path": rel(PRECEDENT_ROWS),
                        "file_bytes": len(precedent_rows_raw),
                        "file_sha256": sha(precedent_rows_raw),
                        "line_number": precedent_item["line_number"],
                        "line_sha256": precedent_item["line_sha256"],
                        "row_payload_sha256": precedent_row["row_payload_sha256"],
                        "finding_ids": precedent_row["precedent_application"]["finding_ids"],
                        "application": precedent_row["precedent_application"]["application"],
                        "exact_unit_wording_supplied_by_precedent": precedent_row["precedent_application"]["exact_unit_wording_supplied_by_precedent"],
                    },
                    "per_choice_six_canon_attestation_or_alternative_dossier_claimed": False,
                    "human_evidence_used_or_required": False,
                },
                "uncertainty_and_recoverability": {
                    "exactly_recoverable": [
                        "semantic identity, locator, role, concepts, and semantic core",
                        "released Latin, Cyrillic, and Arabic per-unit surfaces and hashes",
                        "source formula literals and hashes",
                        "exact surface matches to frozen register rows and their stored notes",
                        "record dependencies, generic receipt state, architecture, and precedent binding",
                    ],
                    "not_recoverable_from_durable_inputs": [
                        "an item-level six-canon attestation for every surface word",
                        "a rejected-alternatives dossier for every surface word",
                        "undocumented internal deliberation that preceded the released wording",
                    ],
                    "final_per_choice_canon_closure_claimed": False,
                    "unknown_evidence_is_nonblocking": True,
                    "revision_rule": "When exact new evidence changes a registered item, make a reversible successor and regenerate only the affected dependency closure; never silently rewrite this ledger.",
                },
                "regeneration_and_rollback": {
                    "builder": rel(Path(__file__)),
                    "rebuild_command": "python toolchain/build_surface_decision_ledger_olp0114_0642.py build",
                    "validator": "toolchain/validate_surface_decision_ledger_olp0114_0642.py",
                    "rollback_scope": "single semantic unit or exact register dependency closure",
                    "preserve_on_rollback": ["unit_id", "frozen semantic unit bytes", "formula literal bytes", "prior published versions"],
                    "reversible": True,
                },
            }
            row["row_payload_sha256"] = payload(row, "row_payload_sha256")
            rows.append(row)
            total_lexeme_matches += len(exact_lexemes)
            total_morpheme_matches += len(exact_morphemes)
            total_residuals += residual_count
            total_formulas += len(formulas)
            total_formula_bytes += sum(item["utf8_bytes"] for item in formulas)
            total_lexical += lexical_count
            total_registry_covered_lexical += covered_lexical_count

    expected_olps = [f"OLP-{number:04d}" for number in range(114, 643)]
    if sorted({row["olp_id"] for row in rows}) != expected_olps or len(record_inventory) != 529:
        raise RuntimeError("record coverage is not exact OLP-0114..OLP-0642")
    if len(rows) != 4343 or len({row["unit_id"] for row in rows}) != 4343:
        raise RuntimeError("unit coverage is not exactly 4,343 unique units")

    shards: list[tuple[Path, bytes]] = []
    shard_rows: list[dict[str, Any]] = []
    shard_parts: list[bytes] = []
    aggregate_digest = hashlib.sha256()
    aggregate_bytes = 0
    row_cursor = 0

    def close_shard() -> None:
        nonlocal row_cursor
        if not shard_parts:
            return
        shard_number = len(shards) + 1
        path = OUTPUT_DIR / f"SURFACE_DECISION_LEDGER.part-{shard_number:04d}.jsonl"
        raw = b"".join(shard_parts)
        first_row = shard_rows[0]
        last_row = shard_rows[-1]
        start = row_cursor + 1
        end = row_cursor + len(shard_rows)
        olps = {item["olp_id"] for item in shard_rows}
        shards.append((path, raw))
        shard_inventory.append({
            "index": shard_number,
            "path": rel(path),
            "row_start_1_based": start,
            "row_end_1_based": end,
            "records": len(shard_rows),
            "olp_record_count": len(olps),
            "first_olp_id": first_row["olp_id"],
            "last_olp_id": last_row["olp_id"],
            "first_unit_id": first_row["unit_id"],
            "last_unit_id": last_row["unit_id"],
            "bytes": len(raw),
            "sha256": sha(raw),
        })
        row_cursor = end
        shard_rows.clear()
        shard_parts.clear()

    shard_inventory: list[dict[str, Any]] = []
    for row in rows:
        line = canonical(row) + b"\n"
        if len(line) > SHARD_LIMIT_BYTES:
            raise RuntimeError(f"single row exceeds shard limit: {row['unit_id']}")
        if shard_parts and sum(len(item) for item in shard_parts) + len(line) > SHARD_LIMIT_BYTES:
            close_shard()
        if SENSITIVE.search(line):
            raise RuntimeError(f"sensitive or private-path pattern in generated row: {row['unit_id']}")
        shard_parts.append(line)
        shard_rows.append(row)
        aggregate_digest.update(line)
        aggregate_bytes += len(line)
    close_shard()
    if row_cursor != len(rows) or not shards or max(len(raw) for _, raw in shards) > SHARD_LIMIT_BYTES:
        raise RuntimeError("shard construction failed its exact coverage or size contract")

    ledger_manifest: dict[str, Any] = {
        "$schema": "SURFACE_DECISION_LEDGER.schema.json#/$defs/shardManifest",
        "schema_version": "olp0114-0642-surface-decision-ledger-shard-manifest-v1",
        "canonical_stream_definition": "ordered byte concatenation of every listed shard, with each row encoded as canonical JSON plus LF",
        "shard_limit_bytes": SHARD_LIMIT_BYTES,
        "aggregate_identity": {
            "records": len(rows),
            "bytes": aggregate_bytes,
            "sha256": aggregate_digest.hexdigest(),
            "first_olp_id": rows[0]["olp_id"],
            "last_olp_id": rows[-1]["olp_id"],
            "first_unit_id": rows[0]["unit_id"],
            "last_unit_id": rows[-1]["unit_id"],
        },
        "ordered_shards": shard_inventory,
    }
    ledger_manifest["document_payload_sha256"] = payload(ledger_manifest, "document_payload_sha256")
    ledger_manifest_raw = emitted(ledger_manifest)
    if SENSITIVE.search(ledger_manifest_raw):
        raise RuntimeError("sensitive or private-path pattern in generated shard manifest")

    receipt: dict[str, Any] = {
        "$schema": "SURFACE_DECISION_LEDGER.schema.json#/$defs/receipt",
        "schema_version": "olp0114-0642-surface-decision-ledger-receipt-v1",
        "scope": {
            "first_record": "OLP-0114",
            "last_record": "OLP-0642",
            "olp_records": 529,
            "semantic_units": len(rows),
            "expected_semantic_units": 4343,
        },
        "claim_boundary": "This supplement makes every recoverable reader-visible decision in OLP-0114..0642 traceable. It proves exact semantic, surface, formula, roster-match, architecture, and precedent bindings. It explicitly does not claim item-level canon closure or reconstructed rejected alternatives where the durable inputs do not contain them.",
        "authority_policy": {
            "frozen_english_is_sole_semantic_authority": True,
            "service_canons": SERVICE_CANONS,
            "service_canon_weights": [1, 1, 1, 1, 1, 1],
            "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
            "precedent_role": "method_style_and_adverse_evidence_only_never_unit_wording_authority",
            "human_evidence_used_or_required": False,
            "unknown_evidence_is_nonblocking": True,
        },
        "counts": {
            "formula_tokens": total_formulas,
            "formula_utf8_bytes": total_formula_bytes,
            "latin_lexical_occurrences": total_lexical,
            "latin_lexical_occurrences_fully_covered_by_exact_register_matches": total_registry_covered_lexical,
            "exact_lexeme_match_spans": total_lexeme_matches,
            "exact_morpheme_match_spans": total_morpheme_matches,
            "residual_lexical_occurrences_with_explicit_uncertainty": total_residuals,
            "sparse_variant_records": variant_records,
            "sparse_variant_changed_units": variant_changed_units,
            "base_script_surfaces": len(rows) * 3,
            "prior_structured_base_profile_record_binding_mismatches": prior_base_profile_binding_mismatches,
            "prior_structured_variant_profile_record_binding_mismatches": prior_variant_profile_binding_mismatches,
        },
        "inputs": {
            "catalog": binding(CATALOG, "exact per-unit released Latin catalog"),
            "lexicon": binding(LEXICON, "frozen register lexeme roster and stored rationale notes"),
            "morphemes": binding(MORPHEMES, "frozen visible morphology roster and stored rationale notes"),
            "register_spec": binding(REGISTER_SPEC, "controlled register invariants"),
            "script_decisions": binding(SCRIPT_DECISIONS, "script projection decisions"),
            "architecture": {"path": rel(ARCHITECTURE), "bytes": len(architecture_raw), "sha256": sha(architecture_raw)},
            "precedent_policy": {"path": rel(PRECEDENT_POLICY), "bytes": len(precedent_policy_raw), "sha256": sha(precedent_policy_raw)},
            "precedent_unit_bindings": {"path": rel(PRECEDENT_ROWS), "bytes": len(precedent_rows_raw), "sha256": sha(precedent_rows_raw)},
            "ledger_schema": binding(SCHEMA, "row and aggregate receipt schema"),
            "builder": binding(Path(__file__), "deterministic ledger builder"),
            "validator": binding(VALIDATOR, "strict schema, hash, topology, privacy, and rebuild validator"),
            "record_inventory_count": len(record_inventory),
            "record_inventory_canonical_sha256": sha(canonical(record_inventory)),
        },
        "output": {
            "ledger_manifest": {
                "path": rel(MANIFEST),
                "bytes": len(ledger_manifest_raw),
                "sha256": sha(ledger_manifest_raw),
            },
            "aggregate_identity": ledger_manifest["aggregate_identity"],
            "shard_count": len(shards),
            "largest_shard_bytes": max(len(raw) for _, raw in shards),
            "shard_limit_bytes": SHARD_LIMIT_BYTES,
        },
        "validation_contract": {
            "canonical_jsonl": True,
            "deterministic_byte_rebuild_required": True,
            "schema_validation_required": True,
            "exact_topology_and_unique_unit_ids_required": True,
            "input_hash_replay_required": True,
            "private_path_and_credential_scan_required": True,
            "all_residuals_must_carry_explicit_uncertainty": True,
        },
    }
    receipt["document_payload_sha256"] = payload(receipt, "document_payload_sha256")
    receipt_raw = emitted(receipt)
    if SENSITIVE.search(receipt_raw):
        raise RuntimeError("sensitive or private-path pattern in generated receipt")
    return shards, ledger_manifest, receipt


def command_build() -> None:
    shards, ledger_manifest, receipt = build_expected()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    expected_paths = {path.resolve() for path, _ in shards}
    for stale in OUTPUT_DIR.glob("SURFACE_DECISION_LEDGER.part-*.jsonl"):
        if stale.resolve() not in expected_paths:
            stale.unlink()
    for path, raw in shards:
        path.write_bytes(raw)
    MANIFEST.write_bytes(emitted(ledger_manifest))
    RECEIPT.write_bytes(emitted(receipt))
    if LEGACY_MONOLITH.is_file():
        LEGACY_MONOLITH.unlink()
    print(
        "PASS build "
        f"records={receipt['scope']['olp_records']} "
        f"units={receipt['scope']['semantic_units']} shards={len(shards)} "
        f"bytes={ledger_manifest['aggregate_identity']['bytes']} "
        f"sha256={ledger_manifest['aggregate_identity']['sha256']}"
    )


def command_check() -> None:
    shards, ledger_manifest, receipt = build_expected()
    expected_paths = {path.resolve() for path, _ in shards}
    actual_paths = {path.resolve() for path in OUTPUT_DIR.glob("SURFACE_DECISION_LEDGER.part-*.jsonl")}
    if actual_paths != expected_paths:
        raise RuntimeError("shard filename inventory differs from deterministic rebuild")
    for path, raw in shards:
        if not path.is_file() or path.read_bytes() != raw:
            raise RuntimeError(f"ledger shard differs from deterministic rebuild: {rel(path)}")
    if not MANIFEST.is_file() or json.loads(MANIFEST.read_bytes()) != ledger_manifest:
        raise RuntimeError("shard manifest differs from deterministic rebuild")
    if not RECEIPT.is_file() or json.loads(RECEIPT.read_bytes()) != receipt:
        raise RuntimeError("receipt differs from deterministic rebuild")
    if LEGACY_MONOLITH.exists():
        raise RuntimeError("oversized legacy monolith is still present")
    print(
        f"PASS check units={receipt['scope']['semantic_units']} shards={len(shards)} "
        f"sha256={ledger_manifest['aggregate_identity']['sha256']}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("build", "check"))
    args = parser.parse_args()
    if args.mode == "build":
        command_build()
    else:
        command_check()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
