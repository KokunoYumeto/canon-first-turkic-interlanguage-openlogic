#!/usr/bin/env python3
"""Assemble the public GitHub tree and source/provenance release asset.

This builder intentionally excludes credentials, user/session transcripts,
absolute machine paths, and abandoned temporary files. It includes the complete
reader corpus, exact semantic records, current register, linguistic decisions,
source closure, QA tooling, a separate comprehensive large-ledger archive, and
the three independently published reader PDFs.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
RELEASE = HERE / "releases" / "canon_first_interturkic_olp0722_v02"
REPO = RELEASE / "github_repo"
ARTIFACTS = RELEASE / "artifacts"
V01 = HERE / "canon_first_corpus_v01"
EXT = HERE / "olp_0643_0722_extension"
PROFILES = HERE / "canon_first_corpus_olp0722"
PDF_DIR = PROJECT / "output" / "pdf"
AUTHORITY = PROJECT.parent / "open_logic" / "olp_tr_9620cc7" / "control" / "CLOSURE_0722.csv"
REPO_URL = "https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic"
CONCEPT_DOI = "10.5281/zenodo.22104592"
PDF_NAMES = [
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
]
COMPLETE_PROVENANCE_NAME = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip"
COMPLETE_PROVENANCE_INPUTS = (
    "04_pipeline/PROVISIONAL_READER_CHOICE_INVENTORY_V01.jsonl",
    "04_pipeline/PROVISIONAL_READER_CHOICE_INVENTORY_V01.summary.json",
    "04_pipeline/OLP0001_CANON_SELECTION_POLICY_V05.pending.json",
    "04_pipeline/OLP0001_CANON_FIRST_DISPOSITIONS.json",
    "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json",
    "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.decisions.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_links.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.decision.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_link.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.md",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.builder.py",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.validator.py",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.hostile_tests.py",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.overlays.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.source_receipts.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.overlay.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.source_receipt.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.md",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.builder.py",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.validator.py",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.hostile_tests.py",
    "output/pdf/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json",
)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def emitted(value: Any) -> bytes:
    return canonical(value) + b"\n"


def copy_file(source: Path, target: Path) -> None:
    if not source.is_file():
        raise RuntimeError(f"required release input missing: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def copy_tree(source: Path, target: Path, pattern: str = "*") -> None:
    files = sorted(path for path in source.rglob(pattern) if path.is_file())
    if not files:
        raise RuntimeError(f"required release tree is empty: {source}/{pattern}")
    for path in files:
        copy_file(path, target / path.relative_to(source))


def read_closure() -> list[dict[str, str]]:
    rows = list(csv.DictReader(AUTHORITY.open("r", encoding="utf-8-sig", newline="")))
    ids = [row["closure_id"] for row in rows]
    if ids != [f"OLP-{number:04d}" for number in range(1, 723)]:
        raise RuntimeError("public source closure is not exact OLP-0001..0722")
    return rows


def verify_inputs() -> dict[str, Any]:
    closure = read_closure()
    v01_manifest = json.loads((V01 / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json").read_bytes())
    extension_manifest = json.loads((EXT / "built" / "OLP-0643-0722.extension.manifest.json").read_bytes())
    profile_manifest = json.loads((PROFILES / "INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json").read_bytes())
    if v01_manifest.get("counts", {}).get("olp_records") != 642:
        raise RuntimeError("V01 predecessor is not exact 642-record corpus")
    if extension_manifest.get("counts", {}).get("olp_records") != 80:
        raise RuntimeError("closure extension is not exact 80-record corpus")
    if profile_manifest.get("counts", {}).get("records") != 722 or profile_manifest.get("counts", {}).get("script_surfaces") != 2166:
        raise RuntimeError("V03 script-profile manifest is not exact 722-record/2166-surface corpus")
    if profile_manifest.get("counts", {}).get("unisolated_latin_letters_in_cyrl_prose") != 0 or profile_manifest.get("counts", {}).get("unisolated_latin_letters_in_arab_prose") != 0:
        raise RuntimeError("V03 script profiles retain mixed-script prose")
    for script in ("Latn", "Cyrl", "Arab"):
        files = sorted((PROFILES / "scripts" / script).glob("OLP-*.txt"))
        if len(files) != 722:
            raise RuntimeError(f"{script}: V03 script surface count is not 722")
        variants = sorted((PROFILES / "variants" / "V02-SPARSE-LX.MATHEMATICS" / script).glob("OLP-*.txt"))
        if len(variants) != 22:
            raise RuntimeError(f"{script}: V03 sparse mathematics variant count is not 22")
    for name in (
        "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.jsonl",
        "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.manifest.json",
    ):
        if not (PROFILES / name).is_file():
            raise RuntimeError(f"per-unit precedent binding missing: {name}")
    for name in PDF_NAMES:
        if not (PDF_DIR / name).is_file():
            raise RuntimeError(f"reader PDF missing: {name}")
    for relative in COMPLETE_PROVENANCE_INPUTS:
        if not (PROJECT / relative).is_file():
            raise RuntimeError(f"complete decision provenance input missing: {relative}")
    if not (PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json").is_file():
        raise RuntimeError("reader PDF QA receipt missing")
    return {"closure": closure, "v01": v01_manifest, "extension": extension_manifest, "profiles": profile_manifest}


def readme() -> str:
    links = "\n".join(
        [
            f"- [Latin reader PDF]({REPO_URL}/releases/latest/download/{PDF_NAMES[0]})",
            f"- [Cyrillic reader PDF]({REPO_URL}/releases/latest/download/{PDF_NAMES[1]})",
            f"- [Arabic reader PDF]({REPO_URL}/releases/latest/download/{PDF_NAMES[2]})",
            f"- [Zenodo concept DOI](https://doi.org/{CONCEPT_DOI})",
        ]
    )
    return f"""# Canon-First Inter-Turkic Open Logic

