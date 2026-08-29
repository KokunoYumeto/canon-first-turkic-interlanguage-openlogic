#!/usr/bin/env python3
"""Build and independently validate clean Latn/Cyrl/Arab profiles for OLP-0001..0722."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import unicodedata
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
V01_LATN = HERE / "canon_first_corpus_v01" / "scripts" / "Latn"
V01_VARIANT_LATN = HERE / "canon_first_corpus_v01" / "variants" / "V02-SPARSE-LX.MATHEMATICS" / "Latn"
EXT_LATN = HERE / "olp_0643_0722_extension" / "built" / "scripts" / "Latn"
OUTPUT = HERE / "canon_first_corpus_olp0722" / "scripts"
MANIFEST = HERE / "canon_first_corpus_olp0722" / "INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json"
PROFILE_MODULE = HERE / "INTERTURKIC_SCRIPT_PROFILES_V03.py"
CLOSURE = PROJECT.parent / "open_logic" / "olp_tr_9620cc7" / "control" / "CLOSURE_0722.csv"
SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
SCRIPTS = ("Latn", "Cyrl", "Arab")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def emitted(value: Any) -> bytes:
    return canonical(value) + b"\n"


def payload(value: dict[str, Any], field: str) -> str:
    return sha(canonical({key: item for key, item in value.items() if key != field}))


def binding(path: Path, raw: bytes, role: str) -> dict[str, Any]:
    relative = Path(os.path.relpath(path.resolve(), PROJECT.resolve())).as_posix()
    return {
        "path": relative,
        "bytes": len(raw),
        "sha256": sha(raw),
        "role": role,
    }


def profile_module() -> Any:
    spec = importlib.util.spec_from_file_location("interturkic_script_profiles_v03", PROFILE_MODULE)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load V03 profile module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def closure_rows() -> list[dict[str, str]]:
    rows = list(csv.DictReader(CLOSURE.open("r", encoding="utf-8-sig", newline="")))
    expected = [f"OLP-{number:04d}" for number in range(1, 723)]
    if [row["closure_id"] for row in rows] != expected:
        raise RuntimeError("source closure is not exact ordered OLP-0001..0722")
    return rows


def source_latn(number: int) -> Path:
    root = V01_LATN if number <= 642 else EXT_LATN
    return root / f"OLP-{number:04d}.txt"


def lri_payloads(text: str, profile: Any) -> list[str]:
    rows: list[str] = []
    stack: list[tuple[str, int]] = []
    for index, char in enumerate(text):
        if char in {profile.LRI, profile.RLI, profile.FSI}:
            stack.append((char, index))
        elif char == profile.PDI:
            if not stack:
                raise RuntimeError("orphan PDI")
            opener, start = stack.pop()
            if opener == profile.LRI:
                rows.append(text[start + 1 : index])
    if stack:
        raise RuntimeError("unclosed isolate")
    return rows


def formula_replay_payloads(text: str, profile: Any) -> list[str]:
    marker = "\n\n" + profile.LATN_FORMULA_HEADING + "\n"
    if marker not in text:
        return []
    tail = text.split(marker, 1)[1]
    return lri_payloads(tail, profile)


def build_expected() -> tuple[dict[Path, bytes], dict[str, Any]]:
    profile = profile_module()
    rows = closure_rows()
    outputs: dict[Path, bytes] = {}
    inventory: list[dict[str, Any]] = []
    variant_inventory: list[dict[str, Any]] = []
    total_formulas = 0
    total_protected = 0
    total_added = 0
    for number, closure in enumerate(rows, 1):
        identity = f"OLP-{number:04d}"
        source = source_latn(number)
        if not source.is_file():
            raise RuntimeError(f"missing canonical Latn surface: {source}")
        source_raw = source.read_bytes()
        source_text = source_raw.decode("utf-8-sig")
        texts = profile.profile_texts(source_text)
        if profile.strip_controls(texts["Latn"]) != profile.strip_controls(source_text):
            raise RuntimeError(f"{identity}: Latn visible text changed during formula isolation")
        latn_payloads = lri_payloads(texts["Latn"], profile)
        for script in ("Cyrl", "Arab"):
            if profile.unisolated_latin_letters(texts[script], script):
                raise RuntimeError(f"{identity}/{script}: unisolated Latin prose remains")
            if lri_payloads(texts[script], profile) != latn_payloads:
                raise RuntimeError(f"{identity}/{script}: protected span bytes/order changed")
        replay = formula_replay_payloads(texts["Latn"], profile)
        expected_formulas = int(closure["math_segment_count"])
        if len(replay) != expected_formulas:
            raise RuntimeError(
                f"{identity}: formula appendix contains {len(replay)} literals, closure requires {expected_formulas}"
            )
        total_formulas += len(replay)
        total_protected += len(latn_payloads)
        total_added += texts["Latn"].count(profile.LRI) - source_text.count(profile.LRI)
        surfaces: list[dict[str, Any]] = []
        for script in SCRIPTS:
            raw = texts[script].encode("utf-8")
            path = OUTPUT / script / f"{identity}.txt"
            outputs[path] = raw
            surfaces.append(binding(path, raw, f"IL-{script}-v0.3_formula_safe_profile"))
        inventory.append(
            {
                "olp_id": identity,
                "source_latn": binding(source, source_raw, "canonical_interturkic_latn_input"),
                "formula_replay_literals": len(replay),
                "protected_ltr_spans": len(latn_payloads),
                "surfaces": surfaces,
            }
        )
    closure_by_id = {row["closure_id"]: row for row in rows}
    variant_sources = sorted(V01_VARIANT_LATN.glob("OLP-*.txt"))
    if len(variant_sources) != 22:
        raise RuntimeError(f"sparse mathematics variant input count differs: {len(variant_sources)}")
    for source in variant_sources:
        identity = source.stem
        if identity not in closure_by_id:
            raise RuntimeError(f"variant identity outside 722-record closure: {identity}")
        source_raw = source.read_bytes()
        source_text = source_raw.decode("utf-8-sig")
        texts = profile.profile_texts(source_text)
        if profile.strip_controls(texts["Latn"]) != profile.strip_controls(source_text):
            raise RuntimeError(f"{identity}/variant: Latn visible text changed")
        latn_payloads = lri_payloads(texts["Latn"], profile)
        replay = formula_replay_payloads(texts["Latn"], profile)
        expected_formulas = int(closure_by_id[identity]["math_segment_count"])
        if len(replay) != expected_formulas:
            raise RuntimeError(
                f"{identity}/variant: formula appendix contains {len(replay)} literals, closure requires {expected_formulas}"
            )
        surfaces: list[dict[str, Any]] = []
        for script in SCRIPTS:
            if script != "Latn" and profile.unisolated_latin_letters(texts[script], script):
                raise RuntimeError(f"{identity}/variant/{script}: unisolated Latin prose remains")
            if lri_payloads(texts[script], profile) != latn_payloads:
                raise RuntimeError(f"{identity}/variant/{script}: protected span bytes/order changed")
            raw = texts[script].encode("utf-8")
            path = OUTPUT.parent / "variants" / "V02-SPARSE-LX.MATHEMATICS" / script / source.name
            outputs[path] = raw
            surfaces.append(binding(path, raw, f"V02_sparse_mathematics_IL-{script}-v0.3_profile"))
        variant_inventory.append(
            {
                "variant_id": "V02-SPARSE-LX.MATHEMATICS",
                "olp_id": identity,
                "source_latn": binding(source, source_raw, "selected_sparse_mathematics_latn_input"),
                "formula_replay_literals": len(replay),
                "surfaces": surfaces,
            }
        )
    closure_raw = CLOSURE.read_bytes()
    module_raw = PROFILE_MODULE.read_bytes()
    profile_table = PROJECT / "03_register" / "SCRIPT_PROFILES_V03.tsv"
    decisions = PROJECT / "03_register" / "SCRIPT_PROFILE_V03_DECISIONS.json"
    lexicon = PROJECT / "03_register" / "LEXICON.tsv"
    morphemes = PROJECT / "03_register" / "MORPHEMES.tsv"
    manifest: dict[str, Any] = {
        "schema_version": "interturkic-script-profiles-olp0722-manifest-v1",
        "scope": {"first": "OLP-0001", "last": "OLP-0722", "records": 722, "base_surfaces": 2166, "variant_surfaces": 66},
        "authority": {
            "frozen_english_source_commit": SOURCE_COMMIT,
            "frozen_english_is_sole_semantic_authority": True,
            "service_canons": ["CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG"],
            "service_canon_weights": [1, 1, 1, 1, 1, 1],
            "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
            "closure": binding(CLOSURE, closure_raw, "exact_722_record_source_closure"),
        },
        "profile_ids": ["IL-Latn-v0.3", "IL-Cyrl-v0.3", "IL-Arab-v0.3"],
        "profile_inputs": [
            binding(PROFILE_MODULE, module_raw, "deterministic_profile_implementation"),
            binding(profile_table, profile_table.read_bytes(), "profile_contract"),
            binding(decisions, decisions.read_bytes(), "mapping_choice_motivations_and_alternatives"),
            binding(lexicon, lexicon.read_bytes(), "selected_canon_lexeme_script_forms"),
            binding(morphemes, morphemes.read_bytes(), "selected_controlled_morpheme_script_forms"),
        ],
        "counts": {
            "records": 722,
            "script_surfaces": 2166,
            "sparse_variant_olp_records": 22,
            "sparse_variant_surfaces": 66,
            "formula_replay_literals": total_formulas,
            "protected_ltr_spans": total_protected,
            "new_formula_isolates_added": total_added,
            "unisolated_latin_letters_in_cyrl_prose": 0,
            "unisolated_latin_letters_in_arab_prose": 0,
            "human_gates": 0,
        },
        "records": inventory,
        "variants": variant_inventory,
        "readiness": {
            "construction_complete": True,
            "deterministic_validation_required": True,
            "human_review_required": False,
            "publication_may_be_blocked_by_human_action": False,
        },
    }
    manifest["document_payload_sha256"] = payload(manifest, "document_payload_sha256")
    return outputs, manifest


def command_build() -> None:
    outputs, manifest = build_expected()
    for path, raw in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_bytes(emitted(manifest))
    print(
        f"PASS build records={manifest['counts']['records']} surfaces={manifest['counts']['script_surfaces']} "
        f"formulas={manifest['counts']['formula_replay_literals']} manifest={MANIFEST}"
    )


def command_validate() -> None:
    outputs, expected_manifest = build_expected()
    for path, raw in outputs.items():
        if not path.is_file() or path.read_bytes() != raw:
            raise RuntimeError(f"generated profile differs from deterministic rebuild: {path}")
    expected_names = {f"OLP-{number:04d}.txt" for number in range(1, 723)}
    for script in SCRIPTS:
        actual_names = {path.name for path in (OUTPUT / script).glob("*.txt")}
        if actual_names != expected_names:
            raise RuntimeError(f"{script}: generated inventory is not exact OLP-0001..0722")
        variant_names = {path.name for path in (OUTPUT.parent / "variants" / "V02-SPARSE-LX.MATHEMATICS" / script).glob("*.txt")}
        expected_variant_names = {path.name for path in V01_VARIANT_LATN.glob("OLP-*.txt")}
        if variant_names != expected_variant_names or len(variant_names) != 22:
            raise RuntimeError(f"{script}: sparse mathematics variant inventory differs")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest != expected_manifest:
        raise RuntimeError("profile manifest differs from deterministic rebuild")
    if manifest["document_payload_sha256"] != payload(manifest, "document_payload_sha256"):
        raise RuntimeError("profile manifest payload hash mismatch")
    print(
        f"PASS validate records=722 surfaces=2166 variants=66 formulas={manifest['counts']['formula_replay_literals']} "
        "cyrl_latin=0 arab_latin=0"
    )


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
