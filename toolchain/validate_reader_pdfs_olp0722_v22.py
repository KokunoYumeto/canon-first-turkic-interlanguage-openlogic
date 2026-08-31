#!/usr/bin/env python3
r"""Deterministically validate the v2.2.0 Inter-Turkic OLP reader PDFs.

The validator deliberately combines PDF-level checks with build-side evidence:

* pypdf and Poppler must both open each PDF;
* the outline must contain the ordered OLP-0001..OLP-0722 section sequence;
* metadata, visible DOI, DOI hyperlink, and title must identify this release;
* every font reported by ``pdffonts`` must be embedded;
* old raw-formula appendices and unregistered TeX leakage are rejected;
* the exact formula provenance inventories must prove 722 records and 40,123
  ordered literals per script; and
* the final LuaLaTeX logs must contain no missing glyphs, undefined references,
  or fatal errors.

Intentional source-code examples are not guessed from page layout.  Their raw
payloads are admitted only through the builder's per-script, hash-checked
exception inventory, while the generated TeX must show that every printable
backslash or dollar escape is enclosed by ``\SourceSnippet{...}``.

Poppler on Windows does not reliably open paths beyond MAX_PATH.  Final PDFs
are therefore copied byte-for-byte to a short temporary directory under the
workspace's ``tmp/pdfs`` tree before Poppler inspection.  The copies are
removed automatically and their hashes are required to match the originals.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

try:
    from pypdf import PdfReader
except ImportError as exc:  # pragma: no cover - exercised only on broken hosts
    raise SystemExit("pypdf is required to validate the reader PDFs") from exc


RELEASE_ROOT = Path(__file__).resolve().parent
QA_ROOT = RELEASE_ROOT / "qa"
ARTIFACT_ROOT = RELEASE_ROOT / "artifacts"
PROJECT_ROOT = RELEASE_ROOT.parents[2]
BUILD_ROOT = PROJECT_ROOT / "tmp" / "pdfs" / "olp0722_v22"
RESERVATION_PATH = RELEASE_ROOT / "ZENODO_DRAFT_RESERVATION.json"
DEFAULT_REPORT = QA_ROOT / "READER_PDF_VALIDATION_V22.json"


def portable_path(path: Path) -> str:
    """Return a stable public locator without exposing a workstation path."""
    resolved = path.resolve()
    for root, prefix in ((RELEASE_ROOT, ""), (PROJECT_ROOT, "project/")):
        try:
            relative = resolved.relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        return prefix + relative
    return path.name

EXPECTED_VERSION = "2.2.0"
EXPECTED_SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
EXPECTED_RECORD_IDS = [f"OLP-{number:04d}" for number in range(1, 723)]
EXPECTED_RECORD_SET = set(EXPECTED_RECORD_IDS)
EXPECTED_LITERAL_COUNT = 40_123
EXPECTED_SUBJECT = "Complete 722-record controlled Inter-Turkic Open Logic reader"
EXPECTED_REPOSITORY_URL = (
    "https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic"
)

SCRIPT_CONFIG: dict[str, dict[str, str]] = {
    "Latn": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
        "metadata_title": "Open Logic - Canon-First Inter-Turkic Reader - Latin script profile",
    },
    "Cyrl": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
        "metadata_title": "Open Logic - Canon-First Inter-Turkic Reader - Cyrillic script profile",
    },
    "Arab": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
        "metadata_title": "Open Logic - Canon-First Inter-Turkic Reader - Arabic script profile",
    },
}

OLD_APPENDIX_PATTERNS: dict[str, re.Pattern[str]] = {
    "exact_formula_replay": re.compile(r"exact\s+formula\s+replay", re.IGNORECASE),
    "full_formula_replay": re.compile(r"full\s+formula\s+replay", re.IGNORECASE),
    # OLP-0097 legitimately discusses a named NORM.FORMULA correction in its
    # prose.  The rejected v2.1 appendix leaked this distinct OLP-0006 marker.
    "olp0006_norm_formula_appendix": re.compile(
        r"NORM\.FORMULA\.OLP0006(?:\b|\.)", re.IGNORECASE
    ),
    "formula_audit_appendix": re.compile(r"formula\s+audit\s+appendix", re.IGNORECASE),
    "markdown_heading_marker": re.compile(r"###"),
}

FATAL_LOG_PATTERNS: dict[str, re.Pattern[str]] = {
    "tex_error_line": re.compile(r"^!\s+", re.MULTILINE),
    "missing_character": re.compile(r"Missing character", re.IGNORECASE),
    "undefined_control_sequence": re.compile(r"Undefined control sequence", re.IGNORECASE),
    "undefined_reference": re.compile(
        r"(?:Reference|Citation).*undefined|There were undefined references",
        re.IGNORECASE,
    ),
    "latex_or_package_error": re.compile(r"^!\s+(?:LaTeX|Package|Class|pdfTeX)\s+Error", re.MULTILINE),
    "fatal_error": re.compile(r"Fatal error", re.IGNORECASE),
    "emergency_stop": re.compile(r"Emergency stop", re.IGNORECASE),
    "no_pages": re.compile(r"No pages of output", re.IGNORECASE),
    "runaway_argument": re.compile(r"Runaway argument", re.IGNORECASE),
    "file_ended_while_scanning": re.compile(r"File ended while scanning", re.IGNORECASE),
    "tex_capacity": re.compile(r"TeX capacity exceeded", re.IGNORECASE),
}


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def workspace_root(path: Path) -> Path:
    for candidate in (path, *path.parents):
        if candidate.name.casefold() == "interlanguage":
            return candidate
    raise RuntimeError(f"cannot locate interlanguage workspace above {path}")


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def run_tool(arguments: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            arguments,
            cwd=cwd,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"required executable not found: {arguments[0]}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-4000:]
        raise RuntimeError(
            f"{' '.join(arguments[:2])} exited {result.returncode}: {detail}"
        )
    return result


def tool_version(executable: str, arguments: list[str]) -> str:
    try:
        result = run_tool([executable, *arguments])
    except RuntimeError as exc:
        return f"ERROR: {exc}"
    combined = (result.stdout + "\n" + result.stderr).strip()
    return combined.splitlines()[0] if combined else "unknown"


def parse_pdfinfo(output: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in output.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip()
    return result


def parse_pdffonts(output: str) -> list[dict[str, Any]]:
    """Parse Poppler's table using its stable rightmost columns.

    Font types contain spaces (for example ``CID TrueType``), so parsing from
    the left is unreliable.  The last five fields are always emb/sub/uni and
    the object/generation numbers.
    """

    rows: list[dict[str, Any]] = []
    separator_seen = False
    for line in output.splitlines():
        stripped = line.strip()
        if not separator_seen:
            if re.fullmatch(r"-+(?:\s+-+)+", stripped):
                separator_seen = True
            continue
        if not stripped:
            continue
        tokens = re.split(r"\s+", stripped)
        if len(tokens) < 8 or tokens[-5] not in {"yes", "no"}:
            raise ValueError(f"unrecognized pdffonts row: {stripped}")
        rows.append(
            {
                "name": tokens[0],
                "type_and_encoding": " ".join(tokens[1:-5]),
                "embedded": tokens[-5] == "yes",
                "subset": tokens[-4] == "yes",
                "unicode_map": tokens[-3] == "yes",
                "object": int(tokens[-2]),
                "generation": int(tokens[-1]),
            }
        )
    return rows


def flatten_outline(items: Iterable[Any]) -> list[str]:
    titles: list[str] = []
    for item in items:
        if isinstance(item, list):
            titles.extend(flatten_outline(item))
        else:
            title = getattr(item, "title", None)
            if title is not None:
                titles.append(str(title))
    return titles


def outline_evidence(reader: PdfReader, errors: list[str]) -> dict[str, Any]:
    try:
        outline = reader.outline
    except Exception as exc:  # pypdf exposes malformed-outline failures lazily
        errors.append(f"PDF outline cannot be read: {type(exc).__name__}: {exc}")
        return {
            "top_level_part_titles": [],
            "top_level_child_counts": [],
            "olp_bookmark_count": 0,
            "unique_olp_bookmark_count": 0,
            "ordered_ids_match": False,
            "missing_ids": EXPECTED_RECORD_IDS,
            "unexpected_ids": [],
            "duplicate_ids": [],
        }

    top_level_titles = [
        str(getattr(item, "title"))
        for item in outline
        if not isinstance(item, list) and getattr(item, "title", None) is not None
    ]
    child_counts = [len(item) for item in outline if isinstance(item, list)]
    titles = flatten_outline(outline)
    ids = [
        match.group(1)
        for title in titles
        if (match := re.match(r"^(OLP-\d{4})\s+-\s+", title))
    ]
    counts = Counter(ids)
    missing = sorted(EXPECTED_RECORD_SET - set(ids))
    unexpected = sorted(set(ids) - EXPECTED_RECORD_SET)
    duplicates = sorted(identity for identity, count in counts.items() if count != 1)

    require(len(top_level_titles) == 2, "outline does not have exactly two corpus part bookmarks", errors)
    require(
        child_counts == [642, 80],
        f"outline child counts are {child_counts}, expected [642, 80]",
        errors,
    )
    require(len(ids) == 722, f"outline has {len(ids)} OLP section bookmarks, expected 722", errors)
    require(not missing, f"outline is missing OLP bookmarks: {missing[:20]}", errors)
    require(not unexpected, f"outline has unexpected OLP bookmarks: {unexpected[:20]}", errors)
    require(not duplicates, f"outline has duplicate OLP bookmarks: {duplicates[:20]}", errors)
    require(ids == EXPECTED_RECORD_IDS, "outline OLP bookmarks are not in canonical order", errors)

    return {
        "top_level_part_titles": top_level_titles,
        "top_level_child_counts": child_counts,
        "olp_bookmark_count": len(ids),
        "unique_olp_bookmark_count": len(set(ids)),
        "ordered_ids_match": ids == EXPECTED_RECORD_IDS,
        "first_id": ids[0] if ids else None,
        "last_id": ids[-1] if ids else None,
        "missing_ids": missing,
        "unexpected_ids": unexpected,
        "duplicate_ids": duplicates,
    }


def external_uris(reader: PdfReader, page_limit: int = 12) -> list[str]:
    uris: set[str] = set()
    for page in reader.pages[:page_limit]:
        for annotation_ref in page.get("/Annots", []) or []:
            try:
                annotation = annotation_ref.get_object()
                action_ref = annotation.get("/A")
                action = action_ref.get_object() if action_ref is not None else None
                uri = action.get("/URI") if action is not None else None
                if uri:
                    uris.add(str(uri))
            except Exception:
                # A malformed annotation will be reported indirectly when the
                # expected DOI link is absent.  Irrelevant annotation types do
                # not make the validator crash.
                continue
    return sorted(uris)


def validate_formula_inventory(script: str) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    path = QA_ROOT / f"FORMULA_LITERAL_INVENTORY_{script.upper()}.json"
    if not path.is_file():
        return {"path": portable_path(path), "exists": False}, [f"missing formula inventory: {path}"]

    try:
        inventory = read_json(path)
    except Exception as exc:
        return {"path": portable_path(path), "exists": True}, [f"formula inventory is invalid JSON: {exc}"]

    records = inventory.get("records_inventory")
    if not isinstance(records, list):
        records = []
        errors.append("formula inventory records_inventory is not an array")
    ids = [record.get("record") for record in records if isinstance(record, dict)]
    counts = Counter(ids)
    duplicate_ids = sorted(str(identity) for identity, count in counts.items() if count != 1)
    missing_ids = sorted(EXPECTED_RECORD_SET - set(ids))
    unexpected_ids = sorted(set(ids) - EXPECTED_RECORD_SET, key=str)
    summed_count = 0
    malformed_records: list[dict[str, Any]] = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            malformed_records.append({"index": index, "reason": "not an object"})
            continue
        literals = record.get("literals")
        count = record.get("count")
        ordered_sha = record.get("ordered_sha256")
        expected_ordered_sha = None
        if isinstance(literals, list) and all(isinstance(item, str) for item in literals):
            payload = "\n".join(literals) + ("\n" if literals else "")
            expected_ordered_sha = sha256_bytes(payload.encode("utf-8"))
        reasons: list[str] = []
        if record.get("script") != script:
            reasons.append("script mismatch")
        if not isinstance(count, int):
            reasons.append("count is not an integer")
        else:
            summed_count += count
        if not isinstance(literals, list):
            reasons.append("literals is not an array")
        elif count != len(literals):
            reasons.append("count does not equal literals length")
        if expected_ordered_sha is None or ordered_sha != expected_ordered_sha:
            reasons.append("ordered literal hash mismatch")
        surface_sha = record.get("surface_sha256")
        if not isinstance(surface_sha, str) or re.fullmatch(r"[0-9a-f]{64}", surface_sha) is None:
            reasons.append("surface_sha256 is malformed")
        if reasons:
            malformed_records.append(
                {"index": index, "record": record.get("record"), "reasons": reasons}
            )

    require(inventory.get("schema") == "canon-first-interturkic.formula-literal-inventory.v1", "formula inventory schema mismatch", errors)
    require(inventory.get("script") == script, "formula inventory top-level script mismatch", errors)
    require(inventory.get("source_commit") == EXPECTED_SOURCE_COMMIT, "formula inventory source commit mismatch", errors)
    require(inventory.get("records") == 722, "formula inventory top-level record count is not 722", errors)
    require(len(records) == 722, f"formula inventory contains {len(records)} record objects, expected 722", errors)
    require(ids == EXPECTED_RECORD_IDS, "formula inventory records are not in canonical order", errors)
    require(not missing_ids, f"formula inventory is missing records: {missing_ids[:20]}", errors)
    require(not unexpected_ids, f"formula inventory has unexpected records: {unexpected_ids[:20]}", errors)
    require(not duplicate_ids, f"formula inventory has duplicate records: {duplicate_ids[:20]}", errors)
    require(inventory.get("literal_count") == EXPECTED_LITERAL_COUNT, "formula inventory literal_count is not 40123", errors)
    require(summed_count == EXPECTED_LITERAL_COUNT, f"summed literal count is {summed_count}, expected 40123", errors)
    require(not malformed_records, f"formula inventory has {len(malformed_records)} malformed records", errors)

    return {
        "path": portable_path(path),
        "exists": True,
        "sha256": sha256_file(path),
        "schema": inventory.get("schema"),
        "source_commit": inventory.get("source_commit"),
        "declared_records": inventory.get("records"),
        "record_objects": len(records),
        "unique_record_ids": len(set(ids)),
        "ordered_ids_match": ids == EXPECTED_RECORD_IDS,
        "declared_literal_count": inventory.get("literal_count"),
        "summed_literal_count": summed_count,
        "malformed_record_count": len(malformed_records),
        "malformed_record_sample": malformed_records[:20],
        "missing_ids": missing_ids,
        "unexpected_ids": unexpected_ids,
        "duplicate_ids": duplicate_ids,
    }, errors


def validate_source_exceptions(script: str) -> tuple[dict[str, Any], set[str], int, list[str]]:
    errors: list[str] = []
    path = QA_ROOT / f"INTENTIONAL_SOURCE_CODE_EXCEPTIONS_{script.upper()}.json"
    if not path.is_file():
        return (
            {"path": portable_path(path), "exists": False},
            set(),
            0,
            [f"missing intentional source-code inventory: {path}"],
        )

    try:
        inventory = read_json(path)
    except Exception as exc:
        return (
            {"path": portable_path(path), "exists": True},
            set(),
            0,
            [f"intentional source-code inventory is invalid JSON: {exc}"],
        )

    exceptions = inventory.get("exceptions")
    if not isinstance(exceptions, list):
        exceptions = []
        errors.append("intentional source-code exceptions is not an array")
    allowed_commands: set[str] = set()
    expected_visible_dollars = 0
    malformed: list[dict[str, Any]] = []
    for index, item in enumerate(exceptions):
        reasons: list[str] = []
        if not isinstance(item, dict):
            malformed.append({"index": index, "reason": "not an object"})
            continue
        payload = item.get("payload")
        if item.get("script") != script:
            reasons.append("script mismatch")
        if item.get("record") not in EXPECTED_RECORD_SET:
            reasons.append("record is outside OLP-0001..0722")
        if not isinstance(payload, str):
            reasons.append("payload is not a string")
        else:
            allowed_commands.update(re.findall(r"\\([A-Za-z@]+)", payload))
            expected_visible_dollars += payload.count("$")
            if item.get("sha256") != sha256_bytes(payload.encode("utf-8")):
                reasons.append("payload hash mismatch")
        if reasons:
            malformed.append({"index": index, "record": item.get("record"), "reasons": reasons})

    require(inventory.get("schema") == "canon-first-interturkic.intentional-source-code.v1", "intentional source-code schema mismatch", errors)
    require(inventory.get("script") == script, "intentional source-code top-level script mismatch", errors)
    require(inventory.get("count") == len(exceptions), "intentional source-code declared count differs from array length", errors)
    require(not malformed, f"intentional source-code inventory has {len(malformed)} malformed entries", errors)

    return {
        "path": portable_path(path),
        "exists": True,
        "sha256": sha256_file(path),
        "schema": inventory.get("schema"),
        "declared_count": inventory.get("count"),
        "exception_count": len(exceptions),
        "allowed_command_count": len(allowed_commands),
        "allowed_commands": sorted(allowed_commands),
        "expected_visible_dollar_count": expected_visible_dollars,
        "malformed_exception_count": len(malformed),
        "malformed_exception_sample": malformed[:20],
    }, allowed_commands, expected_visible_dollars, errors


def macro_argument_spans(text: str, macro: str) -> list[tuple[int, int]]:
    """Return balanced argument spans for invocations of ``macro{...}``."""

    needle = macro + "{"
    spans: list[tuple[int, int]] = []
    position = 0
    while True:
        invocation = text.find(needle, position)
        if invocation < 0:
            return spans
        argument_start = invocation + len(needle)
        depth = 1
        cursor = argument_start
        while cursor < len(text) and depth:
            char = text[cursor]
            if char == "\\" and cursor + 1 < len(text) and text[cursor + 1] in "{}%":
                cursor += 2
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            cursor += 1
        if depth:
            raise ValueError(f"unbalanced argument for {macro} at byte-character offset {invocation}")
        spans.append((argument_start, cursor - 1))
        position = cursor


def position_is_enclosed(position: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= position < end for start, end in spans)


def validate_generated_tex(script: str) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    tex_path = BUILD_ROOT / f"reader-{script}.tex"
    grammar_path = QA_ROOT / f"TYPESETTING_GRAMMAR_{script.upper()}.json"
    if not tex_path.is_file():
        return {"path": portable_path(tex_path), "exists": False}, [f"missing generated TeX: {tex_path}"]
    if not grammar_path.is_file():
        return {"path": portable_path(tex_path), "exists": True}, [f"missing typesetting grammar: {grammar_path}"]

    text = tex_path.read_text(encoding="utf-8", errors="strict")
    grammar = read_json(grammar_path)
    actual_hash = sha256_file(tex_path)
    expected_hash = grammar.get("generated_tex_sha256")
    try:
        spans = macro_argument_spans(text, r"\SourceSnippet")
    except ValueError as exc:
        spans = []
        errors.append(str(exc))

    sentinel_patterns = {
        "printable_backslash": re.compile(r"\\textbackslash\{\}"),
        "printable_dollar": re.compile(r"\\\$"),
    }
    unenclosed: dict[str, list[int]] = {}
    sentinel_counts: dict[str, int] = {}
    for name, pattern in sentinel_patterns.items():
        positions = [match.start() for match in pattern.finditer(text)]
        sentinel_counts[name] = len(positions)
        outside = [position for position in positions if not position_is_enclosed(position, spans)]
        if outside:
            unenclosed[name] = outside[:20]

    render_counts = grammar.get("render_counts")
    declared_source_snippets = (
        render_counts.get("intentional_source_code")
        if isinstance(render_counts, dict)
        else None
    )
    forbidden_tex_markers = {
        "VerbatimInput": text.count(r"\VerbatimInput"),
        "Verbatim_environment": text.count(r"\begin{Verbatim}"),
    }
    old_marker_counts = {
        name: len(pattern.findall(text)) for name, pattern in OLD_APPENDIX_PATTERNS.items()
    }

    require(grammar.get("schema") == "canon-first-interturkic.typesetting-grammar.v1", "typesetting grammar schema mismatch", errors)
    require(grammar.get("script") == script, "typesetting grammar script mismatch", errors)
    require(grammar.get("open_logic_source_commit") == EXPECTED_SOURCE_COMMIT, "typesetting grammar source commit mismatch", errors)
    require(expected_hash == actual_hash, "generated TeX hash differs from typesetting grammar", errors)
    require(declared_source_snippets == len(spans), f"generated TeX has {len(spans)} SourceSnippet invocations but grammar declares {declared_source_snippets}", errors)
    require(not unenclosed, f"printable raw-code sentinels occur outside SourceSnippet: {unenclosed}", errors)
    require(not any(forbidden_tex_markers.values()), f"generated TeX contains forbidden verbatim machinery: {forbidden_tex_markers}", errors)
    require(not any(old_marker_counts.values()), f"generated TeX contains old appendix markers: {old_marker_counts}", errors)

    return {
        "path": portable_path(tex_path),
        "exists": True,
        "sha256": actual_hash,
        "grammar_path": portable_path(grammar_path),
        "grammar_sha256": sha256_file(grammar_path),
        "grammar_generated_tex_sha256": expected_hash,
        "grammar_source_commit": grammar.get("open_logic_source_commit"),
        "source_snippet_invocations": len(spans),
        "declared_source_snippet_count": declared_source_snippets,
        "printable_sentinel_counts": sentinel_counts,
        "unenclosed_sentinels": unenclosed,
        "forbidden_verbatim_counts": forbidden_tex_markers,
        "old_appendix_marker_counts": old_marker_counts,
    }, errors


def validate_log(script: str, pdf_bytes: int, pdf_pages: int) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    path = BUILD_ROOT / f"reader-{script}.log"
    if not path.is_file() or path.stat().st_size == 0:
        return {"path": portable_path(path), "exists": path.is_file()}, [f"missing or empty final build log: {path}"]
    text = path.read_text(encoding="utf-8", errors="replace")
    fatal_counts = {name: len(pattern.findall(text)) for name, pattern in FATAL_LOG_PATTERNS.items()}
    outputs = re.findall(
        rf"Output written on reader-{re.escape(script)}\.pdf \((\d+) pages?, (\d+) bytes?\)\.",
        text,
    )
    output_pages = int(outputs[-1][0]) if outputs else None
    output_bytes = int(outputs[-1][1]) if outputs else None
    overfull = [float(value) for value in re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", text)]
    underfull_hbox_count = len(re.findall(r"Underfull \\hbox", text))
    underfull_vbox_count = len(re.findall(r"Underfull \\vbox", text))

    require(not any(fatal_counts.values()), f"build log contains fatal diagnostics: {fatal_counts}", errors)
    require(bool(outputs), "build log has no final Output written receipt", errors)
    require(output_pages == pdf_pages, f"build log page count {output_pages} differs from PDF page count {pdf_pages}", errors)
    require(output_bytes == pdf_bytes, f"build log byte count {output_bytes} differs from PDF byte count {pdf_bytes}", errors)

    return {
        "path": portable_path(path),
        "exists": True,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "fatal_diagnostic_counts": fatal_counts,
        "output_receipt_count": len(outputs),
        "output_pages": output_pages,
        "output_bytes": output_bytes,
        "layout_diagnostics": {
            "overfull_hbox_count": len(overfull),
            "maximum_overfull_pt": max(overfull) if overfull else 0.0,
            "underfull_hbox_count": underfull_hbox_count,
            "underfull_vbox_count": underfull_vbox_count,
        },
    }, errors


def validate_pdf_text(
    text: str,
    *,
    current_doi: str,
    concept_doi: str,
    allowed_commands: set[str],
    expected_visible_dollars: int,
    declared_source_snippets: int | None,
    errors: list[str],
) -> dict[str, Any]:
    normalized = re.sub(r"\s+", " ", text)
    old_marker_counts = {
        name: len(pattern.findall(text)) for name, pattern in OLD_APPENDIX_PATTERNS.items()
    }
    visible_commands = re.findall(r"\\([A-Za-z@]{2,})", text)
    visible_command_set = set(visible_commands)
    disallowed_commands = sorted(visible_command_set - allowed_commands)
    dollar_count = text.count("$")
    source_label_count = len(re.findall(r"Source\s+directive\s*:", text, re.IGNORECASE))
    text_ids = re.findall(r"\bOLP-(\d{4})\b", text)
    normalized_text_ids = {f"OLP-{number}" for number in text_ids}
    missing_text_ids = sorted(EXPECTED_RECORD_SET - normalized_text_ids)
    unexpected_text_ids = sorted(normalized_text_ids - EXPECTED_RECORD_SET)
    doi_candidates = sorted(set(re.findall(r"10\.5281/zenodo\.\d+", text)))
    allowed_dois = {current_doi, concept_doi}

    require(not any(old_marker_counts.values()), f"PDF text contains old appendix markers: {old_marker_counts}", errors)
    require(not disallowed_commands, f"PDF text exposes unregistered TeX commands: {disallowed_commands}", errors)
    require(dollar_count == expected_visible_dollars, f"PDF text has {dollar_count} literal dollar signs; intentional source inventory proves {expected_visible_dollars}", errors)
    if declared_source_snippets is not None:
        # Poppler can omit or reorder fragments from right-to-left and mixed-
        # script lines, so the generated TeX supplies the exact count.  The
        # PDF-level gate proves that labels survive extraction and that no
        # extra label was introduced; it intentionally does not demand 100%
        # extraction coverage from every script profile.
        require(
            0 < source_label_count <= declared_source_snippets,
            f"PDF text has {source_label_count} Source directive labels; generated TeX proves {declared_source_snippets}",
            errors,
        )
    require(current_doi in text, f"PDF text does not contain reserved DOI {current_doi}", errors)
    require(set(doi_candidates) <= allowed_dois, f"PDF text contains unexpected Zenodo DOI(s): {sorted(set(doi_candidates) - allowed_dois)}", errors)
    require("Open Logic" in normalized and "Canon-First Inter-Turkic Reader" in normalized, "PDF text does not contain the release title", errors)
    require(not missing_text_ids, f"PDF text is missing OLP identities: {missing_text_ids[:20]}", errors)
    require(not unexpected_text_ids, f"PDF text has unexpected OLP identities: {unexpected_text_ids[:20]}", errors)

    return {
        "bytes": len(text.encode("utf-8")),
        "sha256": sha256_bytes(text.encode("utf-8")),
        "old_appendix_marker_counts": old_marker_counts,
        "visible_tex_command_occurrences": len(visible_commands),
        "visible_tex_commands": sorted(visible_command_set),
        "disallowed_tex_commands": disallowed_commands,
        "visible_dollar_count": dollar_count,
        "expected_visible_dollar_count": expected_visible_dollars,
        "source_directive_label_count": source_label_count,
        "declared_source_snippet_count": declared_source_snippets,
        "current_doi_occurrences": text.count(current_doi),
        "zenodo_dois": doi_candidates,
        "unique_olp_ids_in_text": len(normalized_text_ids),
        "missing_olp_ids": missing_text_ids,
        "unexpected_olp_ids": unexpected_text_ids,
    }


def validate_script(
    script: str,
    *,
    current_doi: str,
    concept_doi: str,
    scratch_root: Path,
) -> dict[str, Any]:
    errors: list[str] = []
    cfg = SCRIPT_CONFIG[script]
    pdf_path = ARTIFACT_ROOT / cfg["filename"]
    result: dict[str, Any] = {
        "script": script,
        "status": "FAIL",
        "pdf": {"path": portable_path(pdf_path), "exists": pdf_path.is_file()},
        "errors": errors,
    }

    formula_evidence, formula_errors = validate_formula_inventory(script)
    source_evidence, allowed_commands, expected_dollars, source_errors = validate_source_exceptions(script)
    tex_evidence, tex_errors = validate_generated_tex(script)
    result["formula_provenance"] = formula_evidence
    result["intentional_source_code"] = source_evidence
    result["generated_tex"] = tex_evidence
    errors.extend(formula_errors)
    errors.extend(source_errors)
    errors.extend(tex_errors)

    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        errors.append(f"missing or empty final PDF: {pdf_path}")
        return result

    pdf_bytes = pdf_path.stat().st_size
    pdf_sha = sha256_file(pdf_path)
    result["pdf"].update({"bytes": pdf_bytes, "sha256": pdf_sha})

    stage_path = scratch_root / f"{script.lower()}.pdf"
    shutil.copyfile(pdf_path, stage_path)
    stage_sha = sha256_file(stage_path)
    require(stage_sha == pdf_sha, "short-path Poppler staging copy hash mismatch", errors)

    try:
        reader = PdfReader(str(pdf_path), strict=False)
        page_count = len(reader.pages)
        # Force every page tree entry and media box to resolve, rather than
        # treating a readable trailer as proof that the whole document opens.
        for page in reader.pages:
            _ = page.mediabox
        metadata = {str(key): str(value) for key, value in dict(reader.metadata or {}).items()}
        require(metadata.get("/Title") == cfg["metadata_title"], f"metadata title is {metadata.get('/Title')!r}, expected {cfg['metadata_title']!r}", errors)
        require(metadata.get("/Subject") == EXPECTED_SUBJECT, "metadata subject mismatch", errors)
        result["pdf"]["metadata"] = metadata
        result["pdf"]["pages"] = page_count
        result["outline"] = outline_evidence(reader, errors)
        uris = external_uris(reader)
        expected_doi_uri = f"https://doi.org/{current_doi}"
        require(expected_doi_uri in uris, f"PDF does not contain clickable reserved DOI URI {expected_doi_uri}", errors)
        require(EXPECTED_REPOSITORY_URL in uris, "PDF does not contain clickable repository URI", errors)
        result["external_uris"] = uris
    except Exception as exc:
        errors.append(f"pypdf cannot fully open PDF: {type(exc).__name__}: {exc}")
        page_count = 0

    try:
        pdfinfo_output = run_tool(["pdfinfo", stage_path.name], cwd=scratch_root).stdout
        pdfinfo = parse_pdfinfo(pdfinfo_output)
        require(pdfinfo.get("Title") == cfg["metadata_title"], "Poppler metadata title mismatch", errors)
        require(pdfinfo.get("Pages") == str(page_count), "Poppler page count differs from pypdf", errors)
        require(pdfinfo.get("Encrypted", "no").casefold() == "no", "PDF is encrypted", errors)
        result["pdfinfo"] = pdfinfo
    except Exception as exc:
        errors.append(f"pdfinfo failed: {type(exc).__name__}: {exc}")

    try:
        fonts_output = run_tool(["pdffonts", stage_path.name], cwd=scratch_root).stdout
        fonts = parse_pdffonts(fonts_output)
        unembedded = [font["name"] for font in fonts if not font["embedded"]]
        require(bool(fonts), "pdffonts reported no fonts", errors)
        require(not unembedded, f"unembedded fonts: {unembedded}", errors)
        result["fonts"] = {
            "font_count": len(fonts),
            "all_embedded": bool(fonts) and not unembedded,
            "unembedded_fonts": unembedded,
            "fonts": fonts,
        }
    except Exception as exc:
        errors.append(f"pdffonts failed: {type(exc).__name__}: {exc}")

    try:
        text_path = scratch_root / f"{script.lower()}.txt"
        run_tool(["pdftotext", "-enc", "UTF-8", stage_path.name, text_path.name], cwd=scratch_root)
        extracted_text = text_path.read_text(encoding="utf-8", errors="replace")
        declared_source_snippets = tex_evidence.get("declared_source_snippet_count")
        result["text"] = validate_pdf_text(
            extracted_text,
            current_doi=current_doi,
            concept_doi=concept_doi,
            allowed_commands=allowed_commands,
            expected_visible_dollars=expected_dollars,
            declared_source_snippets=(
                declared_source_snippets if isinstance(declared_source_snippets, int) else None
            ),
            errors=errors,
        )
    except Exception as exc:
        errors.append(f"pdftotext or text validation failed: {type(exc).__name__}: {exc}")

    log_evidence, log_errors = validate_log(script, pdf_bytes, page_count)
    result["build_log"] = log_evidence
    errors.extend(log_errors)

    result["status"] = "PASS" if not errors else "FAIL"
    return result


def validate_reservation() -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    if not RESERVATION_PATH.is_file():
        return {"path": portable_path(RESERVATION_PATH), "exists": False}, [f"missing Zenodo DOI reservation: {RESERVATION_PATH}"]
    try:
        reservation = read_json(RESERVATION_PATH)
    except Exception as exc:
        return {"path": portable_path(RESERVATION_PATH), "exists": True}, [f"Zenodo DOI reservation is invalid JSON: {exc}"]
    doi = reservation.get("doi")
    concept_doi = reservation.get("concept_doi")
    require(reservation.get("schema") == "canon-first-interturkic.zenodo-draft-reservation.v1", "Zenodo reservation schema mismatch", errors)
    require(reservation.get("target_version") == EXPECTED_VERSION, "Zenodo reservation target version is not 2.2.0", errors)
    require(reservation.get("access_intent") == "open", "Zenodo reservation access intent is not open", errors)
    require(isinstance(doi, str) and re.fullmatch(r"10\.5281/zenodo\.\d+", doi) is not None, "reserved DOI is malformed", errors)
    require(isinstance(concept_doi, str) and re.fullmatch(r"10\.5281/zenodo\.\d+", concept_doi) is not None, "concept DOI is malformed", errors)
    require(doi != concept_doi, "version DOI and concept DOI are identical", errors)
    return {
        "path": portable_path(RESERVATION_PATH),
        "exists": True,
        "sha256": sha256_file(RESERVATION_PATH),
        "schema": reservation.get("schema"),
        "target_version": reservation.get("target_version"),
        "access_intent": reservation.get("access_intent"),
        "doi": doi,
        "concept_doi": concept_doi,
        "draft_id": reservation.get("draft_id"),
    }, errors


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--script",
        choices=[*SCRIPT_CONFIG, "all"],
        default="all",
        help="validate one script profile or the complete three-PDF release",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT,
        help=f"JSON report path (default: {DEFAULT_REPORT})",
    )
    args = parser.parse_args()

    scripts = list(SCRIPT_CONFIG) if args.script == "all" else [args.script]
    reservation, reservation_errors = validate_reservation()
    report: dict[str, Any] = {
        "schema": "canon-first-interturkic.reader-pdf-validation.v1",
        "validator": {
            "path": portable_path(Path(__file__).resolve()),
            "sha256": sha256_file(Path(__file__).resolve()),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": args.script,
        "expected": {
            "version": EXPECTED_VERSION,
            "record_count_per_script": 722,
            "literal_count_per_script": EXPECTED_LITERAL_COUNT,
            "source_commit": EXPECTED_SOURCE_COMMIT,
        },
        "tools": {
            "python": sys.version.splitlines()[0],
            "pypdf": __import__("pypdf").__version__,
            "pdfinfo": tool_version("pdfinfo", ["-v"]),
            "pdffonts": tool_version("pdffonts", ["-v"]),
            "pdftotext": tool_version("pdftotext", ["-v"]),
        },
        "zenodo_reservation": reservation,
        "global_errors": reservation_errors,
        "scripts": [],
    }

    current_doi = reservation.get("doi")
    concept_doi = reservation.get("concept_doi")
    if not isinstance(current_doi, str) or not isinstance(concept_doi, str):
        report["global_errors"].append("cannot validate PDFs without valid version and concept DOIs")
    else:
        scratch_parent = workspace_root(RELEASE_ROOT) / "tmp" / "pdfs"
        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="olp0722_v22_validator_", dir=scratch_parent) as temporary:
            scratch_root = Path(temporary)
            for script in scripts:
                report["scripts"].append(
                    validate_script(
                        script,
                        current_doi=current_doi,
                        concept_doi=concept_doi,
                        scratch_root=scratch_root,
                    )
                )

    # A complete run additionally proves the three scripts carry the same
    # canonical ordered formula replay, not merely the same total count.
    if args.script == "all" and len(report["scripts"]) == 3:
        inventory_hashes: dict[str, str] = {}
        literal_payload_hashes: dict[str, str] = {}
        for script in SCRIPT_CONFIG:
            path = QA_ROOT / f"FORMULA_LITERAL_INVENTORY_{script.upper()}.json"
            if path.is_file():
                inventory = read_json(path)
                records = inventory.get("records_inventory", [])
                payload = "".join(
                    "\n".join(record.get("literals", []))
                    + ("\n" if record.get("literals") else "")
                    for record in records
                    if isinstance(record, dict)
                )
                inventory_hashes[script] = sha256_file(path)
                literal_payload_hashes[script] = sha256_bytes(payload.encode("utf-8"))
        equivalent = len(set(literal_payload_hashes.values())) == 1 and len(literal_payload_hashes) == 3
        report["cross_script_formula_provenance"] = {
            "inventory_file_sha256": inventory_hashes,
            "ordered_literal_payload_sha256": literal_payload_hashes,
            "ordered_literals_identical": equivalent,
        }
        if not equivalent:
            report["global_errors"].append("ordered formula literals differ across script profiles")

    report["status"] = (
        "PASS"
        if not report["global_errors"]
        and len(report["scripts"]) == len(scripts)
        and all(item.get("status") == "PASS" for item in report["scripts"])
        else "FAIL"
    )
    atomic_write_json(args.output.resolve(), report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "scope": args.script,
                "report": portable_path(args.output),
                "global_error_count": len(report["global_errors"]),
                "scripts": [
                    {
                        "script": item.get("script"),
                        "status": item.get("status"),
                        "error_count": len(item.get("errors", [])),
                    }
                    for item in report["scripts"]
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