This repository preserves a complete 722-record reader edition of the Open Logic Project in a controlled constructed Inter-Turkic register.

{links}

## What is here

- `corpus/scripts/`: readable OLP-0001 through OLP-0722 base surfaces in Latin, clean Cyrillic, and clean Arabic profiles.
- `corpus/variants/V02-SPARSE-LX.MATHEMATICS/`: the canon-supported sparse mathematics lexical variant for its 22 applicable records in all three scripts.
- `corpus/semantics/`: 722 exact-source semantic records. Frozen English bytes are the sole semantic authority.
- `corpus/structured-units-v01/`: the validated predecessor unit and receipt records for OLP-0001 through OLP-0642.
- `catalog/`: the Latin linguistic catalogs for the 642-reader predecessor and the 80-record retained closure extension.
- `provenance/decisions/`: register selection, architecture, per-unit linguistic motivations, alternatives, equal-six-canon basis notes, witness use, uncertainty, and an exact precedent-method binding for every semantic unit.
- `provenance/source-closure/`: the exact 722-row source inventory.
- `register/`: the controlled register, lexicon, morphemes, and script profiles.
- `toolchain/`: deterministic extension, corpus, PDF, and release builders/validators.

## Scope

OLP-0001 through OLP-0642 are the 642 modules reachable from the ordinary Open Logic reader graph. OLP-0643 through OLP-0722 are 80 retained modules outside that graph. Both groups belong to the frozen 722-file source closure and are included in every PDF.

## Language authority

The Inter-Turkic wording is not Turkish and is not an edition of any single named Turkic language. Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur are equal service canons. Turkish is witness-only and is never a pivot, default, weight, or tie-break. Latin, Cyrillic, and Arabic are synchronized projections of the same linguistic surface, not separate semantic translations. V03 uses explicit canon-selected lexeme and morpheme target forms when unambiguous, then an exhaustive documented residual mapping; protected formulas remain byte-exact LTR islands.

