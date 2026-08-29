#!/usr/bin/env python3
"""Strict validator for the canon-first corpus derivation V01."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import jsonschema

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
OUTPUT_REL = Path("05_interlanguage/canon_first_corpus_v01")
MANIFEST_NAME = "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json"
FORBIDDEN = re.compile(r"(?:OPEN_HOLD|HOLD_PENDING|AÇIQ/HOLD|HUMAN_REVIEW_REQUIRED|COMMUNITY_REVIEW_REQUIRED|COMPREHENSION_REQUIRED)", re.IGNORECASE)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def set_hash(values: list[Any]) -> str:
    return sha(canonical(values))


def payload(value: dict[str, Any], field: str) -> str:
    return sha(canonical({key: item for key, item in value.items() if key != field}))


def forbidden_state_path(value: Any, path: str = "$") -> str | None:
    """Return the first active forbidden state, without rejecting false flags.

    The manifest intentionally records ``human_review_required: false``.  A raw
    text search confuses that explicit denial with an active requirement.  We
    still fail closed when a forbidden marker appears as data, or when a key
    bearing such a marker has any truthy value.
    """
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}"
            if FORBIDDEN.search(key) and bool(item):
                return child
            found = forbidden_state_path(item, child)
            if found is not None:
                return found
        return None
    if isinstance(value, list):
        for index, item in enumerate(value):
            found = forbidden_state_path(item, f"{path}[{index}]")
            if found is not None:
                return found
        return None
    if isinstance(value, str) and FORBIDDEN.search(value):
        return path
    return None


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_json(raw: bytes, label: str, canonical_file: bool = True) -> dict[str, Any]:
    value = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ValueError(f"{label}: JSON root is not an object")
    if canonical_file and raw != canonical(value) + b"\n":
        raise ValueError(f"{label}: noncanonical JSON bytes")
    return value


def load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def resolve_binding(project: Path, output: Path, item: dict[str, Any]) -> bytes:
    path = item["path"]
    prefix = OUTPUT_REL.as_posix() + "/"
    target = output / path[len(prefix):] if path.startswith(prefix) else project / path
    if target.stat().st_size != item["bytes"]:
        raise ValueError(f"binding mismatch: {path}")
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != item["sha256"]:
        raise ValueError(f"binding mismatch: {path}")
    return target.read_bytes() if item["bytes"] <= 64 * 1024 * 1024 else b""


def validate(project: Path, output: Path) -> dict[str, Any]:
    builder = load_module(HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.builder.py", "canon_first_builder_validation")
    catalog_tool = load_module(HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.catalog_tool.py", "canon_first_catalog_validation")
    manifest_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.schema.json").read_text(encoding="utf-8"))
    unit_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.unit.schema.json").read_text(encoding="utf-8"))
    receipt_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.receipt.schema.json").read_text(encoding="utf-8"))
    manifest_raw = (output / MANIFEST_NAME).read_bytes()
    manifest = load_json(manifest_raw, MANIFEST_NAME)
    jsonschema.Draft202012Validator(manifest_schema).validate(manifest)
    if manifest["document_payload_sha256"] != payload(manifest, "document_payload_sha256"):
        raise ValueError("manifest payload mismatch")
    forbidden_path = forbidden_state_path(manifest)
    if forbidden_path is not None:
        raise ValueError(f"forbidden blocking state in manifest at {forbidden_path}")

    authority_raws = {item["path"]: resolve_binding(project, output, item) for item in manifest["authority_bindings"]}
    mechanical_raws = {item["path"]: resolve_binding(project, output, item) for item in manifest["mechanical_data_bindings"]}
    catalog_binding = manifest["translation_catalog"]["binding"]
    catalog_raw = resolve_binding(project, output, catalog_binding)
    catalog_path = project / catalog_binding["path"]
    catalog_rows = catalog_tool.validate_catalog(project, catalog_path, require_full=True)
    if catalog_raw != catalog_path.read_bytes() or len(catalog_rows) != 4343:
        raise ValueError("catalog binding/replay mismatch")
    catalog_by_unit = {(row["olp_id"], row["unit_id"]): row for row in catalog_rows}

    decisions_by_olp, links_by_olp = builder.ledger_links(project)
    lexemes, morphemes, _ = builder.parse_register({
        **authority_raws,
        **mechanical_raws,
    })
    global_formulas: list[dict[str, Any]] = []
    semantic_bindings: list[dict[str, Any]] = []
    all_unit_ids: list[str] = []
    source_commits: set[str] = set()
    total_formula_bytes = 0
    expected_files = {MANIFEST_NAME}
    artifact_rows: list[dict[str, Any]] = []
    sparse_count = 0
    semantic_unit_count = 0

    if [row["olp_id"] for row in manifest["units"]] != [f"OLP-{ordinal:04d}" for ordinal in range(1, 643)]:
        raise ValueError("manifest OLP partition/order mismatch")
    for ordinal, manifest_row in enumerate(manifest["units"], 1):
        olp_id = f"OLP-{ordinal:04d}"
        if manifest_row["olp_id"] != olp_id:
            raise ValueError("manifest OLP identity mismatch")
        semantic_raw = resolve_binding(project, output, manifest_row["semantic_record"])
        semantics = load_json(semantic_raw, f"{olp_id} semantics", canonical_file=False)
        if semantics.get("olp_id") != olp_id:
            raise ValueError(f"{olp_id}: semantic identity mismatch")
        semantic_bindings.append(manifest_row["semantic_record"])
        source_commits.add(semantics["authority"]["source_commit"])

        unit_raw = resolve_binding(project, output, manifest_row["unit_record"])
        receipt_raw = resolve_binding(project, output, manifest_row["receipt"])
        unit = load_json(unit_raw, f"{olp_id} unit")
        receipt = load_json(receipt_raw, f"{olp_id} receipt")
        jsonschema.Draft202012Validator(unit_schema).validate(unit)
        jsonschema.Draft202012Validator(receipt_schema).validate(receipt)
        if unit["document_payload_sha256"] != payload(unit, "document_payload_sha256"):
            raise ValueError(f"{olp_id}: unit payload mismatch")
        if receipt["receipt_payload_sha256"] != payload(receipt, "receipt_payload_sha256"):
            raise ValueError(f"{olp_id}: receipt payload mismatch")
        if unit["olp_id"] != olp_id or receipt["olp_id"] != olp_id:
            raise ValueError(f"{olp_id}: derived identity mismatch")
        unit_forbidden = forbidden_state_path(unit)
        receipt_forbidden = forbidden_state_path(receipt)
        if unit_forbidden is not None or receipt_forbidden is not None:
            location = unit_forbidden if unit_forbidden is not None else receipt_forbidden
            raise ValueError(f"{olp_id}: forbidden state in structured output at {location}")
        if unit["semantic_record"] != manifest_row["semantic_record"]:
            raise ValueError(f"{olp_id}: semantic binding divergence")

        expected_micro: list[dict[str, Any]] = []
        formulas: list[dict[str, Any]] = []
        for semantic_unit in semantics["units"]:
            unit_id = semantic_unit["unit_id"]
            all_unit_ids.append(unit_id)
            unit_formulas = builder.formula_rows(semantic_unit)
            formulas.extend(unit_formulas)
            global_formulas.extend({"olp_id": olp_id, "unit_id": unit_id, **row} for row in unit_formulas)
            total_formula_bytes += sum(row["utf8_bytes"] for row in unit_formulas)
            catalog_row = catalog_by_unit.get((olp_id, unit_id))
            prose = catalog_row["latn_prose"] if ordinal >= 114 else None
            expected_micro.append({
                "unit_id": unit_id, "source_locator": semantic_unit["source_locator"],
                "semantic_core_sha256": sha(semantic_unit["semantic_core"].encode("utf-8")),
                "unit_payload_sha256": sha(canonical(semantic_unit)), "latn_prose": prose,
                "latn_prose_sha256": sha(prose.encode("utf-8")) if prose is not None else None,
                "formula_inventory": unit_formulas,
                "formula_inventory_sha256": set_hash([{"token_id": row["token_id"], "sha256": row["sha256"]} for row in unit_formulas]),
            })
        if unit["semantic_units"] != expected_micro:
            raise ValueError(f"{olp_id}: semantic-unit/formula replay mismatch")
        semantic_unit_count += len(expected_micro)
        if manifest_row["semantic_unit_count"] != len(expected_micro) or manifest_row["formula_token_count"] != len(formulas):
            raise ValueError(f"{olp_id}: manifest per-unit counts mismatch")
        if manifest_row["catalog_row_count"] != (len(expected_micro) if ordinal >= 114 else 0):
            raise ValueError(f"{olp_id}: catalog row count mismatch")

        base_texts: dict[str, str] = {}
        for script, item in zip(("Latn", "Cyrl", "Arab"), manifest_row["base_surfaces"]):
            raw = resolve_binding(project, output, item)
            base_texts[script] = raw.decode("utf-8")
            profile = unit["profile_surfaces"][script]
            if (profile["path"], profile["bytes"], profile["sha256"], profile["formula_literal_count"]) != (item["path"], item["bytes"], item["sha256"], len(formulas)):
                raise ValueError(f"{olp_id}: structured {script} profile binding mismatch")
            expected_files.add(Path(item["path"]).relative_to(OUTPUT_REL).as_posix())
            artifact_rows.append({"path": item["path"], "bytes": item["bytes"], "sha256": item["sha256"]})
        expected_profiles = builder.profile_texts(base_texts["Latn"])
        if base_texts != expected_profiles:
            raise ValueError(f"{olp_id}: script profile is not a deterministic Latn derivation")
        if ordinal <= 113:
            candidate_path, candidate_raw, candidate_text = builder.predecessor_latn(project, ordinal)
            expected_candidate = builder.binding(builder.rel(candidate_path, project), candidate_raw, "reversible_predecessor_Latn_surface_candidate_not_status_or_verdict_authority")
            expected_latn = builder.append_formula_replay(candidate_text, formulas)
            if unit["derivation"]["latn_input_bindings"] != [expected_candidate] or unit["derivation"]["catalog_row_payload_sha256s"]:
                raise ValueError(f"{olp_id}: predecessor derivation binding mismatch")
            if receipt["rollback_receipt"]["prior_latn_binding"] != expected_candidate or receipt["rollback_receipt"]["catalog_row_payload_sha256s"]:
                raise ValueError(f"{olp_id}: predecessor rollback binding mismatch")
        else:
            olp_catalog = [catalog_by_unit[(olp_id, semantic_unit["unit_id"])] for semantic_unit in semantics["units"]]
            expected_hashes = [row["row_payload_sha256"] for row in olp_catalog]
            expected_text = f"{olp_id}\n\n" + "\n\n".join(f"{index}. {row['latn_prose']}" for index, row in enumerate(olp_catalog, 1))
            expected_latn = builder.append_formula_replay(expected_text, formulas)
            if unit["derivation"]["latn_input_bindings"] or unit["derivation"]["catalog_row_payload_sha256s"] != expected_hashes:
                raise ValueError(f"{olp_id}: catalog derivation binding mismatch")
            if receipt["rollback_receipt"]["prior_latn_binding"] is not None or receipt["rollback_receipt"]["catalog_row_payload_sha256s"] != expected_hashes:
                raise ValueError(f"{olp_id}: catalog rollback binding mismatch")
        if base_texts["Latn"] != expected_latn:
            raise ValueError(f"{olp_id}: Latn surface is not the exact selected input derivation")
        builder.validate_formula_replay(base_texts, formulas, olp_id)
        if any(FORBIDDEN.search(text) for text in base_texts.values()):
            raise ValueError(f"{olp_id}: forbidden state in reader surface")
        variant_latn, trigger_count = builder.replace_sparse(base_texts["Latn"])
        if bool(trigger_count) != bool(manifest_row["variant_surfaces"]):
            raise ValueError(f"{olp_id}: sparse-variant applicability mismatch")
        variant_bindings = manifest_row["variant_surfaces"]
        sparse = unit["sparse_variant"]
        if sparse["applicable"] is not bool(trigger_count) or sparse["trigger_occurrence_count"] != trigger_count:
            raise ValueError(f"{olp_id}: structured sparse trigger mismatch")
        if [row["path"] for row in sparse["overlays"]] != [row["path"] for row in variant_bindings]:
            raise ValueError(f"{olp_id}: structured sparse overlay inventory mismatch")
        if trigger_count:
            sparse_count += 1
            expected_variants = builder.profile_texts(variant_latn)
            if len(variant_bindings) != 3:
                raise ValueError(f"{olp_id}: sparse variant does not have three profiles")
            for script, item in zip(("Latn", "Cyrl", "Arab"), variant_bindings):
                raw = resolve_binding(project, output, item)
                if raw.decode("utf-8") != expected_variants[script]:
                    raise ValueError(f"{olp_id}: sparse {script} overlay differs from exact base replacement")
                expected_files.add(Path(item["path"]).relative_to(OUTPUT_REL).as_posix())
                artifact_rows.append({"path": item["path"], "bytes": item["bytes"], "sha256": item["sha256"]})
            builder.validate_formula_replay(expected_variants, formulas, olp_id)
        lexeme_ids, morpheme_ids = builder.dependencies(base_texts["Latn"], lexemes, morphemes)
        deps = unit["register_dependencies"]
        if deps["lexeme_row_ids"] != lexeme_ids or deps["morpheme_row_ids"] != morpheme_ids:
            raise ValueError(f"{olp_id}: register dependency replay mismatch")
        if receipt["dependency_receipt"]["lexeme_row_ids"] != lexeme_ids or receipt["dependency_receipt"]["morpheme_row_ids"] != morpheme_ids:
            raise ValueError(f"{olp_id}: dependency receipt mismatch")
        if receipt["artifact_receipt"] != {"unit_record": manifest_row["unit_record"], "base_surfaces": manifest_row["base_surfaces"], "variant_surfaces": manifest_row["variant_surfaces"]}:
            raise ValueError(f"{olp_id}: artifact receipt mismatch")
        choice = receipt["choice_receipt"]
        if choice["global_decision_id_set_sha256"] != set_hash(choice["global_decision_ids"]):
            raise ValueError(f"{olp_id}: global decision-set hash mismatch")
        if choice["global_occurrence_link_id_set_sha256"] != set_hash(choice["global_occurrence_link_ids"]):
            raise ValueError(f"{olp_id}: global occurrence-set hash mismatch")
        unit_artifacts = [manifest_row["unit_record"], manifest_row["receipt"], *manifest_row["base_surfaces"], *manifest_row["variant_surfaces"]]
        if manifest_row["unit_artifact_set_sha256"] != set_hash(unit_artifacts):
            raise ValueError(f"{olp_id}: unit artifact-set hash mismatch")
        if receipt["dependency_receipt"]["base_surface_set_sha256"] != set_hash(manifest_row["base_surfaces"]):
            raise ValueError(f"{olp_id}: base surface-set dependency hash mismatch")
        if receipt["dependency_receipt"]["variant_surface_set_sha256"] != set_hash(manifest_row["variant_surfaces"]):
            raise ValueError(f"{olp_id}: variant surface-set dependency hash mismatch")
        if ordinal <= 113:
            if not receipt["choice_receipt"]["global_ledger_scope_covered"] or receipt["choice_receipt"]["decision_state"] != "CURRENT_LEDGER_PROVISIONAL_RETAIN_REDERIVATION":
                raise ValueError(f"{olp_id}: current-ledger choice boundary lost")
            if receipt["choice_receipt"]["global_decision_ids"] != decisions_by_olp.get(olp_id, []):
                raise ValueError(f"{olp_id}: global decision receipt differs from exact ledger")
            if receipt["choice_receipt"]["global_occurrence_link_ids"] != links_by_olp.get(olp_id, []):
                raise ValueError(f"{olp_id}: global occurrence receipt differs from exact ledger")
        else:
            if receipt["choice_receipt"]["global_ledger_scope_covered"] or receipt["choice_receipt"]["global_decision_ids"] or receipt["choice_receipt"]["global_occurrence_link_ids"]:
                raise ValueError(f"{olp_id}: future ledger coverage fabricated")
        expected_files.add(Path(manifest_row["unit_record"]["path"]).relative_to(OUTPUT_REL).as_posix())
        expected_files.add(Path(manifest_row["receipt"]["path"]).relative_to(OUTPUT_REL).as_posix())
        artifact_rows.extend([
            {"path": manifest_row["unit_record"]["path"], "bytes": manifest_row["unit_record"]["bytes"], "sha256": manifest_row["unit_record"]["sha256"]},
            {"path": manifest_row["receipt"]["path"], "bytes": manifest_row["receipt"]["bytes"], "sha256": manifest_row["receipt"]["sha256"]},
        ])

    if manifest["semantic_inventory"] != {
        "first_olp":"OLP-0001", "last_olp":"OLP-0642", "olp_count":642, "semantic_unit_count":semantic_unit_count,
        "record_binding_set_sha256":set_hash(semantic_bindings), "unit_id_set_sha256":set_hash(all_unit_ids),
        "source_commit_set":sorted(source_commits), "frozen_English_is_semantic_authority":True,
    }:
        raise ValueError("global semantic inventory mismatch")
    formula_summary = manifest["formula_preservation"]
    expected_formula_hash = set_hash([
        {"olp_id": row["olp_id"], "unit_id": row["unit_id"], "token_id": row["token_id"], "sha256": row["sha256"]}
        for row in global_formulas
    ])
    if (formula_summary["source_formula_token_count"], formula_summary["source_formula_literal_bytes"], formula_summary["source_formula_inventory_sha256"]) != (len(global_formulas), total_formula_bytes, expected_formula_hash):
        raise ValueError("global formula inventory mismatch")
    if manifest["counts"]["semantic_units"] != semantic_unit_count or manifest["counts"]["sparse_variant_olp_records"] != sparse_count or manifest["counts"]["sparse_variant_script_surfaces"] != sparse_count * 3:
        raise ValueError("manifest aggregate count mismatch")

    actual_files = sorted(path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file())
    if actual_files != sorted(expected_files):
        missing = sorted(expected_files - set(actual_files))
        extra = sorted(set(actual_files) - expected_files)
        raise ValueError(f"generated tree inventory mismatch missing={missing[:3]} extra={extra[:3]}")
    tree_rows = sorted([*artifact_rows, {"path": (OUTPUT_REL / MANIFEST_NAME).as_posix(), "bytes": len(manifest_raw), "sha256": sha(manifest_raw)}], key=lambda row: row["path"])
    return {
        "olp_records": 642,
        "semantic_units": semantic_unit_count,
        "formula_tokens": len(global_formulas),
        "sparse_variant_olps": sparse_count,
        "files": len(actual_files),
        "tree_sha256": set_hash(tree_rows),
        "manifest_sha256": sha(manifest_raw),
        "manifest_payload_sha256": manifest["document_payload_sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", default=str(PROJECT))
    parser.add_argument("--output-dir")
    args = parser.parse_args()
    project = Path(args.project_root).resolve()
    output = Path(args.output_dir).resolve() if args.output_dir else project / OUTPUT_REL
    result = validate(project, output)
    print("PASS " + " ".join(f"{key}={value}" for key, value in result.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
