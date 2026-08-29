#!/usr/bin/env python3
"""Build one explicit precedent/method binding for every OLP semantic unit.

The bound pan-Turkic precedents provide construction method, transparent-style
support, multiscript support, and adverse checks.  They do not provide any
unit's formal-logic wording.  This supplement makes that boundary explicit at
every exact semantic-unit locator while pointing to the actual reader-choice
record used for that unit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
SEMANTICS = PROJECT / "02_semantics" / "units"
V01_UNITS = HERE / "canon_first_corpus_v01" / "units"
TAIL_TRANSLATIONS = HERE / "olp_0643_0722_extension" / "translations"
PRECEDENT = PROJECT / "03_register" / "INTERLANGUAGE_PRECEDENT_BINDING_V02.json"
OUTPUT_ROOT = HERE / "canon_first_corpus_olp0722"
OUTPUT = OUTPUT_ROOT / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.jsonl"
MANIFEST = OUTPUT_ROOT / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.manifest.json"
SERVICE_CANONS = ["CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG"]
FINDING_IDS = [
    "PRECEDENT-METHOD-AUDITABLE-LAYERS",
    "PRECEDENT-METHOD-MULTISCRIPT",
    "PRECEDENT-STYLE-TRANSPARENT",
    "PRECEDENT-ADVERSE-NO-DEMOGRAPHIC-WEIGHT",
    "PRECEDENT-ADVERSE-NO-TURKISH-BASE",
    "PRECEDENT-NO-FORMAL-LOGIC-WORDING",
]


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def emitted(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def payload(value: dict[str, Any], key: str) -> str:
    return sha(canonical({name: item for name, item in value.items() if name != key}))


def relative(path: Path) -> str:
    return path.resolve().relative_to(PROJECT.resolve()).as_posix()


def file_binding(path: Path, role: str) -> dict[str, Any]:
    raw = path.read_bytes()
    return {"path": relative(path), "role": role, "bytes": len(raw), "sha256": sha(raw)}


def load(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    return json.loads(raw), raw


def semantic_unit_hash(unit: dict[str, Any]) -> str:
    return sha(canonical(unit))


def build_expected() -> tuple[bytes, dict[str, Any]]:
    precedent, precedent_raw = load(PRECEDENT)
    if precedent.get("binding_id") != "INTERTURKIC-PRECEDENT-BINDING-V02":
        raise RuntimeError("unexpected precedent binding")
    available_findings = {item["finding_id"] for item in precedent.get("precedent_findings", [])}
    if set(FINDING_IDS) - available_findings:
        raise RuntimeError("precedent binding lacks a required finding")

    rows: list[dict[str, Any]] = []
    semantic_files: list[dict[str, Any]] = []
    decision_files: dict[str, dict[str, Any]] = {}
    predecessor_units = 0
    tail_units = 0
    for number in range(1, 723):
        identity = f"OLP-{number:04d}"
        semantic_path = SEMANTICS / f"{identity}.units.json" if number <= 642 else HERE / "olp_0643_0722_extension" / "built" / "semantics" / f"{identity}.units.json"
        semantic, semantic_raw = load(semantic_path)
        if semantic.get("olp_id") != identity:
            raise RuntimeError(f"semantic identity mismatch: {semantic_path}")
        semantic_files.append({"path": relative(semantic_path), "bytes": len(semantic_raw), "sha256": sha(semantic_raw)})

        if number <= 642:
            decision_path = V01_UNITS / f"{identity}.json"
            decision, decision_raw = load(decision_path)
            decisions = decision.get("semantic_units", [])
            decision_mode = "V01_DERIVED_UNIT"
        else:
            decision_path = TAIL_TRANSLATIONS / f"{identity}.translation.json"
            decision, decision_raw = load(decision_path)
            decisions = decision.get("units", [])
            decision_mode = "TAIL_SIX_CANON_TRANSLATION_UNIT"
        decision_files.setdefault(
            relative(decision_path),
            {"path": relative(decision_path), "bytes": len(decision_raw), "sha256": sha(decision_raw), "mode": decision_mode},
        )
        if decision.get("olp_id") != identity:
            raise RuntimeError(f"decision identity mismatch: {decision_path}")

        semantic_units = semantic.get("units", [])
        semantic_ids = [item.get("unit_id") for item in semantic_units]
        decision_ids = [item.get("unit_id") for item in decisions]
        if not semantic_units or semantic_ids != decision_ids or len(semantic_ids) != len(set(semantic_ids)):
            raise RuntimeError(f"semantic/decision unit topology differs: {identity}")

        for index, (unit, choice) in enumerate(zip(semantic_units, decisions)):
            unit_id = unit["unit_id"]
            semantic_core = unit.get("semantic_core", "")
            latn_prose = choice.get("latn_prose")
            row: dict[str, Any] = {
                "schema_version": "interturkic-precedent-unit-binding-v1",
                "olp_id": identity,
                "unit_id": unit_id,
                "semantic_binding": {
                    "semantic_record_path": relative(semantic_path),
                    "semantic_record_bytes": len(semantic_raw),
                    "semantic_record_sha256": sha(semantic_raw),
                    "json_pointer": f"/units/{index}",
                    "source_locator": unit.get("source_locator"),
                    "semantic_core_sha256": sha(str(semantic_core).encode("utf-8")),
                    "semantic_unit_canonical_sha256": semantic_unit_hash(unit),
                    "frozen_english_is_sole_semantic_authority": True,
                },
                "reader_choice_binding": {
                    "mode": decision_mode,
                    "path": relative(decision_path),
                    "bytes": len(decision_raw),
                    "sha256": sha(decision_raw),
                    "json_pointer": f"/{'semantic_units' if number <= 642 else 'units'}/{index}",
                    "choice_object_canonical_sha256": sha(canonical(choice)),
                    "latn_prose_sha256": sha(str(latn_prose).encode("utf-8")) if latn_prose is not None else None,
                },
                "precedent_application": {
                    "binding_id": precedent["binding_id"],
                    "binding_path": relative(PRECEDENT),
                    "binding_bytes": len(precedent_raw),
                    "binding_sha256": sha(precedent_raw),
                    "finding_ids": FINDING_IDS,
                    "exact_unit_wording_supplied_by_precedent": False,
                    "application": precedent["per_unit_application"]["binding_text"],
                },
                "authority": {
                    "service_canons": SERVICE_CANONS,
                    "service_canon_weights": [1, 1, 1, 1, 1, 1],
                    "precedents_are_evidence_only": True,
                    "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
                    "human_gate": False,
                },
                "recoverability": {
                    "reversible": True,
                    "rollback_scope": "single_semantic_unit",
                    "unit_id_and_frozen_semantics_preserved": True,
                },
            }
            row["row_payload_sha256"] = payload(row, "row_payload_sha256")
            rows.append(row)
            if number <= 642:
                predecessor_units += 1
            else:
                tail_units += 1

    expected_ids = {f"OLP-{number:04d}" for number in range(1, 723)}
    if {row["olp_id"] for row in rows} != expected_ids:
        raise RuntimeError("precedent supplement is not exact OLP-0001..0722")
    unit_keys = [(row["olp_id"], row["unit_id"]) for row in rows]
    if len(unit_keys) != len(set(unit_keys)):
        raise RuntimeError("duplicate unit binding")

    output_raw = b"".join(canonical(row) + b"\n" for row in rows)
    semantic_inventory_sha = sha(canonical(semantic_files))
    decision_inventory = list(decision_files.values())
    manifest: dict[str, Any] = {
        "schema_version": "interturkic-precedent-unit-bindings-olp0722-manifest-v1",
        "scope": {
            "first": "OLP-0001",
            "last": "OLP-0722",
            "olp_records": 722,
            "semantic_units": len(rows),
            "predecessor_units": predecessor_units,
            "closure_extension_units": tail_units,
        },
        "architecture": precedent["architecture_consequence"],
        "precedent_binding": file_binding(PRECEDENT, "method_style_adverse_evidence_only"),
        "semantic_record_inventory": {
            "records": len(semantic_files),
            "canonical_inventory_sha256": semantic_inventory_sha,
        },
        "reader_choice_record_inventory": {
            "records": len(decision_inventory),
            "canonical_inventory_sha256": sha(canonical(decision_inventory)),
        },
        "output": {
            "path": relative(OUTPUT),
            "records": len(rows),
            "bytes": len(output_raw),
            "sha256": sha(output_raw),
        },
        "authority": {
            "frozen_english_is_sole_semantic_authority": True,
            "service_canons": SERVICE_CANONS,
            "service_canon_weights": [1, 1, 1, 1, 1, 1],
            "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
            "human_review_required": False,
            "publication_may_be_blocked_by_human_action": False,
        },
    }
    manifest["document_payload_sha256"] = payload(manifest, "document_payload_sha256")
    return output_raw, manifest


def command_build() -> None:
    output_raw, manifest = build_expected()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(output_raw)
    MANIFEST.write_bytes(emitted(manifest))
    print(f"PASS build records={manifest['scope']['olp_records']} units={manifest['scope']['semantic_units']} sha256={manifest['output']['sha256']}")


def command_validate() -> None:
    output_raw, expected_manifest = build_expected()
    if not OUTPUT.is_file() or OUTPUT.read_bytes() != output_raw:
        raise RuntimeError("precedent unit binding JSONL differs from deterministic rebuild")
    if not MANIFEST.is_file() or json.loads(MANIFEST.read_bytes()) != expected_manifest:
        raise RuntimeError("precedent unit binding manifest differs from deterministic rebuild")
    if expected_manifest["document_payload_sha256"] != payload(expected_manifest, "document_payload_sha256"):
        raise RuntimeError("precedent unit binding manifest payload hash mismatch")
    print(f"PASS validate records=722 units={expected_manifest['scope']['semantic_units']} sha256={expected_manifest['output']['sha256']}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("build", "validate"))
    args = parser.parse_args()
    if args.mode == "build":
        command_build()
    else:
        command_validate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