The semantic authority is the exact English source at Open Logic commit `9620cc73f9c8e0ad003c514a5d3748f29611c4c0`. Formula strings are preserved byte-for-byte as searchable TeX source text in the structured reader.

## Reproducibility

The release assets include a source/provenance ZIP, a separate comprehensive decision-provenance ZIP containing the canonical large choice ledgers and occurrence links, a SHA-256 inventory, three searchable PDFs with clickable contents and outlines, and sanitized publication receipts. Temporary partial files, credentials, task transcripts, and private machine paths are not published.

## License and attribution

This adaptation is distributed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). The original material is attributed to the Open Logic Project. This adaptation does not imply endorsement by the original project.
"""


def license_notice() -> str:
    return """# License

Creative Commons Attribution 4.0 International (CC BY 4.0)

<https://creativecommons.org/licenses/by/4.0/>

You may share and adapt the material for any purpose, provided appropriate credit is given, a link to the license is supplied, and changes are indicated.

Original source: Open Logic Project. This controlled Inter-Turkic edition is an adaptation and does not imply endorsement by the original project.
"""


def release_notes() -> str:
    return """# Complete 722-record reader edition

This release adds the three reader-facing Latin, Cyrillic, and Arabic PDFs and closes the exact frozen Open Logic inventory through OLP-0722.

- 722 semantic records: 642 reader-reachable plus 80 retained closure records
- one canon-first Inter-Turkic linguistic surface under six equally weighted service canons
- Turkish retained only as a comparison witness, never as a translation pivot
- 2,166 clean V03 script surfaces with formula-safe LTR isolates
- searchable PDFs with clickable contents and all 722 records in the outline
- complete source, per-unit motivations, alternatives, six-canon notes, manifests, hashes, and deterministic builders

The Cyrillic and Arabic editions correct the mixed-script residue in the predecessor mechanical profiles. The frozen English source at commit `9620cc73f9c8e0ad003c514a5d3748f29611c4c0` remains the sole semantic authority.
"""


def citation() -> str:
    return f"""cff-version: 1.2.0
message: "If you use this edition, cite the Zenodo record."
title: "Canon-First Inter-Turkic Open Logic: Complete 722-Record Reader Edition"
type: dataset
authors:
  - name: "Open Interlanguage Project"
