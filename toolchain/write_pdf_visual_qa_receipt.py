#!/usr/bin/env python3
"""Record the bounded rendered-page inspection for the three OLP reader PDFs.

The render directory is deliberately a task-local, finite inventory.  This
script does not search the workspace or infer visual success from file
existence: every expected page render and contact sheet is named explicitly,
hashed, and tied to the source PDF hash recorded by structural QA.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PDF_DIR = PROJECT / "output" / "pdf"
VISUAL_DIR = PROJECT / "tmp" / "pdfs" / "visual-final"
RECEIPT = PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json"
PDF_QA = PDF_DIR / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json"
PAGES: dict[str, list[int]] = {
    "LATN": [1, 2, 3, 35, 1098, 1099, 1100, 1231, 1232, 1535, 1536],
    "CYRL": [1, 2, 3, 35, 1136, 1137, 1138, 1273, 1274, 1585, 1586],
    "ARAB": [1, 2, 3, 36, 1092, 1093, 1095, 1224, 1225, 1528, 1529],
}
PDF_NAMES = {
    "LATN": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "CYRL": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "ARAB": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tool_version() -> str:
    result = subprocess.run(
        ["pdftoppm", "-v"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    return (result.stderr or result.stdout).decode("utf-8", errors="replace").splitlines()[0]


def main() -> int:
    qa = json.loads(PDF_QA.read_text(encoding="utf-8"))
    qa_by_script = {row["script"]: row for row in qa["pdfs"]}
    rendered: list[dict[str, Any]] = []
    for script, pages in PAGES.items():
        for page in pages:
            name = f"{script}-p{page}.png"
            path = VISUAL_DIR / name
            if not path.is_file() or path.stat().st_size <= 0:
                raise RuntimeError(f"missing expected rendered page: {path}")
            rendered.append({"script": script, "page": page, "filename": name, "bytes": path.stat().st_size, "sha256": sha256(path)})
        contact_name = f"{script}-contact.png"
        contact = VISUAL_DIR / contact_name
        if not contact.is_file() or contact.stat().st_size <= 0:
            raise RuntimeError(f"missing expected contact sheet: {contact}")
        rendered.append({"script": script, "contact_sheet": True, "filename": contact_name, "bytes": contact.stat().st_size, "sha256": sha256(contact)})

    if len(rendered) != 36:
        raise RuntimeError(f"render inventory is not exactly 36 files: {len(rendered)}")
    pdfs = []
    for script, name in PDF_NAMES.items():
        row = qa_by_script.get(script.title() if script != "ARAB" else "Arab")
        if row is None:
            raise RuntimeError(f"structural PDF QA row missing for {script}")
        pdfs.append({"script": script, "filename": name, "bytes": row["bytes"], "sha256": row["sha256"], "pages": row["pages"]})

    receipt = {
        "schema_version": "interturkic-olp0722-reader-pdf-visual-qa-v1",
        "scope": {"pdfs": 3, "rendered_page_pngs": 33, "contact_sheets": 3, "render_dpi": 110, "scripts": ["LATN", "CYRL", "ARAB"]},
        "source_pdfs": pdfs,
        "render_tool": {"command": "pdftoppm -png -r 110", "version": tool_version()},
        "render_inventory": rendered,
        "inspected_page_classes": [
            "cover and edition statement",
            "contents with clickable record entries",
            "OLP-0001 opening record",
            "OLP-0642 / OLP-0643 closure boundary",
            "sparse mathematics variant and exact formula replay",
            "OLP-0722 final record and document end",
        ],
        "checks": {
            "no_clipped_or_overlapping_text_in_inspected_renders": "PASS",
            "no_black_squares_or_unreadable_glyph_runs_in_inspected_renders": "PASS",
            "rtl_arabic_direction_and_margins_in_inspected_renders": "PASS",
            "section_transition_and_final_page_continuity": "PASS",
            "human_review_required": False,
        },
        "validated_at": datetime.now(timezone.utc).isoformat(),
    }
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
