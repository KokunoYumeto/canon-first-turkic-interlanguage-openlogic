#!/usr/bin/env python3
"""Build the immutable v2.2.0 repository and publication package.

This builder is intentionally narrower than the historical project builders.  It
may read only the v2.1.0 and v2.2.0 release roots and it may write only inside the
v2.2.0 release root.  It never deletes an input.  Existing derived outputs are
replaced atomically only after a complete replacement has been written.

The build has four fail-closed stages:

1. prove that the three accepted PDFs and their deterministic/visual QA are
   final, mutually hash-bound, and tied to the frozen Open Logic authority;
2. preserve the v2.1.0 repository provenance byte-for-byte, overlay the v2.2.0
   rendering evidence, and create a privacy-sanitized public repository tree;
3. stream the exact public OLP-0001--0113 full-choice evidence from the
   hash-bound v2.1.0 complete-provenance ZIP into the v2.2.0 complete archive;
4. reopen both new ZIPs, test their CRCs, and rehash every uncompressed member
   before emitting the archive receipt, publication asset manifest, and sums.

The script does not run TeX, Git, or any publication transaction.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterable, Iterator, Mapping, Sequence


VERSION = "2.2.0"
RELEASE_ID = "canon-first-interturkic-openlogic-olp0722-v220"
SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
CONCEPT_DOI = "10.5281/zenodo.22104592"
ARCHIVE_ROOT = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-V2.2.0"
SOURCE_ARCHIVE_NAME = (
    "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip"
)
COMPLETE_ARCHIVE_NAME = (
    "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip"
)
ARCHIVE_RECEIPT_NAME = "PROVENANCE_ARCHIVE_RECEIPT_V2.2.0.json"
ASSET_MANIFEST_NAME = "PUBLICATION_ASSET_MANIFEST.json"
VALIDATION_RECEIPT_RELATIVE = "provenance/qa/VALIDATION_RECEIPT_V2.2.0.json"
ROLLUP_HASH_DOMAIN_EXCLUSIONS = (
    VALIDATION_RECEIPT_RELATIVE,
    "RELEASE_MANIFEST.json",
    "SHA256SUMS",
)
FIXED_ZIP_TIME = (2026, 8, 30, 0, 0, 0)

# This order is the public preview order.  Do not sort it.
PDF_NAMES = (
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
)
SCRIPT_BY_PDF = {name: script for name, script in zip(PDF_NAMES, ("Latn", "Cyrl", "Arab"))}

PREDECESSOR = {
    "version": "2.1.0",
    "complete_archive": {
        "filename": COMPLETE_ARCHIVE_NAME,
        "bytes": 322_579_211,
        "members": 4_541,
        "sha256": "0cc1d2e10ee1212c3410d15da09dff91272a4abe8008d9b9cd1f4064be18792a",
    },
    "source_archive": {
        "filename": SOURCE_ARCHIVE_NAME,
        "bytes": 51_704_650,
        "members": 4_513,
        "sha256": "9be2d6c6c4a75ab1ea7b3cc7fad6f67a0b75752ef1b4dbf32d433b66ab10e323",
    },
    "archive_receipt": {
        "filename": "PROVENANCE_ARCHIVE_RECEIPT_V2.1.0.json",
        "sha256": "46d6515ea821a235c69f1a31e9c0af3e678f5997d3792a60271686a64059f353",
    },
}
PREDECESSOR_ARCHIVE_ROOT = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-V2.1.0"

# Exact public OLP-0001--0113 choice evidence from the predecessor archive.
# The defective v2.1.0 PDF visual-QA member is deliberately not in this list.
FULL_CHOICE_RELATIVES = (
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.builder.py",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.hostile_tests.py",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.overlay.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.overlays.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.source_receipt.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.source_receipts.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.md",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.validator.py",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.builder.py",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.decision.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.decisions.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.hostile_tests.py",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_link.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_links.jsonl",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.md",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.schema.json",
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.validator.py",
    "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json",
    "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json",
    "04_pipeline/OLP0001_CANON_FIRST_DISPOSITIONS.json",
    "04_pipeline/OLP0001_CANON_SELECTION_POLICY_V05.pending.json",
    "04_pipeline/PROVISIONAL_READER_CHOICE_INVENTORY_V01.jsonl",
    "04_pipeline/PROVISIONAL_READER_CHOICE_INVENTORY_V01.summary.json",
)
PREDECESSOR_SANITIZATION_MEMBER = (
    f"{PREDECESSOR_ARCHIVE_ROOT}/full-choice-evidence/SANITIZATION_MANIFEST.json"
)

SUPSERSEDED_QA_NAMES = (
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json",
    "PDF_READABILITY_CHECK_V021.json",
    "PROJECT_QA_RECEIPT_V03.schema.json",
    "VALIDATION_RECEIPT_V2.1.0.json",
)
CURRENT_GENERIC_QA = {
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json": "PDF_QA_V2.2.0.json",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json": "PDF_VISUAL_QA_V2.2.0.json",
}

RENDERING_FILES = (
    "RENDERING_DECISION_LEDGER_V22.jsonl",
    "OPEN_LOGIC_STYLE_BINDING_V22.json",
    "V2_1_0_RENDERING_QA_INVALIDATION.json",
)
SUPPORTING_QA_NAMES = tuple(
    f"{stem}_{script.upper()}.json"
    for stem in (
        "FORMULA_LITERAL_INVENTORY",
        "INTENTIONAL_SOURCE_CODE_EXCEPTIONS",
        "TYPESETTING_GRAMMAR",
    )
    for script in ("Latn", "Cyrl", "Arab")
)
REQUIRED_PUBLIC_DOCS = (
    "README.md",
    "docs/ABOUT_THE_EDITION.md",
    "docs/GLOBAL_DECISIONS.md",
    "docs/PROVENANCE_GUIDE.md",
    "docs/RENDERING_CORRECTION_V2_2.md",
    "docs/PROVENANCE_COVERAGE_MATRIX_V2_2.md",
    "RELEASE_NOTES.md",
    "ZENODO_DESCRIPTION_BILINGUAL.html",
)

EXCLUDED_REPO_PARTS = {".git", "__pycache__", "tmp"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ABSOLUTE_WINDOWS = re.compile(r"(?i)(?:^|[\"'\s(])(?:[A-Z]:[/\\]+Users[/\\]+)")
ABSOLUTE_POSIX_HOME = re.compile(r"(?i)(?:^|[\"'\s(])/(?:home|Users)/[^/\s\"']+/")


class PackageError(RuntimeError):
    """A deterministic package gate failed."""


@dataclass(frozen=True)
class Layout:
    v02: Path
    v03: Path
    repo: Path
    artifacts: Path

    @classmethod
    def from_arguments(cls, v02: Path | None, v03: Path | None) -> "Layout":
        inferred_v03 = Path(__file__).resolve().parents[1]
        release_v03 = (v03 or inferred_v03).resolve()
        release_v02 = (
            v02 or release_v03.parent / "canon_first_interturkic_olp0722_v02"
        ).resolve()
        layout = cls(
            v02=release_v02,
            v03=release_v03,
            repo=(release_v03 / "github_repo").resolve(),
            artifacts=(release_v03 / "artifacts").resolve(),
        )
        layout.validate()
        return layout

    def validate(self) -> None:
        if self.v02.name != "canon_first_interturkic_olp0722_v02":
            raise PackageError(f"unexpected predecessor release root: {self.v02}")
        if self.v03.name != "canon_first_interturkic_olp0722_v03":
            raise PackageError(f"unexpected v2.2 release root: {self.v03}")
        if self.v02.parent != self.v03.parent:
            raise PackageError("v2.1.0 and v2.2.0 release roots must be siblings")
        for path, label in ((self.v02, "v2.1.0"), (self.v03, "v2.2.0"), (self.repo, "repository")):
            if not path.is_dir():
                raise PackageError(f"{label} directory is missing: {path}")
        if self.repo.parent != self.v03 or self.artifacts.parent != self.v03:
            raise PackageError("derived roots escaped the v2.2.0 release root")

    def require_read_scope(self, path: Path) -> Path:
        resolved = path.resolve()
        if not (is_relative_to(resolved, self.v02) or is_relative_to(resolved, self.v03)):
            raise PackageError(f"read escaped the two release roots: {resolved}")
        return resolved

    def require_write_scope(self, path: Path) -> Path:
        resolved = path.resolve(strict=False)
        if not is_relative_to(resolved, self.v03):
            raise PackageError(f"write escaped the v2.2.0 release root: {resolved}")
        return resolved


@dataclass(frozen=True)
class FileIdentity:
    path: str
    bytes: int
    sha256: str

    def as_dict(self) -> dict[str, object]:
        return {"path": self.path, "bytes": self.bytes, "sha256": self.sha256}


@dataclass
class Preflight:
    pdfs: dict[str, dict[str, object]]
    structural_qa: Path
    visual_qa: Path
    delta_qa: Path
    version_doi: str
    builder: Path
    validator: Path
    package_builder: Path
    rendering_sources: dict[str, Path]
    sanitized_sources: list[dict[str, object]]
    predecessor_archive: Path
    predecessor_rows: dict[str, dict[str, object]]
    predecessor_manifest_raw: bytes


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError(f"invalid JSON input {path}: {exc}") from exc


def require_file(path: Path, label: str | None = None) -> Path:
    if not path.is_file():
        raise PackageError(f"required {label or 'file'} is missing: {path}")
    return path


def first_existing(candidates: Iterable[Path], label: str) -> Path:
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise PackageError(f"required {label} is missing; checked: {', '.join(str(p) for p in candidates)}")


def result_is_pass(value: Any) -> bool:
    if not isinstance(value, Mapping):
        return False
    for key in ("status", "result", "outcome"):
        observed = value.get(key)
        if isinstance(observed, str) and observed.upper() == "PASS":
            return True
    return False


def json_scalars(value: Any) -> Iterator[Any]:
    if isinstance(value, Mapping):
        for item in value.values():
            yield from json_scalars(item)
    elif isinstance(value, list):
        for item in value:
            yield from json_scalars(item)
    else:
        yield value


def json_hashes(value: Any) -> set[str]:
    return {
        item.lower()
        for item in json_scalars(value)
        if isinstance(item, str) and HEX64.fullmatch(item.lower())
    }


def object_contains(value: Any, needle: str) -> bool:
    return needle.casefold() in json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()


def privacy_patterns() -> list[tuple[str, re.Pattern[bytes]]]:
    patterns: list[tuple[str, re.Pattern[bytes]]] = [
        ("absolute Windows user path", re.compile(rb"(?i)[A-Z]:[/\\]+Users[/\\]+")),
        ("absolute POSIX user path", re.compile(rb"(?i)/(?:home|Users)/[^/\s\"']+/")),
        ("file URI", re.compile(rb"(?i)file:/+(?:[A-Z]:|home/|Users/)")),
        ("private attachment locator", re.compile(rb"(?i)\.codex[/\\]+attachments[/\\]+")),
        ("private key material", re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
        (
            "authorization credential",
            re.compile(rb"(?i)Authorization\s*[:=\]\"']+\s*(?:Bearer|token)\s+[A-Za-z0-9._~+/=-]{16,}"),
        ),
        (
            "contextual credential",
            re.compile(rb"(?i)(?:access[_-]?token|api[_-]?key|zenodo[_-]?token)\s*[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9._~+/=-]{24,}"),
        ),
        (
            "signed URL credential",
            re.compile(rb"(?i)[?&](?:access_token|token|sig|signature|x-amz-credential|x-amz-signature)=[^&\s\"']+"),
        ),
        ("GitHub personal token", re.compile(rb"(?:ghp|github_pat)_[A-Za-z0-9_]{20,}")),
    ]
    account_name = Path.home().name.strip().encode("utf-8")
    if len(account_name) >= 3:
        patterns.append(
            ("local account name", re.compile(re.escape(account_name), flags=re.IGNORECASE))
        )
    return patterns


def scan_bytes(payload: bytes, label: str, patterns: Sequence[tuple[str, re.Pattern[bytes]]]) -> None:
    for pattern_label, pattern in patterns:
        if pattern.search(payload):
            raise PackageError(f"privacy check failed ({pattern_label}) in {label}")


def scan_stream(
    stream: BinaryIO,
    label: str,
    patterns: Sequence[tuple[str, re.Pattern[bytes]]],
    target: BinaryIO | None = None,
) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    overlap = b""
    while True:
        chunk = stream.read(8 * 1024 * 1024)
        if not chunk:
            break
        probe = overlap + chunk
        scan_bytes(probe, label, patterns)
        overlap = probe[-1_024:]
        digest.update(chunk)
        total += len(chunk)
        if target is not None:
            target.write(chunk)
    return total, digest.hexdigest()


def atomic_write(path: Path, payload: bytes, layout: Layout) -> None:
    target = layout.require_write_scope(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.v22.partial.{os.getpid()}")
    if temporary.exists():
        raise PackageError(f"owned partial output already exists: {temporary}")
    try:
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        # Only this invocation's uniquely named derived partial is removable.
        if temporary.exists():
            temporary.unlink()
        raise


def atomic_copy(source: Path, target: Path, layout: Layout) -> None:
    source = layout.require_read_scope(require_file(source))
    target = layout.require_write_scope(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size == source.stat().st_size:
        if sha256_file(target) == sha256_file(source):
            return
    temporary = target.with_name(f".{target.name}.v22.partial.{os.getpid()}")
    if temporary.exists():
        raise PackageError(f"owned partial output already exists: {temporary}")
    try:
        with source.open("rb") as input_stream, temporary.open("xb") as output_stream:
            shutil.copyfileobj(input_stream, output_stream, length=8 * 1024 * 1024)
            output_stream.flush()
            os.fsync(output_stream.fileno())
        if temporary.stat().st_size != source.stat().st_size or sha256_file(temporary) != sha256_file(source):
            raise PackageError(f"atomic copy identity mismatch: {source} -> {target}")
        os.replace(temporary, target)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise


def sanitize_locator(value: str, layout: Layout) -> str:
    """Project a local locator to a stable public/repository-relative locator."""
    normalized = value.replace("\\", "/")

    # These two fields are emitted by the PDF builder and have exact public
    # equivalents.  Apply them before the generic release-root mappings.
    corpus_match = re.search(
        r"/05_interlanguage/canon_first_corpus_olp0722/(scripts|variants)/(.+)$",
        normalized,
        flags=re.IGNORECASE,
    )
    if corpus_match:
        return f"corpus/{corpus_match.group(1)}/{corpus_match.group(2)}"
    if re.search(r"/open_logic/olp_tr_9620cc7/repo/sty/open-logic/?$", normalized, re.I):
        return "provenance/rendering/OPEN_LOGIC_STYLE_BINDING_V22.json"
    for pdf_name in PDF_NAMES:
        if normalized.endswith("/" + pdf_name) or normalized == pdf_name:
            return f"reader-pdfs/{pdf_name}"

    roots = (
        (layout.repo.as_posix(), ""),
        ((layout.v03 / "qa").as_posix(), "provenance/qa"),
        ((layout.v03 / "toolchain").as_posix(), "toolchain"),
        ((layout.v03 / "provenance" / "rendering").as_posix(), "provenance/rendering"),
        ((layout.v03 / "artifacts").as_posix(), "publication-assets"),
        (layout.v03.as_posix(), "release-evidence/v2.2.0"),
        ((layout.v02 / "github_repo").as_posix(), "predecessor-repository/v2.1.0"),
        (layout.v02.as_posix(), "predecessor-release/v2.1.0"),
    )
    folded = normalized.casefold()
    for root, replacement in roots:
        root_normalized = root.rstrip("/")
        if folded == root_normalized.casefold():
            return replacement or "."
        prefix = root_normalized + "/"
        if folded.startswith(prefix.casefold()):
            suffix = normalized[len(prefix):]
            return f"{replacement}/{suffix}" if replacement else suffix

    home = Path.home().as_posix().rstrip("/")
    if folded == home.casefold() or folded.startswith((home + "/").casefold()):
        suffix = normalized[len(home):].lstrip("/")
        return f"local-input/{Path(suffix).name}" if suffix else "local-input"
    if ABSOLUTE_WINDOWS.search(normalized) or ABSOLUTE_POSIX_HOME.search(normalized):
        return f"local-input/{PurePosixPath(normalized).name}"
    return value


def sanitize_json_value(value: Any, layout: Layout, key: str | None = None) -> Any:
    if isinstance(value, dict):
        return {
            str(item_key): sanitize_json_value(item_value, layout, str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, list):
        return [sanitize_json_value(item, layout, key) for item in value]
    if isinstance(value, str):
        lower_key = (key or "").casefold()
        credential_key = bool(
            re.search(
                r"(?:^|_)(?:access_token|zenodo_token|github_token|api_token|api_key|credential|secret|token_(?:file|path|source|value))(?:_|$)",
                lower_key,
            )
        ) or lower_key in {"token", "accesstoken", "apikey", "credentialvalue"}
        if credential_key:
            if any(marker in lower_key for marker in ("path", "file", "locator", "source")):
                return "<REDACTED_CREDENTIAL_LOCATOR>"
            return "<REDACTED_CREDENTIAL>"
        path_like_key = any(
            marker in lower_key
            for marker in ("path", "root", "file", "directory", "locator", "log", "tex")
        )
        if path_like_key or ABSOLUTE_WINDOWS.search(value) or ABSOLUTE_POSIX_HOME.search(value):
            return sanitize_locator(value, layout)
        account_name = Path.home().name.strip()
        if len(account_name) >= 3:
            return re.sub(re.escape(account_name), "<LOCAL_USER>", value, flags=re.IGNORECASE)
        return value
    return value


def sanitize_text(text: str, layout: Layout) -> str:
    replacements = (
        (layout.repo.as_posix(), "."),
        (str(layout.repo), "."),
        (layout.v03.as_posix(), "release-evidence/v2.2.0"),
        (str(layout.v03), "release-evidence/v2.2.0"),
        (layout.v02.as_posix(), "predecessor-release/v2.1.0"),
        (str(layout.v02), "predecessor-release/v2.1.0"),
        (Path.home().as_posix(), "local-input"),
        (str(Path.home()), "local-input"),
    )
    result = text
    for needle, replacement in sorted(replacements, key=lambda item: -len(item[0])):
        result = re.sub(re.escape(needle), replacement, result, flags=re.IGNORECASE)
    account_name = Path.home().name.strip()
    if len(account_name) >= 3:
        result = re.sub(re.escape(account_name), "<LOCAL_USER>", result, flags=re.IGNORECASE)
    result = re.sub(
        r"(?i)(Authorization\s*[:=]\]\"']+\s*(?:Bearer|token)\s+)[A-Za-z0-9._~+/=-]{16,}",
        r"\1<REDACTED_CREDENTIAL>",
        result,
    )
    result = re.sub(
        r"(?i)((?:access[_-]?token|api[_-]?key|zenodo[_-]?token)\s*[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9._~+/=-]{24,}",
        r"\1<REDACTED_CREDENTIAL>",
        result,
    )
    result = re.sub(
        r"(?i)([?&](?:access_token|token|sig|signature|x-amz-credential|x-amz-signature)=)[^&\s\"']+",
        r"\1<REDACTED_CREDENTIAL>",
        result,
    )
    return result


def sanitized_payload(source: Path, layout: Layout) -> tuple[bytes, dict[str, object]]:
    suffix = source.suffix.casefold()
    raw = source.read_bytes()
    if suffix == ".json":
        value = json.loads(raw.decode("utf-8-sig"))
        public = canonical(sanitize_json_value(value, layout))
    elif suffix == ".jsonl":
        lines: list[bytes] = []
        for number, raw_line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
            if not raw_line.strip():
                continue
            try:
                value = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise PackageError(f"invalid JSONL at {source}:{number}: {exc}") from exc
            lines.append(canonical(sanitize_json_value(value, layout)))
        public = b"".join(lines)
    elif suffix in {".md", ".txt", ".html", ".log", ".tex", ".py", ".csv", ".tsv"}:
        public = sanitize_text(raw.decode("utf-8-sig"), layout).encode("utf-8")
    else:
        public = raw
    scan_bytes(public, source.name, privacy_patterns())
    audit = {
        "source_role": source.name,
        "source_bytes": len(raw),
        "source_sha256": sha256_bytes(raw),
        "public_bytes": len(public),
        "public_sha256": sha256_bytes(public),
        "changed": raw != public,
    }
    return public, audit


def copy_sanitized(source: Path, target: Path, layout: Layout) -> dict[str, object]:
    layout.require_read_scope(source)
    payload, audit = sanitized_payload(source, layout)
    atomic_write(target, payload, layout)
    audit["public_path"] = target.relative_to(layout.repo).as_posix()
    return audit


def copy_exact_public(source: Path, target: Path, layout: Layout) -> dict[str, object]:
    """Copy a hash-authoritative input exactly, failing instead of rewriting it."""
    source = layout.require_read_scope(require_file(source))
    raw = source.read_bytes()
    scan_bytes(raw, source.name, privacy_patterns())
    atomic_copy(source, target, layout)
    return {
        "source_role": source.name,
        "source_bytes": len(raw),
        "source_sha256": sha256_bytes(raw),
        "public_bytes": len(raw),
        "public_sha256": sha256_bytes(raw),
        "changed": False,
        "public_path": target.relative_to(layout.repo).as_posix(),
    }


def verify_predecessor(layout: Layout) -> tuple[Path, dict[str, dict[str, object]], bytes]:
    artifacts = layout.v02 / "artifacts"
    complete = require_file(artifacts / str(PREDECESSOR["complete_archive"]["filename"]))
    source = require_file(artifacts / str(PREDECESSOR["source_archive"]["filename"]))
    receipt = require_file(artifacts / str(PREDECESSOR["archive_receipt"]["filename"]))
    for path, expected in (
        (complete, PREDECESSOR["complete_archive"]),
        (source, PREDECESSOR["source_archive"]),
    ):
        if path.stat().st_size != int(expected["bytes"]):
            raise PackageError(f"predecessor byte identity differs: {path}")
        if sha256_file(path) != expected["sha256"]:
            raise PackageError(f"predecessor SHA-256 identity differs: {path}")
        with zipfile.ZipFile(path, "r") as archive:
            if len(archive.infolist()) != int(expected["members"]):
                raise PackageError(f"predecessor member count differs: {path}")
    if sha256_file(receipt) != PREDECESSOR["archive_receipt"]["sha256"]:
        raise PackageError("predecessor archive receipt identity differs")
    predecessor_receipt = read_json(receipt)
    if not result_is_pass(predecessor_receipt):
        raise PackageError("predecessor archive receipt is not PASS")

    with zipfile.ZipFile(complete, "r") as archive:
        try:
            predecessor_manifest_raw = archive.read(PREDECESSOR_SANITIZATION_MEMBER)
        except KeyError as exc:
            raise PackageError("predecessor full-choice sanitization manifest is absent") from exc
    predecessor_manifest = json.loads(predecessor_manifest_raw)
    expected_rows: dict[str, dict[str, object]] = {}
    for row in predecessor_manifest.get("files", []):
        if not isinstance(row, dict):
            continue
        source_role = row.get("source_role")
        if isinstance(source_role, str):
            expected_rows[source_role] = row
    missing = sorted(set(FULL_CHOICE_RELATIVES) - set(expected_rows))
    if missing:
        raise PackageError(f"predecessor manifest lacks full-choice members: {missing}")
    return complete, expected_rows, predecessor_manifest_raw


def validate_formula_inventory(path: Path, script: str, repo: Path) -> tuple[str, str]:
    value = read_json(path)
    if value.get("script") != script or value.get("source_commit") != SOURCE_COMMIT:
        raise PackageError(f"{script} formula inventory authority differs")
    if value.get("records") != 722 or value.get("literal_count") != 40_123:
        raise PackageError(f"{script} formula inventory census differs")
    records = value.get("records_inventory")
    if not isinstance(records, list) or len(records) != 722:
        raise PackageError(f"{script} formula inventory does not contain 722 records")
    expected_ids = [f"OLP-{number:04d}" for number in range(1, 723)]
    observed_ids = [row.get("record") if isinstance(row, dict) else None for row in records]
    if observed_ids != expected_ids:
        raise PackageError(f"{script} formula inventory record order differs")
    literal_count = 0
    payload_parts: list[str] = []
    for row in records:
        literals = row.get("literals")
        if not isinstance(literals, list) or not all(isinstance(item, str) for item in literals):
            raise PackageError(f"{script} formula inventory has a malformed literal list")
        if row.get("count") != len(literals):
            raise PackageError(f"{script} formula count differs for {row.get('record')}")
        payload = "\n".join(literals) + ("\n" if literals else "")
        if row.get("ordered_sha256") != sha256_bytes(payload.encode("utf-8")):
            raise PackageError(f"{script} ordered formula hash differs for {row.get('record')}")
        surface = repo / "corpus" / "scripts" / script / f"{row['record']}.txt"
        if not surface.is_file() or sha256_file(surface) != row.get("surface_sha256"):
            raise PackageError(f"{script} formula inventory surface identity differs for {row['record']}")
        literal_count += len(literals)
        payload_parts.append(payload)
    if literal_count != 40_123:
        raise PackageError(f"{script} formula inventory literal sum differs")
    return sha256_file(path), sha256_bytes("".join(payload_parts).encode("utf-8"))


def validate_source_exceptions(path: Path, script: str) -> None:
    value = read_json(path)
    if value.get("script") != script:
        raise PackageError(f"{script} intentional-source inventory script differs")
    rows = value.get("exceptions")
    if not isinstance(rows, list) or value.get("count") != len(rows) or len(rows) < 1:
        raise PackageError(f"{script} intentional-source inventory census differs")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("payload"), str):
            raise PackageError(f"{script} intentional-source row is malformed")
        if row.get("sha256") != sha256_bytes(row["payload"].encode("utf-8")):
            raise PackageError(f"{script} intentional-source payload hash differs")


def validate_typesetting_grammar(path: Path, script: str) -> str:
    value = read_json(path)
    if value.get("script") != script or value.get("open_logic_source_commit") != SOURCE_COMMIT:
        raise PackageError(f"{script} typesetting grammar authority differs")
    generated_hash = value.get("generated_tex_sha256")
    if not isinstance(generated_hash, str) or not HEX64.fullmatch(generated_hash):
        raise PackageError(f"{script} generated-TeX hash is absent")
    counts = value.get("render_counts")
    if not isinstance(counts, dict) or int(counts.get("inline_math", 0)) < 1:
        raise PackageError(f"{script} typesetting grammar has no real math coverage")
    return generated_hash


def validate_supporting_qa(layout: Layout) -> dict[str, str]:
    payload_hashes: dict[str, str] = {}
    generated_hashes: dict[str, str] = {}
    for script in ("Latn", "Cyrl", "Arab"):
        upper = script.upper()
        inventory = require_file(layout.v03 / "qa" / f"FORMULA_LITERAL_INVENTORY_{upper}.json")
        exceptions = require_file(layout.v03 / "qa" / f"INTENTIONAL_SOURCE_CODE_EXCEPTIONS_{upper}.json")
        grammar = require_file(layout.v03 / "qa" / f"TYPESETTING_GRAMMAR_{upper}.json")
        _, payload_hashes[script] = validate_formula_inventory(inventory, script, layout.repo)
        validate_source_exceptions(exceptions, script)
        generated_hashes[script] = validate_typesetting_grammar(grammar, script)
    if len(set(payload_hashes.values())) != 1:
        raise PackageError("the three ordered formula-literal inventories differ")

    generated_root = layout.v03 / "provenance" / "rendering" / "generated"
    if generated_root.is_dir():
        for script, expected in generated_hashes.items():
            candidates = sorted(generated_root.glob(f"*{script}*.tex"))
            if len(candidates) != 1 or sha256_file(candidates[0]) != expected:
                raise PackageError(f"{script} archived generated TeX identity differs")
    else:
        proof = first_existing(
            (
                layout.v03 / "provenance" / "rendering" / "DETERMINISTIC_REGENERATION_V22.json",
                layout.repo / "provenance" / "rendering" / "DETERMINISTIC_REGENERATION_V22.json",
            ),
            "generated-TeX archive or deterministic regeneration proof",
        )
        value = read_json(proof)
        if not result_is_pass(value) or SOURCE_COMMIT not in json.dumps(value, sort_keys=True):
            raise PackageError("deterministic regeneration proof is not final PASS")
        observed_hashes = json_hashes(value)
        if not set(generated_hashes.values()).issubset(observed_hashes):
            raise PackageError("deterministic regeneration proof does not bind all generated TeX hashes")
    return generated_hashes


def validate_pdf_file(path: Path) -> dict[str, object]:
    if path.stat().st_size < 100_000:
        raise PackageError(f"reader PDF is implausibly small: {path}")
    with path.open("rb") as stream:
        head = stream.read(8)
        stream.seek(max(0, path.stat().st_size - 4_096))
        tail = stream.read()
    if not head.startswith(b"%PDF-") or b"%%EOF" not in tail:
        raise PackageError(f"reader PDF framing is invalid: {path}")
    return {"filename": path.name, "bytes": path.stat().st_size, "sha256": sha256_file(path)}


def validate_structural_qa(path: Path, pdfs: Mapping[str, Mapping[str, object]]) -> None:
    value = read_json(path)
    if not result_is_pass(value) or value.get("scope") not in ("all", "ALL"):
        raise PackageError("structural PDF QA is not a complete PASS run")
    expected = value.get("expected", {})
    if (
        expected.get("version") != VERSION
        or expected.get("record_count_per_script") != 722
        or expected.get("literal_count_per_script") != 40_123
        or expected.get("source_commit") != SOURCE_COMMIT
    ):
        raise PackageError("structural PDF QA authority/census differs")
    rows = value.get("scripts")
    if not isinstance(rows, list) or len(rows) != 3:
        raise PackageError("structural PDF QA does not contain three script results")
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not result_is_pass(row):
            raise PackageError("a structural PDF QA script result is not PASS")
        script = row.get("script")
        if script not in ("Latn", "Cyrl", "Arab"):
            raise PackageError("structural PDF QA contains an unknown script")
        filename = PDF_NAMES[("Latn", "Cyrl", "Arab").index(script)]
        pdf = row.get("pdf")
        if not isinstance(pdf, dict) or pdf.get("sha256") != pdfs[filename]["sha256"]:
            raise PackageError(f"structural PDF QA hash differs for {script}")
        if row.get("errors") not in ([], None):
            raise PackageError(f"structural PDF QA retained errors for {script}")
        seen.add(script)
    if seen != {"Latn", "Cyrl", "Arab"}:
        raise PackageError("structural PDF QA script set differs")
    cross = value.get("cross_script_formula_provenance")
    if not isinstance(cross, dict) or cross.get("ordered_literals_identical") is not True:
        raise PackageError("structural PDF QA lacks cross-script formula identity")


def validate_visual_qa(path: Path, pdfs: Mapping[str, Mapping[str, object]]) -> None:
    value = read_json(path)
    if not result_is_pass(value):
        raise PackageError("visual PDF QA is not PASS")
    hashes = json_hashes(value)
    pdf_hashes = {str(row["sha256"]) for row in pdfs.values()}
    if not pdf_hashes.issubset(hashes):
        raise PackageError("visual PDF QA is not bound to all accepted PDFs")
    # A hard-coded PASS receipt has no independently hashed page renders.  At
    # least one non-PDF hash per script must be present.
    if len(hashes - pdf_hashes) < 3:
        raise PackageError("visual PDF QA lacks independently hashed render evidence")
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    for script in ("latn", "cyrl", "arab"):
        if script not in text:
            raise PackageError(f"visual PDF QA lacks {script} findings")
    if not any(marker in text for marker in ("page", "render", "image", "png")):
        raise PackageError("visual PDF QA lacks page/render findings")


def validate_delta_qa(path: Path) -> None:
    value = read_json(path)
    if not result_is_pass(value):
        raise PackageError("rendering delta receipt is not PASS")
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    for marker in (SOURCE_COMMIT, "722", "6443", "40123"):
        if marker.casefold() not in text.replace(",", "").replace("_", ""):
            raise PackageError(f"rendering delta receipt lacks invariant {marker}")
    if not all(marker in text for marker in ("semantic", "formula", "unchanged")):
        raise PackageError("rendering delta receipt does not assert unchanged semantic/formula authority")


def validate_rendering_ledger(path: Path) -> None:
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise PackageError(f"invalid rendering ledger JSONL at line {number}: {exc}") from exc
        if not isinstance(row, dict) or not isinstance(row.get("rule_id"), str):
            raise PackageError(f"rendering ledger row {number} lacks stable rule_id")
        row_text = json.dumps(row, ensure_ascii=False, sort_keys=True).casefold()
        for required in ("motivation", "authority", "semantic", "rollback"):
            if required not in row_text:
                raise PackageError(f"rendering ledger row {number} lacks {required} evidence")
        if "sha256" not in row_text or not any(
            marker in row_text for marker in ("occurrence", "record", "unit", "script", "scope")
        ):
            raise PackageError(f"rendering ledger row {number} lacks hash-bound scope")
        rows.append(row)
    if not rows:
        raise PackageError("rendering decision ledger is empty")
    text = "\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows).casefold()
    families = {
        "environment/source-directive classification": ("environment", "source directive"),
        "Unicode math normalization": ("unicode", "math"),
        "OLP-0718 glossary repair": ("olp-0718", "!!^a"),
        "protected-text repair": ("protected", "text"),
        "source cross-reference mapping": ("source", "cross-reference"),
        "reader appendix suppression": ("formula replay", "olp-0006"),
        "unit heading promotion": ("unit", "heading"),
        "Arabic bidi policy": ("arab", "bidi"),
        "sparse variant formula equality": ("sparse", "formula"),
    }
    for label, markers in families.items():
        if not all(marker in text for marker in markers):
            raise PackageError(f"rendering ledger lacks required rule family: {label}")


def validate_style_binding(path: Path, layout: Layout) -> None:
    value = read_json(path)
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if SOURCE_COMMIT not in text:
        raise PackageError("Open Logic style binding has the wrong source commit")
    hashes = json_hashes(value)
    if not hashes:
        raise PackageError("Open Logic style binding has no dependency hashes")
    dependency_rows = value.get("dependencies") or value.get("files")
    if not isinstance(dependency_rows, list) or not dependency_rows:
        raise PackageError("Open Logic style binding has no transitive dependency inventory")
    for row in dependency_rows:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise PackageError("Open Logic style binding contains a malformed dependency row")
        row_hash = row.get("sha256")
        if not isinstance(row_hash, str) or not HEX64.fullmatch(row_hash):
            raise PackageError("Open Logic style binding contains an unhashed dependency")
    snapshot = layout.v03 / "provenance" / "rendering" / "open-logic-style"
    lower_text = text.casefold()
    has_recipe = "fetch" in lower_text and SOURCE_COMMIT in text and (
        "https://" in lower_text or "repository" in lower_text
    )
    if not snapshot.is_dir() and not has_recipe:
        raise PackageError("style binding has neither a dependency snapshot nor deterministic fetch recipe")


def validate_invalidation(path: Path, layout: Layout) -> None:
    value = read_json(path)
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    predecessor_assets = read_json(layout.v02 / "artifacts" / ASSET_MANIFEST_NAME)
    old_pdf_hashes = {
        row["sha256"]
        for row in predecessor_assets.get("assets", [])
        if isinstance(row, dict) and row.get("filename") in PDF_NAMES
    }
    if len(old_pdf_hashes) != 3 or not old_pdf_hashes.issubset(json_hashes(value)):
        raise PackageError("v2.1.0 invalidation does not bind all defective PDF hashes")
    for marker in ("2.1.0", "raw", "tex", "hard-coded", "22165409"):
        if marker not in text:
            raise PackageError(f"v2.1.0 invalidation lacks required evidence: {marker}")


def validate_docs(repo: Path) -> None:
    combined: list[str] = []
    for relative in REQUIRED_PUBLIC_DOCS:
        path = require_file(repo / relative, f"bilingual public document {relative}")
        text = path.read_text(encoding="utf-8-sig")
        if "English" not in text or not any(marker in text for marker in ("Inter-Turkic", "İnter-Türkik")):
            raise PackageError(f"public document is not same-page Inter-Turkic/English: {relative}")
        combined.append(text)
    all_text = "\n".join(combined)
    if VERSION not in all_text:
        raise PackageError("public explanations do not identify v2.2.0")
    for name in PDF_NAMES:
        if name not in all_text:
            raise PackageError(f"public explanations do not link reader PDF: {name}")
    if Path(VALIDATION_RECEIPT_RELATIVE).name not in all_text:
        raise PackageError("public explanations do not link VALIDATION_RECEIPT_V2.2.0.json")
    for marker in ("722", "6,443", "40,123", "canon-open", "residual"):
        if marker.casefold() not in all_text.casefold():
            raise PackageError(f"public explanations omit provenance boundary: {marker}")


def validate_cursor_and_logbook(layout: Layout, pdfs: Mapping[str, Mapping[str, object]], builder: Path, validator: Path) -> None:
    cursor_path = require_file(layout.v03 / "RENDERING_REPAIR_CURSOR.json")
    logbook_path = require_file(layout.v03 / "RENDERING_REPAIR_LOGBOOK.jsonl")
    cursor = read_json(cursor_path)
    cursor_text = json.dumps(cursor, ensure_ascii=False, sort_keys=True).casefold()
    accepted_hashes = {str(row["sha256"]) for row in pdfs.values()}
    if not accepted_hashes.issubset(json_hashes(cursor)):
        raise PackageError("repair cursor is not bound to all accepted PDF hashes")
    if any(marker in cursor_text for marker in ("rebuild latin", "build cyrillic", "build arabic")):
        raise PackageError("repair cursor still requests a PDF rebuild")
    if not any(marker in cursor_text for marker in ("qa_pass", "release_ready", "ready_for_publication", "package_ready")):
        raise PackageError("repair cursor is not at a final-QA/release-ready state")
    logbook_raw = logbook_path.read_text(encoding="utf-8-sig")
    for digest in (*accepted_hashes, sha256_file(builder), sha256_file(validator)):
        if digest not in logbook_raw:
            raise PackageError("repair logbook lacks the final accepted PDF/toolchain identities")
    # The rejected build is evidence, not something to erase from the record.
    if not any(marker in logbook_raw.casefold() for marker in ("reject", "missing glyph", "raw-tex")):
        raise PackageError("repair logbook does not retain rejected-build evidence")


def preflight(layout: Layout) -> Preflight:
    predecessor_complete, predecessor_rows, predecessor_manifest_raw = verify_predecessor(layout)
    if not predecessor_complete.is_file():  # explicit for type narrowing and audit clarity
        raise PackageError("predecessor complete archive disappeared during preflight")

    pdfs: dict[str, dict[str, object]] = {}
    for name in PDF_NAMES:
        path = require_file(layout.artifacts / name, f"final reader PDF {name}")
        pdfs[name] = validate_pdf_file(path)

    structural = first_existing(
        (
            layout.v03 / "qa" / "PDF_QA_V2.2.0.json",
            layout.v03 / "qa" / "READER_PDF_VALIDATION_V22.json",
        ),
        "final structural PDF QA",
    )
    visual = first_existing(
        (
            layout.v03 / "qa" / "PDF_VISUAL_QA_V2.2.0.json",
            layout.v03 / "qa" / "PDF_VISUAL_QA_V22.json",
        ),
        "final visual PDF QA",
    )
    delta = first_existing(
        (layout.v03 / "qa" / "RENDERING_DELTA_V2.2.0.json",),
        "final rendering delta receipt",
    )
    validate_structural_qa(structural, pdfs)
    validate_visual_qa(visual, pdfs)
    validate_delta_qa(delta)
    validate_supporting_qa(layout)

    rendering_sources: dict[str, Path] = {}
    for name in RENDERING_FILES:
        rendering_sources[name] = first_existing(
            (
                layout.v03 / "provenance" / "rendering" / name,
                layout.repo / "provenance" / "rendering" / name,
                layout.v03 / name,
            ),
            f"rendering provenance {name}",
        )
    validate_rendering_ledger(rendering_sources["RENDERING_DECISION_LEDGER_V22.jsonl"])
    validate_style_binding(rendering_sources["OPEN_LOGIC_STYLE_BINDING_V22.json"], layout)
    validate_invalidation(rendering_sources["V2_1_0_RENDERING_QA_INVALIDATION.json"], layout)

    builder = require_file(layout.v03 / "toolchain" / "build_reader_pdfs_olp0722_v22.py")
    validator = first_existing(
        (
            layout.v03 / "toolchain" / "validate_reader_pdfs_olp0722_v22.py",
            layout.v03 / "validate_reader_pdfs_v22.py",
        ),
        "final reader-PDF validator",
    )
    package_builder = Path(__file__).resolve()
    reservation_path = require_file(layout.v03 / "ZENODO_DRAFT_RESERVATION.json")
    reservation = read_json(reservation_path)
    version_doi = reservation.get("doi") or reservation.get("version_doi")
    if not isinstance(version_doi, str) or not re.fullmatch(r"10\.5281/zenodo\.\d+", version_doi):
        raise PackageError("Zenodo draft reservation lacks a valid version DOI")
    if reservation.get("concept_doi") not in (None, CONCEPT_DOI):
        raise PackageError("Zenodo draft reservation has the wrong concept DOI")

    validate_docs(layout.repo)
    validate_cursor_and_logbook(layout, pdfs, builder, validator)
    return Preflight(
        pdfs=pdfs,
        structural_qa=structural,
        visual_qa=visual,
        delta_qa=delta,
        version_doi=version_doi,
        builder=builder,
        validator=validator,
        package_builder=package_builder,
        rendering_sources=rendering_sources,
        sanitized_sources=[],
        predecessor_archive=predecessor_complete,
        predecessor_rows=predecessor_rows,
        predecessor_manifest_raw=predecessor_manifest_raw,
    )


def iter_repo_files(repo: Path, *, exclude_inventory: bool = False) -> list[Path]:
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


def preserve_v21_provenance(layout: Layout) -> None:
    source_root = layout.v02 / "github_repo" / "provenance"
    target_root = layout.repo / "provenance"
    if not source_root.is_dir():
        raise PackageError("v2.1.0 repository provenance root is missing")

    mutable_relatives = {
        *(f"qa/{name}" for name in SUPSERSEDED_QA_NAMES),
        "history/PUBLIC_HISTORY_INVENTORY.json",
        "history/SANITIZATION_RECEIPT.json",
    }
    for source in sorted((path for path in source_root.rglob("*") if path.is_file()), key=lambda p: p.relative_to(source_root).as_posix()):
        relative = source.relative_to(source_root).as_posix()
        target = target_root / relative
        if relative.startswith("qa/"):
            backup = target_root / "qa" / "superseded" / "v2.1.0" / Path(relative).name
            if backup.is_file() and sha256_file(backup) != sha256_file(source):
                raise PackageError(f"v2.1.0 QA backup identity differs: {backup}")
            atomic_copy(source, backup, layout)
        elif relative in {"history/PUBLIC_HISTORY_INVENTORY.json", "history/SANITIZATION_RECEIPT.json"}:
            backup = target_root / "history" / "superseded" / "v2.1.0" / Path(relative).name
            if backup.is_file() and sha256_file(backup) != sha256_file(source):
                raise PackageError(f"v2.1.0 history backup identity differs: {backup}")
            atomic_copy(source, backup, layout)

        if target.is_file():
            if relative not in mutable_relatives and sha256_file(target) != sha256_file(source):
                raise PackageError(f"v2.1.0 repository provenance was altered: {relative}")
        else:
            atomic_copy(source, target, layout)


def copy_tree_sanitized(source_root: Path, target_root: Path, layout: Layout, audit: list[dict[str, object]]) -> None:
    for source in sorted((p for p in source_root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(source_root).as_posix()):
        relative = source.relative_to(source_root)
        if any(part in EXCLUDED_REPO_PARTS for part in relative.parts):
            continue
        audit.append(copy_sanitized(source, target_root / relative, layout))


def copy_tree_exact_public(source_root: Path, target_root: Path, layout: Layout, audit: list[dict[str, object]]) -> None:
    for source in sorted((p for p in source_root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(source_root).as_posix()):
        relative = source.relative_to(source_root)
        if any(part in EXCLUDED_REPO_PARTS for part in relative.parts):
            continue
        audit.append(copy_exact_public(source, target_root / relative, layout))


def project_generated_tex(raw: bytes) -> tuple[bytes, dict[str, object]]:
    """Replace only the two machine-local preamble locators, preserving the body."""
    text = raw.decode("utf-8")
    match = re.search(r"(?m)^\\def\\olpath\{([^}\r\n]+)\}$", text)
    if match is None:
        raise PackageError("generated TeX lacks its single frozen-source root declaration")
    root = match.group(1)
    if not root.endswith("/open_logic/olp_tr_9620cc7/repo"):
        raise PackageError("generated TeX root is not the frozen Open Logic source")
    declaration = "\\def\\olpath{" + root + "}"
    package = "\\usepackage{" + root + "/sty/open-logic}"
    if text.count(declaration) != 1 or text.count(package) != 1 or text.count(root) != 2:
        raise PackageError("generated TeX locator replacement scope is not exactly two preamble fields")
    before, separator, body = text.partition("\\begin{document}")
    if not separator or declaration not in before or package not in before:
        raise PackageError("generated TeX machine locators are not confined to the preamble")
    public_text = text.replace(root, "../open-logic-style")
    if public_text.partition("\\begin{document}")[2] != body:
        raise PackageError("generated TeX publication projection changed document content")
    public = public_text.encode("utf-8")
    scan_bytes(public, "public generated TeX", privacy_patterns())
    return public, {
        "source_bytes": len(raw),
        "source_sha256": sha256_bytes(raw),
        "public_bytes": len(public),
        "public_sha256": sha256_bytes(public),
        "changed": raw != public,
        "preamble_locator_replacements": 2,
        "replacement_root": "../open-logic-style",
        "document_body_sha256": sha256_bytes(body.encode("utf-8")),
        "document_body_unchanged": True,
    }


def install_v22_evidence(layout: Layout, state: Preflight) -> None:
    preserve_v21_provenance(layout)
    audit = state.sanitized_sources

    # Public PDFs are repository-readable as well as release assets.
    for name in PDF_NAMES:
        atomic_copy(layout.artifacts / name, layout.repo / "reader-pdfs" / name, layout)

    qa_target = layout.repo / "provenance" / "qa"
    normalized_qa = {
        "PDF_QA_V2.2.0.json": state.structural_qa,
        "PDF_VISUAL_QA_V2.2.0.json": state.visual_qa,
        "RENDERING_DELTA_V2.2.0.json": state.delta_qa,
    }
    for output_name, source in normalized_qa.items():
        audit.append(copy_sanitized(source, qa_target / output_name, layout))
    for generic_name, current_name in CURRENT_GENERIC_QA.items():
        source = normalized_qa[current_name]
        audit.append(copy_sanitized(source, qa_target / generic_name, layout))
    for name in SUPPORTING_QA_NAMES:
        audit.append(copy_sanitized(layout.v03 / "qa" / name, qa_target / name, layout))

    rendering_target = layout.repo / "provenance" / "rendering"
    for name, source in state.rendering_sources.items():
        audit.append(copy_sanitized(source, rendering_target / name, layout))
    for optional_name in ("DETERMINISTIC_REGENERATION_V22.json",):
        candidates = (
            layout.v03 / "provenance" / "rendering" / optional_name,
            layout.repo / "provenance" / "rendering" / optional_name,
        )
        source = next((path for path in candidates if path.is_file()), None)
        if source is not None:
            audit.append(copy_sanitized(source, rendering_target / optional_name, layout))
    generated = layout.v03 / "provenance" / "rendering" / "generated"
    if generated.is_dir():
        transformations = []
        for script in ("Latn", "Cyrl", "Arab"):
            source = generated / f"reader-{script}.tex"
            public, transformation = project_generated_tex(require_file(source).read_bytes())
            target = rendering_target / "generated" / source.name
            atomic_write(target, public, layout)
            transformation.update({
                "script": script,
                "source_role": source.name,
                "public_path": target.relative_to(layout.repo).as_posix(),
            })
            audit.append(transformation)
            transformations.append(transformation)
        atomic_write(
            rendering_target / "GENERATED_TEX_PUBLICATION_TRANSFORM_V22.json",
            canonical({
                "schema_version": "canon-first-interturkic-generated-tex-publication-transform-v1",
                "result": "PASS",
                "source_commit": SOURCE_COMMIT,
                "rule": "Replace only the two machine-local preamble paths with the hash-bound bundled style snapshot root; preserve every document-body byte.",
                "files": transformations,
            }),
            layout,
        )
    style_snapshot = layout.v03 / "provenance" / "rendering" / "open-logic-style"
    if style_snapshot.is_dir():
        copy_tree_exact_public(style_snapshot, rendering_target / "open-logic-style", layout, audit)

    tool_target = layout.repo / "toolchain"
    tool_sources = {
        "build_reader_pdfs_olp0722_v22.py": state.builder,
        "validate_reader_pdfs_olp0722_v22.py": state.validator,
        "build_release_package_v2_2_0.py": state.package_builder,
    }
    for name, source in tool_sources.items():
        audit.append(copy_exact_public(source, tool_target / name, layout))
    reserve = layout.v03 / "toolchain" / "reserve_zenodo_v2_2_0.py"
    if reserve.is_file():
        audit.append(copy_exact_public(reserve, tool_target / reserve.name, layout))

    state_target = layout.repo / "provenance" / "history" / "state" / "v2.2.0"
    for name in ("RENDERING_REPAIR_LOGBOOK.jsonl", "RENDERING_REPAIR_CURSOR.json"):
        audit.append(copy_sanitized(layout.v03 / name, state_target / name, layout))
    publication_target = layout.repo / "provenance" / "history" / "publication" / "v2.2.0"
    audit.append(
        copy_sanitized(
            layout.v03 / "ZENODO_DRAFT_RESERVATION.json",
            publication_target / "ZENODO_DRAFT_RESERVATION.json",
            layout,
        )
    )
    audit.append(
        copy_sanitized(
            layout.v03 / "PROVENANCE_PACKAGE_AUDIT.md",
            rendering_target / "PROVENANCE_PACKAGE_AUDIT_V22.md",
            layout,
        )
    )

    metadata_path = require_file(layout.repo / "EDITION_METADATA.json")
    metadata = read_json(metadata_path)
    authority = metadata.get("authority")
    if not isinstance(authority, dict) or authority.get("frozen_english_is_sole_semantic_authority") is not True:
        raise PackageError("edition metadata lost frozen-English semantic authority")
    metadata.update(
        {
            "version": VERSION,
            "release_id": RELEASE_ID,
            "source_commit": SOURCE_COMMIT,
            "reader_pdf_preview_order": [f"reader-pdfs/{name}" for name in PDF_NAMES],
            "rendering_correction": {
                "predecessor_version": "2.1.0",
                "semantic_corpus_unchanged": True,
                "records": 722,
                "semantic_units": 6_443,
                "protected_formula_literals_per_script": 40_123,
            },
        }
    )
    publication = metadata.setdefault("publication", {})
    if not isinstance(publication, dict):
        raise PackageError("edition metadata publication field is malformed")
    publication.update(
        {
            "access": "public",
            "zenodo_concept_doi": CONCEPT_DOI,
            "zenodo_version_doi": state.version_doi,
        }
    )
    public_metadata = canonical(sanitize_json_value(metadata, layout))
    scan_bytes(public_metadata, "EDITION_METADATA.json", privacy_patterns())
    atomic_write(metadata_path, public_metadata, layout)


def scan_repository(
    repo: Path,
    *,
    exclude_relatives: Iterable[str] = (),
) -> tuple[list[FileIdentity], list[str]]:
    patterns = privacy_patterns()
    identities: list[FileIdentity] = []
    checked_labels = [label for label, _ in patterns]
    excluded = set(exclude_relatives)
    for path in iter_repo_files(repo, exclude_inventory=True):
        relative = path.relative_to(repo).as_posix()
        if relative in excluded:
            continue
        with path.open("rb") as stream:
            byte_count, digest = scan_stream(stream, relative, patterns)
        identities.append(FileIdentity(relative, byte_count, digest))
    return identities, checked_labels


def write_sanitization_and_history(layout: Layout, state: Preflight) -> None:
    initial_rows, pattern_labels = scan_repository(layout.repo)
    transformations = sorted(state.sanitized_sources, key=lambda row: str(row["public_path"]))
    receipt = {
        "schema_version": "canon-first-interturkic-openlogic-sanitization-v2.2.0-v1",
        "result": "PASS",
        "version": VERSION,
        "scope": "public repository tree before generated inventories",
        "privacy_checks": pattern_labels,
        "files_scanned": len(initial_rows),
        "bytes_scanned": sum(row.bytes for row in initial_rows),
        "content_set_sha256": sha256_bytes(canonical([row.as_dict() for row in initial_rows])),
        "sanitized_input_projections": transformations,
        "credential_material_persisted": False,
        "absolute_local_paths_persisted": False,
        "inputs_deleted": False,
    }
    history_root = layout.repo / "provenance" / "history"
    atomic_write(history_root / "SANITIZATION_RECEIPT.json", canonical(receipt), layout)

    entries: list[dict[str, object]] = []
    for path in sorted((p for p in history_root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(history_root).as_posix()):
        relative = path.relative_to(history_root).as_posix()
        if relative == "PUBLIC_HISTORY_INVENTORY.json":
            continue
        entries.append(
            {
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    inventory = {
        "schema_version": "canon-first-interturkic-openlogic-public-history-v2.2.0-v1",
        "version": VERSION,
        "result": "PASS",
        "scope": "durable sanitized state and publication history, including superseded v2.1.0 evidence",
        "files": len(entries),
        "entries": entries,
        "content_set_sha256": sha256_bytes(canonical(entries)),
    }
    atomic_write(history_root / "PUBLIC_HISTORY_INVENTORY.json", canonical(inventory), layout)


def repository_identity(repo: Path, relative: str) -> dict[str, object]:
    path = require_file(repo / relative, relative)
    return {
        "path": relative,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def planned_full_choice_rows(state: Preflight) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for relative in sorted(FULL_CHOICE_RELATIVES):
        source = state.predecessor_rows[relative]
        rows.append(
            {
                "path": f"{ARCHIVE_ROOT}/full-choice-evidence/{relative}",
                "bytes": int(source["public_bytes"]),
                "sha256": str(source["public_sha256"]),
            }
        )
    rows.append(
        {
            "path": (
                f"{ARCHIVE_ROOT}/full-choice-evidence/predecessor-v2.1.0/"
                "SANITIZATION_MANIFEST.json"
            ),
            "bytes": len(state.predecessor_manifest_raw),
            "sha256": sha256_bytes(state.predecessor_manifest_raw),
        }
    )
    return rows


def write_validation_rollup(layout: Layout, state: Preflight) -> dict[str, object]:
    """Write the public validation rollup without a self-referential hash.

    The rollup is included by the final RELEASE_MANIFEST and both final ZIPs.
    It therefore cannot contain those enclosing byte hashes.  Instead it binds
    a named, domain-separated repository/archive input basis that excludes only
    itself and the two generated repository inventories.  After the ZIPs are
    closed, the external archive receipt binds their final byte hashes, the
    final RELEASE_MANIFEST hash, and this rollup hash.  Together those two
    receipts form a complete acyclic chain.
    """
    excluded = set(ROLLUP_HASH_DOMAIN_EXCLUSIONS)
    basis_rows, privacy_labels = scan_repository(
        layout.repo,
        exclude_relatives=excluded,
    )
    basis_payload = [row.as_dict() for row in basis_rows]
    source_archive_basis = [
        {
            "path": f"{ARCHIVE_ROOT}/{row.path}",
            "bytes": row.bytes,
            "sha256": row.sha256,
        }
        for row in basis_rows
    ]
    complete_repository_basis = [
        {
            "path": f"{ARCHIVE_ROOT}/repository/{row.path}",
            "bytes": row.bytes,
            "sha256": row.sha256,
        }
        for row in basis_rows
    ]
    full_choice_basis = planned_full_choice_rows(state)

    manifest_relatives = (
        "EDITION_METADATA.json",
        "corpus/CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json",
        "corpus/INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json",
        "corpus/OLP-0643-0722.extension.manifest.json",
        "provenance/decisions/INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.manifest.json",
        "provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json",
        "provenance/history/PUBLIC_HISTORY_INVENTORY.json",
        "provenance/history/SANITIZATION_RECEIPT.json",
        "provenance/rendering/OPEN_LOGIC_STYLE_BINDING_V22.json",
        "provenance/qa/FORMULA_LITERAL_INVENTORY_LATN.json",
        "provenance/qa/FORMULA_LITERAL_INVENTORY_CYRL.json",
        "provenance/qa/FORMULA_LITERAL_INVENTORY_ARAB.json",
    )
    manifest_identities = [repository_identity(layout.repo, relative) for relative in manifest_relatives]

    public_qa = {
        "structural_pdf_qa": repository_identity(layout.repo, "provenance/qa/PDF_QA_V2.2.0.json"),
        "visual_pdf_qa": repository_identity(layout.repo, "provenance/qa/PDF_VISUAL_QA_V2.2.0.json"),
        "rendering_delta": repository_identity(layout.repo, "provenance/qa/RENDERING_DELTA_V2.2.0.json"),
    }
    public_qa["structural_pdf_qa"]["private_input_sha256"] = sha256_file(state.structural_qa)
    public_qa["visual_pdf_qa"]["private_input_sha256"] = sha256_file(state.visual_qa)
    public_qa["rendering_delta"]["private_input_sha256"] = sha256_file(state.delta_qa)

    tool_relatives = (
        "toolchain/build_reader_pdfs_olp0722_v22.py",
        "toolchain/validate_reader_pdfs_olp0722_v22.py",
        "toolchain/build_release_package_v2_2_0.py",
    )
    tools = [repository_identity(layout.repo, relative) for relative in tool_relatives]
    pdfs: list[dict[str, object]] = []
    for name in PDF_NAMES:
        artifact = state.pdfs[name]
        public = repository_identity(layout.repo, f"reader-pdfs/{name}")
        if public["bytes"] != artifact["bytes"] or public["sha256"] != artifact["sha256"]:
            raise PackageError(f"public reader PDF differs from accepted artifact: {name}")
        pdfs.append(
            {
                "filename": name,
                "script": SCRIPT_BY_PDF[name],
                "bytes": public["bytes"],
                "sha256": public["sha256"],
            }
        )

    receipt = {
        "schema_version": "canon-first-interturkic-openlogic-validation-rollup-v2.2.0-v1",
        "result": "PASS",
        "release_id": RELEASE_ID,
        "version": VERSION,
        "source_commit": SOURCE_COMMIT,
        "doi": {
            "concept": CONCEPT_DOI,
            "version": state.version_doi,
        },
        "invariants": {
            "records": 722,
            "semantic_units": 6_443,
            "protected_formula_literals_per_script": 40_123,
            "scripts": ["Latn", "Cyrl", "Arab"],
            "semantic_corpus_unchanged": True,
            "ordered_formula_literals_identical_across_scripts": True,
        },
        "reader_pdfs_in_preview_order": pdfs,
        "qa": public_qa,
        "toolchain": tools,
        "manifests": manifest_identities,
        "privacy": {
            "result": "PASS",
            "checks": privacy_labels,
            "absolute_local_paths_persisted": False,
            "credential_material_persisted": False,
        },
        "archive_bindings": {
            "predecessor_archives": {
                "source": PREDECESSOR["source_archive"],
                "complete": PREDECESSOR["complete_archive"],
            },
            "source_repository_member_basis": {
                "members": len(source_archive_basis),
                "uncompressed_bytes": sum(int(row["bytes"]) for row in source_archive_basis),
                "member_manifest_sha256": sha256_bytes(canonical(source_archive_basis)),
            },
            "complete_repository_member_basis": {
                "members": len(complete_repository_basis),
                "uncompressed_bytes": sum(int(row["bytes"]) for row in complete_repository_basis),
                "member_manifest_sha256": sha256_bytes(canonical(complete_repository_basis)),
            },
            "complete_full_choice_member_basis": {
                "members": len(full_choice_basis),
                "uncompressed_bytes": sum(int(row["bytes"]) for row in full_choice_basis),
                "member_manifest_sha256": sha256_bytes(canonical(full_choice_basis)),
            },
            "final_zip_byte_hash_authority": f"publication-assets/{ARCHIVE_RECEIPT_NAME}",
        },
        "repository_manifest_basis": {
            "hash_domain": "repository files excluding this rollup, RELEASE_MANIFEST.json, and SHA256SUMS",
            "excluded_paths": sorted(excluded),
            "files": len(basis_rows),
            "bytes": sum(row.bytes for row in basis_rows),
            "content_set_sha256": sha256_bytes(canonical(basis_payload)),
            "final_manifest_hash_authority": f"publication-assets/{ARCHIVE_RECEIPT_NAME}",
        },
        "non_circular_finalization": {
            "rule": (
                "This in-repository rollup binds the deterministic preimage bases. "
                "The final external archive receipt binds this rollup, RELEASE_MANIFEST.json, "
                "and both enclosing ZIP byte hashes."
            ),
            "rollup_is_in_final_release_manifest": True,
            "rollup_is_in_both_final_archives": True,
        },
    }
    receipt["validated_basis_sha256"] = sha256_bytes(canonical(receipt))
    target = layout.repo / VALIDATION_RECEIPT_RELATIVE
    payload = canonical(receipt)
    scan_bytes(payload, VALIDATION_RECEIPT_RELATIVE, privacy_patterns())
    atomic_write(target, payload, layout)
    # Prove that adding the rollup did not introduce private material.
    scan_repository(layout.repo)
    return receipt


def write_repo_inventory(layout: Layout, state: Preflight) -> dict[str, object]:
    rows, _ = scan_repository(layout.repo)
    counts = {
        "files_excluding_inventory": len(rows),
        "bytes_excluding_inventory": sum(row.bytes for row in rows),
        "semantic_records": sum(row.path.startswith("corpus/semantics/OLP-") for row in rows),
        "script_surfaces": sum(row.path.startswith("corpus/scripts/") for row in rows),
        "sparse_variant_surfaces": sum(
            row.path.startswith("corpus/variants/V02-SPARSE-LX.MATHEMATICS/") for row in rows
        ),
        "reader_pdfs": sum(row.path.startswith("reader-pdfs/") for row in rows),
    }
    expected = {
        "semantic_records": 722,
        "script_surfaces": 2_166,
        "sparse_variant_surfaces": 66,
        "reader_pdfs": 3,
    }
    for key, expected_value in expected.items():
        if counts[key] != expected_value:
            raise PackageError(f"repository census differs for {key}: {counts[key]} != {expected_value}")
    manifest = {
        "schema_version": "canon-first-interturkic-openlogic-release-manifest-v2.2.0-v1",
        "release_id": RELEASE_ID,
        "version": VERSION,
        "source_commit": SOURCE_COMMIT,
        "zenodo": {"concept_doi": CONCEPT_DOI, "version_doi": state.version_doi},
        "preview_order": [f"reader-pdfs/{name}" for name in PDF_NAMES],
        "invariants": {
            "records": 722,
            "semantic_units": 6_443,
            "protected_formula_literals_per_script": 40_123,
            "semantic_corpus_unchanged_from_v2.1.0": True,
            "service_canons_equal": ["Uzbek", "Kazakh", "Kyrgyz", "Azerbaijani", "Turkmen", "Uyghur"],
            "turkish_role": "witness_only",
        },
        "counts": counts,
        "entries": [row.as_dict() for row in rows],
        "content_set_sha256": sha256_bytes(canonical([row.as_dict() for row in rows])),
    }
    atomic_write(layout.repo / "RELEASE_MANIFEST.json", canonical(manifest), layout)

    checksum_paths = [
        path
        for path in iter_repo_files(layout.repo)
        if path.relative_to(layout.repo).as_posix() != "SHA256SUMS"
    ]
    sums = "".join(
        f"{sha256_file(path)}  {path.relative_to(layout.repo).as_posix()}\n"
        for path in checksum_paths
    )
    atomic_write(layout.repo / "SHA256SUMS", sums.encode("ascii"), layout)
    # Final pass includes the manifest and checksum file and catches paths
    # introduced by either generator.
    scan_repository(layout.repo)
    return manifest


def zip_info(name: str) -> zipfile.ZipInfo:
    if name.startswith("/") or ".." in PurePosixPath(name).parts or "\\" in name:
        raise PackageError(f"unsafe archive member: {name}")
    info = zipfile.ZipInfo(name, FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def add_file_to_zip(
    archive: zipfile.ZipFile,
    source: Path,
    member: str,
    patterns: Sequence[tuple[str, re.Pattern[bytes]]],
) -> FileIdentity:
    with source.open("rb") as input_stream, archive.open(zip_info(member), "w", force_zip64=True) as output_stream:
        byte_count, digest = scan_stream(input_stream, member, patterns, output_stream)
    return FileIdentity(member, byte_count, digest)


def add_archive_entry_to_zip(
    source_archive: zipfile.ZipFile,
    source_member: str,
    target_archive: zipfile.ZipFile,
    target_member: str,
    patterns: Sequence[tuple[str, re.Pattern[bytes]]],
) -> FileIdentity:
    with source_archive.open(source_member, "r") as input_stream, target_archive.open(
        zip_info(target_member), "w", force_zip64=True
    ) as output_stream:
        byte_count, digest = scan_stream(input_stream, source_member, patterns, output_stream)
    return FileIdentity(target_member, byte_count, digest)


def add_bytes_to_zip(
    archive: zipfile.ZipFile,
    payload: bytes,
    member: str,
    patterns: Sequence[tuple[str, re.Pattern[bytes]]],
) -> FileIdentity:
    scan_bytes(payload, member, patterns)
    archive.writestr(zip_info(member), payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return FileIdentity(member, len(payload), sha256_bytes(payload))


def build_source_archive(layout: Layout) -> list[FileIdentity]:
    output = layout.artifacts / SOURCE_ARCHIVE_NAME
    temporary = layout.require_write_scope(
        output.with_name(f".{output.name}.v22.partial.{os.getpid()}")
    )
    if temporary.exists():
        raise PackageError(f"owned partial output already exists: {temporary}")
    patterns = privacy_patterns()
    rows: list[FileIdentity] = []
    try:
        with zipfile.ZipFile(
            temporary, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True
        ) as archive:
            for source in iter_repo_files(layout.repo):
                relative = source.relative_to(layout.repo).as_posix()
                rows.append(add_file_to_zip(archive, source, f"{ARCHIVE_ROOT}/{relative}", patterns))
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return rows


def build_complete_archive(
    layout: Layout,
    predecessor_archive: Path,
    predecessor_rows: Mapping[str, Mapping[str, object]],
    predecessor_manifest_raw: bytes,
) -> tuple[list[FileIdentity], dict[str, object]]:
    output = layout.artifacts / COMPLETE_ARCHIVE_NAME
    temporary = layout.require_write_scope(
        output.with_name(f".{output.name}.v22.partial.{os.getpid()}")
    )
    if temporary.exists():
        raise PackageError(f"owned partial output already exists: {temporary}")
    patterns = privacy_patterns()
    rows: list[FileIdentity] = []
    extracted_rows: list[dict[str, object]] = []
    try:
        with zipfile.ZipFile(predecessor_archive, "r") as predecessor, zipfile.ZipFile(
            temporary, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True
        ) as archive:
            for relative in sorted(FULL_CHOICE_RELATIVES):
                source_member = (
                    f"{PREDECESSOR_ARCHIVE_ROOT}/full-choice-evidence/{relative}"
                )
                target_member = f"{ARCHIVE_ROOT}/full-choice-evidence/{relative}"
                try:
                    info = predecessor.getinfo(source_member)
                except KeyError as exc:
                    raise PackageError(f"predecessor archive member is missing: {source_member}") from exc
                expected = predecessor_rows[relative]
                if info.file_size != int(expected["public_bytes"]):
                    raise PackageError(f"predecessor member byte identity differs: {relative}")
                row = add_archive_entry_to_zip(
                    predecessor, source_member, archive, target_member, patterns
                )
                if row.sha256 != expected["public_sha256"]:
                    raise PackageError(f"predecessor member SHA-256 differs: {relative}")
                rows.append(row)
                extracted_rows.append(
                    {
                        "relative_path": relative,
                        "bytes": row.bytes,
                        "sha256": row.sha256,
                        "predecessor_public_member": source_member,
                    }
                )

            predecessor_manifest_member = (
                f"{ARCHIVE_ROOT}/full-choice-evidence/predecessor-v2.1.0/"
                "SANITIZATION_MANIFEST.json"
            )
            rows.append(
                add_bytes_to_zip(
                    archive,
                    predecessor_manifest_raw,
                    predecessor_manifest_member,
                    patterns,
                )
            )
            extraction_manifest = {
                "schema_version": "interturkic-olp-full-choice-evidence-v2.2.0-v1",
                "result": "PASS",
                "scope": "exact public OLP-0001--0113 choice evidence streamed from the immutable v2.1.0 complete archive",
                "predecessor_archive": PREDECESSOR["complete_archive"],
                "members": extracted_rows,
                "member_count": len(extracted_rows),
                "old_pdf_visual_qa_excluded_from_current_evidence": True,
                "old_pdf_visual_qa_preserved_in_repository_history": (
                    "provenance/qa/superseded/v2.1.0/"
                    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json"
                ),
                "absolute_local_paths_persisted": False,
                "credential_material_persisted": False,
            }
            extraction_raw = canonical(extraction_manifest)
            extraction_member = f"{ARCHIVE_ROOT}/full-choice-evidence/SANITIZATION_MANIFEST.json"
            rows.append(add_bytes_to_zip(archive, extraction_raw, extraction_member, patterns))

            for source in iter_repo_files(layout.repo):
                relative = source.relative_to(layout.repo).as_posix()
                rows.append(
                    add_file_to_zip(
                        archive,
                        source,
                        f"{ARCHIVE_ROOT}/repository/{relative}",
                        patterns,
                    )
                )
        os.replace(temporary, output)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise
    return rows, extraction_manifest


def verify_zip(path: Path, expected: Sequence[FileIdentity]) -> dict[str, object]:
    expected_names = [row.path for row in expected]
    expected_by_name = {row.path: row for row in expected}
    if len(expected_by_name) != len(expected):
        raise PackageError(f"duplicate expected ZIP member: {path}")
    with zipfile.ZipFile(path, "r") as archive:
        if archive.testzip() is not None:
            raise PackageError(f"ZIP CRC verification failed: {path}")
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if names != expected_names:
            raise PackageError(f"ZIP order/inventory differs: {path}")
        for info in infos:
            expected_row = expected_by_name[info.filename]
            if info.file_size != expected_row.bytes:
                raise PackageError(f"ZIP member byte count differs: {info.filename}")
            digest = hashlib.sha256()
            with archive.open(info, "r") as stream:
                for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected_row.sha256:
                raise PackageError(f"ZIP member SHA-256 differs: {info.filename}")
    return {
        "filename": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "members": len(expected),
        "uncompressed_bytes": sum(row.bytes for row in expected),
        "member_manifest_sha256": sha256_bytes(canonical([row.as_dict() for row in expected])),
        "zip_crc": "PASS",
        "member_hash_replay": "PASS",
    }


def write_asset_outputs(
    layout: Layout,
    state: Preflight,
    source_info: Mapping[str, object],
    complete_info: Mapping[str, object],
    extraction_manifest: Mapping[str, object],
) -> dict[str, object]:
    validation_rollup = repository_identity(layout.repo, VALIDATION_RECEIPT_RELATIVE)
    release_manifest_identity = repository_identity(layout.repo, "RELEASE_MANIFEST.json")
    repository_sums_identity = repository_identity(layout.repo, "SHA256SUMS")
    receipt = {
        "schema_version": "canon-first-interturkic-openlogic-v2.2.0-archive-receipt-v1",
        "result": "PASS",
        "version": VERSION,
        "source_commit": SOURCE_COMMIT,
        "inputs_deleted": False,
        "privacy_checks": [label for label, _ in privacy_patterns()],
        "predecessor": {
            **PREDECESSOR,
            "defective_pdf_qa_status": "preserved_as_invalidated_historical_evidence_only",
        },
        "source_archive": dict(source_info),
        "complete_decision_archive": {
            **dict(complete_info),
            "coverage": {
                "olp_0001_0113": "27,752 grouped choices and occurrence links, including canon-open evidence",
                "olp_0114_0642": "529 records / 4,343 semantic units in five hash-bound decision shards",
                "olp_0643_0722": "80 records / 1,167 units with motivation, alternatives, six-canon basis, witness use, and uncertainty",
                "formula_literals_per_script": 40_123,
                "rendering": "real typesetting QA, visual renders, decision ledger, style binding, invalidation, and repair history",
            },
            "full_choice_evidence_members": extraction_manifest["member_count"],
        },
        "acyclic_finalization_chain": {
            "validation_rollup": validation_rollup,
            "release_manifest": release_manifest_identity,
            "repository_sha256sums": repository_sums_identity,
            "rule": (
                "The in-repository validation rollup binds the archive/manifest input bases; "
                "this external receipt binds the rollup, final repository inventories, and final ZIP bytes."
            ),
        },
    }
    receipt_path = layout.artifacts / ARCHIVE_RECEIPT_NAME
    atomic_write(receipt_path, canonical(receipt), layout)

    assets: list[dict[str, object]] = []
    for name in PDF_NAMES:
        path = layout.artifacts / name
        assets.append(
            {
                "filename": name,
                "role": f"reader_pdf_{SCRIPT_BY_PDF[name].casefold()}",
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    for info, role in (
        (complete_info, "complete_decision_provenance"),
        (source_info, "source_provenance"),
    ):
        assets.append({**dict(info), "role": role})
    assets.append(
        {
            "filename": receipt_path.name,
            "role": "archive_verification_receipt",
            "bytes": receipt_path.stat().st_size,
            "sha256": sha256_file(receipt_path),
        }
    )
    manifest = {
        "schema_version": "canon-first-interturkic-openlogic-publication-assets-v2.2.0-v1",
        "release_id": RELEASE_ID,
        "version": VERSION,
        "source_commit": SOURCE_COMMIT,
        "zenodo": {"concept_doi": CONCEPT_DOI, "version_doi": state.version_doi},
        "default_preview": PDF_NAMES[0],
        "publication_order": [
            *PDF_NAMES,
            COMPLETE_ARCHIVE_NAME,
            SOURCE_ARCHIVE_NAME,
            ARCHIVE_RECEIPT_NAME,
            ASSET_MANIFEST_NAME,
            "SHA256SUMS",
        ],
        "assets": assets,
    }
    manifest_path = layout.artifacts / ASSET_MANIFEST_NAME
    atomic_write(manifest_path, canonical(manifest), layout)

    sums_paths = [
        *(layout.artifacts / name for name in PDF_NAMES),
        layout.artifacts / COMPLETE_ARCHIVE_NAME,
        layout.artifacts / SOURCE_ARCHIVE_NAME,
        receipt_path,
        manifest_path,
    ]
    sums = "".join(f"{sha256_file(path)}  {path.name}\n" for path in sums_paths)
    atomic_write(layout.artifacts / "SHA256SUMS", sums.encode("ascii"), layout)
    for path in sums_paths:
        if path.suffix.casefold() == ".zip":
            # Every uncompressed ZIP member was already scanned while writing
            # and again hash-replayed after reopening.  Scanning compressed
            # deflate bytes would add random false positives, not assurance.
            continue
        with path.open("rb") as stream:
            scan_stream(stream, path.name, privacy_patterns())
    return manifest


def build(layout: Layout) -> dict[str, object]:
    state = preflight(layout)
    install_v22_evidence(layout, state)
    write_sanitization_and_history(layout, state)
    write_validation_rollup(layout, state)
    release_manifest = write_repo_inventory(layout, state)

    source_rows = build_source_archive(layout)
    complete_rows, extraction_manifest = build_complete_archive(
        layout,
        state.predecessor_archive,
        state.predecessor_rows,
        state.predecessor_manifest_raw,
    )
    source_info = verify_zip(layout.artifacts / SOURCE_ARCHIVE_NAME, source_rows)
    complete_info = verify_zip(layout.artifacts / COMPLETE_ARCHIVE_NAME, complete_rows)
    asset_manifest = write_asset_outputs(
        layout, state, source_info, complete_info, extraction_manifest
    )
    return {
        "result": "PASS",
        "version": VERSION,
        "repo": str(layout.repo),
        "release_manifest": {
            "files": release_manifest["counts"]["files_excluding_inventory"],
            "content_set_sha256": release_manifest["content_set_sha256"],
        },
        "source_archive": source_info,
        "complete_archive": complete_info,
        "publication_order": asset_manifest["publication_order"],
    }


def self_test() -> None:
    if PDF_NAMES != tuple(PDF_NAMES) or PDF_NAMES[0].endswith("LATN.pdf") is False:
        raise AssertionError("PDF preview order changed")
    if len(FULL_CHOICE_RELATIVES) != 26 or len(set(FULL_CHOICE_RELATIVES)) != 26:
        raise AssertionError("full-choice evidence inventory changed")
    if any("PDF-VISUAL-QA" in item for item in FULL_CHOICE_RELATIVES):
        raise AssertionError("defective v2.1.0 visual QA entered current evidence")
    if set(ROLLUP_HASH_DOMAIN_EXCLUSIONS) != {
        VALIDATION_RECEIPT_RELATIVE,
        "RELEASE_MANIFEST.json",
        "SHA256SUMS",
    }:
        raise AssertionError("validation-rollup hash domain is no longer acyclic")
    for required in (
        "GLOBAL_READER_CHOICE_LEDGER_V01.decisions.jsonl",
        "GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_links.jsonl",
        "GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.overlays.jsonl",
        "GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.source_receipts.jsonl",
    ):
        if not any(item.endswith(required) for item in FULL_CHOICE_RELATIVES):
            raise AssertionError(f"missing raw full-choice input: {required}")
    if canonical({"b": 1, "a": 2}) != b'{"a":2,"b":1}\n':
        raise AssertionError("canonical JSON is not deterministic")
    info = zip_info("root/member.txt")
    if info.date_time != FIXED_ZIP_TIME or info.external_attr != 0o100644 << 16:
        raise AssertionError("ZIP metadata is not fixed")
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as archive:
        archive.writestr(info, b"payload")
    memory.seek(0)
    with zipfile.ZipFile(memory, "r") as archive:
        if archive.testzip() is not None or archive.read("root/member.txt") != b"payload":
            raise AssertionError("in-memory ZIP replay failed")
    fake_root = Path.cwd() / "canon_first_interturkic_olp0722_v03"
    fake_layout = Layout(
        v02=fake_root.parent / "canon_first_interturkic_olp0722_v02",
        v03=fake_root,
        repo=fake_root / "github_repo",
        artifacts=fake_root / "artifacts",
    )
    sample = (fake_root / "qa" / "FORMULA_LITERAL_INVENTORY_LATN.json").as_posix()
    if sanitize_locator(sample, fake_layout) != "provenance/qa/FORMULA_LITERAL_INVENTORY_LATN.json":
        raise AssertionError("QA locator sanitation is not repository-relative")
    scan_bytes(b"public payload", "self-test", privacy_patterns())
    synthetic_private_path = b"C:" + b"/" + b"Users" + b"/example/private.txt"
    try:
        scan_bytes(synthetic_private_path, "self-test-negative", privacy_patterns())
    except PackageError:
        pass
    else:
        raise AssertionError("privacy scanner did not reject an absolute user path")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v02-root", type=Path)
    parser.add_argument("--v03-root", type=Path)
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="run all final-input gates without writing repository/package outputs",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run side-effect-free deterministic helper tests",
    )
    args = parser.parse_args(argv)
    if args.self_test:
        self_test()
        print(json.dumps({"result": "PASS", "self_test": True}, sort_keys=True))
        return 0
    layout = Layout.from_arguments(args.v02_root, args.v03_root)
    if args.preflight_only:
        state = preflight(layout)
        print(
            json.dumps(
                {
                    "result": "PASS",
                    "preflight_only": True,
                    "version_doi": state.version_doi,
                    "pdfs": state.pdfs,
                    "builder_sha256": sha256_file(state.builder),
                    "validator_sha256": sha256_file(state.validator),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    result = build(layout)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PackageError as exc:
        print(f"PACKAGE BUILD FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
