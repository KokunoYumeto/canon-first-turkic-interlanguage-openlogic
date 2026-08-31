#!/usr/bin/env python3
"""Prepare and finalize visual-QA evidence for the v2.2.0 reader PDFs.

This workflow is intentionally non-TeX. The prepare command stages short PDF
names, uses Poppler text extraction to locate the requested body records,
renders those exact pages to PNG, hashes the source PDFs and every PNG, and
emits a PENDING manifest plus an unfilled findings template. The finalize
command never infers visual quality: it accepts only an explicit findings JSON,
rechecks all bound bytes, and fails unless every required observation is an
explicit PASS.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


RELEASE_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = RELEASE_ROOT / "artifacts"
QA_DIR = RELEASE_ROOT / "qa"
SAMPLES_DIR = QA_DIR / "visual-samples"
PENDING_MANIFEST = QA_DIR / "VISUAL_QA_MANIFEST_PENDING.json"
FINDINGS_TEMPLATE = QA_DIR / "VISUAL_QA_FINDINGS_TEMPLATE.json"
DEFAULT_FINDINGS = QA_DIR / "VISUAL_QA_FINDINGS.json"
FINAL_MANIFEST = QA_DIR / "PDF_VISUAL_QA_V2.2.0.json"

PDFS = {
    "LATN": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "CYRL": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "ARAB": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
}

TARGETS = (
    ("cover", None, "Cover, title hierarchy, edition identity, and margins."),
    (
        "olp-0006",
        "OLP-0006",
        "Early body page; prose, formula typography, navigation, and page furniture.",
    ),
    (
        "olp-0066",
        "OLP-0066",
        "Formula-rich page used to inspect real math typesetting and glyph coverage.",
    ),
    (
        "olp-0075",
        "OLP-0075",
        "Proof-tree sample; inspect rule geometry, labels, and non-overlap.",
    ),
    (
        "olp-0102",
        "OLP-0102",
        "Mixed prose and formal notation across an early-to-middle record.",
    ),
    (
        "olp-0650",
        "OLP-0650",
        "Late model/set notation and dense formula layout.",
    ),
    (
        "olp-0718",
        "OLP-0718",
        "Late-corpus source-normalization edge case and surrounding prose.",
    ),
    (
        "olp-0722",
        "OLP-0722",
        "Final record start; title, body direction, formulas, and late navigation.",
    ),
)

COMMON_CRITERIA = (
    "glyphs",
    "formulas",
    "proof_trees",
    "clipping",
    "overlap",
    "headers",
    "footers",
)


class VisualQAError(RuntimeError):
    """A deterministic preparation or finalization failure."""


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path: Path, *, relative_to: Path = RELEASE_ROOT) -> dict[str, Any]:
    try:
        shown = path.resolve().relative_to(relative_to.resolve()).as_posix()
    except ValueError:
        shown = path.name
    return {
        "path": shown,
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def canonical_sha256(value: Any) -> str:
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise VisualQAError(f"Required JSON does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise VisualQAError(f"Invalid JSON in {path}: {exc}") from exc


def find_workspace_root() -> Path | None:
    for candidate in (RELEASE_ROOT, *RELEASE_ROOT.parents):
        if candidate.name.casefold() == "interlanguage":
            return candidate
    return None


def find_tool(name: str) -> Path:
    override = os.environ.get(name.upper())
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override))
    poppler_bin = (
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "native"
        / "poppler"
        / "Library"
        / "bin"
    )
    candidates.append(poppler_bin / f"{name}.exe")
    located = shutil.which(name)
    if located:
        candidates.append(Path(located))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise VisualQAError(
        f"Required non-TeX tool {name!r} was not found. "
        f"Set the {name.upper()} environment variable to its executable."
    )


def run_checked(
    argv: list[str], *, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        argv,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        command_name = Path(argv[0]).name
        detail = (completed.stderr or completed.stdout).strip()
        raise VisualQAError(
            f"{command_name} failed with exit code {completed.returncode}: {detail}"
        )
    return completed


def tool_version(executable: Path) -> str:
    for flag in ("-v", "--version"):
        completed = subprocess.run(
            [str(executable), flag],
            text=True,
            encoding="utf-8",
            errors="replace",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        text = "\n".join(
            part.strip()
            for part in (completed.stdout, completed.stderr)
            if part.strip()
        )
        if text:
            return text.splitlines()[0]
    return "version unavailable"


def pdf_page_count(pdfinfo: Path, staged_pdf: Path) -> int:
    completed = run_checked([str(pdfinfo), str(staged_pdf)])
    match = re.search(r"(?mi)^Pages:\s*(\d+)\s*$", completed.stdout)
    if not match:
        raise VisualQAError(
            f"pdfinfo did not report a page count for {staged_pdf.name}"
        )
    return int(match.group(1))


def extract_pages(
    pdftotext: Path, staged_pdf: Path, staged_text: Path
) -> list[str]:
    run_checked(
        [
            str(pdftotext),
            "-enc",
            "UTF-8",
            "-layout",
            str(staged_pdf),
            str(staged_text),
        ]
    )
    raw = staged_text.read_text(encoding="utf-8", errors="replace")
    pages = raw.split("\f")
    while pages and not pages[-1].strip():
        pages.pop()
    if not pages:
        raise VisualQAError(f"pdftotext yielded no pages for {staged_pdf.name}")
    return pages


def locate_record(pages: list[str], record_id: str) -> tuple[list[int], int]:
    hits = [
        page_number
        for page_number, text in enumerate(pages, start=1)
        if record_id in text
    ]
    if not hits:
        raise VisualQAError(f"{record_id} was not found in extracted PDF text")
    selected = max(hits)
    if selected <= 17:
        raise VisualQAError(
            f"{record_id} was found only in front matter/TOC pages: {hits}"
        )
    return hits, selected


def render_page(
    pdftoppm: Path,
    staged_pdf: Path,
    page_number: int,
    staged_prefix: Path,
    destination: Path,
    dpi: int,
) -> None:
    run_checked(
        [
            str(pdftoppm),
            "-f",
            str(page_number),
            "-l",
            str(page_number),
            "-singlefile",
            "-r",
            str(dpi),
            "-png",
            str(staged_pdf),
            str(staged_prefix),
        ]
    )
    rendered = staged_prefix.with_suffix(".png")
    if not rendered.is_file() or rendered.stat().st_size == 0:
        raise VisualQAError(
            f"pdftoppm did not create a non-empty PNG for page {page_number}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rendered, destination)
    if sha256(rendered) != sha256(destination):
        raise VisualQAError(
            f"Rendered PNG copy verification failed for {destination.name}"
        )


def reset_owned_outputs(replace: bool) -> None:
    owned_json = (PENDING_MANIFEST, FINDINGS_TEMPLATE, FINAL_MANIFEST)
    existing_json = [path for path in owned_json if path.exists()]
    existing_samples: list[Path] = []
    if SAMPLES_DIR.exists():
        unexpected = [
            path for path in SAMPLES_DIR.iterdir() if not path.is_file()
        ]
        if unexpected:
            raise VisualQAError(
                "visual-samples contains an unexpected directory; refusing to alter it: "
                + ", ".join(path.name for path in unexpected)
            )
        existing_samples = list(SAMPLES_DIR.glob("*.png"))
        other_files = [
            path
            for path in SAMPLES_DIR.iterdir()
            if path.is_file() and path.suffix != ".png"
        ]
        if other_files:
            raise VisualQAError(
                "visual-samples contains unexpected non-PNG files; refusing to alter it: "
                + ", ".join(path.name for path in other_files)
            )
    if (existing_json or existing_samples) and not replace:
        raise VisualQAError(
            "Visual-QA outputs already exist. Re-run prepare with --replace only after "
            "confirming those exact workflow-owned outputs may be regenerated."
        )
    if replace:
        for path in (*owned_json, *existing_samples):
            if path.exists():
                path.unlink()
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


def prior_arabic_reference(
    arab_pdf_sha256: str, selected_pages: dict[str, int]
) -> dict[str, Any]:
    workspace = find_workspace_root()
    if workspace is None:
        return {
            "status": "UNAVAILABLE",
            "reason": "workspace root could not be derived",
        }
    reference_pdf = workspace / "tmp" / "pdfs" / "olp-v22-arab-final.pdf"
    reference_dir = workspace / "tmp" / "pdfs" / "visual-v22-arab"
    if not reference_pdf.is_file() or not reference_dir.is_dir():
        return {
            "status": "UNAVAILABLE",
            "reason": "prior scratch PDF or image directory is absent",
        }
    reference_pdf_hash = sha256(reference_pdf)
    if reference_pdf_hash != arab_pdf_sha256:
        return {
            "status": "HASH_MISMATCH",
            "reason": (
                "prior scratch PDF is not byte-identical to the current Arabic artifact"
            ),
            "reference_pdf_sha256": reference_pdf_hash,
            "current_pdf_sha256": arab_pdf_sha256,
        }
    files: list[dict[str, Any]] = []
    missing: list[str] = []
    for sample_key, page_number in selected_pages.items():
        if sample_key == "document-last":
            continue
        expected = reference_dir / f"p{page_number:04d}-{page_number:04d}.png"
        if not expected.is_file():
            missing.append(expected.name)
            continue
        files.append(
            {
                "sample_key": sample_key,
                "page": page_number,
                "path": expected.relative_to(workspace).as_posix(),
                "bytes": expected.stat().st_size,
                "sha256": sha256(expected),
            }
        )
    return {
        "status": "MATCHED" if not missing else "PARTIAL",
        "authority": "non-authoritative scratch reference; no findings imported",
        "reference_pdf_path": reference_pdf.relative_to(workspace).as_posix(),
        "reference_pdf_sha256": reference_pdf_hash,
        "reference_directory": reference_dir.relative_to(workspace).as_posix(),
        "matched_files": files,
        "missing_expected_files": missing,
    }


def findings_template(
    manifest_sha256: str, manifest: dict[str, Any]
) -> dict[str, Any]:
    scripts: dict[str, Any] = {}
    for script, entry in manifest["scripts"].items():
        sample_keys = [sample["sample_key"] for sample in entry["samples"]]
        criteria_names = list(COMMON_CRITERIA)
        if script == "ARAB":
            criteria_names.append("bidi")
        scripts[script] = {
            "criteria": {
                criterion: {
                    "status": "PENDING",
                    "observations": "",
                    "evidence_samples": [],
                }
                for criterion in criteria_names
            },
            "samples": {
                sample_key: {
                    "status": "PENDING",
                    "observations": "",
                }
                for sample_key in sample_keys
            },
        }
    return {
        "schema": "canon-first-interturkic-visual-findings-v2.2.0/1",
        "status": "PENDING",
        "pending_manifest_path": PENDING_MANIFEST.relative_to(
            RELEASE_ROOT
        ).as_posix(),
        "pending_manifest_sha256": manifest_sha256,
        "reviewer": {
            "reviewer_id": "",
            "reviewer_kind": "",
            "reviewed_at_utc": "",
            "method": "",
        },
        "instructions": [
            "Copy this file to qa/VISUAL_QA_FINDINGS.json before editing.",
            "Inspect every listed PNG at readable zoom; do not infer findings from extraction.",
            "For every sample and required criterion, replace PENDING with PASS only when directly observed.",
            "Every PASS requires a non-empty observation; each criterion also requires one or more evidence_samples.",
            "Arabic additionally requires an explicit bidi PASS covering RTL prose and LTR formula/identifier islands.",
            "Any defect must remain FAIL or PENDING; the finalizer will refuse to emit a PASS manifest.",
        ],
        "scripts": scripts,
    }


def prepare(args: argparse.Namespace) -> None:
    if args.dpi < 144:
        raise VisualQAError("DPI must be at least 144 for readable visual evidence")
    reset_owned_outputs(args.replace)

    pdftotext = find_tool("pdftotext")
    pdftoppm = find_tool("pdftoppm")
    pdfinfo = find_tool("pdfinfo")

    manifest: dict[str, Any] = {
        "schema": "canon-first-interturkic-visual-qa-v2.2.0/1",
        "status": "PENDING",
        "prepared_at_utc": utc_now(),
        "pending_reason": "Explicit visual findings have not yet been supplied.",
        "workflow": {
            "script": file_record(Path(__file__).resolve()),
            "mode": "non-TeX Poppler text-location and page-rendering workflow",
            "staging": (
                "Short-name PDF and PNG copies in an automatically removed system "
                "temporary directory; release outputs are copied only after hash checks."
            ),
            "render_dpi": args.dpi,
            "selection_rule": (
                "cover=page 1; each OLP target=greatest pdftotext page containing "
                "the exact record ID (thereby excluding TOC/front-matter hits); "
                "document-last is additionally sampled when OLP-0722 begins earlier."
            ),
            "tools": {
                "pdftotext": {
                    "name": pdftotext.name,
                    "version": tool_version(pdftotext),
                },
                "pdftoppm": {
                    "name": pdftoppm.name,
                    "version": tool_version(pdftoppm),
                },
                "pdfinfo": {
                    "name": pdfinfo.name,
                    "version": tool_version(pdfinfo),
                },
            },
        },
        "required_criteria": {
            "LATN": list(COMMON_CRITERIA),
            "CYRL": list(COMMON_CRITERIA),
            "ARAB": [*COMMON_CRITERIA, "bidi"],
        },
        "scripts": {},
    }

    with tempfile.TemporaryDirectory(prefix="olp-v22-vqa-") as temporary:
        stage = Path(temporary)
        for script, filename in PDFS.items():
            source_pdf = ARTIFACTS_DIR / filename
            if not source_pdf.is_file() or source_pdf.stat().st_size == 0:
                raise VisualQAError(f"Missing or empty final PDF: {source_pdf}")
            source_record = file_record(source_pdf)
            staged_pdf = stage / f"{script}.pdf"
            staged_text = stage / f"{script}.txt"
            shutil.copy2(source_pdf, staged_pdf)
            if sha256(staged_pdf) != source_record["sha256"]:
                raise VisualQAError(f"Short-path staging hash mismatch for {script}")

            page_count = pdf_page_count(pdfinfo, staged_pdf)
            pages = extract_pages(pdftotext, staged_pdf, staged_text)
            if len(pages) != page_count:
                raise VisualQAError(
                    f"{script}: pdfinfo reports {page_count} pages, but pdftotext "
                    f"yielded {len(pages)} page segments"
                )

            selected: dict[str, int] = {"cover": 1}
            locators: list[dict[str, Any]] = [
                {
                    "sample_key": "cover",
                    "record_id": None,
                    "all_text_hits": [],
                    "selected_page": 1,
                    "expectation": TARGETS[0][2],
                }
            ]
            for sample_key, record_id, expectation in TARGETS[1:]:
                assert record_id is not None
                hits, selected_page = locate_record(pages, record_id)
                selected[sample_key] = selected_page
                locators.append(
                    {
                        "sample_key": sample_key,
                        "record_id": record_id,
                        "all_text_hits": hits,
                        "selected_page": selected_page,
                        "expectation": expectation,
                    }
                )
            if selected["olp-0722"] != page_count:
                selected["document-last"] = page_count
                locators.append(
                    {
                        "sample_key": "document-last",
                        "record_id": "OLP-0722 continuation",
                        "all_text_hits": [],
                        "selected_page": page_count,
                        "expectation": (
                            "Last page of the final record; inspect completion, bottom "
                            "margin, footer, and absence of truncation."
                        ),
                    }
                )

            samples: list[dict[str, Any]] = []
            for index, locator in enumerate(locators, start=1):
                sample_key = locator["sample_key"]
                page_number = locator["selected_page"]
                destination = (
                    SAMPLES_DIR
                    / f"{script}-{sample_key}-p{page_number:04d}.png"
                )
                staged_prefix = stage / f"{script}-{index:02d}"
                render_page(
                    pdftoppm,
                    staged_pdf,
                    page_number,
                    staged_prefix,
                    destination,
                    args.dpi,
                )
                samples.append(
                    {
                        "sample_key": sample_key,
                        "record_id": locator["record_id"],
                        "page": page_number,
                        "expectation": locator["expectation"],
                        **file_record(destination),
                    }
                )

            manifest["scripts"][script] = {
                "pdf": source_record,
                "page_count": page_count,
                "pdftotext_utf8_bytes": staged_text.stat().st_size,
                "pdftotext_utf8_sha256": sha256(staged_text),
                "locators": locators,
                "samples": samples,
            }

    arab_pages = {
        sample["sample_key"]: sample["page"]
        for sample in manifest["scripts"]["ARAB"]["samples"]
    }
    manifest["prior_arabic_visual_reference"] = prior_arabic_reference(
        manifest["scripts"]["ARAB"]["pdf"]["sha256"], arab_pages
    )
    manifest["sample_set_sha256"] = canonical_sha256(
        [
            {
                "script": script,
                "sample_key": sample["sample_key"],
                "page": sample["page"],
                "path": sample["path"],
                "bytes": sample["bytes"],
                "sha256": sample["sha256"],
            }
            for script, entry in manifest["scripts"].items()
            for sample in entry["samples"]
        ]
    )

    write_json(PENDING_MANIFEST, manifest)
    pending_sha = sha256(PENDING_MANIFEST)
    write_json(FINDINGS_TEMPLATE, findings_template(pending_sha, manifest))
    summary = {
        "status": "PENDING",
        "pending_manifest": file_record(PENDING_MANIFEST),
        "findings_template": file_record(FINDINGS_TEMPLATE),
        "sample_count": sum(
            len(entry["samples"]) for entry in manifest["scripts"].values()
        ),
        "scripts": {
            script: {
                "pdf_sha256": entry["pdf"]["sha256"],
                "page_count": entry["page_count"],
                "pages": {
                    sample["sample_key"]: sample["page"]
                    for sample in entry["samples"]
                },
            }
            for script, entry in manifest["scripts"].items()
        },
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2))


def require_nonempty(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VisualQAError(f"{label} must be a non-empty string")
    return value.strip()


def validate_timestamp(value: Any, label: str) -> str:
    text = require_nonempty(value, label)
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise VisualQAError(
            f"{label} is not an ISO-8601 timestamp: {text}"
        ) from exc
    if parsed.tzinfo is None:
        raise VisualQAError(f"{label} must include an explicit timezone: {text}")
    return text


def verify_bound_files(manifest: dict[str, Any]) -> None:
    current_script = file_record(Path(__file__).resolve())
    expected_script = manifest["workflow"]["script"]
    if (
        current_script["bytes"] != expected_script["bytes"]
        or current_script["sha256"] != expected_script["sha256"]
    ):
        raise VisualQAError(
            "The visual-QA workflow script changed after preparation; prepare fresh evidence"
        )
    for script, entry in manifest["scripts"].items():
        records = [("PDF", entry["pdf"])]
        records.extend(("PNG", sample) for sample in entry["samples"])
        for record_type, record in records:
            path = RELEASE_ROOT / record["path"]
            if not path.is_file():
                raise VisualQAError(
                    f"{script} {record_type} is missing: {record['path']}"
                )
            if (
                path.stat().st_size != record["bytes"]
                or sha256(path) != record["sha256"]
            ):
                raise VisualQAError(
                    f"{script} {record_type} bytes changed after preparation: "
                    f"{record['path']}"
                )


def validate_findings(
    findings: dict[str, Any], manifest: dict[str, Any]
) -> None:
    if (
        findings.get("schema")
        != "canon-first-interturkic-visual-findings-v2.2.0/1"
    ):
        raise VisualQAError("Findings schema is absent or unsupported")
    if findings.get("status") != "COMPLETE":
        raise VisualQAError("Findings status must be the explicit value COMPLETE")
    if findings.get("pending_manifest_sha256") != sha256(PENDING_MANIFEST):
        raise VisualQAError(
            "Findings are not bound to the current PENDING manifest hash"
        )

    reviewer = findings.get("reviewer")
    if not isinstance(reviewer, dict):
        raise VisualQAError("Findings reviewer object is required")
    require_nonempty(reviewer.get("reviewer_id"), "reviewer.reviewer_id")
    require_nonempty(reviewer.get("reviewer_kind"), "reviewer.reviewer_kind")
    validate_timestamp(
        reviewer.get("reviewed_at_utc"), "reviewer.reviewed_at_utc"
    )
    require_nonempty(reviewer.get("method"), "reviewer.method")

    findings_scripts = findings.get("scripts")
    if not isinstance(findings_scripts, dict):
        raise VisualQAError("Findings scripts object is required")
    for script, manifest_entry in manifest["scripts"].items():
        script_findings = findings_scripts.get(script)
        if not isinstance(script_findings, dict):
            raise VisualQAError(f"Findings for {script} are required")
        expected_samples = {
            sample["sample_key"] for sample in manifest_entry["samples"]
        }
        sample_findings = script_findings.get("samples")
        if not isinstance(sample_findings, dict):
            raise VisualQAError(f"{script}.samples must be an object")
        for sample_key in sorted(expected_samples):
            finding = sample_findings.get(sample_key)
            if not isinstance(finding, dict):
                raise VisualQAError(f"{script}.samples.{sample_key} is required")
            if finding.get("status") != "PASS":
                raise VisualQAError(
                    f"{script}.samples.{sample_key}.status must be explicit PASS"
                )
            require_nonempty(
                finding.get("observations"),
                f"{script}.samples.{sample_key}.observations",
            )

        criteria_findings = script_findings.get("criteria")
        if not isinstance(criteria_findings, dict):
            raise VisualQAError(f"{script}.criteria must be an object")
        for criterion in manifest["required_criteria"][script]:
            finding = criteria_findings.get(criterion)
            if not isinstance(finding, dict):
                raise VisualQAError(
                    f"{script}.criteria.{criterion} is required"
                )
            if finding.get("status") != "PASS":
                raise VisualQAError(
                    f"{script}.criteria.{criterion}.status must be explicit PASS"
                )
            require_nonempty(
                finding.get("observations"),
                f"{script}.criteria.{criterion}.observations",
            )
            evidence_samples = finding.get("evidence_samples")
            if not isinstance(evidence_samples, list) or not evidence_samples:
                raise VisualQAError(
                    f"{script}.criteria.{criterion}.evidence_samples must be non-empty"
                )
            unknown = [
                item
                for item in evidence_samples
                if item not in expected_samples
            ]
            if unknown:
                raise VisualQAError(
                    f"{script}.criteria.{criterion} cites unknown samples: {unknown}"
                )
            if (
                criterion == "proof_trees"
                and "olp-0075" not in evidence_samples
            ):
                raise VisualQAError(
                    f"{script}.criteria.proof_trees must cite olp-0075"
                )


def finalize(args: argparse.Namespace) -> None:
    manifest = load_json(PENDING_MANIFEST)
    if manifest.get("schema") != "canon-first-interturkic-visual-qa-v2.2.0/1":
        raise VisualQAError("PENDING manifest schema is absent or unsupported")
    if manifest.get("status") != "PENDING":
        raise VisualQAError("Input manifest is not in the expected PENDING state")
    findings_path = Path(args.findings).resolve()
    if findings_path == FINDINGS_TEMPLATE.resolve():
        raise VisualQAError(
            "Refusing to finalize directly from the template; copy it to an "
            "explicit findings JSON"
        )
    findings = load_json(findings_path)
    verify_bound_files(manifest)
    validate_findings(findings, manifest)

    final = {
        "schema": "canon-first-interturkic-visual-qa-v2.2.0/1",
        "status": "PASS",
        "finalized_at_utc": utc_now(),
        "pending_manifest": file_record(PENDING_MANIFEST),
        "findings": file_record(findings_path),
        "sample_set_sha256": manifest["sample_set_sha256"],
        "required_criteria": manifest["required_criteria"],
        "scripts": manifest["scripts"],
        "prior_arabic_visual_reference": manifest.get(
            "prior_arabic_visual_reference"
        ),
        "attestation": (
            "PASS was emitted only after exact PDF/PNG hash revalidation and "
            "explicit findings for every sample and required visual criterion."
        ),
    }
    write_json(FINAL_MANIFEST, final)
    print(
        json.dumps(
            {
                "status": "PASS",
                "final_manifest": file_record(FINAL_MANIFEST),
                "findings": file_record(findings_path),
                "sample_count": sum(
                    len(entry["samples"])
                    for entry in manifest["scripts"].values()
                ),
            },
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description=(
            "Prepare or finalize non-TeX visual QA for v2.2.0 reader PDFs."
        )
    )
    subcommands = root.add_subparsers(dest="command", required=True)
    prepare_parser = subcommands.add_parser(
        "prepare",
        help="Locate and render exact pages; emit PENDING evidence and template.",
    )
    prepare_parser.add_argument(
        "--dpi",
        type=int,
        default=180,
        help="Poppler render resolution (minimum 144; default 180).",
    )
    prepare_parser.add_argument(
        "--replace",
        action="store_true",
        help="Replace only this workflow's exact JSON and PNG outputs.",
    )
    prepare_parser.set_defaults(func=prepare)

    finalize_parser = subcommands.add_parser(
        "finalize",
        help="Validate explicit findings and exact bytes; emit final PASS evidence.",
    )
    finalize_parser.add_argument(
        "--findings",
        default=str(DEFAULT_FINDINGS),
        help="Explicit completed findings JSON (not the generated template).",
    )
    finalize_parser.set_defaults(func=finalize)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        args.func(args)
    except VisualQAError as exc:
        print(f"VISUAL-QA ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
