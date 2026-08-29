#!/usr/bin/env python3
"""Independent structural, searchability, font, link, and layout QA for the three OLP-0722 PDFs."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pdfplumber
from pypdf import PdfReader


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PDF_DIR = PROJECT / "output" / "pdf"
RECEIPT = PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json"
FILES = {
    "Latn": PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "Cyrl": PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "Arab": PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
}
EXPECTED_ID_SEQUENCE = [f"OLP-{number:04d}" for number in range(1, 723)]
EXPECTED_IDS = set(EXPECTED_ID_SEQUENCE)
VARIANT_DIR = (
    PROJECT
    / "05_interlanguage"
    / "canon_first_corpus_olp0722"
    / "variants"
    / "V02-SPARSE-LX.MATHEMATICS"
    / "Latn"
)
SURFACE_ROOT = PROJECT / "05_interlanguage" / "canon_first_corpus_olp0722" / "scripts"
VARIANT_ROOT = (
    PROJECT
    / "05_interlanguage"
    / "canon_first_corpus_olp0722"
    / "variants"
    / "V02-SPARSE-LX.MATHEMATICS"
)
EXPECTED_URIS = {
    "https://doi.org/10.5281/zenodo.22104592",
    "https://doi.org/10.5281/zenodo.22143428",
    "https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic",
}
PDF_BUILDER_PATH = PROJECT / "05_interlanguage" / "build_reader_pdfs_olp0722.py"
_PDF_BUILDER: Any | None = None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def outline_entries(reader: PdfReader, items: Iterable[Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, list):
            entries.extend(outline_entries(reader, item))
            continue
        title = getattr(item, "title", None)
        if not isinstance(title, str):
            continue
        try:
            page = reader.get_destination_page_number(item)
        except Exception as error:
            raise RuntimeError(f"outline destination cannot be resolved: {title!r}: {error}") from error
        entries.append({"title": title, "page_index": page})
    return entries


def font_rows(path: Path) -> tuple[list[dict[str, str]], str]:
    result = subprocess.run(
        ["pdffonts", str(path)], text=True, encoding="utf-8", errors="replace", capture_output=True
    )
    if result.returncode:
        raise RuntimeError(f"pdffonts failed for {path.name}: {result.stderr[-2000:]}")
    lines = [line.rstrip() for line in result.stdout.splitlines() if line.strip()]
    if len(lines) < 3:
        raise RuntimeError(f"pdffonts returned no font inventory for {path.name}")
    rows: list[dict[str, str]] = []
    for line in lines[2:]:
        fields = re.split(r"\s+", line.strip())
        if len(fields) < 8:
            raise RuntimeError(f"cannot parse pdffonts row for {path.name}: {line}")
        rows.append(
            {
                "name": fields[0],
                "type_and_encoding": " ".join(fields[1:-5]),
                "embedded": fields[-5],
                "subset": fields[-4],
                "unicode": fields[-3],
            }
        )
    if any(row["embedded"] != "yes" for row in rows):
        raise RuntimeError(f"{path.name}: one or more fonts are not embedded")
    return rows, result.stdout


def script_letters(text: str) -> dict[str, int]:
    counts = {"LATIN": 0, "CYRILLIC": 0, "ARABIC": 0}
    for char in text:
        name = unicodedata.name(char, "")
        for script in counts:
            if script in name and unicodedata.category(char).startswith("L"):
                counts[script] += 1
                break
    return counts


def searchable_pages(path: Path, expected_pages: int) -> list[str]:
    result = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", "-eol", "unix", str(path), "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode:
        error = result.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"pdftotext failed for {path.name}: {error[-2000:]}")
    text = result.stdout.decode("utf-8", errors="strict")
    pages = text.split("\f")
    if pages and pages[-1] == "":
        pages.pop()
    if len(pages) != expected_pages:
        raise RuntimeError(
            f"{path.name}: pdftotext page partition mismatch: {len(pages)} != {expected_pages}"
        )
    return pages


def pdf_builder() -> Any:
    global _PDF_BUILDER
    if _PDF_BUILDER is None:
        spec = importlib.util.spec_from_file_location("interturkic_olp0722_pdf_builder", PDF_BUILDER_PATH)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load PDF builder: {PDF_BUILDER_PATH}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PDF_BUILDER = module
    return _PDF_BUILDER


def expected_surface_target_letters(script: str) -> int:
    expected_base = [f"OLP-{number:04d}.txt" for number in range(1, 723)]
    base_paths = sorted((SURFACE_ROOT / script).glob("OLP-*.txt"))
    if [path.name for path in base_paths] != expected_base:
        raise RuntimeError(f"{script}: base surface inventory is not exact OLP-0001..0722")
    variant_paths = sorted((VARIANT_ROOT / script).glob("OLP-*.txt"))
    expected_variants = sorted(path.name for path in VARIANT_DIR.glob("OLP-*.txt"))
    if len(variant_paths) != 22 or [path.name for path in variant_paths] != expected_variants:
        raise RuntimeError(f"{script}: sparse-variant surface inventory is not the exact 22-record set")
    target = {"Latn": "LATIN", "Cyrl": "CYRILLIC", "Arab": "ARABIC"}[script]
    total = 0
    builder = pdf_builder()
    for surface in [*base_paths, *variant_paths]:
        paragraphs, formulas = builder.parse_surface(surface, script)
        total += script_letters("\n".join([*paragraphs, *formulas]))[target]
    return total


def validate_one(script: str, path: Path) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size < 100_000:
        raise RuntimeError(f"missing or implausibly small PDF: {path}")
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise RuntimeError(f"{path.name}: PDF is encrypted")
    if len(reader.pages) < 100:
        raise RuntimeError(f"{path.name}: implausibly few pages for 722 records")
    page_texts = searchable_pages(path, len(reader.pages))
    named_destinations = reader.named_destinations
    entries = outline_entries(reader, reader.outline)
    outline_records = [
        {"olp_id": match.group(0), "page_index": entry["page_index"]}
        for entry in entries
        if (match := re.match(r"OLP-[0-9]{4}\b", entry["title"]))
    ]
    outline_ids = [entry["olp_id"] for entry in outline_records]
    outline_pages = [entry["page_index"] for entry in outline_records]
    if outline_ids != EXPECTED_ID_SEQUENCE:
        raise RuntimeError(f"{path.name}: outline order is not exact OLP-0001..0722")
    if any(page is None or page < 0 or page >= len(reader.pages) for page in outline_pages):
        raise RuntimeError(f"{path.name}: one or more OLP outline destinations are invalid")
    if outline_pages != sorted(outline_pages):
        raise RuntimeError(f"{path.name}: OLP outline destinations are not in document order")

    expected_variant_ids = {path.stem for path in VARIANT_DIR.glob("OLP-*.txt")}
    if len(expected_variant_ids) != 22:
        raise RuntimeError(f"canonical sparse-variant inventory is not exactly 22 records: {VARIANT_DIR}")

    ids: set[str] = set()
    links = 0
    uris: set[str] = set()
    goto_destinations: list[str] = []
    goto_pages: list[int] = []
    extracted_digest = hashlib.sha256()
    letters = {"LATIN": 0, "CYRILLIC": 0, "ARABIC": 0}
    blank_pages: list[int] = []
    sparse_variant_ids: list[str] = []
    current_olp_id: str | None = None
    navigation_token = re.compile(
        r"(OLP-[0-9]{4})|(Sparse\s+mathematics\s+lexical\s+variant)"
    )
    for page_number, page in enumerate(reader.pages, 1):
        box = page.mediabox
        if float(box.width) <= 0 or float(box.height) <= 0:
            raise RuntimeError(f"{path.name}: invalid page box on page {page_number}")
        text = page_texts[page_number - 1]
        if not text.strip():
            blank_pages.append(page_number)
        ids.update(re.findall(r"OLP-[0-9]{4}", text))
        for match in navigation_token.finditer(text):
            if match.group(1):
                current_olp_id = match.group(1)
            else:
                if current_olp_id is None:
                    raise RuntimeError(f"{path.name}: sparse-variant heading has no preceding OLP identity")
                sparse_variant_ids.append(current_olp_id)
        extracted_digest.update(text.encode("utf-8"))
        extracted_digest.update(b"\0")
        page_counts = script_letters(text)
        for key in letters:
            letters[key] += page_counts[key]
        for reference in page.get("/Annots", []) or []:
            annotation = reference.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            links += 1
            action = annotation.get("/A")
            if not action:
                raise RuntimeError(f"{path.name}: link annotation on page {page_number} has no action")
            action_kind = str(action.get("/S", ""))
            if action_kind == "/URI":
                uri = action.get("/URI")
                if not uri:
                    raise RuntimeError(f"{path.name}: URI action on page {page_number} has no URI")
                uris.add(str(uri))
            elif action_kind == "/GoTo":
                destination = str(action.get("/D", ""))
                if not destination or destination not in named_destinations:
                    raise RuntimeError(
                        f"{path.name}: unresolved internal destination on page {page_number}: {destination!r}"
                    )
                target_page = reader.get_destination_page_number(named_destinations[destination])
                if target_page is None or target_page < 0 or target_page >= len(reader.pages):
                    raise RuntimeError(
                        f"{path.name}: invalid internal destination page on page {page_number}: {destination!r}"
                    )
                goto_destinations.append(destination)
                goto_pages.append(target_page)
            else:
                raise RuntimeError(
                    f"{path.name}: unsupported link action on page {page_number}: {action_kind!r}"
                )
    if ids != EXPECTED_IDS:
        raise RuntimeError(f"{path.name}: extracted text does not expose exact OLP-0001..0722 IDs")
    if len(sparse_variant_ids) != 22 or set(sparse_variant_ids) != expected_variant_ids:
        raise RuntimeError(
            f"{path.name}: sparse mathematics variants do not match the exact 22-record inventory: "
            f"found={sparse_variant_ids} expected={sorted(expected_variant_ids)}"
        )
    if len(goto_destinations) != 724 or len(set(goto_destinations)) != 724:
        raise RuntimeError(
            f"{path.name}: internal contents links are not exactly 724 unique destinations: "
            f"count={len(goto_destinations)} unique={len(set(goto_destinations))}"
        )
    if uris != EXPECTED_URIS:
        raise RuntimeError(f"{path.name}: external URI inventory mismatch: {sorted(uris)}")
    if links != len(goto_destinations) + len(uris):
        raise RuntimeError(f"{path.name}: link-action census is internally inconsistent: {links}")
    expected_script = {"Latn": "LATIN", "Cyrl": "CYRILLIC", "Arab": "ARABIC"}[script]
    required_target_letters = expected_surface_target_letters(script)
    if letters[expected_script] < required_target_letters:
        raise RuntimeError(
            f"{path.name}: searchable {expected_script} letters do not cover the complete base/variant "
            f"surface inventory: extracted={letters[expected_script]} required={required_target_letters}"
        )
    if len(blank_pages) > 4:
        raise RuntimeError(f"{path.name}: excessive blank pages: {blank_pages}")

    fonts, _ = font_rows(path)
    non_unicode_fonts = [row["name"] for row in fonts if row["unicode"] != "yes"]
    unexpected_non_unicode_fonts = [
        name for name in non_unicode_fonts if name.split("+")[-1] not in {"CMSY6"}
    ]
    if unexpected_non_unicode_fonts:
        raise RuntimeError(
            f"{path.name}: text fonts without Unicode maps: {unexpected_non_unicode_fonts}"
        )

    log_path = PROJECT / "tmp" / "pdfs" / f"reader-{script}.log"
    if not log_path.is_file():
        raise RuntimeError(f"{path.name}: final LuaLaTeX log is missing: {log_path}")
    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    tex_log_counts = {
        "missing_glyphs": log_text.count("Missing character:"),
        "overfull_boxes": len(re.findall(r"Overfull \\[hv]box", log_text)),
        "underfull_boxes": len(re.findall(r"Underfull \\[hv]box", log_text)),
    }
    if any(tex_log_counts.values()):
        raise RuntimeError(f"{path.name}: final LuaLaTeX log has layout/glyph failures: {tex_log_counts}")
    if f"Output written on reader-{script}.pdf" not in log_text:
        raise RuntimeError(f"{path.name}: final LuaLaTeX log has no successful output marker")

    last_page = len(reader.pages) - 1
    sample_indices = {
        round(step * last_page / 24) for step in range(25)
    }
    sample_indices.update({0, 1, last_page - 1, last_page, outline_pages[641], outline_pages[642]})
    sample_indices = sorted(index for index in sample_indices if 0 <= index <= last_page)
    layout_samples: list[dict[str, Any]] = []
    with pdfplumber.open(path) as document:
        for index in sample_indices:
            page = document.pages[index]
            words = page.extract_words(keep_blank_chars=False)
            overflow = [
                word for word in words
                if float(word["x0"]) < -1
                or float(word["x1"]) > float(page.width) + 1
                or float(word["top"]) < -1
                or float(word["bottom"]) > float(page.height) + 1
            ]
            if overflow:
                raise RuntimeError(f"{path.name}: text box overflow on sampled page {index + 1}")
            layout_samples.append({"page": index + 1, "words": len(words), "overflow_words": 0})

    metadata = reader.metadata or {}
    return {
        "script": script,
        "filename": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "pages": len(reader.pages),
        "outline_olp_records": len(outline_ids),
        "outline_destinations_valid_and_ordered": True,
        "searchable_olp_ids": len(ids),
        "searchable_sparse_variant_records": len(sparse_variant_ids),
        "sparse_variant_olp_ids": sorted(sparse_variant_ids),
        "link_annotations": links,
        "unique_resolvable_internal_links": len(set(goto_destinations)),
        "internal_link_target_page_range": [min(goto_pages), max(goto_pages)],
        "external_uris": sorted(uris),
        "script_letter_counts": letters,
        "required_surface_target_script_letters": required_target_letters,
        "blank_pages": blank_pages,
        "fonts": fonts,
        "all_fonts_embedded": True,
        "non_unicode_symbol_fonts": non_unicode_fonts,
        "tex_log_counts": tex_log_counts,
        "layout_samples": layout_samples,
        "extracted_text_sha256": extracted_digest.hexdigest(),
        "pdf_title": str(metadata.get("/Title", "")),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-receipt", action="store_true")
    args = parser.parse_args()
    rows = []
    for script, path in FILES.items():
        print(f"VALIDATING {script}: {path.name}", flush=True)
        rows.append(validate_one(script, path))
    receipt = {
        "schema_version": "interturkic-olp0722-reader-pdf-qa-v1",
        "scope": {"pdfs": 3, "records_per_pdf": 722, "sparse_variant_records_per_pdf": 22, "scripts": list(FILES)},
        "checks": {
            "searchable_text": "PASS",
            "exact_olp_id_inventory": "PASS",
            "clickable_contents_and_external_links": "PASS",
            "pdf_outline_722_ordered_resolvable_records": "PASS",
            "sparse_mathematics_variant_exact_22_record_inventory": "PASS",
            "embedded_fonts": "PASS",
            "complete_target_script_surface_letter_coverage": "PASS",
            "tex_log_missing_overfull_underfull_zero": "PASS",
            "sampled_text_boxes_within_page_25_quantiles_plus_boundaries": "PASS",
            "human_review_required": False,
        },
        "pdfs": rows,
        "validated_at": datetime.now(timezone.utc).isoformat(),
    }
    if args.write_receipt:
        RECEIPT.parent.mkdir(parents=True, exist_ok=True)
        RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