version: "2.0.0"
doi: "{CONCEPT_DOI}"
license: CC-BY-4.0
repository-code: "{REPO_URL}"
"""


def build_repo(stage: Path, state: dict[str, Any]) -> None:
    (stage / "README.md").write_text(readme(), encoding="utf-8", newline="\n")
    (stage / "LICENSE.md").write_text(license_notice(), encoding="utf-8", newline="\n")
    (stage / "CITATION.cff").write_text(citation(), encoding="utf-8", newline="\n")
    (stage / "RELEASE_NOTES.md").write_text(release_notes(), encoding="utf-8", newline="\n")
    # Exact source/formula bytes must never be changed by Git EOL filters.
    (stage / ".gitattributes").write_text("* -text\n", encoding="ascii", newline="\n")

    # Complete readable surfaces.
    for script in ("Latn", "Cyrl", "Arab"):
        copy_tree(PROFILES / "scripts" / script, stage / "corpus" / "scripts" / script, "OLP-*.txt")
        copy_tree(
            PROFILES / "variants" / "V02-SPARSE-LX.MATHEMATICS" / script,
            stage / "corpus" / "variants" / "V02-SPARSE-LX.MATHEMATICS" / script,
            "OLP-*.txt",
        )

    # Exact semantics: predecessor records plus new tail records.
    for number in range(1, 643):
        identity = f"OLP-{number:04d}.units.json"
        copy_file(PROJECT / "02_semantics" / "units" / identity, stage / "corpus" / "semantics" / identity)
    copy_tree(EXT / "built" / "semantics", stage / "corpus" / "semantics", "OLP-*.units.json")

    copy_tree(V01 / "units", stage / "corpus" / "structured-units-v01", "OLP-*.json")
    copy_tree(V01 / "receipts", stage / "corpus" / "receipts-v01", "OLP-*.json")
    copy_file(V01 / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json", stage / "corpus" / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json")
    copy_file(EXT / "built" / "OLP-0643-0722.extension.manifest.json", stage / "corpus" / "OLP-0643-0722.extension.manifest.json")
    copy_file(PROFILES / "INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json", stage / "corpus" / "INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json")

    copy_file(HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.latn.catalog.jsonl", stage / "catalog" / "CANON_FIRST_CORPUS_DERIVATION_V01.latn.catalog.jsonl")
    copy_file(EXT / "built" / "OLP-0643-0722.latn.catalog.jsonl", stage / "catalog" / "OLP-0643-0722.latn.catalog.jsonl")

    for name in (
        "REGISTER_SPEC.md", "LEXICON.tsv", "MORPHEMES.tsv", "SCRIPT_PROFILES.tsv",
        "SCRIPT_PROFILES_V03.tsv", "SCRIPT_PROFILE_V03_DECISIONS.json",
        "INTERLANGUAGE_PRECEDENT_BINDING_V02.json",
    ):
        copy_file(PROJECT / "03_register" / name, stage / "register" / name)

    copy_file(AUTHORITY, stage / "provenance" / "source-closure" / "CLOSURE_0722.csv")
    canon_root = PROJECT / "01_authority" / "language_canons"
    copy_file(canon_root / "GLOBAL_PUBLICATION_CURRENT.json", stage / "provenance" / "canon" / "GLOBAL_PUBLICATION_CURRENT.json")
    copy_file(
        canon_root / "global_publications" / "turkic-global-canon-20260822-v3" / "GLOBAL_PUBLICATION_BUNDLE.json",
        stage / "provenance" / "canon" / "turkic-global-canon-20260822-v3" / "GLOBAL_PUBLICATION_BUNDLE.json",
    )
    for lane in ("PRECEDENT-PAN-TURKIC", "PRECEDENT-PAN-TURKIC-SUCCESSOR-20260821"):
        lane_root = canon_root / "evidence-only" / lane
        for name in ("MANIFEST.jsonl", "PRECEDENT_ASSERTIONS.jsonl", "CANON_REVIEWS.jsonl"):
            copy_file(lane_root / name, stage / "provenance" / "interlanguage-precedents" / lane / name)
        receipt = lane_root / "BUILD_RECEIPT.json"
        if receipt.exists():
            copy_file(receipt, stage / "provenance" / "interlanguage-precedents" / lane / receipt.name)
    copy_tree(EXT / "translations", stage / "provenance" / "decisions" / "OLP-0643-0722", "*.translation.json")
    copy_tree(EXT / "scaffolds", stage / "provenance" / "exact-source-partitions" / "OLP-0643-0722", "*.scaffold.json")
    copy_file(
        PROFILES / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.jsonl",
        stage / "provenance" / "decisions" / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.jsonl",
    )
    copy_file(
        PROFILES / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.manifest.json",
        stage / "provenance" / "decisions" / "INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.manifest.json",
    )
    decision_files = [
        "04_pipeline/OLP0001_CANON_SELECTION_POLICY_V05.pending.json",
        "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json",
        "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json",
        "04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json",
        "04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.worklist.json",
        "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json",
        "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json",
    ]
    for relative in decision_files:
        source = PROJECT / relative
        if source.exists():
            copy_file(source, stage / "provenance" / "decisions" / source.name)

    tool_files = [
        "05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.builder.py",
        "05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.catalog_tool.py",
        "05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.validator.py",
        "05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.hostile_tests.py",
        "05_interlanguage/build_olp_0643_0722_extension.py",
        "05_interlanguage/INTERTURKIC_SCRIPT_PROFILES_V03.py",
        "05_interlanguage/build_script_profiles_olp0722.py",
        "05_interlanguage/build_precedent_unit_bindings_olp0722.py",
        "05_interlanguage/build_reader_pdfs_olp0722.py",
        "05_interlanguage/build_olp0722_public_release.py",
        "06_tests/validate_reader_pdfs_olp0722.py",
        "06_tests/write_pdf_visual_qa_receipt.py",
        "05_interlanguage/releases/canon_first_interturkic_olp0722_v02/github_publish_olp0722_v02.py",
        "05_interlanguage/releases/canon_first_interturkic_olp0722_v02/zenodo_publish_olp0722_v02.py",
    ]
    for relative in tool_files:
        source = PROJECT / relative
        copy_file(source, stage / "toolchain" / source.name)

    qa_files = [
        PROJECT / "06_tests" / "VALIDATION_RECEIPT.json",
        PROJECT / "06_tests" / "PROJECT_QA_RECEIPT_V03.schema.json",
        PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json",
        PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json",
    ]
    for source in qa_files:
        if source.exists():
            copy_file(source, stage / "provenance" / "qa" / source.name)

    metadata = {
        "schema_version": "canon-first-interturkic-openlogic-olp0722-public-tree-v1",
        "release_id": "canon-first-interturkic-openlogic-olp0722-v02",
        "source_commit": "9620cc73f9c8e0ad003c514a5d3748f29611c4c0",
        "scope": {"records": 722, "reader_reachable": 642, "retained_closure": 80, "scripts": ["Latn", "Cyrl", "Arab"], "sparse_variant_records": 22, "sparse_variant_surfaces": 66},
        "script_profile_ids": ["IL-Latn-v0.3", "IL-Cyrl-v0.3", "IL-Arab-v0.3"],
        "authority": {
            "frozen_english_is_sole_semantic_authority": True,
            "service_canons": ["CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG"],
            "service_canon_weights": [1, 1, 1, 1, 1, 1],
            "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
        },
        "publication": {"github": REPO_URL, "zenodo_concept_doi": CONCEPT_DOI, "access": "public"},
        "human_gate": False,
    }
    (stage / "EDITION_METADATA.json").write_bytes(emitted(metadata))


def inventory(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        if relative in {"RELEASE_MANIFEST.json", "SHA256SUMS"}:
            continue
        raw = path.read_bytes()
        # Construct the private-prefix guard at runtime so this source file
        # can itself be shipped in the reproducibility toolchain without
        # tripping its own artifact-content check.
        private_prefixes = (
            ("C:" + "\\" + "Users" + "\\").encode("ascii"),
            ("C:" + "/" + "Users" + "/").encode("ascii"),
        )
        if any(prefix in raw for prefix in private_prefixes):
            raise RuntimeError(f"absolute private machine path in public artifact: {relative}")
        lowered = relative.casefold()
        if "token" in lowered or "credential" in lowered or "secret" in lowered:
            raise RuntimeError(f"credential-like public filename rejected: {relative}")
        rows.append({"path": relative, "bytes": len(raw), "sha256": sha(raw)})
    return rows


def finalize_manifest(stage: Path) -> dict[str, Any]:
    rows = inventory(stage)
    counts = {
        "files": len(rows),
        "bytes": sum(row["bytes"] for row in rows),
        "script_surfaces": sum(row["path"].startswith("corpus/scripts/") for row in rows),
        "sparse_variant_surfaces": sum(row["path"].startswith("corpus/variants/V02-SPARSE-LX.MATHEMATICS/") for row in rows),
        "semantic_records": sum(row["path"].startswith("corpus/semantics/") for row in rows),
        "translation_decision_records": sum("provenance/decisions/OLP-0643-0722/" in row["path"] for row in rows),
    }
    if counts["script_surfaces"] != 2166 or counts["sparse_variant_surfaces"] != 66 or counts["semantic_records"] != 722 or counts["translation_decision_records"] != 80:
        raise RuntimeError(f"public inventory census differs: {counts}")
    manifest = {
        "schema_version": "canon-first-interturkic-openlogic-release-manifest-v1",
        "release_id": "canon-first-interturkic-openlogic-olp0722-v02",
        "counts": counts,
        "files": rows,
        "content_set_sha256": sha(canonical(rows)),
    }
    (stage / "RELEASE_MANIFEST.json").write_bytes(emitted(manifest))
    all_rows = inventory(stage)
    sums = "".join(f"{row['sha256']}  {row['path']}\n" for row in all_rows if row["path"] != "SHA256SUMS")
    (stage / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    return manifest


def reproducible_zip(root: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix()
            info = zipfile.ZipInfo(f"CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722/{relative}")
            info.date_time = (1980, 1, 1, 0, 0, 0)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def verify_zip(path: Path, expected_files: int) -> dict[str, Any]:
    with zipfile.ZipFile(path, "r") as archive:
        bad = archive.testzip()
        files = [item for item in archive.infolist() if not item.is_dir()]
        if bad or len(files) != expected_files:
            raise RuntimeError(f"release ZIP verification failed: bad={bad} files={len(files)} expected={expected_files}")
    return {"filename": path.name, "bytes": path.stat().st_size, "sha256": sha_file(path), "members": len(files)}


def reproducible_selected_zip(items: tuple[str, ...], output: Path) -> None:
    """Stream exact large provenance files into a deterministic Zip64 archive."""
    output.parent.mkdir(parents=True, exist_ok=True)
    prefix = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE"
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for relative in sorted(items):
            source = PROJECT / relative
            info = zipfile.ZipInfo(f"{prefix}/{Path(relative).as_posix()}")
            info.date_time = (1980, 1, 1, 0, 0, 0)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            with source.open("rb") as input_handle, archive.open(info, "w", force_zip64=True) as output_handle:
                shutil.copyfileobj(input_handle, output_handle, length=8 * 1024 * 1024)


def build() -> None:
    state = verify_inputs()
    RELEASE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="olp0722-public-", dir=RELEASE) as temporary:
        stage = Path(temporary) / "repo"
        stage.mkdir()
        build_repo(stage, state)
        manifest = finalize_manifest(stage)
        if REPO.exists():
            if REPO.name != "github_repo" or REPO.parent != RELEASE:
                raise RuntimeError("refusing to replace unrecognized public staging tree")
            shutil.rmtree(REPO)
        shutil.move(str(stage), str(REPO))

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    source_zip = ARTIFACTS / "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip"
    reproducible_zip(REPO, source_zip)
    source_info = verify_zip(source_zip, manifest["counts"]["files"] + 2)
    assets = [source_info]
    complete_provenance = ARTIFACTS / COMPLETE_PROVENANCE_NAME
    reproducible_selected_zip(COMPLETE_PROVENANCE_INPUTS, complete_provenance)
    assets.append(verify_zip(complete_provenance, len(COMPLETE_PROVENANCE_INPUTS)))
    for name in PDF_NAMES:
        source = PDF_DIR / name
        target = ARTIFACTS / name
        copy_file(source, target)
        raw = target.read_bytes()
        assets.append({"filename": name, "bytes": len(raw), "sha256": sha(raw)})
    asset_manifest = {
        "schema_version": "canon-first-interturkic-openlogic-publication-assets-v1",
        "release_id": "canon-first-interturkic-openlogic-olp0722-v02",
        "assets": assets,
    }
    (ARTIFACTS / "PUBLICATION_ASSET_MANIFEST.json").write_bytes(emitted(asset_manifest))
    sums = "".join(f"{item['sha256']}  {item['filename']}\n" for item in assets)
    (ARTIFACTS / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    print(json.dumps({"repo": REPO.as_posix(), "manifest": manifest["counts"], "assets": assets}, indent=2))


if __name__ == "__main__":
    build()
