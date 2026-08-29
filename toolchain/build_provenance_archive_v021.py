#!/usr/bin/env python3
"""Build the v2.1.0 public source and comprehensive provenance archives."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import BinaryIO, Iterable


VERSION = "2.1.0"
SOURCE_NAME = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip"
PROVENANCE_NAME = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip"
ARCHIVE_ROOT = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-V2.1.0"
FIXED_ZIP_TIME = (2026, 8, 29, 0, 0, 0)

FULL_CHOICE_INPUTS = (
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

EXCLUDED_REPO_PARTS = {".git", "tmp", "__pycache__"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def repo_files(repo: Path, *, exclude_inventory: bool = False) -> list[Path]:
    files: list[Path] = []
    for path in repo.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(repo)
        if any(part in EXCLUDED_REPO_PARTS for part in relative.parts):
            continue
        if exclude_inventory and relative.as_posix() in {"RELEASE_MANIFEST.json", "SHA256SUMS"}:
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(repo).as_posix())


def rebuild_repo_inventory(repo: Path) -> None:
    files = repo_files(repo, exclude_inventory=True)
    rows = [
        {
            "path": path.relative_to(repo).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in files
    ]
    manifest = {
        "schema_version": "canon-first-interturkic-openlogic-public-tree-v2",
        "version": VERSION,
        "scope": "complete public repository tree excluding Git metadata and temporary render files",
        "files": len(rows),
        "bytes": sum(int(row["bytes"]) for row in rows),
        "entries": rows,
    }
    (repo / "RELEASE_MANIFEST.json").write_bytes(canonical(manifest))
    checksum_files = sorted(
        (path for path in repo_files(repo) if path.relative_to(repo).as_posix() != "SHA256SUMS"),
        key=lambda item: item.relative_to(repo).as_posix(),
    )
    sums = "".join(f"{sha256_file(path)}  {path.relative_to(repo).as_posix()}\n" for path in checksum_files)
    (repo / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")


def privacy_patterns() -> list[tuple[str, re.Pattern[bytes]]]:
    patterns = [
        ("absolute Windows user path", re.compile(rb"(?i)[A-Za-z]:[/\\]+Users[/\\]+")),
        ("private attachment locator", re.compile(rb"(?i)\.codex[/\\]+attachments[/\\]+")),
        ("authorization credential", re.compile(rb"(?i)Authorization\s*[:=]\s*(?:Bearer|token)\s+[A-Za-z0-9._~+/=-]{12,}")),
        ("signed URL credential", re.compile(rb"(?i)[?&](?:access_token|token|sig|signature|x-amz-credential|x-amz-signature)=[^&\s\"']+")),
    ]
    username = os.environ.get("USERNAME", "").strip().encode("utf-8")
    if len(username) >= 3:
        patterns.append(("local username", re.compile(re.escape(username), flags=re.IGNORECASE)))
    return patterns


def copy_checked(source: BinaryIO, target: BinaryIO, source_label: str, patterns: list[tuple[str, re.Pattern[bytes]]]) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    overlap = b""
    while True:
        chunk = source.read(4 * 1024 * 1024)
        if not chunk:
            break
        probe = overlap + chunk
        for label, pattern in patterns:
            if pattern.search(probe):
                raise ValueError(f"privacy check failed ({label}) in {source_label}")
        overlap = probe[-512:]
        digest.update(chunk)
        total += len(chunk)
        target.write(chunk)
    return total, digest.hexdigest()


def sanitization_rules(project: Path) -> list[tuple[str, bytes, bytes]]:
    """Return deterministic private-locator replacements, longest first."""
    rules: list[tuple[str, bytes, bytes]] = []
    seen: set[bytes] = set()

    def add_forms(label: str, value: str, replacement: bytes) -> None:
        slash = value.replace("\\", "/")
        backslash = value.replace("/", "\\")
        values = {slash, backslash}
        for multiplier in (2, 4):
            values.add(backslash.replace("\\", "\\" * multiplier))
        for item in values:
            for variant in {item, item.lower(), item.upper()}:
                raw = variant.encode("utf-8")
                if raw and raw not in seen:
                    seen.add(raw)
                    rules.append((label, raw, replacement))

    add_forms("project_root", str(project), b"<PROJECT_ROOT>")
    add_forms("user_home", str(Path.home()), b"<USER_HOME>")
    username = os.environ.get("USERNAME", "").strip()
    if username:
        for variant in {username, username.lower(), username.upper()}:
            raw = variant.encode("utf-8")
            if raw not in seen:
                seen.add(raw)
                rules.append(("local_username", raw, b"<LOCAL_USER>"))
    return sorted(rules, key=lambda item: (-len(item[1]), item[0], item[1]))


def copy_sanitized(
    source: BinaryIO,
    target: BinaryIO,
    source_label: str,
    rules: list[tuple[str, bytes, bytes]],
    patterns: list[tuple[str, re.Pattern[bytes]]],
) -> dict[str, object]:
    """Stream a deterministic sanitized projection without loading huge ledgers."""
    source_digest = hashlib.sha256()
    public_digest = hashlib.sha256()
    source_bytes = 0
    public_bytes = 0
    redactions: dict[str, int] = {}
    privacy_overlap = b""
    buffer = b""
    keep = max((len(needle) for _, needle, _ in rules), default=1) - 1

    def emit(raw: bytes) -> None:
        nonlocal public_bytes, privacy_overlap
        if not raw:
            return
        probe = privacy_overlap + raw
        for privacy_label, pattern in patterns:
            if pattern.search(probe):
                raise ValueError(f"privacy check failed after sanitization ({privacy_label}) in {source_label}")
        privacy_overlap = probe[-512:]
        public_digest.update(raw)
        public_bytes += len(raw)
        target.write(raw)

    def process(*, final: bool) -> None:
        nonlocal buffer
        while buffer:
            safe_start_limit = len(buffer) if final else len(buffer) - keep
            if safe_start_limit <= 0:
                return
            selected: tuple[int, str, bytes, bytes] | None = None
            for label, needle, replacement in rules:
                position = buffer.find(needle)
                if position < 0 or position >= safe_start_limit:
                    continue
                candidate = (position, label, needle, replacement)
                if selected is None or position < selected[0] or (
                    position == selected[0] and len(needle) > len(selected[2])
                ):
                    selected = candidate
            if selected is None:
                emit(buffer[:safe_start_limit])
                buffer = buffer[safe_start_limit:]
                if not final:
                    return
                continue
            position, label, needle, replacement = selected
            emit(buffer[:position])
            emit(replacement)
            redactions[label] = redactions.get(label, 0) + 1
            buffer = buffer[position + len(needle):]

    while True:
        chunk = source.read(4 * 1024 * 1024)
        if not chunk:
            break
        source_digest.update(chunk)
        source_bytes += len(chunk)
        buffer += chunk
        process(final=False)
    process(final=True)
    return {
        "source_bytes": source_bytes,
        "source_sha256": source_digest.hexdigest(),
        "public_bytes": public_bytes,
        "public_sha256": public_digest.hexdigest(),
        "redactions": dict(sorted(redactions.items())),
    }


def zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def add_path(archive: zipfile.ZipFile, source: Path, member: str, patterns: list[tuple[str, re.Pattern[bytes]]]) -> dict[str, object]:
    info = zip_info(member)
    with source.open("rb") as input_stream, archive.open(info, "w", force_zip64=True) as output_stream:
        byte_count, file_hash = copy_checked(input_stream, output_stream, str(source), patterns)
    return {"path": member, "bytes": byte_count, "sha256": file_hash}


def add_sanitized_path(
    archive: zipfile.ZipFile,
    source: Path,
    source_role: str,
    member: str,
    rules: list[tuple[str, bytes, bytes]],
    patterns: list[tuple[str, re.Pattern[bytes]]],
) -> tuple[dict[str, object], dict[str, object]]:
    info = zip_info(member)
    with source.open("rb") as input_stream, archive.open(info, "w", force_zip64=True) as output_stream:
        result = copy_sanitized(input_stream, output_stream, source_role, rules, patterns)
    archive_row = {"path": member, "bytes": result["public_bytes"], "sha256": result["public_sha256"]}
    audit_row = {
        "source_role": source_role,
        "source_bytes": result["source_bytes"],
        "source_sha256": result["source_sha256"],
        "public_member": member,
        "public_bytes": result["public_bytes"],
        "public_sha256": result["public_sha256"],
        "redactions": result["redactions"],
    }
    return archive_row, audit_row


def add_bytes(
    archive: zipfile.ZipFile,
    raw: bytes,
    member: str,
    patterns: list[tuple[str, re.Pattern[bytes]]],
) -> dict[str, object]:
    for label, pattern in patterns:
        if pattern.search(raw):
            raise ValueError(f"privacy check failed ({label}) in generated member {member}")
    archive.writestr(zip_info(member), raw)
    return {"path": member, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def write_source_zip(repo: Path, output: Path, patterns: list[tuple[str, re.Pattern[bytes]]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    temporary = output.with_suffix(output.suffix + ".partial")
    if temporary.exists():
        temporary.unlink()
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for source in repo_files(repo):
            relative = source.relative_to(repo).as_posix()
            rows.append(add_path(archive, source, f"{ARCHIVE_ROOT}/{relative}", patterns))
    temporary.replace(output)
    return rows


def write_provenance_zip(
    project: Path,
    repo: Path,
    output: Path,
    patterns: list[tuple[str, re.Pattern[bytes]]],
) -> tuple[list[dict[str, object]], dict[str, object]]:
    external_inputs: list[tuple[Path, str, str]] = []
    for relative in FULL_CHOICE_INPUTS:
        source = project / relative
        if not source.is_file():
            raise FileNotFoundError(source)
        external_inputs.append((source, relative, f"{ARCHIVE_ROOT}/full-choice-evidence/{relative}"))
    repo_inputs: list[tuple[Path, str]] = []
    for source in repo_files(repo):
        relative = source.relative_to(repo).as_posix()
        repo_inputs.append((source, f"{ARCHIVE_ROOT}/repository/{relative}"))
    external_inputs.sort(key=lambda row: row[2])
    repo_inputs.sort(key=lambda row: row[1])

    rows: list[dict[str, object]] = []
    sanitized_rows: list[dict[str, object]] = []
    rules = sanitization_rules(project)
    temporary = output.with_suffix(output.suffix + ".partial")
    if temporary.exists():
        temporary.unlink()
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for source, source_role, member in external_inputs:
            archive_row, audit_row = add_sanitized_path(
                archive, source, source_role, member, rules, patterns
            )
            rows.append(archive_row)
            sanitized_rows.append(audit_row)
        for source, member in repo_inputs:
            rows.append(add_path(archive, source, member, patterns))
        sanitization_manifest = {
            "schema_version": "interturkic-olp-full-choice-evidence-public-projection-v1",
            "scope": "complete listed choice-evidence inputs with private machine locators replaced",
            "files": sanitized_rows,
            "redaction_totals": {
                label: sum(int(row["redactions"].get(label, 0)) for row in sanitized_rows)
                for label in sorted({key for row in sanitized_rows for key in row["redactions"]})
            },
        }
        manifest_raw = canonical(sanitization_manifest)
        manifest_member = f"{ARCHIVE_ROOT}/full-choice-evidence/SANITIZATION_MANIFEST.json"
        manifest_row = add_bytes(archive, manifest_raw, manifest_member, patterns)
        rows.append(manifest_row)
    temporary.replace(output)
    return rows, {
        "member": manifest_member,
        "bytes": manifest_row["bytes"],
        "sha256": manifest_row["sha256"],
        "source_files": len(sanitized_rows),
        "files_with_redactions": sum(1 for row in sanitized_rows if row["redactions"]),
        "redaction_totals": sanitization_manifest["redaction_totals"],
    }


def verify_zip(path: Path, expected: list[dict[str, object]]) -> None:
    expected_by_path = {str(row["path"]): row for row in expected}
    with zipfile.ZipFile(path, "r") as archive:
        if archive.testzip() is not None:
            raise ValueError(f"ZIP CRC failure: {path}")
        actual_names = archive.namelist()
        if actual_names != list(expected_by_path):
            raise ValueError(f"ZIP member order or inventory mismatch: {path}")
        for info in archive.infolist():
            if info.file_size != int(expected_by_path[info.filename]["bytes"]):
                raise ValueError(f"ZIP member byte mismatch: {info.filename}")
            digest = hashlib.sha256()
            with archive.open(info, "r") as stream:
                for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != str(expected_by_path[info.filename]["sha256"]):
                raise ValueError(f"ZIP member SHA-256 mismatch: {info.filename}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--artifacts", type=Path)
    args = parser.parse_args()
    repo = (args.repo_root or Path(__file__).resolve().parents[1]).resolve()
    project = (args.project_root or repo.parents[3]).resolve()
    artifacts = (args.artifacts or repo.parent / "artifacts").resolve()
    artifacts.mkdir(parents=True, exist_ok=True)

    required_gap = (
        repo / "provenance" / "decisions" / "OLP-0114-0642" / "SURFACE_DECISION_LEDGER.manifest.json",
        repo / "provenance" / "decisions" / "OLP-0114-0642" / "SURFACE_DECISION_LEDGER.schema.json",
        repo / "provenance" / "decisions" / "OLP-0114-0642" / "SURFACE_DECISION_LEDGER_RECEIPT.json",
        repo / "provenance" / "decisions" / "OLP-0114-0642" / "SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json",
        repo / "docs" / "PROVENANCE_GUIDE.md",
        repo / "provenance" / "history" / "PUBLIC_HISTORY_INVENTORY.json",
        repo / "provenance" / "history" / "SANITIZATION_RECEIPT.json",
        repo / "provenance" / "qa" / "VALIDATION_RECEIPT_V2.1.0.json",
    )
    missing = [str(path) for path in required_gap if not path.is_file()]
    if missing:
        raise FileNotFoundError("v2.1.0 provenance inputs missing: " + ", ".join(missing))

    ledger_dir = repo / "provenance" / "decisions" / "OLP-0114-0642"
    ledger_manifest = json.loads((ledger_dir / "SURFACE_DECISION_LEDGER.manifest.json").read_bytes())
    shard_rows = ledger_manifest.get("ordered_shards")
    if not isinstance(shard_rows, list) or not shard_rows:
        raise ValueError("middle-band ledger shard manifest has no ordered shards")
    listed_shards: list[Path] = []
    for index, row in enumerate(shard_rows, 1):
        if not isinstance(row, dict) or int(row.get("index", -1)) != index:
            raise ValueError("middle-band ledger shard order is invalid")
        relative = str(row.get("path", ""))
        path = repo / relative
        if path.parent != ledger_dir or not path.name.startswith("SURFACE_DECISION_LEDGER.part-") or not path.is_file():
            raise ValueError(f"middle-band ledger shard is missing or unsafe: {relative}")
        if path.stat().st_size != int(row.get("bytes", -1)) or sha256_file(path) != row.get("sha256"):
            raise ValueError(f"middle-band ledger shard identity differs: {relative}")
        if path.stat().st_size > 30_000_000:
            raise ValueError(f"middle-band ledger shard exceeds its public size contract: {relative}")
        listed_shards.append(path.resolve())
    observed_shards = sorted(path.resolve() for path in ledger_dir.glob("SURFACE_DECISION_LEDGER.part-*.jsonl"))
    if sorted(listed_shards) != observed_shards:
        raise ValueError("middle-band ledger shard inventory differs from its manifest")
    if (ledger_dir / "SURFACE_DECISION_LEDGER.jsonl").exists():
        raise ValueError("obsolete oversized monolithic ledger is still present")

    rebuild_repo_inventory(repo)
    patterns = privacy_patterns()
    source_path = artifacts / SOURCE_NAME
    provenance_path = artifacts / PROVENANCE_NAME
    source_rows = write_source_zip(repo, source_path, patterns)
    provenance_rows, provenance_sanitization = write_provenance_zip(project, repo, provenance_path, patterns)
    verify_zip(source_path, source_rows)
    verify_zip(provenance_path, provenance_rows)

    receipt = {
        "schema_version": "canon-first-interturkic-openlogic-v021-archive-receipt-v1",
        "result": "PASS",
        "version": VERSION,
        "privacy_checks": [label for label, _ in patterns],
        "source_archive": {
            "filename": source_path.name,
            "bytes": source_path.stat().st_size,
            "sha256": sha256_file(source_path),
            "members": len(source_rows),
            "uncompressed_bytes": sum(int(row["bytes"]) for row in source_rows),
        },
        "provenance_archive": {
            "filename": provenance_path.name,
            "bytes": provenance_path.stat().st_size,
            "sha256": sha256_file(provenance_path),
            "members": len(provenance_rows),
            "uncompressed_bytes": sum(int(row["bytes"]) for row in provenance_rows),
            "coverage": {
                "olp_0001_0113": "full grouped-choice and occurrence ledgers with explicit canon-open partitions",
                "olp_0114_0642": "4343-unit source-bound surface-decision ledger in an ordered, hash-bound shard set",
                "olp_0643_0722": "1167-unit translation-decision records",
                "formulas": "exact replay evidence for 40123 literals",
                "history": "privacy-sanitized durable cursor, append-only logbook, requirements, decisions, and publication receipts",
            },
            "full_choice_evidence_sanitization": provenance_sanitization,
        },
    }
    receipt_path = artifacts / "PROVENANCE_ARCHIVE_RECEIPT_V2.1.0.json"
    receipt_path.write_bytes(canonical(receipt))
    pdf_names = (
        "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
        "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
        "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
    )
    core_paths = [source_path, provenance_path, *(artifacts / name for name in pdf_names), receipt_path]
    missing_core = [str(path) for path in core_paths if not path.is_file()]
    if missing_core:
        raise FileNotFoundError("publication core asset missing: " + ", ".join(missing_core))
    archive_members = {source_path.name: len(source_rows), provenance_path.name: len(provenance_rows)}
    asset_rows: list[dict[str, object]] = []
    for path in core_paths:
        row: dict[str, object] = {
            "filename": path.name,
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        if path.name in archive_members:
            row["members"] = archive_members[path.name]
        asset_rows.append(row)
    asset_manifest = {
        "schema_version": "canon-first-interturkic-openlogic-publication-assets-v2",
        "release_id": "canon-first-interturkic-openlogic-olp0722-v021",
        "version": VERSION,
        "assets": asset_rows,
    }
    (artifacts / "PUBLICATION_ASSET_MANIFEST.json").write_bytes(canonical(asset_manifest))
    sums = "".join(f"{row['sha256']}  {row['filename']}\n" for row in sorted(asset_rows, key=lambda item: str(item["filename"])))
    (artifacts / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
