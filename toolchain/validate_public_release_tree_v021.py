#!/usr/bin/env python3
"""Validate the human-facing, public v2.1 repository before archive creation."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote


REPO = Path(__file__).resolve().parents[1]
ARTIFACTS = REPO.parent / "artifacts"
OUTPUT = REPO / "provenance" / "qa" / "VALIDATION_RECEIPT_V2.1.0.json"
LEDGER_DIR = REPO / "provenance" / "decisions" / "OLP-0114-0642"
LEDGER_MANIFEST = LEDGER_DIR / "SURFACE_DECISION_LEDGER.manifest.json"
LEDGER_RECEIPT = LEDGER_DIR / "SURFACE_DECISION_LEDGER_RECEIPT.json"
LEDGER_VALIDATION_RECEIPT = LEDGER_DIR / "SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json"
LEDGER_VALIDATOR = REPO / "toolchain" / "validate_surface_decision_ledger_olp0114_0642.py"
HISTORY_INVENTORY = REPO / "provenance" / "history" / "PUBLIC_HISTORY_INVENTORY.json"
HISTORY_RECEIPT = REPO / "provenance" / "history" / "SANITIZATION_RECEIPT.json"
PDF_RECEIPT = REPO / "provenance" / "qa" / "PDF_READABILITY_CHECK_V021.json"
CANON_PROJECTION = (
    REPO
    / "provenance"
    / "canon"
    / "turkic-global-canon-20260822-v3"
    / "GLOBAL_PUBLICATION_BUNDLE.public.json"
)

PUBLIC_PAGES = (
    REPO / "README.md",
    REPO / "RELEASE_NOTES.md",
    REPO / "docs" / "ABOUT_THE_EDITION.md",
    REPO / "docs" / "GLOBAL_DECISIONS.md",
    REPO / "docs" / "PROVENANCE_GUIDE.md",
    REPO / "register" / "REGISTER_SPEC.md",
)
ZENODO_HTML = REPO / "ZENODO_DESCRIPTION_BILINGUAL.html"
PDF_IDENTITIES = {
    "Latn": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
        "bytes": 4_106_911,
        "sha256": "df7100cd394bf707823f3ce40512214607405c361e0c5bc164bc6df8eee09ac6",
        "pages": 1536,
    },
    "Cyrl": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
        "bytes": 4_192_626,
        "sha256": "39b31dde402672c5d82d6609fa6ea84fb00b299987ab9b751a2adfe7c22a5156",
        "pages": 1586,
    },
    "Arab": {
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
        "bytes": 13_744_022,
        "sha256": "70e13ac65a223cd7e147111afd8b03fba1f640e8d52f125cea891974247b389d",
        "pages": 1529,
    },
}
EXCLUDED_PARTS = {".git", "tmp", "__pycache__"}
MAX_GITHUB_BLOB = 100 * 1024 * 1024


def canonical(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def digest_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def public_files() -> list[Path]:
    return sorted(
        path
        for path in REPO.rglob("*")
        if path.is_file()
        and not any(part in EXCLUDED_PARTS for part in path.relative_to(REPO).parts)
        and path != OUTPUT
    )


def sensitive_patterns() -> list[tuple[str, re.Pattern[bytes]]]:
    patterns = [
        ("absolute Windows user path", re.compile(rb"(?i)[A-Za-z]:[/\\]+Users[/\\]+")),
        ("private attachment locator", re.compile(rb"(?i)\.codex[/\\]+attachments[/\\]+")),
        (
            "authorization credential",
            re.compile(rb"(?i)Authorization\s*[:=]\s*(?:Bearer|token)\s+[A-Za-z0-9._~+/=-]{12,}"),
        ),
        (
            "signed URL credential",
            re.compile(rb"(?i)[?&](?:access_token|token|sig|signature|x-amz-credential|x-amz-signature)=[^&\s\"']+"),
        ),
    ]
    username = os.environ.get("USERNAME", "").strip().encode("utf-8")
    if len(username) >= 3:
        patterns.append(("local username", re.compile(re.escape(username), re.IGNORECASE)))
    return patterns


def scan_privacy(files: list[Path]) -> dict[str, object]:
    patterns = sensitive_patterns()
    total = 0
    for path in files:
        overlap = b""
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                total += len(chunk)
                probe = overlap + chunk
                for label, pattern in patterns:
                    if pattern.search(probe):
                        raise RuntimeError(f"privacy scan failed ({label}): {path.relative_to(REPO).as_posix()}")
                overlap = probe[-512:]
    return {"result": "PASS", "files": len(files), "bytes": total, "checks": [label for label, _ in patterns]}


def validate_relative_links(path: Path, text: str) -> int:
    checked = 0
    for raw_target in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", text):
        target = raw_target.strip().split(maxsplit=1)[0].strip("<>")
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        clean = unquote(target.split("#", 1)[0].split("?", 1)[0])
        candidate = (path.parent / clean).resolve()
        try:
            candidate.relative_to(REPO)
        except ValueError as error:
            raise RuntimeError(f"relative link escapes repository in {path.name}: {target}") from error
        if not candidate.exists():
            raise RuntimeError(f"broken relative link in {path.relative_to(REPO).as_posix()}: {target}")
        checked += 1
    return checked


def validate_pages() -> dict[str, object]:
    page_rows = []
    links = 0
    forbidden = re.compile(r"(?i)RELEASE-FILL|\bTBD\b|\bschema_version\b|\bhuman_gate\b|state machine")
    for path in PUBLIC_PAGES:
        if not path.is_file():
            raise FileNotFoundError(path)
        text = path.read_text(encoding="utf-8")
        inter = text.count("**Inter-Turkic (Latn).**")
        english = text.count("**English.**")
        if inter < 2 or inter != english:
            raise RuntimeError(f"bilingual paragraph pairing differs: {path.relative_to(REPO).as_posix()}")
        if forbidden.search(text):
            raise RuntimeError(f"placeholder or internal status jargon remains: {path.relative_to(REPO).as_posix()}")
        if "<div" in text.lower():
            raise RuntimeError(f"div layout remains in human-facing page: {path.relative_to(REPO).as_posix()}")
        links += validate_relative_links(path, text)
        page_rows.append(
            {
                "path": path.relative_to(REPO).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": digest_file(path),
                "paired_paragraphs": inter,
            }
        )

    readme = (REPO / "README.md").read_text(encoding="utf-8")
    first_block = readme[:2500]
    positions = [first_block.find(PDF_IDENTITIES[script]["filename"]) for script in ("Latn", "Cyrl", "Arab")]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        raise RuntimeError("README does not lead with Latin, Cyrillic, then Arabic PDF links")

    zenodo = ZENODO_HTML.read_text(encoding="utf-8")
    if re.search(r"(?i)<\s*div\b", zenodo) or forbidden.search(html.unescape(zenodo)):
        raise RuntimeError("Zenodo description contains layout slop, placeholders, or internal status jargon")
    heading_languages = re.findall(r"(?is)<h2\s+[^>]*lang=[\"']([^\"']+)[\"'][^>]*>", zenodo)
    expected = ["art-x-intertrk" if index % 2 == 0 else "en" for index in range(len(heading_languages))]
    if len(heading_languages) < 8 or [item.lower() for item in heading_languages] != expected:
        raise RuntimeError("Zenodo sections are not valid alternating Inter-Turkic/English pairs")
    positions = [zenodo.find(PDF_IDENTITIES[script]["filename"]) for script in ("Latn", "Cyrl", "Arab")]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        raise RuntimeError("Zenodo description does not link Latin, Cyrillic, then Arabic PDFs")
    return {"result": "PASS", "pages": page_rows, "zenodo_pairs": len(heading_languages) // 2, "relative_links": links}


def validate_metadata_and_corpus() -> dict[str, object]:
    metadata = json.loads((REPO / "EDITION_METADATA.json").read_bytes())
    if metadata.get("version") != "2.1.0" or metadata.get("scope", {}).get("records") != 722:
        raise RuntimeError("edition metadata version or record scope differs")
    if metadata.get("scope", {}).get("scripts") != ["Latn", "Cyrl", "Arab"]:
        raise RuntimeError("edition metadata script order differs")
    authority = metadata.get("authority", {})
    if authority.get("service_canons") != ["CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG"]:
        raise RuntimeError("six-canon authority list differs")
    if authority.get("service_canon_weights") != [1, 1, 1, 1, 1, 1]:
        raise RuntimeError("service canon weights are not equal")
    if authority.get("turkish_role") != "witness_only_never_pivot_default_weight_or_tie_break":
        raise RuntimeError("Turkish authority boundary differs")
    middle_path = metadata.get("provenance_coverage", {}).get("olp_0114_0642", {}).get("surface_decision_ledger")
    if middle_path != "provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json":
        raise RuntimeError("edition metadata does not point to the sharded middle-band ledger manifest")

    counts = {}
    for script in ("Latn", "Cyrl", "Arab"):
        files = sorted((REPO / "corpus" / "scripts" / script).glob("OLP-*.txt"))
        expected_names = [f"OLP-{number:04d}.txt" for number in range(1, 723)]
        if [path.name for path in files] != expected_names:
            raise RuntimeError(f"{script} corpus does not contain exact OLP-0001..OLP-0722 coverage")
        counts[script] = len(files)
    semantics = sorted((REPO / "corpus" / "semantics").glob("OLP-*.units.json"))
    if len(semantics) != 722:
        raise RuntimeError("semantic record count differs from 722")
    return {"result": "PASS", "script_records": counts, "semantic_records": len(semantics)}


def validate_ledger() -> dict[str, object]:
    for path in (LEDGER_MANIFEST, LEDGER_RECEIPT, LEDGER_VALIDATION_RECEIPT, LEDGER_VALIDATOR):
        if not path.is_file():
            raise FileNotFoundError(path)
    manifest_raw = LEDGER_MANIFEST.read_bytes()
    manifest = json.loads(manifest_raw)
    receipt = json.loads(LEDGER_RECEIPT.read_bytes())
    aggregate = manifest.get("aggregate_identity", {})
    if aggregate.get("records") != 4343 or aggregate.get("sha256") != "760ddda0bdc9e1ab3b69d1fecf12b94d772adcbfd0ef6289770062e0fa926358":
        raise RuntimeError("middle-band aggregate identity differs from the validated monolithic stream")
    shards = manifest.get("ordered_shards")
    if not isinstance(shards, list) or len(shards) < 2:
        raise RuntimeError("middle-band ledger is not safely sharded")
    total_bytes = 0
    total_rows = 0
    aggregate_digest = hashlib.sha256()
    for index, row in enumerate(shards, 1):
        if int(row.get("index", -1)) != index:
            raise RuntimeError("middle-band shard order differs")
        path = REPO / str(row.get("path", ""))
        if path.parent != LEDGER_DIR or not path.is_file():
            raise RuntimeError("middle-band shard path is missing or unsafe")
        if path.stat().st_size != int(row.get("bytes", -1)) or digest_file(path) != row.get("sha256"):
            raise RuntimeError(f"middle-band shard identity differs: {path.name}")
        if path.stat().st_size > 30_000_000:
            raise RuntimeError(f"middle-band shard is too large: {path.name}")
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                aggregate_digest.update(chunk)
        total_bytes += path.stat().st_size
        total_rows += int(row.get("records", -1))
    if total_bytes != aggregate.get("bytes") or total_rows != 4343 or aggregate_digest.hexdigest() != aggregate.get("sha256"):
        raise RuntimeError("middle-band ordered aggregate replay differs")
    if (LEDGER_DIR / "SURFACE_DECISION_LEDGER.jsonl").exists():
        raise RuntimeError("obsolete over-limit monolithic ledger remains")
    output = receipt.get("output", {})
    if output.get("shard_count") != len(shards) or output.get("aggregate_identity") != aggregate:
        raise RuntimeError("middle-band receipt does not bind the shard manifest")
    counts = receipt.get("counts", {})
    if counts.get("base_script_surfaces") != 13_029 or counts.get("formula_tokens") != 27_182:
        raise RuntimeError("middle-band receipt aggregate counts differ")
    validation_raw = LEDGER_VALIDATION_RECEIPT.read_bytes()
    validation = json.loads(validation_raw)
    if validation.get("validation", {}).get("result") != "PASS" or validation.get("aggregate_identity", {}).get("sha256") != aggregate.get("sha256"):
        raise RuntimeError("independent middle-band validation receipt is not PASS or binds another aggregate")
    validation_shards = validation.get("ordered_shards")
    if not isinstance(validation_shards, list) or [
        (row.get("index"), row.get("path"), row.get("records"), row.get("bytes"), row.get("sha256"))
        for row in validation_shards
    ] != [
        (row.get("index"), row.get("path"), row.get("records"), row.get("bytes"), row.get("sha256"))
        for row in shards
    ]:
        raise RuntimeError("independent validation receipt shard inventory differs")
    artifact_paths = {
        "builder": REPO / "toolchain" / "build_surface_decision_ledger_olp0114_0642.py",
        "validator": LEDGER_VALIDATOR,
        "schema": LEDGER_DIR / "SURFACE_DECISION_LEDGER.schema.json",
        "shard_manifest": LEDGER_MANIFEST,
        "construction_receipt": LEDGER_RECEIPT,
    }
    for key, path in artifact_paths.items():
        described = validation.get("artifact_identities", {}).get(key, {})
        if described.get("bytes") != path.stat().st_size or described.get("sha256") != digest_file(path):
            raise RuntimeError(f"independent validation receipt artifact binding differs: {key}")
    return {
        "result": "PASS",
        "units": 4343,
        "records": 529,
        "shards": len(shards),
        "aggregate_bytes": total_bytes,
        "aggregate_sha256": aggregate["sha256"],
        "residual_occurrences_explicitly_uncertain": counts.get("residual_lexical_occurrences_with_explicit_uncertainty"),
        "claim_boundary": receipt.get("claim_boundary"),
        "independent_validation_receipt_sha256": digest_bytes(validation_raw),
    }


def validate_history_and_canon() -> dict[str, object]:
    inventory_raw = HISTORY_INVENTORY.read_bytes()
    inventory = json.loads(inventory_raw)
    history_receipt = json.loads(HISTORY_RECEIPT.read_bytes())
    if history_receipt.get("result") != "PASS" or history_receipt.get("inventory_sha256") != digest_bytes(inventory_raw):
        raise RuntimeError("sanitized history receipt does not bind its inventory")
    history_rows = inventory.get("files")
    if not isinstance(history_rows, list) or len(history_rows) < 30:
        raise RuntimeError("sanitized durable history inventory is incomplete")
    for row in history_rows:
        path = REPO / str(row.get("public_path", ""))
        if not path.is_file() or path.stat().st_size != int(row.get("public_bytes", -1)) or digest_file(path) != row.get("public_sha256"):
            raise RuntimeError(f"sanitized history member differs: {row.get('public_path')}")
    if not CANON_PROJECTION.is_file():
        raise FileNotFoundError(CANON_PROJECTION)
    canon = json.loads(CANON_PROJECTION.read_bytes())
    identity = canon.get("canonical_source_identity", {})
    if identity.get("sha256") != "fdc6db239bb03925876205b5de0074795dfe5275d088356dbd1e76a3215735f0":
        raise RuntimeError("public canon projection does not bind the frozen canonical bundle")
    raw_bundle = CANON_PROJECTION.with_name("GLOBAL_PUBLICATION_BUNDLE.json")
    if raw_bundle.exists():
        raise RuntimeError("private-locator canon bundle remains in the public tree")
    return {
        "result": "PASS",
        "history_files": len(history_rows),
        "history_inventory_sha256": digest_bytes(inventory_raw),
        "canon_public_projection_sha256": digest_file(CANON_PROJECTION),
        "canon_source_identity_sha256": identity["sha256"],
    }


def validate_pdfs() -> dict[str, object]:
    receipt = json.loads(PDF_RECEIPT.read_bytes())
    if receipt.get("result") != "PASS":
        raise RuntimeError("PDF readability receipt is not PASS")
    rows = []
    for script, expected in PDF_IDENTITIES.items():
        path = ARTIFACTS / str(expected["filename"])
        observed = {"bytes": path.stat().st_size, "sha256": digest_file(path)}
        if observed != {"bytes": expected["bytes"], "sha256": expected["sha256"]}:
            raise RuntimeError(f"{script} PDF byte identity differs")
        described = receipt.get("files", {}).get(script, {})
        if any(described.get(key) != expected[key] for key in ("filename", "bytes", "sha256", "pages")):
            raise RuntimeError(f"{script} PDF readability binding differs")
        if described.get("outline_olp_ids") != 722 or not described.get("sampled_searchable_pages"):
            raise RuntimeError(f"{script} PDF readability/navigation evidence differs")
        rows.append({"script": script, **expected})
    return {"result": "PASS", "files": rows, "readability_receipt_sha256": digest_file(PDF_RECEIPT)}


def main() -> int:
    files = public_files()
    oversized = [path for path in files if path.stat().st_size >= MAX_GITHUB_BLOB]
    if oversized:
        raise RuntimeError("GitHub-incompatible repository blob: " + ", ".join(path.relative_to(REPO).as_posix() for path in oversized))
    largest = max(files, key=lambda path: path.stat().st_size)
    presentation = validate_pages()
    corpus = validate_metadata_and_corpus()
    ledger = validate_ledger()
    history = validate_history_and_canon()
    pdfs = validate_pdfs()
    privacy = scan_privacy(files)
    citation = (REPO / "CITATION.cff").read_text(encoding="utf-8")
    if 'version: "2.1.0"' not in citation or "10.5281/zenodo.22104592" not in citation:
        raise RuntimeError("citation metadata does not bind v2.1 and the concept DOI")
    receipt = {
        "schema_version": "canon-first-interturkic-openlogic-public-tree-validation-v2",
        "version": "2.1.0",
        "result": "PASS",
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "records": 722,
            "semantic_units": 6443,
            "script_surfaces": 2166,
            "formula_literals": 40123,
            "service_canons": 6,
            "turkish_role": "witness_only",
        },
        "presentation": presentation,
        "corpus": corpus,
        "middle_band_provenance": ledger,
        "durable_history_and_canon": history,
        "pdfs": pdfs,
        "privacy": privacy,
        "repository_transport": {
            "result": "PASS",
            "files": len(files),
            "largest_file": largest.relative_to(REPO).as_posix(),
            "largest_file_bytes": largest.stat().st_size,
            "maximum_allowed_blob_bytes": MAX_GITHUB_BLOB - 1,
        },
        "claim_boundary": (
            "The release proves exact source, semantic, formula, surface, register-roster, architecture, precedent, "
            "history, and publication bindings at their recorded scopes. It does not invent item-level canon closure "
            "or rejected alternatives where the durable record is absent; those occurrences remain explicitly uncertain."
        ),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(canonical(receipt))
    print(
        "PASS public release tree "
        f"records=722 pages={len(PUBLIC_PAGES) + 1} ledger_shards={ledger['shards']} "
        f"history_files={history['history_files']} privacy_files={privacy['files']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
