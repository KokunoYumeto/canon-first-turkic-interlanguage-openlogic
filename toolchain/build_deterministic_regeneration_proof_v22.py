#!/usr/bin/env python3
"""Build the deterministic generated-TeX identity proof for release v2.2.0.

This is deliberately a non-TeX verifier.  It binds the frozen semantic
authority, exact builder, three formula inventories, three grammar receipts,
archived generated TeX sources, final PDFs, and structural QA report.  It does
not claim that arbitrary LuaLaTeX installations produce byte-identical PDFs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import runpy
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
RELEASE = HERE.parent
INTERLANGUAGE = RELEASE.parent.parent
REPO = RELEASE / "github_repo"
QA = RELEASE / "qa"
RENDERING = RELEASE / "provenance" / "rendering"
GENERATED = RENDERING / "generated"
ARTIFACTS = RELEASE / "artifacts"
OUTPUT = RENDERING / "DETERMINISTIC_REGENERATION_V22.json"

VERSION = "2.2.0"
SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
FORMULA_PAYLOAD_SHA256 = "5fa8d80a79342b62dead02a38bffc1e1dd86edcf935bac08645017bb6d7e0173"
EXPECTED_BUILDER_SHA256 = "45f6fe949a987dc0c15b60cb136c75d02365c9863518aaef4c68305804534bda"
EXPECTED_GENERATED = {
    "Latn": "920fa2beac0c7c970ed0f4795898a44699950eb73636608a0b54f15d1d2e33c5",
    "Cyrl": "b6df9601f54895243b7552cce1b7ef6637aabb95a89402cc99b2e15f519d987d",
    "Arab": "1a4064a55a5b99395a2e487a14c5d66b1d86806d2a13787007673edb6d65096d",
}
EXPECTED_PDFS = {
    "Latn": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
        "bytes": 3_330_477,
        "pages": 902,
        "sha256": "204a370adab407c93a88a0621c8a54dc4b5b38221aa261955971221cfb92a631",
    },
    "Cyrl": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
        "bytes": 3_405_355,
        "pages": 948,
        "sha256": "ea0e17c6159901f192fc5e14f62a273cd383b6be72494f23a3975751034a755f",
    },
    "Arab": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
        "bytes": 12_324_346,
        "pages": 1105,
        "sha256": "1a8b8fa9174d7d8b04e58765beafa13b12ce527d6b8cc8d4be4c29b832339416",
    },
}


class ProofError(RuntimeError):
    pass


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require_file(path: Path) -> Path:
    if not path.is_file():
        raise ProofError(f"required file is missing: {path.name}")
    return path


def identity(path: Path, public_path: str) -> dict[str, Any]:
    raw = require_file(path).read_bytes()
    return {"path": public_path, "bytes": len(raw), "sha256": sha256_bytes(raw)}


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(require_file(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ProofError(f"JSON root is not an object: {path.name}")
    return value


def require_equal(observed: Any, expected: Any, label: str) -> None:
    if observed != expected:
        raise ProofError(f"{label} differs: {observed!r} != {expected!r}")


def formula_payload(inventory: dict[str, Any]) -> str:
    records = inventory.get("records_inventory")
    if not isinstance(records, list) or len(records) != 722:
        raise ProofError("formula inventory is not exactly 722 records")
    parts: list[str] = []
    literal_count = 0
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("literals"), list):
            raise ProofError("formula inventory contains a malformed record")
        literals = record["literals"]
        if not all(isinstance(value, str) for value in literals):
            raise ProofError("formula inventory contains a non-string literal")
        literal_count += len(literals)
        parts.append("\n".join(literals) + ("\n" if literals else ""))
    require_equal(literal_count, 40_123, "formula literal count")
    return sha256_bytes("".join(parts).encode("utf-8"))


def validate_authority() -> list[dict[str, Any]]:
    closure_path = REPO / "provenance" / "source-closure" / "CLOSURE_0722.csv"
    with require_file(closure_path).open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require_equal(len(rows), 722, "source-closure row count")
    require_equal({row.get("source_commit") for row in rows}, {SOURCE_COMMIT}, "source-closure commit set")

    profile_path = REPO / "corpus" / "INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json"
    profile = read_json(profile_path)
    require_equal(profile.get("authority", {}).get("frozen_english_source_commit"), SOURCE_COMMIT, "profile authority")
    counts = profile.get("counts", {})
    require_equal(counts.get("records"), 722, "profile record count")
    require_equal(counts.get("formula_replay_literals"), 40_123, "profile formula count")
    require_equal(counts.get("script_surfaces"), 2_166, "profile surface count")

    derivation_path = REPO / "corpus" / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json"
    derivation = read_json(derivation_path)
    require_equal(derivation.get("counts", {}).get("olp_records"), 642, "reader-reachable record count")
    require_equal(derivation.get("counts", {}).get("semantic_units"), 5_276, "reader-reachable unit count")

    extension_path = REPO / "corpus" / "OLP-0643-0722.extension.manifest.json"
    extension = read_json(extension_path)
    require_equal(extension.get("authority", {}).get("source_commit"), SOURCE_COMMIT, "extension authority")
    require_equal(extension.get("scope", {}).get("olp_records"), 80, "supplement record count")
    require_equal(extension.get("scope", {}).get("semantic_units"), 1_167, "supplement unit count")

    return [
        identity(closure_path, "provenance/source-closure/CLOSURE_0722.csv"),
        identity(profile_path, "corpus/INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json"),
        identity(derivation_path, "corpus/CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json"),
        identity(extension_path, "corpus/OLP-0643-0722.extension.manifest.json"),
    ]


def validate_scripts(structural: dict[str, Any]) -> list[dict[str, Any]]:
    rows = structural.get("scripts")
    if not isinstance(rows, list) or len(rows) != 3:
        raise ProofError("structural QA does not contain three scripts")
    structural_by_script = {row.get("script"): row for row in rows if isinstance(row, dict)}
    results: list[dict[str, Any]] = []
    payload_hashes: set[str] = set()

    for script in ("Latn", "Cyrl", "Arab"):
        grammar_path = QA / f"TYPESETTING_GRAMMAR_{script.upper()}.json"
        inventory_path = QA / f"FORMULA_LITERAL_INVENTORY_{script.upper()}.json"
        tex_path = GENERATED / f"reader-{script}.tex"
        grammar = read_json(grammar_path)
        inventory = read_json(inventory_path)
        require_equal(grammar.get("script"), script, f"{script} grammar script")
        require_equal(grammar.get("open_logic_source_commit"), SOURCE_COMMIT, f"{script} grammar authority")
        require_equal(inventory.get("script"), script, f"{script} inventory script")
        require_equal(inventory.get("source_commit"), SOURCE_COMMIT, f"{script} inventory authority")
        require_equal(inventory.get("records"), 722, f"{script} inventory record count")
        require_equal(inventory.get("literal_count"), 40_123, f"{script} inventory literal count")

        tex = identity(tex_path, f"local-build/generated/reader-{script}.tex")
        require_equal(tex["sha256"], EXPECTED_GENERATED[script], f"{script} generated TeX frozen hash")
        require_equal(grammar.get("generated_tex_sha256"), tex["sha256"], f"{script} grammar/generated TeX binding")
        project_tex = runpy.run_path(str(HERE / "build_release_package_v2_2_0.py"))["project_generated_tex"]
        public_tex, projection = project_tex(tex_path.read_bytes())
        payload_hash = formula_payload(inventory)
        require_equal(payload_hash, FORMULA_PAYLOAD_SHA256, f"{script} ordered formula payload")
        payload_hashes.add(payload_hash)

        expected_pdf = EXPECTED_PDFS[script]
        pdf_path = ARTIFACTS / str(expected_pdf["filename"])
        pdf = identity(pdf_path, f"reader-pdfs/{expected_pdf['filename']}")
        require_equal(pdf["bytes"], expected_pdf["bytes"], f"{script} PDF byte count")
        require_equal(pdf["sha256"], expected_pdf["sha256"], f"{script} PDF hash")
        structural_row = structural_by_script.get(script)
        if not isinstance(structural_row, dict) or structural_row.get("status") != "PASS":
            raise ProofError(f"{script} structural QA is not PASS")
        require_equal(structural_row.get("pdf", {}).get("sha256"), pdf["sha256"], f"{script} structural/PDF binding")
        require_equal(structural_row.get("pdf", {}).get("pages"), expected_pdf["pages"], f"{script} page count")

        results.append(
            {
                "script": script,
                "formula_inventory": identity(inventory_path, f"provenance/qa/FORMULA_LITERAL_INVENTORY_{script.upper()}.json"),
                "grammar_receipt": identity(grammar_path, f"provenance/qa/TYPESETTING_GRAMMAR_{script.upper()}.json"),
                "ordered_formula_payload_sha256": payload_hash,
                "generated_tex": tex,
                "public_generated_tex": {
                    "path": f"provenance/rendering/generated/reader-{script}.tex",
                    "bytes": len(public_tex),
                    "sha256": sha256_bytes(public_tex),
                    "preamble_locator_replacements": projection["preamble_locator_replacements"],
                    "document_body_unchanged": projection["document_body_unchanged"],
                    "document_body_sha256": projection["document_body_sha256"],
                },
                "reader_pdf": {**pdf, "pages": expected_pdf["pages"]},
                "result": "PASS",
            }
        )

    require_equal(payload_hashes, {FORMULA_PAYLOAD_SHA256}, "cross-script ordered formula payload set")
    return results


def build() -> dict[str, Any]:
    canonical_builder = INTERLANGUAGE / "build_reader_pdfs_olp0722_v22.py"
    packaged_builder = HERE / "build_reader_pdfs_olp0722_v22.py"
    canonical_builder_id = identity(canonical_builder, "project/05_interlanguage/build_reader_pdfs_olp0722_v22.py")
    packaged_builder_id = identity(packaged_builder, "toolchain/build_reader_pdfs_olp0722_v22.py")
    require_equal(canonical_builder_id["sha256"], EXPECTED_BUILDER_SHA256, "canonical builder frozen hash")
    require_equal(packaged_builder_id["sha256"], EXPECTED_BUILDER_SHA256, "packaged builder frozen hash")

    structural_path = QA / "READER_PDF_VALIDATION_V22.json"
    structural = read_json(structural_path)
    require_equal(structural.get("status"), "PASS", "structural QA result")
    require_equal(structural.get("scope"), "all", "structural QA scope")
    expected = structural.get("expected", {})
    require_equal(expected.get("version"), VERSION, "structural QA version")
    require_equal(expected.get("record_count_per_script"), 722, "structural QA record count")
    require_equal(expected.get("literal_count_per_script"), 40_123, "structural QA formula count")
    require_equal(expected.get("source_commit"), SOURCE_COMMIT, "structural QA authority")

    inputs = validate_authority()
    profile_module = INTERLANGUAGE / "INTERTURKIC_SCRIPT_PROFILES_V03.py"
    inputs.extend(
        [
            identity(profile_module, "project/05_interlanguage/INTERTURKIC_SCRIPT_PROFILES_V03.py"),
            identity(RELEASE / "ZENODO_DRAFT_RESERVATION.json", "release-evidence/v2.2.0/ZENODO_DRAFT_RESERVATION.json"),
            identity(RENDERING / "OPEN_LOGIC_STYLE_BINDING_V22.json", "provenance/rendering/OPEN_LOGIC_STYLE_BINDING_V22.json"),
        ]
    )
    scripts = validate_scripts(structural)

    return {
        "schema_version": "canon-first-interturkic-deterministic-regeneration-v22-v1",
        "result": "PASS",
        "version": VERSION,
        "source_commit": SOURCE_COMMIT,
        "scope": "generated TeX identity and final reader artifact binding",
        "claim": (
            "The original generated TeX hashes bind the exact builder outputs to the grammar receipts, "
            "frozen semantic authority, ordered formula inventories, final PDFs, and structural QA. "
            "Public generated TeX copies replace only two machine-local preamble locators with the "
            "bundled style snapshot root; original and public hashes are separately bound and every "
            "document-body byte is unchanged. PDF byte reproducibility across arbitrary TeX installations "
            "is not asserted; the released PDF bytes are separately hash-bound."
        ),
        "builder": {
            "canonical": canonical_builder_id,
            "packaged_copy": packaged_builder_id,
            "generate_only_command": "python 05_interlanguage/build_reader_pdfs_olp0722_v22.py --script all --generate-only",
            "compile_command": "python 05_interlanguage/build_reader_pdfs_olp0722_v22.py --script all",
            "compile_engine": "LuaHBTeX 1.25.7 / MiKTeX 26.5, two LuaLaTeX passes per script",
        },
        "authority_counts": {
            "records_per_script": 722,
            "semantic_units": 6_443,
            "protected_formula_literals_per_script": 40_123,
            "script_surfaces": 2_166,
        },
        "content_addressed_inputs": inputs,
        "scripts": scripts,
        "structural_qa": identity(structural_path, "provenance/qa/PDF_QA_V2.2.0.json"),
        "verification_steps": [
            "Verify every content-addressed input byte count and SHA-256.",
            "Verify each formula inventory contains 722 ordered records and 40,123 literals from the frozen source commit.",
            "Replay the ordered literal payload hash and require the same hash for all three scripts.",
            "Verify each archived generated TeX SHA-256 equals its independent grammar receipt hash.",
            "Verify each final reader PDF byte count and SHA-256 equals the complete structural QA receipt.",
        ],
        "human_review_required": False,
    }


def main() -> int:
    proof = build()
    raw = (json.dumps(proof, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(OUTPUT.suffix + ".tmp")
    temporary.write_bytes(raw)
    temporary.replace(OUTPUT)
    print(json.dumps({"result": "PASS", "path": OUTPUT.name, "bytes": len(raw), "sha256": sha256_bytes(raw)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
