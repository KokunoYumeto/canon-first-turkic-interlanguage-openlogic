#!/usr/bin/env python3
"""Hostile mutation suite for canon-first corpus derivation V01."""
from __future__ import annotations

import copy
import argparse
import importlib.util
import json
import tempfile
from pathlib import Path
from typing import Any, Callable

import jsonschema

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
OUTPUT = PROJECT / "05_interlanguage" / "canon_first_corpus_v01"


def load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load_module(HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.builder.py", "canon_first_builder_hostile")
validator = load_module(HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.validator.py", "canon_first_validator_hostile")
catalog = load_module(HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.catalog_tool.py", "canon_first_catalog_hostile")


def expect_fail(name: str, operation: Callable[[], Any]) -> None:
    try:
        operation()
    except Exception:
        return
    raise AssertionError(f"hostile mutation was accepted: {name}")


def preflight() -> int:
    checks = 0
    mutations = 0
    # Validate every schema and every live authority/mechanical pin before a
    # full translation catalog exists.
    for path in HERE.glob("CANON_FIRST_CORPUS_DERIVATION_V01.*.schema.json"):
        jsonschema.Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
        checks += 1
    raws, authorities, mechanical = builder.validate_authority(PROJECT)
    if (len(authorities), len(mechanical)) != (11, 3):
        raise AssertionError("authority/mechanical binding count changed")
    decisions, links = builder.ledger_links(PROJECT)
    if len(decisions) != 113 or sum(map(len, links.values())) != 160820:
        raise AssertionError("global ledger streaming replay changed")
    checks += 2

    semantic_units = formulas = formula_bytes = 0
    mathematics_probe: tuple[str, str] | None = None
    for ordinal in range(1, 643):
        olp_id = f"OLP-{ordinal:04d}"
        semantics = json.loads((PROJECT / f"02_semantics/units/{olp_id}.units.json").read_bytes())
        semantic_units += len(semantics["units"])
        for unit in semantics["units"]:
            rows = builder.formula_rows(unit)
            formulas += len(rows)
            formula_bytes += sum(row["utf8_bytes"] for row in rows)
            if ordinal >= 114 and mathematics_probe is None and (
                "META.MATHEMATICS" in unit.get("concepts", [])
                or "mathematics" in unit["semantic_core"].casefold()
            ):
                mathematics_probe = (olp_id, unit["unit_id"])
        if ordinal <= 113:
            builder.predecessor_latn(PROJECT, ordinal)
    if (semantic_units, formulas, formula_bytes) != (5276, 33441, 662436):
        raise AssertionError("semantic/formula census changed")
    checks += 1

    # Every currently materialized genuine batch must remain valid under the
    # live helper contract; the full-range gap is expected at this stage.
    batch_dir = HERE / "catalog_batches"
    seen: set[tuple[str, str]] = set()
    batch_rows: list[dict[str, Any]] = []
    for path in sorted(batch_dir.glob("*.catalog.jsonl")):
        rows = catalog.validate_catalog(PROJECT, path, require_full=False)
        for row in rows:
            identity = (row["olp_id"], row["unit_id"])
            if identity in seen:
                raise AssertionError(f"duplicate identity across live batches: {identity}")
            seen.add(identity)
        batch_rows.extend(rows)
    if not batch_rows:
        raise AssertionError("no genuine catalog batches found")
    checks += 1

    with tempfile.TemporaryDirectory(prefix="canon-corpus-preflight-pins-") as temporary:
        root = Path(temporary)
        for source in (
            "01_authority/language_canons/GLOBAL_PUBLICATION_CURRENT.json",
            "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json",
            "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json",
            "04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json",
            "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json",
        ):
            target = root / source
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((PROJECT / source).read_bytes() + b"tamper")
            expect_fail(source, lambda source=source: builder.read_pin(root, source, builder.PINS[source]))
            mutations += 1

    first = batch_rows[0]
    semantics = json.loads((PROJECT / first["semantic_binding"]["path"]).read_bytes())
    semantic_unit = next(unit for unit in semantics["units"] if unit["unit_id"] == first["unit_id"])
    expect_fail("English replay", lambda: catalog.build_row(PROJECT, first["olp_id"], first["unit_id"], semantic_unit["semantic_core"]))
    expect_fail("blocking state", lambda: catalog.build_row(PROJECT, first["olp_id"], first["unit_id"], "Bu yazım OPEN_HOLD qal-ar."))
    expect_fail("formula placeholder", lambda: catalog.build_row(PROJECT, first["olp_id"], first["unit_id"], "Bu aksioma {{FORMULA:1}} men ber-il-ir."))
    expect_fail("sparse form in base catalog", lambda: catalog.build_row(PROJECT, first["olp_id"], first["unit_id"], "Bu riyaziyyat yazım-ı birbaşa seç-il-ir."))
    mutations += 4
    if mathematics_probe is not None:
        expect_fail("missing mathematics base", lambda: catalog.build_row(PROJECT, mathematics_probe[0], mathematics_probe[1], "Bu bilim sahası açıq biçim-de tanıt-il-ir."))
        mutations += 1

    catalog_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.latn_catalog_row.schema.json").read_text(encoding="utf-8"))
    for name, mutate in (
        ("catalog human gate", lambda row: row["construction"].__setitem__("human_gate", True)),
        ("catalog blocking unknown", lambda row: row["construction"].__setitem__("unknown_evidence_nonblocking", False)),
        ("catalog overlay finality", lambda row: row["source_body_overlay"].__setitem__("bound", True)),
        ("catalog irreversible", lambda row: row["rollback"].__setitem__("reversible", False)),
    ):
        changed = copy.deepcopy(first)
        mutate(changed)
        expect_fail(name, lambda changed=changed: jsonschema.Draft202012Validator(catalog_schema).validate(changed))
        mutations += 1

    with tempfile.TemporaryDirectory(prefix="canon-corpus-preflight-catalog-") as temporary:
        temp = Path(temporary)
        raw = catalog.canonical(first) + b"\n"
        duplicate = temp / "duplicate.jsonl"
        duplicate.write_bytes(raw + raw)
        expect_fail("duplicate rows", lambda: catalog.validate_catalog(PROJECT, duplicate, require_full=False))
        noncanonical = temp / "noncanonical.jsonl"
        noncanonical.write_text(json.dumps(first, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        expect_fail("noncanonical bytes", lambda: catalog.validate_catalog(PROJECT, noncanonical, require_full=False))
        mutations += 2

    probe = "matematika " + builder.LRI + "matematika" + builder.PDI
    sparse, count = builder.replace_sparse(probe)
    if count != 1 or sparse != "riyaziyyat " + builder.LRI + "matematika" + builder.PDI:
        raise AssertionError("sparse replacement touched formula island")
    if builder.profile_texts(probe) != builder.profile_texts(probe):
        raise AssertionError("pure profile derivation is nondeterministic")
    checks += 2
    expect_fail("unbalanced bidi", lambda: builder.profile_texts(builder.LRI + "formula"))
    mutations += 1
    print(
        f"PASS preflight checks={checks} mutations={mutations} batches={len(list(batch_dir.glob('*.catalog.jsonl')))} "
        f"catalog_rows={len(batch_rows)} semantic_units={semantic_units} formulas={formulas} formula_bytes={formula_bytes}"
    )
    return 0


def main() -> int:
    checks = 0
    mutations = 0

    full = validator.validate(PROJECT, OUTPUT)
    checks += 1
    if full["olp_records"] != 642:
        raise AssertionError("full validator count changed")

    # A second complete source replay must be byte-identical to the stored tree.
    second = builder.build_tree(PROJECT)
    builder.compare_tree(PROJECT, second)
    second_tree = builder.tree_hash(second)
    checks += 1

    manifest_raw = (OUTPUT / validator.MANIFEST_NAME).read_bytes()
    manifest = validator.load_json(manifest_raw, "manifest")
    unit_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.unit.schema.json").read_text(encoding="utf-8"))
    receipt_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.receipt.schema.json").read_text(encoding="utf-8"))
    manifest_schema = json.loads((HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.schema.json").read_text(encoding="utf-8"))

    # Exact live-input pin tampering, including the required pointer and V06 tests.
    with tempfile.TemporaryDirectory(prefix="canon-corpus-hostile-pins-") as temporary:
        root = Path(temporary)
        for source in (
            "01_authority/language_canons/GLOBAL_PUBLICATION_CURRENT.json",
            "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json",
            "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json",
            "04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json",
            "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json",
        ):
            target = root / source
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((PROJECT / source).read_bytes() + b"x")
            expect_fail(source + " pin", lambda source=source: builder.read_pin(root, source, builder.PINS[source]))
            mutations += 1

    # Manifest binding mutations must fail against live bytes.
    for role in (
        "sole_authoritative_committed_v3_pointer",
        "exact_99_subject_architecture_seed_inventory",
        "exact_99_subject_architecture_seed_summary",
        "selected_H4_sparse_architecture",
        "current_partial_closure_global_ledger_summary",
        "current_partial_closure_global_grouped_decisions",
        "current_partial_closure_exact_occurrence_links",
    ):
        item = next(row for row in manifest["authority_bindings"] if row["role"] == role)
        mutated = copy.deepcopy(item)
        mutated["sha256"] = "0" * 64
        expect_fail(role + " manifest binding", lambda mutated=mutated: validator.resolve_binding(PROJECT, OUTPUT, mutated))
        mutations += 1

    def schema_reject(schema: dict[str, Any], document: dict[str, Any]) -> None:
        jsonschema.Draft202012Validator(schema).validate(document)

    for name, mutate in (
        ("human review requirement", lambda value: value["readiness"].__setitem__("human_review_required", True)),
        ("human publication block", lambda value: value["readiness"].__setitem__("publication_may_be_blocked_by_human_action", True)),
        ("final canon closure", lambda value: value["readiness"].__setitem__("final_canon_closure", True)),
        ("source overlay false claim", lambda value: value["global_ledger_boundary"].__setitem__("source_body_overlay_bound", True)),
        ("future ledger false claim", lambda value: value["global_ledger_boundary"].__setitem__("future_units_covered", True)),
        ("second variant", lambda value: value["architecture"]["variant_ids"].append("V02-SPARSE-OTHER")),
        ("script as register", lambda value: value["architecture"].__setitem__("linguistic_register_count", 3)),
        ("blocking unknown", lambda value: value["global_ledger_boundary"].__setitem__("unknowns_block", True)),
    ):
        changed = copy.deepcopy(manifest)
        mutate(changed)
        expect_fail(name, lambda changed=changed: schema_reject(manifest_schema, changed))
        mutations += 1

    sample_unit_raw = (OUTPUT / "units" / "OLP-0114.json").read_bytes()
    sample_unit = validator.load_json(sample_unit_raw, "sample unit")
    changed = copy.deepcopy(sample_unit)
    changed["semantic_record"]["sha256"] = "0" * 64
    expect_fail("semantic binding tamper", lambda: validator.resolve_binding(PROJECT, OUTPUT, changed["semantic_record"]))
    mutations += 1
    changed = copy.deepcopy(sample_unit)
    changed["architecture"]["hypothesis_id"] = "H2_TWO_LINGUISTIC_INTERLANGUAGES"
    expect_fail("architecture downgrade", lambda: schema_reject(unit_schema, changed))
    mutations += 1
    changed = copy.deepcopy(sample_unit)
    changed["derivation"]["historical_status_or_verdict_authority"] = True
    expect_fail("historical verdict authority", lambda: schema_reject(unit_schema, changed))
    mutations += 1
    changed = copy.deepcopy(sample_unit)
    formula_unit = next((row for row in changed["semantic_units"] if row["formula_inventory"]), None)
    if formula_unit is not None:
        formula_unit["formula_inventory"][0]["literal"] += "x"
        if changed == sample_unit:
            raise AssertionError("formula mutation did not change sample")
        # The payload still advertises the original exact semantics and therefore
        # cannot equal the deterministic second build.
        expect_fail("formula mutation", lambda: (_ for _ in ()).throw(ValueError()) if changed != json.loads(second[builder.OUTPUT_REL.as_posix() + "/units/OLP-0114.json"]) else None)
        mutations += 1

    sample_receipt = validator.load_json((OUTPUT / "receipts" / "OLP-0114.receipt.json").read_bytes(), "sample receipt")
    for name, mutate in (
        ("receipt human gate", lambda value: value.__setitem__("human_gate", True)),
        ("receipt final closure", lambda value: value["choice_receipt"].__setitem__("final_canon_closure_claimed", True)),
        ("fabricated future ledger coverage", lambda value: value["choice_receipt"].__setitem__("global_ledger_scope_covered", True)),
        ("irreversible rollback", lambda value: value["rollback_receipt"].__setitem__("reversible", False)),
    ):
        changed = copy.deepcopy(sample_receipt)
        mutate(changed)
        expect_fail(name, lambda changed=changed: schema_reject(receipt_schema, changed))
        mutations += 1

    # Actual surface and sparse-overlay byte mutations must fail exact bindings.
    for item in (manifest["units"][113]["base_surfaces"][0],):
        changed = copy.deepcopy(item)
        changed["bytes"] += 1
        expect_fail("surface binding byte tamper", lambda changed=changed: validator.resolve_binding(PROJECT, OUTPUT, changed))
        mutations += 1
    variant_row = next(row for row in manifest["units"] if row["variant_surfaces"])
    changed = copy.deepcopy(variant_row["variant_surfaces"][0])
    changed["sha256"] = "f" * 64
    expect_fail("sparse variant hash tamper", lambda: validator.resolve_binding(PROJECT, OUTPUT, changed))
    mutations += 1

    # Catalog prose must remain genuine and formula-free.
    semantics = json.loads((PROJECT / "02_semantics/units/OLP-0114.units.json").read_text(encoding="utf-8"))
    first = semantics["units"][0]
    expect_fail("copied English catalog prose", lambda: catalog.build_row(PROJECT, "OLP-0114", first["unit_id"], first["semantic_core"]))
    mutations += 1
    expect_fail("HOLD catalog prose", lambda: catalog.build_row(PROJECT, "OLP-0114", first["unit_id"], "Bu semantik yazım OPEN_HOLD qal-ar."))
    mutations += 1
    expect_fail("formula placeholder catalog prose", lambda: catalog.build_row(PROJECT, "OLP-0114", first["unit_id"], "Bu aksioma {{FORMULA:1}} men ber-il-ir."))
    mutations += 1
    live_rows = catalog.validate_catalog(PROJECT, PROJECT / builder.CATALOG_REL, require_full=True)
    with tempfile.TemporaryDirectory(prefix="canon-corpus-hostile-catalog-") as temporary:
        temp = Path(temporary)
        duplicate = temp / "duplicate.jsonl"
        raw = catalog.canonical(live_rows[0]) + b"\n"
        duplicate.write_bytes(raw + raw)
        expect_fail("duplicate catalog row", lambda: catalog.validate_catalog(PROJECT, duplicate, require_full=False))
        mutations += 1
        noncanonical = temp / "noncanonical.jsonl"
        noncanonical.write_text(json.dumps(live_rows[0], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        expect_fail("noncanonical catalog bytes", lambda: catalog.validate_catalog(PROJECT, noncanonical, require_full=False))
        mutations += 1
        missing = temp / "missing.jsonl"
        missing.write_bytes(raw)
        expect_fail("catalog gap", lambda: catalog.validate_catalog(PROJECT, missing, require_full=True))
        mutations += 1

    # Formula islands must never be changed by the sparse replacement or script
    # projections, and malformed bidi must fail.
    probe = "matematika " + builder.LRI + "matematika" + builder.PDI
    sparse, count = builder.replace_sparse(probe)
    if count != 1 or sparse != "riyaziyyat " + builder.LRI + "matematika" + builder.PDI:
        raise AssertionError("sparse overlay escaped its exact prose subject")
    checks += 1
    expect_fail("unbalanced isolate", lambda: builder.profile_texts(builder.LRI + "formula"))
    mutations += 1

    print(
        f"PASS hostile checks={checks} mutations={mutations} deterministic_tree_sha256={second_tree} "
        f"manifest_payload={manifest['document_payload_sha256']}"
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    raise SystemExit(preflight() if args.preflight else main())
