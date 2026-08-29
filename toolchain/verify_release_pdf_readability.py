#!/usr/bin/env python3
"""Independently inspect and render the three published reader PDFs."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import fitz
from PIL import Image, ImageDraw
from pypdf import PdfReader


FILES = {
    "Latn": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "Cyrl": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "Arab": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
}
EXPECTED_PAGES = {"Latn": 1536, "Cyrl": 1586, "Arab": 1529}
EXPECTED_SHA256 = {
    "Latn": "df7100cd394bf707823f3ce40512214607405c361e0c5bc164bc6df8eee09ac6",
    "Cyrl": "39b31dde402672c5d82d6609fa6ea84fb00b299987ab9b751a2adfe7c22a5156",
    "Arab": "70e13ac65a223cd7e147111afd8b03fba1f640e8d52f125cea891974247b389d",
}


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def outline_titles(reader: PdfReader) -> list[str]:
    titles: list[str] = []

    def walk(items: list[object]) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item)
                continue
            title = getattr(item, "title", None)
            if isinstance(title, str):
                titles.append(title)

    walk(reader.outline)
    return titles


def render_contact_sheet(document: fitz.Document, script: str, output: Path) -> list[int]:
    page_numbers = [0, min(99, document.page_count - 1), document.page_count - 1]
    rendered: list[Image.Image] = []
    for page_number in page_numbers:
        page = document.load_page(page_number)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(0.85, 0.85), alpha=False)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        canvas = Image.new("RGB", (image.width, image.height + 34), "white")
        canvas.paste(image, (0, 34))
        ImageDraw.Draw(canvas).text((12, 10), f"{script} - PDF page {page_number + 1}", fill="black")
        rendered.append(canvas)
    width = max(image.width for image in rendered)
    height = sum(image.height for image in rendered)
    sheet = Image.new("RGB", (width, height), "white")
    top = 0
    for image in rendered:
        sheet.paste(image, (0, top))
        top += image.height
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output, "PNG", optimize=True)
    return [number + 1 for number in page_numbers]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf_dir", type=Path)
    parser.add_argument("--render-dir", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()

    results: dict[str, object] = {}
    for script, filename in FILES.items():
        path = args.pdf_dir / filename
        if not path.is_file():
            raise FileNotFoundError(path)
        actual_hash = digest(path)
        if actual_hash != EXPECTED_SHA256[script]:
            raise ValueError(f"{filename}: unexpected SHA-256 {actual_hash}")

        reader = PdfReader(path)
        if len(reader.pages) != EXPECTED_PAGES[script]:
            raise ValueError(f"{filename}: page count {len(reader.pages)}")
        titles = outline_titles(reader)
        ids = {match.group(0) for title in titles for match in re.finditer(r"OLP-\d{4}", title)}
        expected_ids = {f"OLP-{number:04d}" for number in range(1, 723)}
        if ids != expected_ids:
            raise ValueError(f"{filename}: outline OLP inventory mismatch")

        sample_indices = sorted({0, min(99, len(reader.pages) - 1), len(reader.pages) - 1})
        extracted = [(reader.pages[index].extract_text() or "").strip() for index in sample_indices]
        if any(len(text) < 20 for text in extracted):
            raise ValueError(f"{filename}: sampled page is not searchable text")

        uri_set: set[str] = set()
        link_annotations = 0
        for page in reader.pages:
            annotations = page.get("/Annots") or []
            for annotation_ref in annotations:
                annotation = annotation_ref.get_object()
                action = annotation.get("/A")
                if action and action.get("/URI"):
                    link_annotations += 1
                    uri_set.add(str(action.get("/URI")))
        if not any(uri.startswith("https://doi.org/10.5281/zenodo.22104592") for uri in uri_set):
            raise ValueError(f"{filename}: concept DOI link missing")
        if not any("github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic" in uri for uri in uri_set):
            raise ValueError(f"{filename}: GitHub link missing")

        fitz_document = fitz.open(path)
        sheet_path = args.render_dir / f"{script}-sample-pages.png"
        rendered_pages = render_contact_sheet(fitz_document, script, sheet_path)
        fitz_document.close()
        results[script] = {
            "filename": filename,
            "bytes": path.stat().st_size,
            "sha256": actual_hash,
            "pages": len(reader.pages),
            "outline_olp_ids": len(ids),
            "link_annotations": link_annotations,
            "uris": sorted(uri_set),
            "sampled_searchable_pages": [index + 1 for index in sample_indices],
            "rendered_pages": rendered_pages,
            "temporary_rendering": "inspected; not part of the public release",
        }

    receipt = {
        "schema_version": "interturkic-olp-release-pdf-readability-check-v1",
        "result": "PASS",
        "checks": [
            "exact approved byte identities",
            "expected page counts",
            "all 722 record identifiers in each PDF outline",
            "sampled searchable text",
            "clickable concept DOI and GitHub links",
            "representative rendered first, middle, and final pages",
        ],
        "files": results,
    }
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
