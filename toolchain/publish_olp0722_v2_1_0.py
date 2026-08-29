#!/usr/bin/env python3
"""Build-gate, publish, and anonymously verify the human-facing OLP-0722 v2.1 release.

The default operation is read-only preflight.  ``--publish`` performs the already
authorized GitHub and Zenodo transactions, but only after the bilingual pages,
updated provenance archives, manifests, privacy scan, and deterministic checks
all pass.

Release-input contract
----------------------
* ``github_repo/README.md`` and ``github_repo/RELEASE_NOTES.md`` contain paired
  Inter-Turkic and English sections on the same page.
* ``github_repo/ZENODO_DESCRIPTION_BILINGUAL.html`` uses alternating
  ``<h2 lang="art-x-intertrk">`` and ``<h2 lang="en">`` sections.  It is plain,
  readable HTML; no ``div`` layout is accepted.
* ``artifacts/PUBLICATION_ASSET_MANIFEST.json`` has ``version: "2.1.0"`` and
  enumerates every core GitHub/Zenodo asset with exact byte and SHA-256 values.
* ``artifacts/SHA256SUMS`` contains exactly those manifest assets.

The three existing reader PDFs remain byte-identical.  The Zenodo new-version
draft inherits the two V01 lineage files, replaces any changed v2 filenames,
and is explicitly sorted Latn, Cyrl, Arab before publication so the Latin PDF
is the default preview.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable


SCRIPT_DIR = Path(__file__).resolve().parent
if SCRIPT_DIR.name == "toolchain" and (SCRIPT_DIR.parent / ".git").is_dir():
    REPO = SCRIPT_DIR.parent
    HERE = REPO.parent
else:
    HERE = SCRIPT_DIR
    REPO = HERE / "github_repo"
PROJECT = HERE.parents[2]
ARTIFACTS = HERE / "artifacts"
RECEIPTS = HERE / "publication_receipts" / "v2.1.0"
MANIFEST = ARTIFACTS / "PUBLICATION_ASSET_MANIFEST.json"
SUMS = ARTIFACTS / "SHA256SUMS"
ZENODO_HTML = REPO / "ZENODO_DESCRIPTION_BILINGUAL.html"
QA_RECEIPT = REPO / "provenance" / "qa" / "VALIDATION_RECEIPT_V2.1.0.json"
PUBLIC_PAGES = (
    REPO / "README.md",
    REPO / "RELEASE_NOTES.md",
    REPO / "docs" / "ABOUT_THE_EDITION.md",
    REPO / "docs" / "GLOBAL_DECISIONS.md",
    REPO / "docs" / "PROVENANCE_GUIDE.md",
    ZENODO_HTML,
)

VERSION = "2.1.0"
TAG = "v2.1.0"
OWNER = "KokunoYumeto"
REPOSITORY_NAME = "canon-first-turkic-interlanguage-openlogic"
FULL_REPOSITORY = f"{OWNER}/{REPOSITORY_NAME}"
GITHUB_URL = f"https://github.com/{FULL_REPOSITORY}"
GITHUB_RELEASE_URL = f"{GITHUB_URL}/releases/tag/{TAG}"
GITHUB_DESCRIPTION = (
    "Inter-Türkik Açıq Mantiq oquwşısı — 722 kayıt, üç yazı | "
    "Human-readable canon-first Inter-Turkic Open Logic reader"
)
RELEASE_TITLE = "Inter-Türkik Açıq Mantiq / Inter-Turkic Open Logic — v2.1.0"
GITHUB_REPOSITORY_BLOB_LIMIT = 100 * 1024 * 1024
GITHUB_REPOSITORY_WARNING_SIZE = 50 * 1024 * 1024
GITHUB_RELEASE_ASSET_LIMIT = 2 * 1024 * 1024 * 1024

ZENODO_API = "https://zenodo.org/api"
ZENODO_PREDECESSOR = 22143428
ZENODO_PREDECESSOR_DOI = "10.5281/zenodo.22143428"
ZENODO_CONCEPT = 22104592
ZENODO_CONCEPT_DOI = "10.5281/zenodo.22104592"
ZENODO_TOKEN_FILE: Path | None = None
ZENODO_TITLE = (
    "Inter-Türkik Açıq Mantiq: 722-kayıt oquwşı yayını / "
    "Canon-First Inter-Turkic Open Logic: Complete 722-Record Reader Edition"
)

PDF_ORDER = (
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
)
EXPECTED_PDF_SHA256 = {
    PDF_ORDER[0]: "df7100cd394bf707823f3ce40512214607405c361e0c5bc164bc6df8eee09ac6",
    PDF_ORDER[1]: "39b31dde402672c5d82d6609fa6ea84fb00b299987ab9b751a2adfe7c22a5156",
    PDF_ORDER[2]: "70e13ac65a223cd7e147111afd8b03fba1f640e8d52f125cea891974247b389d",
}
SOURCE_ARCHIVE = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip"
DECISION_ARCHIVE = "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip"
OLD_ARCHIVE_SHA256 = {
    SOURCE_ARCHIVE: "a8685a5ceb9ab525b693109bb674dfb4f03d88e24ee65be4298b5fc63f7d9c01",
    DECISION_ARCHIVE: "ab0e9dd3cb6ff3e6a26c30211e8f0563e526555d096cc6be26a2e1c5d609303d",
}
INHERITED_KEEP = {
    "CANON-FIRST-CORPUS-DERIVATION-V01.zip": (
        PROJECT / "05_interlanguage" / "releases" / "canon_first_corpus_v01"
        / "CANON-FIRST-CORPUS-DERIVATION-V01.zip"
    ),
    "RELEASE_RECEIPT.json": (
        PROJECT / "05_interlanguage" / "releases" / "canon_first_corpus_v01"
        / "RELEASE_RECEIPT.json"
    ),
}

GITHUB_RECEIPT = RECEIPTS / "GITHUB_PUBLICATION_RECEIPT.json"
ZENODO_INTENT = RECEIPTS / "ZENODO_INTENT.json"
ZENODO_PREPARATION_RECEIPT = RECEIPTS / "ZENODO_PREPARATION_RECEIPT.json"
ZENODO_RECEIPT = RECEIPTS / "ZENODO_PUBLICATION_RECEIPT.json"
PUBLICATION_RECEIPT = RECEIPTS / "PUBLICATION_RECEIPT.json"
RUNTIME_RECEIPT_NAMES = {GITHUB_RECEIPT.name, ZENODO_RECEIPT.name, PUBLICATION_RECEIPT.name}

TEXT_SUFFIXES = {
    ".cff", ".csv", ".html", ".json", ".jsonl", ".md", ".py", ".tex",
    ".toml", ".tsv", ".txt", ".yaml", ".yml",
}
REPO_EXCLUDED_PARTS = {".git", "tmp", "__pycache__"}
SENSITIVE_PATTERNS = (
    re.compile(rb"(?i)c:[\\/]+users[\\/]+"),
    re.compile(rb"(?i)\.codex[\\/]+attachments[\\/]+"),
    re.compile(rb"(?i)github_pat_[a-z0-9_]{20,}"),
    re.compile(rb"(?i)\bgh[pousr]_[a-z0-9]{20,}"),
    re.compile(rb"(?i)access[_-]?token\s*[=:]\s*[a-z0-9_.-]{16,}"),
    re.compile(rb"(?i)authorization\s*:\s*bearer\s+[a-z0-9_.-]{16,}"),
    re.compile(rb"(?i)new\s+zenodo\s+token\.md"),
)

_ZENODO_TOKEN: str | None = None


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def pretty(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pretty(value))


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest_file(path: Path, algorithm: str = "sha256") -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_error_text(raw: bytes | str, limit: int = 3000) -> str:
    value = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
    if _ZENODO_TOKEN:
        value = value.replace(_ZENODO_TOKEN, "<redacted>")
    value = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9_.-]{16,}", r"\1<redacted>", value)
    value = re.sub(r"(?i)(access_token=)[^&\s]+", r"\1<redacted>", value)
    value = re.sub(r"(?i)github_pat_[A-Za-z0-9_]+", "<redacted>", value)
    home_text = str(Path.home())
    value = value.replace(home_text, "<private-home>").replace(home_text.replace("\\", "/"), "<private-home>")
    return value[:limit]


def run(args: list[str], *, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if check and result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(args)}\n{safe_error_text(result.stderr[-4000:])}"
        )
    return result


def public_request(url: str, *, timeout: int = 900) -> tuple[bytes, str, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Open-Interlanguage-Project-public-readback-v2.1",
            "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), response.geturl(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        detail = safe_error_text(error.read())
        raise RuntimeError(f"anonymous HTTP {error.code} for {url}: {detail}") from None


def public_json(url: str) -> dict[str, Any]:
    raw, _, _ = public_request(url)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f"anonymous JSON response is not an object: {url}")
    return value


def public_download(url: str, target: Path, *, timeout: int = 1800) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "Open-Interlanguage-Project-public-readback-v2.1"})
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, target.open("wb") as handle:
            while True:
                chunk = response.read(8 * 1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    except urllib.error.HTTPError as error:
        detail = safe_error_text(error.read())
        raise RuntimeError(f"anonymous download HTTP {error.code}: {detail}") from None
    return size, digest.hexdigest()


def zenodo_token() -> str:
    global _ZENODO_TOKEN
    if _ZENODO_TOKEN is None:
        environment_value = os.environ.get("ZENODO_TOKEN", "").strip()
        if environment_value:
            candidates = [environment_value]
        elif ZENODO_TOKEN_FILE is not None:
            content = ZENODO_TOKEN_FILE.read_text(encoding="utf-8")
            candidates = sorted(set(match.group(0) for match in re.finditer(r"[A-Za-z0-9_-]{40,}", content)))
        else:
            raise RuntimeError("Zenodo credential is absent; use ZENODO_TOKEN or --token-file")
        if len(candidates) != 1 or re.fullmatch(r"[A-Za-z0-9_-]{40,}", candidates[0]) is None:
            raise RuntimeError("Zenodo credential selection is not unique")
        _ZENODO_TOKEN = candidates[0]
    return _ZENODO_TOKEN


def zenodo_request(
    method: str,
    url: str,
    *,
    body: Any | None = None,
    raw_stream: Any | None = None,
    content_length: int | None = None,
    auth: bool = True,
    expected: tuple[int, ...] = (200,),
    timeout: int = 900,
) -> tuple[int, Any]:
    if body is not None and raw_stream is not None:
        raise RuntimeError("Zenodo request cannot have both JSON and file bodies")
    headers = {"User-Agent": "Open-Interlanguage-Project-Zenodo-v2.1"}
    if auth:
        headers["Authorization"] = f"Bearer {zenodo_token()}"
    data: Any | None = None
    if body is not None:
        data = canonical(body)
        headers["Content-Type"] = "application/json"
    elif raw_stream is not None:
        data = raw_stream
        headers["Content-Type"] = "application/octet-stream"
        if content_length is None:
            raise RuntimeError("streaming upload has no content length")
        headers["Content-Length"] = str(content_length)
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, data=data, headers=headers, method=method), timeout=timeout
        ) as response:
            payload = response.read()
            status = response.status
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        detail = safe_error_text(error.read())
        raise RuntimeError(f"Zenodo {method} HTTP {error.code}: {detail}") from None
    if status not in expected:
        raise RuntimeError(f"Zenodo {method} returned HTTP {status}; expected {expected}")
    if not payload:
        return status, None
    return status, json.loads(payload) if "json" in content_type else payload


def zenodo_json(url: str, *, auth: bool = True) -> dict[str, Any]:
    value = zenodo_request("GET", url, auth=auth)[1]
    if not isinstance(value, dict):
        raise RuntimeError("Zenodo response is not an object")
    return value


def contains_sensitive(raw: bytes, *, presentation_page: bool = False) -> bool:
    if any(pattern.search(raw) for pattern in SENSITIVE_PATTERNS):
        return True
    home = str(Path.home()).encode("utf-8", errors="ignore")
    if home and home.lower() in raw.lower():
        return True
    if presentation_page:
        account_word = Path.home().name.encode("utf-8", errors="ignore")
        if account_word:
            pattern = re.compile(rb"(?i)(?<![a-z])" + re.escape(account_word) + rb"(?![a-z])")
            if pattern.search(raw):
                return True
    return False


def scan_stream(handle: Any, *, presentation_page: bool = False) -> bool:
    overlap = b""
    while True:
        chunk = handle.read(1024 * 1024)
        if not chunk:
            return False
        sample = overlap + chunk
        if contains_sensitive(sample, presentation_page=presentation_page):
            return True
        overlap = sample[-512:]


def verify_zip_and_privacy(path: Path) -> int:
    members = 0
    with zipfile.ZipFile(path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            member = PurePosixPath(info.filename)
            if member.is_absolute() or ".." in member.parts or "\\" in info.filename:
                raise RuntimeError(f"unsafe ZIP member path in {path.name}")
            if contains_sensitive(info.filename.encode("utf-8", errors="replace")):
                raise RuntimeError(f"private data in a member name of {path.name}")
            members += 1
            with archive.open(info, "r") as handle:
                if member.suffix.lower() in TEXT_SUFFIXES:
                    if scan_stream(handle):
                        raise RuntimeError(f"private path or credential pattern in {path.name}:{info.filename}")
                else:
                    for _ in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                        pass
    if members == 0:
        raise RuntimeError(f"empty ZIP archive: {path.name}")
    return members


def source_zip_inventory(path: Path) -> dict[str, dict[str, Any]]:
    """Return the exact repository-relative byte inventory of the source ZIP."""
    rows: dict[str, dict[str, Any]] = {}
    archive_root: str | None = None
    with zipfile.ZipFile(path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            parts = PurePosixPath(info.filename).parts
            if len(parts) < 2:
                raise RuntimeError("source archive member is outside its single release directory")
            if archive_root is None:
                archive_root = parts[0]
            elif parts[0] != archive_root:
                raise RuntimeError("source archive has more than one top-level release directory")
            relative = PurePosixPath(*parts[1:]).as_posix()
            if relative in rows:
                raise RuntimeError(f"duplicate repository path in source archive: {relative}")
            with archive.open(info, "r") as handle:
                digest = hashlib.sha256()
                size = 0
                for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                    digest.update(chunk)
                    size += len(chunk)
            rows[relative] = {"bytes": size, "sha256": digest.hexdigest()}
    return rows


def repository_files(*, include_transient: bool = False) -> list[Path]:
    files: list[Path] = []
    for item in REPO.rglob("*"):
        if not item.is_file():
            continue
        relative = item.relative_to(REPO)
        if ".git" in relative.parts:
            continue
        if not include_transient and any(part in REPO_EXCLUDED_PARTS for part in relative.parts):
            continue
        files.append(item)
    return sorted(files)


def validate_repository_publishability() -> dict[str, Any]:
    all_files = repository_files(include_transient=True)
    transient = [
        path.relative_to(REPO).as_posix()
        for path in all_files
        if any(part in {"tmp", "__pycache__"} for part in path.relative_to(REPO).parts)
        or path.suffix.lower() == ".pyc"
        or path.name.endswith(".partial")
    ]
    tracked_paths = set(filter(None, run(["git", "ls-files", "-z"], cwd=REPO).stdout.split("\0")))
    tracked_transient = sorted(set(transient) & tracked_paths)
    public_files = repository_files()
    oversized = [
        (path.relative_to(REPO).as_posix(), path.stat().st_size)
        for path in public_files if path.stat().st_size > GITHUB_REPOSITORY_BLOB_LIMIT
    ]
    problems: list[str] = []
    if oversized:
        problems.append(
            "GitHub rejects regular repository blobs larger than 100 MiB; split these files: "
            + json.dumps(oversized, ensure_ascii=False)
        )
    if tracked_transient:
        problems.append(f"temporary files are tracked in the public repository: {tracked_transient[:20]}")
    if problems:
        raise RuntimeError(" | ".join(problems))
    warnings = [
        {"path": path.relative_to(REPO).as_posix(), "bytes": path.stat().st_size}
        for path in public_files if path.stat().st_size > GITHUB_REPOSITORY_WARNING_SIZE
    ]
    return {
        "files": len(public_files),
        "bytes": sum(path.stat().st_size for path in public_files),
        "largest_blob_bytes": max((path.stat().st_size for path in public_files), default=0),
        "blobs_above_50_mib_warning": warnings,
        "all_blobs_at_or_below_100_mib": True,
        "tracked_temporary_files_absent": True,
        "untracked_temporary_files_excluded": len(transient),
    }


def validate_unpushed_git_blobs() -> dict[str, Any]:
    remote = run(["git", "rev-parse", "--verify", "origin/main"], cwd=REPO, check=False)
    if remote.returncode:
        raise RuntimeError("origin/main is unavailable for the bounded unpublished-history check")
    rows = run(["git", "rev-list", "--objects", "origin/main..HEAD"], cwd=REPO).stdout.splitlines()
    checked = 0
    largest = 0
    oversized: list[tuple[str, int]] = []
    for row in rows:
        object_id, _, object_path = row.partition(" ")
        if not object_id:
            continue
        if run(["git", "cat-file", "-t", object_id], cwd=REPO).stdout.strip() != "blob":
            continue
        size = int(run(["git", "cat-file", "-s", object_id], cwd=REPO).stdout.strip())
        checked += 1
        largest = max(largest, size)
        if size > GITHUB_REPOSITORY_BLOB_LIMIT:
            oversized.append((object_path or object_id, size))
    if oversized:
        raise RuntimeError(
            "unpushed Git history contains blobs GitHub will reject; rewrite the unpublished commits: "
            + json.dumps(oversized, ensure_ascii=False)
        )
    return {"unpublished_blobs_checked": checked, "largest_unpublished_blob_bytes": largest, "pass": True}


def validate_bilingual_markdown(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    headings = re.findall(r"(?im)^#{1,6}\s+(.+)$", text)
    paired_headings = [heading for heading in headings if len([part for part in heading.split(" · ") if part.strip()]) == 2]
    if len(paired_headings) < 3:
        raise RuntimeError(f"{path.name} does not expose at least three paired Inter-Turkic · English headings")
    if contains_sensitive(text.encode("utf-8"), presentation_page=True):
        raise RuntimeError(f"private identity/path material in presentation page: {path.name}")


def validate_public_pages() -> None:
    for path in PUBLIC_PAGES:
        if not path.is_file():
            raise RuntimeError(f"required public page is missing: {path.relative_to(REPO).as_posix()}")
        raw = path.read_bytes()
        if re.search(rb"(?i)RELEASE-FILL", raw):
            raise RuntimeError(f"unresolved RELEASE-FILL marker in public page: {path.relative_to(REPO).as_posix()}")
        if path.suffix.lower() == ".md":
            validate_bilingual_markdown(path)
    zenodo_description()


def validate_qa_receipt() -> dict[str, Any]:
    if not QA_RECEIPT.is_file():
        raise RuntimeError("final v2.1 deterministic QA receipt is absent")
    value = json.loads(QA_RECEIPT.read_bytes())
    if not isinstance(value, dict) or value.get("version") != VERSION or value.get("result") != "PASS":
        raise RuntimeError("final v2.1 deterministic QA receipt does not say version=2.1.0 and result=PASS")
    if contains_sensitive(QA_RECEIPT.read_bytes()):
        raise RuntimeError("final v2.1 deterministic QA receipt contains private path or credential material")
    return value


def zenodo_description() -> str:
    text = ZENODO_HTML.read_text(encoding="utf-8").strip()
    if re.search(r"(?i)<\s*div\b", text):
        raise RuntimeError("Zenodo description must be readable prose, not div layout")
    headings = re.findall(r"(?is)<h2\s+[^>]*lang=[\"']([^\"']+)[\"'][^>]*>", text)
    all_language_tags = re.findall(r"(?is)\blang=[\"']([^\"']+)[\"']", text)
    if any(tag.lower() not in {"art-x-intertrk", "en"} for tag in all_language_tags):
        raise RuntimeError("Zenodo description contains an invalid or unexpected language tag")
    if len(headings) < 4 or len(headings) % 2:
        raise RuntimeError("Zenodo description needs at least two paired language sections")
    expected = ["art-x-intertrk" if index % 2 == 0 else "en" for index in range(len(headings))]
    if [item.lower() for item in headings] != expected:
        raise RuntimeError("Zenodo description sections must alternate Inter-Turkic then English")
    if re.search(r"(?i)\b(schema_version|pending\.json|worklist|state machine)\b", html.unescape(text)):
        raise RuntimeError("Zenodo description contains internal schema/status jargon")
    if contains_sensitive(text.encode("utf-8"), presentation_page=True):
        raise RuntimeError("private identity/path material in Zenodo description")
    return text


def load_asset_manifest(*, deep_scan: bool) -> tuple[dict[str, Any], dict[str, Path]]:
    value = json.loads(MANIFEST.read_bytes())
    if value.get("version") != VERSION:
        raise RuntimeError("publication asset manifest is not the integrated v2.1.0 manifest")
    rows = value.get("assets")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("publication asset manifest has no assets")
    assets: dict[str, Path] = {}
    described: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("publication asset manifest contains a non-object row")
        name = row.get("filename")
        if not isinstance(name, str) or not name or Path(name).name != name:
            raise RuntimeError("publication asset filename is missing or unsafe")
        if name in described or name in RUNTIME_RECEIPT_NAMES or name in {MANIFEST.name, SUMS.name}:
            raise RuntimeError(f"duplicate or reserved publication asset filename: {name}")
        path = ARTIFACTS / name
        if not path.is_file():
            raise RuntimeError(f"publication asset missing: {name}")
        if path.stat().st_size > GITHUB_RELEASE_ASSET_LIMIT:
            raise RuntimeError(f"GitHub release asset exceeds the conservative 2 GiB per-file limit: {name}")
        observed = {"bytes": path.stat().st_size, "sha256": digest_file(path)}
        expected = {"bytes": int(row.get("bytes", -1)), "sha256": str(row.get("sha256", "")).lower()}
        if observed != expected:
            raise RuntimeError(f"publication asset manifest mismatch: {name}")
        described[name] = row
        assets[name] = path
    required = set(PDF_ORDER) | {SOURCE_ARCHIVE, DECISION_ARCHIVE}
    missing = required - set(assets)
    if missing:
        raise RuntimeError(f"publication asset manifest lacks required assets: {sorted(missing)}")
    for name, expected_hash in EXPECTED_PDF_SHA256.items():
        if digest_file(assets[name]) != expected_hash:
            raise RuntimeError(f"reader PDF bytes changed unexpectedly: {name}")
    for name, old_hash in OLD_ARCHIVE_SHA256.items():
        if digest_file(assets[name]) == old_hash:
            raise RuntimeError(f"v2.1 provenance integration is absent; archive is still v2.0: {name}")
    sum_rows: dict[str, str] = {}
    for line in SUMS.read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match or Path(match.group(2)).name != match.group(2):
            raise RuntimeError("invalid artifacts/SHA256SUMS row")
        sum_rows[match.group(2)] = match.group(1)
    expected_sums = {name: digest_file(path) for name, path in assets.items()}
    if sum_rows != expected_sums:
        raise RuntimeError("artifacts/SHA256SUMS does not exactly cover the v2.1 core assets")
    if deep_scan:
        for name, path in assets.items():
            if path.suffix.lower() == ".zip":
                members = verify_zip_and_privacy(path)
                declared_members = described[name].get("members")
                if declared_members is not None and int(declared_members) != members:
                    raise RuntimeError(f"ZIP member count differs from manifest: {name}")
                print(json.dumps({"stage": "archive_verified", "name": name, "members": members}), flush=True)
            elif path.suffix.lower() in TEXT_SUFFIXES and contains_sensitive(path.read_bytes()):
                raise RuntimeError(f"private path or credential pattern in public asset: {name}")
        archived_repository = source_zip_inventory(assets[SOURCE_ARCHIVE])
        live_repository = local_repo_inventory()
        if archived_repository != live_repository:
            missing = sorted(set(live_repository) - set(archived_repository))[:20]
            extra = sorted(set(archived_repository) - set(live_repository))[:20]
            changed = sorted(
                item for item in set(live_repository) & set(archived_repository)
                if live_repository[item] != archived_repository[item]
            )[:20]
            raise RuntimeError(
                f"source archive is not the exact release repository: missing={missing} extra={extra} changed={changed}"
            )
    return value, assets


def scan_repository_privacy() -> None:
    for path in repository_files():
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        presentation = path.name in {"README.md", "RELEASE_NOTES.md", ZENODO_HTML.name}
        with path.open("rb") as handle:
            if scan_stream(handle, presentation_page=presentation):
                relative = path.relative_to(REPO).as_posix()
                raise RuntimeError(f"private identity/path or credential pattern in public repository file: {relative}")


def validate_public_lineage() -> dict[str, Any]:
    predecessor = public_json(f"{ZENODO_API}/records/{ZENODO_PREDECESSOR}")
    latest_url = predecessor.get("links", {}).get("latest")
    latest = public_json(latest_url) if latest_url else predecessor
    if predecessor.get("doi") != ZENODO_PREDECESSOR_DOI or predecessor.get("conceptdoi") != ZENODO_CONCEPT_DOI:
        raise RuntimeError("configured Zenodo predecessor/concept identity differs")
    if predecessor.get("metadata", {}).get("access_right") != "open":
        raise RuntimeError("Zenodo predecessor is not open access")
    latest_id = int(latest.get("id", -1))
    if latest_id == ZENODO_PREDECESSOR:
        state = "predecessor_is_latest"
    elif (
        latest.get("conceptdoi") == ZENODO_CONCEPT_DOI
        and latest.get("metadata", {}).get("version") == VERSION
        and latest.get("metadata", {}).get("access_right") == "open"
    ):
        state = "v2.1_is_already_public"
    else:
        raise RuntimeError("Zenodo concept has an unexpected newer public version")
    return {"predecessor": predecessor, "latest": latest, "state": state}


def preflight(*, deep_scan: bool = True) -> tuple[dict[str, Any], dict[str, Path]]:
    required = [*PUBLIC_PAGES, QA_RECEIPT, MANIFEST, SUMS, REPO / ".gitattributes"]
    for path in required:
        if not path.is_file():
            raise RuntimeError(f"release input missing: {path.name}")
    if (REPO / ".gitattributes").read_text(encoding="ascii") != "* -text\n":
        raise RuntimeError("Git exact-byte EOL protection differs")
    repository_size = validate_repository_publishability()
    unpublished_history = validate_unpushed_git_blobs()
    validate_public_pages()
    qa_receipt = validate_qa_receipt()
    manifest, assets = load_asset_manifest(deep_scan=deep_scan)
    if deep_scan:
        scan_repository_privacy()
    for name, path in INHERITED_KEEP.items():
        if not path.is_file():
            raise RuntimeError(f"inherited Zenodo lineage file missing: {name}")
    lineage = validate_public_lineage()
    predecessor_files = {
        str(item.get("key") or item.get("filename")): item
        for item in lineage["predecessor"].get("files", [])
    }
    immutable_local = dict(INHERITED_KEEP)
    immutable_local.update({name: assets[name] for name in PDF_ORDER})
    for name, path in immutable_local.items():
        item = predecessor_files.get(name)
        observed = None if item is None else (
            int(item.get("size", item.get("filesize", -1))),
            str(item.get("checksum", "")).lower().removeprefix("md5:"),
        )
        expected = (path.stat().st_size, digest_file(path, "md5"))
        if observed != expected:
            raise RuntimeError(f"public Zenodo predecessor immutable bytes differ: {name}")
    return {
        "schema_version": "interturkic-olp0722-v2.1-preflight-v1",
        "version": VERSION,
        "core_assets": len(assets),
        "manifest_sha256": digest_file(MANIFEST),
        "repository_pages": [path.relative_to(REPO).as_posix() for path in PUBLIC_PAGES],
        "qa_receipt": {
            "path": QA_RECEIPT.relative_to(REPO).as_posix(),
            "sha256": digest_file(QA_RECEIPT),
            "result": qa_receipt["result"],
            "version": qa_receipt["version"],
        },
        "github_repository_size": repository_size,
        "github_unpublished_history": unpublished_history,
        "zenodo_predecessor": lineage["predecessor"]["id"],
        "zenodo_lineage_state": lineage["state"],
        "zenodo_concept_doi": ZENODO_CONCEPT_DOI,
        "privacy_scan": "PASS" if deep_scan else "DEFERRED",
        "archive_validation": "PASS" if deep_scan else "DEFERRED",
    }, assets


def local_repo_inventory() -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for path in repository_files():
        relative = path.relative_to(REPO).as_posix()
        rows[relative] = {"bytes": path.stat().st_size, "sha256": digest_file(path)}
    if len(rows) < 2000:
        raise RuntimeError("bounded public repository staging tree is implausibly small")
    return rows


def commit_and_push_repository() -> str:
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=REPO).stdout.strip()
    if branch != "main":
        raise RuntimeError(f"release repository is on {branch}, not main")
    remotes = run(["git", "remote", "get-url", "origin"], cwd=REPO).stdout.strip().removesuffix(".git")
    if remotes.lower() != GITHUB_URL.lower():
        raise RuntimeError("release repository origin differs from the intended public repository")
    run(["git", "config", "core.autocrlf", "false"], cwd=REPO)
    run(["git", "config", "user.name", "Open Interlanguage Project"], cwd=REPO)
    run(["git", "config", "user.email", "open-interlanguage-project@users.noreply.github.com"], cwd=REPO)
    # This is intentionally scoped to the release staging repository, never the workspace root.
    run(
        [
            "git", "add", "-A", "--", ".",
            ":(exclude)tmp/**", ":(exclude)**/__pycache__/**",
            ":(exclude)**/*.pyc", ":(exclude)**/*.partial",
        ],
        cwd=REPO,
    )
    staged = run(["git", "diff", "--cached", "--quiet"], cwd=REPO, check=False)
    if staged.returncode not in (0, 1):
        raise RuntimeError("cannot determine the staged release change set")
    if staged.returncode == 1:
        run(["git", "commit", "-m", "Publish bilingual human-facing Inter-Turkic edition v2.1"], cwd=REPO)
    commit = run(["git", "rev-parse", "HEAD"], cwd=REPO).stdout.strip()
    validate_repository_publishability()
    validate_unpushed_git_blobs()
    run(["git", "push", "origin", "main"], cwd=REPO)
    run(
        [
            "gh", "repo", "edit", FULL_REPOSITORY,
            "--description", GITHUB_DESCRIPTION,
            "--visibility", "public", "--accept-visibility-change-consequences",
            "--add-topic", "inter-turkic", "--add-topic", "open-logic",
            "--add-topic", "formal-logic", "--add-topic", "controlled-language",
            "--add-topic", "multiscript", "--add-topic", "linguistics",
        ]
    )
    return commit


def github_release_assets(assets: dict[str, Path]) -> dict[str, Path]:
    result = dict(assets)
    result[MANIFEST.name] = MANIFEST
    result[SUMS.name] = SUMS
    return result


def ensure_github_release(commit: str, assets: dict[str, Path]) -> None:
    release = run(["gh", "release", "view", TAG, "--repo", FULL_REPOSITORY, "--json", "tagName"], check=False)
    paths = [str(path) for _, path in sorted(assets.items())]
    if release.returncode:
        run(
            [
                "gh", "release", "create", TAG, *paths,
                "--repo", FULL_REPOSITORY,
                "--target", commit,
                "--title", RELEASE_TITLE,
                "--notes-file", str(REPO / "RELEASE_NOTES.md"),
                "--latest",
            ]
        )
    else:
        remote_tag = public_json(f"https://api.github.com/repos/{FULL_REPOSITORY}/git/ref/tags/{TAG}")
        tagged = remote_tag.get("object", {}).get("sha")
        if tagged != commit:
            raise RuntimeError("existing v2.1.0 tag does not point to the integrated release commit")
        run(["gh", "release", "upload", TAG, *paths, "--repo", FULL_REPOSITORY, "--clobber"])
        run(
            [
                "gh", "release", "edit", TAG, "--repo", FULL_REPOSITORY,
                "--title", RELEASE_TITLE,
                "--notes-file", str(REPO / "RELEASE_NOTES.md"),
                "--latest",
            ]
        )


def verify_github_public(commit: str, core_assets: dict[str, Path]) -> dict[str, Any]:
    repository = public_json(f"https://api.github.com/repos/{FULL_REPOSITORY}")
    if repository.get("private") is not False or repository.get("visibility") != "public":
        raise RuntimeError("GitHub repository is not anonymously public")
    if repository.get("description") != GITHUB_DESCRIPTION:
        raise RuntimeError("GitHub About description differs from the bilingual release description")
    remote_commit = public_json(f"https://api.github.com/repos/{FULL_REPOSITORY}/commits/main")
    if remote_commit.get("sha") != commit:
        raise RuntimeError("public GitHub main differs from the pushed release commit")

    local = local_repo_inventory()
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="github-repo-readback-", dir=RECEIPTS) as temp:
        archive_path = Path(temp) / "repository.zip"
        archive_bytes, archive_hash = public_download(
            f"https://api.github.com/repos/{FULL_REPOSITORY}/zipball/{commit}", archive_path
        )
        observed: dict[str, dict[str, Any]] = {}
        with zipfile.ZipFile(archive_path, "r") as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                parts = PurePosixPath(info.filename).parts
                relative = PurePosixPath(*parts[1:]).as_posix()
                raw = archive.read(info)
                observed[relative] = {"bytes": len(raw), "sha256": sha256_bytes(raw)}
    if observed != local:
        missing = sorted(set(local) - set(observed))[:20]
        extra = sorted(set(observed) - set(local))[:20]
        changed = sorted(path for path in set(local) & set(observed) if local[path] != observed[path])[:20]
        raise RuntimeError(f"anonymous GitHub repository bytes differ: missing={missing} extra={extra} changed={changed}")

    release = public_json(f"https://api.github.com/repos/{FULL_REPOSITORY}/releases/tags/{TAG}")
    if release.get("draft") or release.get("prerelease"):
        raise RuntimeError("GitHub v2.1.0 release is not a normal public release")
    if release.get("name") != RELEASE_TITLE:
        raise RuntimeError("GitHub v2.1.0 release title differs from the bilingual title")
    observed_assets = {row["name"]: row for row in release.get("assets", [])}
    extras = set(observed_assets) - set(core_assets)
    if extras - RUNTIME_RECEIPT_NAMES or set(core_assets) - set(observed_assets):
        raise RuntimeError(f"GitHub release core inventory differs: {sorted(observed_assets)}")
    rows = []
    for name, path in sorted(core_assets.items()):
        item = observed_assets[name]
        expected = {"bytes": path.stat().st_size, "sha256": digest_file(path)}
        with tempfile.TemporaryDirectory(prefix="github-asset-readback-", dir=RECEIPTS) as temp:
            target = Path(temp) / name
            got_bytes, got_hash = public_download(item["browser_download_url"], target)
        if {"bytes": got_bytes, "sha256": got_hash} != expected:
            raise RuntimeError(f"anonymous GitHub asset readback differs: {name}")
        rows.append({"filename": name, **expected, "download_url": item["browser_download_url"]})
        print(json.dumps({"stage": "github_readback", "name": name, **expected}), flush=True)
    content_rows = [{"path": path, **local[path]} for path in sorted(local)]
    receipt = {
        "schema_version": "interturkic-olp0722-github-publication-receipt-v2",
        "version": VERSION,
        "repository": GITHUB_URL,
        "visibility": "public",
        "default_branch": "main",
        "commit": commit,
        "tag": TAG,
        "release_url": release["html_url"],
        "repository_zip_readback": {
            "download_url": f"https://api.github.com/repos/{FULL_REPOSITORY}/zipball/{commit}",
            "bytes": archive_bytes,
            "sha256": archive_hash,
            "files": len(local),
            "content_set_sha256": sha256_bytes(canonical(content_rows)),
            "exact_public_byte_inventory": True,
        },
        "core_release_assets": rows,
        "receipt_scope_note": "Runtime receipts are cross-published after their covered transaction and are not self-hashed.",
        "anonymous_readback": "PASS",
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    if GITHUB_RECEIPT.is_file():
        previous = json.loads(GITHUB_RECEIPT.read_bytes())
        stable_keys = ("version", "repository", "commit", "tag", "release_url", "core_release_assets", "anonymous_readback")
        same_publication = all(previous.get(key) == receipt.get(key) for key in stable_keys)
        same_content_set = (
            previous.get("repository_zip_readback", {}).get("content_set_sha256")
            == receipt.get("repository_zip_readback", {}).get("content_set_sha256")
        )
        if same_publication and same_content_set:
            receipt = previous
    save_json(GITHUB_RECEIPT, receipt)
    shutil.copyfile(GITHUB_RECEIPT, ARTIFACTS / GITHUB_RECEIPT.name)
    return receipt


def upload_github_runtime_receipt(path: Path) -> dict[str, Any]:
    if contains_sensitive(path.read_bytes(), presentation_page=True):
        raise RuntimeError(f"runtime receipt failed the privacy gate: {path.name}")
    run(["gh", "release", "upload", TAG, str(path), "--repo", FULL_REPOSITORY, "--clobber"])
    release = public_json(f"https://api.github.com/repos/{FULL_REPOSITORY}/releases/tags/{TAG}")
    assets = {row["name"]: row for row in release.get("assets", [])}
    item = assets.get(path.name)
    if not item:
        raise RuntimeError(f"GitHub runtime receipt is not public: {path.name}")
    with tempfile.TemporaryDirectory(prefix="github-receipt-readback-", dir=RECEIPTS) as temp:
        observed_bytes, observed_hash = public_download(item["browser_download_url"], Path(temp) / path.name)
    expected = {"bytes": path.stat().st_size, "sha256": digest_file(path)}
    if {"bytes": observed_bytes, "sha256": observed_hash} != expected:
        raise RuntimeError(f"GitHub runtime receipt readback differs: {path.name}")
    return {"filename": path.name, **expected, "download_url": item["browser_download_url"]}


def zenodo_metadata() -> dict[str, Any]:
    return {
        "title": ZENODO_TITLE,
        "upload_type": "dataset",
        "publication_date": date.today().isoformat(),
        "description": zenodo_description(),
        "creators": [{"name": "Open Interlanguage Project"}],
        "access_right": "open",
        "license": "cc-by-4.0",
        "version": VERSION,
        "keywords": [
            "Inter-Turkic", "Turkic interlanguage", "Open Logic Project", "formal logic",
            "controlled natural language", "multiscript corpus", "Latin script",
            "Cyrillic script", "Arabic script", "linguistic provenance", "reproducible corpus",
        ],
        "related_identifiers": [
            {
                "identifier": "https://github.com/OpenLogicProject/OpenLogic/tree/9620cc73f9c8e0ad003c514a5d3748f29611c4c0",
                "relation": "isDerivedFrom",
                "scheme": "url",
            },
            {"identifier": GITHUB_URL, "relation": "isSupplementedBy", "scheme": "url"},
            {"identifier": GITHUB_RELEASE_URL, "relation": "isSupplementedBy", "scheme": "url"},
        ],
    }


def zenodo_draft_candidates() -> list[dict[str, Any]]:
    query = urllib.parse.quote(f"conceptrecid:{ZENODO_CONCEPT}")
    value = zenodo_request(
        "GET", f"{ZENODO_API}/deposit/depositions?status=draft&all_versions=true&size=100&q={query}"
    )[1]
    if not isinstance(value, list):
        raise RuntimeError("unexpected Zenodo draft-search response")
    return [
        item for item in value
        if not item.get("submitted")
        and str(item.get("conceptrecid") or item.get("metadata", {}).get("conceptrecid")) == str(ZENODO_CONCEPT)
    ]


def reserve_zenodo_version() -> dict[str, Any]:
    if ZENODO_INTENT.is_file():
        intent = json.loads(ZENODO_INTENT.read_bytes())
        if intent.get("version") != VERSION or intent.get("predecessor_record_id") != ZENODO_PREDECESSOR:
            raise RuntimeError("stored Zenodo v2.1 intent has a different release identity")
        return intent
    lineage = validate_public_lineage()
    if lineage["state"] != "predecessor_is_latest":
        raise RuntimeError("Zenodo v2.1 is already public; reserve is not applicable")
    drafts = zenodo_draft_candidates()
    if len(drafts) > 1:
        raise RuntimeError("multiple open drafts exist in the target Zenodo concept lineage")
    if drafts:
        draft = drafts[0]
    else:
        _, original = zenodo_request(
            "POST",
            f"{ZENODO_API}/deposit/depositions/{ZENODO_PREDECESSOR}/actions/newversion",
            expected=(201, 202),
        )
        if not isinstance(original, dict):
            raise RuntimeError("Zenodo new-version action returned no deposition object")
        latest_draft = original.get("links", {}).get("latest_draft")
        if not latest_draft:
            raise RuntimeError("Zenodo new-version action returned no latest_draft link")
        draft = zenodo_json(latest_draft)
    draft_id = int(draft["id"])
    reserved = draft.get("metadata", {}).get("prereserve_doi", {}).get("doi")
    if not reserved:
        draft = zenodo_json(f"{ZENODO_API}/deposit/depositions/{draft_id}")
        reserved = draft.get("metadata", {}).get("prereserve_doi", {}).get("doi")
    if not reserved:
        raise RuntimeError("Zenodo did not reserve the v2.1 DOI")
    intent = {
        "schema_version": "interturkic-olp0722-zenodo-intent-v2",
        "version": VERSION,
        "concept_record_id": ZENODO_CONCEPT,
        "concept_doi": ZENODO_CONCEPT_DOI,
        "predecessor_record_id": ZENODO_PREDECESSOR,
        "predecessor_doi": ZENODO_PREDECESSOR_DOI,
        "draft_id": draft_id,
        "reserved_doi": reserved,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    save_json(ZENODO_INTENT, intent)
    print(json.dumps({"stage": "zenodo_reserved", "draft_id": draft_id, "reserved_doi": reserved}), flush=True)
    return intent


def deposition_files(deposit: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in deposit.get("files", []):
        name = item.get("key") or item.get("filename")
        if name:
            result[str(name)] = item
    return result


def local_zenodo_files(core_assets: dict[str, Path]) -> dict[str, Path]:
    files = dict(INHERITED_KEEP)
    files.update(core_assets)
    artifact_receipt = ARTIFACTS / GITHUB_RECEIPT.name
    if not artifact_receipt.is_file() or digest_file(artifact_receipt) != digest_file(GITHUB_RECEIPT):
        raise RuntimeError("verified GitHub receipt is not staged for Zenodo")
    files[GITHUB_RECEIPT.name] = artifact_receipt
    return files


def prepare_zenodo(core_assets: dict[str, Path]) -> tuple[dict[str, Any], list[str]]:
    intent = reserve_zenodo_version()
    draft_id = int(intent["draft_id"])
    deposit = zenodo_json(f"{ZENODO_API}/deposit/depositions/{draft_id}")
    if deposit.get("submitted"):
        return deposit, list(PDF_ORDER) + sorted(set(local_zenodo_files(core_assets)) - set(PDF_ORDER))
    zenodo_request("PUT", f"{ZENODO_API}/deposit/depositions/{draft_id}", body={"metadata": zenodo_metadata()})
    deposit = zenodo_json(f"{ZENODO_API}/deposit/depositions/{draft_id}")
    bucket = str(deposit.get("links", {}).get("bucket", "")).rstrip("/")
    if not bucket:
        raise RuntimeError("Zenodo v2.1 draft has no file bucket")
    target_files = local_zenodo_files(core_assets)
    current = deposition_files(deposit)
    extras = set(current) - set(target_files)
    if extras:
        raise RuntimeError(f"Zenodo new-version draft has unexpected inherited files: {sorted(extras)}")
    for name, path in target_files.items():
        existing = current.get(name)
        expected = (path.stat().st_size, digest_file(path, "md5"))
        immutable_inherited = name in INHERITED_KEEP or name in PDF_ORDER
        if immutable_inherited and not existing:
            raise RuntimeError(f"Zenodo new-version draft failed to inherit required public bytes: {name}")
        if existing:
            observed = (
                int(existing.get("filesize", existing.get("size", -1))),
                str(existing.get("checksum", "")).lower().removeprefix("md5:"),
            )
            if observed == expected:
                continue
            if immutable_inherited:
                raise RuntimeError(f"Zenodo inherited immutable bytes differ: {name}")
            file_id = existing.get("id")
            if not file_id:
                raise RuntimeError(f"changed Zenodo file has no deletion identity: {name}")
            zenodo_request(
                "DELETE", f"{ZENODO_API}/deposit/depositions/{draft_id}/files/{file_id}", expected=(204,)
            )
        upload_url = bucket + "/" + urllib.parse.quote(name, safe="")
        with path.open("rb") as handle:
            zenodo_request(
                "PUT", upload_url, raw_stream=handle, content_length=path.stat().st_size,
                expected=(200, 201), timeout=1800,
            )
        deposit = zenodo_json(f"{ZENODO_API}/deposit/depositions/{draft_id}")
        current = deposition_files(deposit)
        item = current.get(name)
        if not item:
            raise RuntimeError(f"Zenodo upload is not visible: {name}")
        observed = (
            int(item.get("filesize", item.get("size", -1))),
            str(item.get("checksum", "")).lower().removeprefix("md5:"),
        )
        if observed != expected:
            raise RuntimeError(f"Zenodo draft upload differs: {name}")
        print(json.dumps({"stage": "zenodo_uploaded", "name": name, "bytes": expected[0]}), flush=True)
    deposit = zenodo_json(f"{ZENODO_API}/deposit/depositions/{draft_id}")
    current = deposition_files(deposit)
    if set(current) != set(target_files):
        raise RuntimeError("Zenodo v2.1 draft inventory differs from the intended inventory")
    order = list(PDF_ORDER) + sorted(set(target_files) - set(PDF_ORDER))
    sort_payload = [{"id": current[name]["id"]} for name in order]
    _, sorted_files = zenodo_request(
        "PUT", f"{ZENODO_API}/deposit/depositions/{draft_id}/files", body=sort_payload
    )
    if not isinstance(sorted_files, list):
        raise RuntimeError("Zenodo file-sort endpoint returned no ordered list")
    observed_order = [str(item.get("filename") or item.get("key")) for item in sorted_files]
    if observed_order != order:
        raise RuntimeError(f"Zenodo draft file order differs after sort: {observed_order}")
    receipt = {
        "schema_version": "interturkic-olp0722-zenodo-preparation-receipt-v2",
        "version": VERSION,
        "draft_id": draft_id,
        "reserved_doi": intent["reserved_doi"],
        "file_order": order,
        "default_preview": PDF_ORDER[0],
        "metadata_title": ZENODO_TITLE,
        "files": [
            {"filename": name, "bytes": target_files[name].stat().st_size, "sha256": digest_file(target_files[name])}
            for name in order
        ],
        "prepared_at": datetime.now(timezone.utc).isoformat(),
    }
    save_json(ZENODO_PREPARATION_RECEIPT, receipt)
    print(json.dumps({"stage": "zenodo_prepared", "draft_id": draft_id, "default_preview": PDF_ORDER[0]}), flush=True)
    return deposit, order


def verify_zenodo_public(record_id: int, doi: str, files: dict[str, Path], order: list[str]) -> dict[str, Any]:
    deadline = time.time() + 240
    record: dict[str, Any] | None = None
    while time.time() < deadline:
        try:
            candidate = public_json(f"{ZENODO_API}/records/{record_id}")
            if candidate.get("doi") == doi:
                record = candidate
                break
        except Exception:
            pass
        time.sleep(3)
    if record is None:
        raise RuntimeError("published Zenodo v2.1 record did not become anonymously readable")
    metadata = record.get("metadata", {})
    if record.get("conceptdoi") != ZENODO_CONCEPT_DOI or metadata.get("access_right") != "open":
        raise RuntimeError("published Zenodo concept/access state differs")
    if metadata.get("version") != VERSION or metadata.get("title") != ZENODO_TITLE:
        raise RuntimeError("published Zenodo bilingual metadata differs")
    public_files = record.get("files", [])
    observed_order = [str(item.get("key") or item.get("filename")) for item in public_files]
    if observed_order != order or observed_order[:3] != list(PDF_ORDER):
        raise RuntimeError(f"public Zenodo order does not front Latn/Cyrl/Arab: {observed_order}")
    observed = {str(item.get("key") or item.get("filename")): item for item in public_files}
    if set(observed) != set(files):
        raise RuntimeError("public Zenodo file inventory differs")

    page_raw, _, _ = public_request(f"https://zenodo.org/records/{record_id}")
    if any(name.encode("utf-8") not in page_raw for name in PDF_ORDER):
        raise RuntimeError("anonymous Zenodo record page does not expose all three reader PDFs")
    thumbnail_links = json.dumps(record.get("links", {}).get("thumbnails", {}), ensure_ascii=False)
    if PDF_ORDER[0] not in urllib.parse.unquote(thumbnail_links):
        raise RuntimeError("public Zenodo preview thumbnails are not anchored to the Latin PDF")
    rows = []
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    for name in order:
        path = files[name]
        item = observed[name]
        url = item.get("links", {}).get("self")
        if not url:
            raise RuntimeError(f"public Zenodo download URL absent: {name}")
        with tempfile.TemporaryDirectory(prefix="zenodo-readback-", dir=RECEIPTS) as temp:
            got_bytes, got_hash = public_download(url, Path(temp) / name)
        expected = {"bytes": path.stat().st_size, "sha256": digest_file(path)}
        if {"bytes": got_bytes, "sha256": got_hash} != expected:
            raise RuntimeError(f"anonymous Zenodo file readback differs: {name}")
        rows.append({"filename": name, **expected, "download_url": url})
        print(json.dumps({"stage": "zenodo_readback", "name": name, **expected}), flush=True)
    receipt = {
        "schema_version": "interturkic-olp0722-zenodo-publication-receipt-v2",
        "version": VERSION,
        "record_id": record_id,
        "version_doi": doi,
        "concept_record_id": ZENODO_CONCEPT,
        "concept_doi": ZENODO_CONCEPT_DOI,
        "record_url": f"https://zenodo.org/records/{record_id}",
        "access": "open",
        "file_order": order,
        "default_preview": PDF_ORDER[0],
        "files": rows,
        "anonymous_record_page": "PASS",
        "anonymous_readback": "PASS",
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    save_json(ZENODO_RECEIPT, receipt)
    return receipt


def publish_zenodo(core_assets: dict[str, Path]) -> dict[str, Any]:
    lineage = validate_public_lineage()
    if lineage["state"] == "v2.1_is_already_public":
        latest = lineage["latest"]
        files = local_zenodo_files(core_assets)
        order = list(PDF_ORDER) + sorted(set(files) - set(PDF_ORDER))
        return verify_zenodo_public(int(latest["id"]), str(latest["doi"]), files, order)
    intent = reserve_zenodo_version()
    deposit, order = prepare_zenodo(core_assets)
    draft_id = int(intent["draft_id"])
    if not deposit.get("submitted"):
        _, result = zenodo_request(
            "POST", f"{ZENODO_API}/deposit/depositions/{draft_id}/actions/publish", expected=(201, 202)
        )
        if not isinstance(result, dict):
            result = zenodo_json(f"{ZENODO_API}/deposit/depositions/{draft_id}")
        deposit = result
    record_id = int(deposit.get("record_id") or deposit.get("id") or draft_id)
    doi = str(deposit.get("doi") or deposit.get("metadata", {}).get("doi") or intent["reserved_doi"])
    files = local_zenodo_files(core_assets)
    return verify_zenodo_public(record_id, doi, files, order)


def publish_all() -> dict[str, Any]:
    preflight_receipt, manifest_assets = preflight(deep_scan=True)
    core_assets = github_release_assets(manifest_assets)
    commit = commit_and_push_repository()
    ensure_github_release(commit, core_assets)
    github = verify_github_public(commit, core_assets)
    github_runtime = upload_github_runtime_receipt(GITHUB_RECEIPT)
    zenodo = publish_zenodo(core_assets)
    zenodo_runtime = upload_github_runtime_receipt(ZENODO_RECEIPT)
    final = {
        "schema_version": "interturkic-olp0722-publication-receipt-v2",
        "version": VERSION,
        "github": {
            "repository": github["repository"],
            "commit": github["commit"],
            "release_url": github["release_url"],
            "publication_receipt": github_runtime,
        },
        "zenodo": {
            "concept_doi": zenodo["concept_doi"],
            "version_doi": zenodo["version_doi"],
            "record_url": zenodo["record_url"],
            "publication_receipt_on_github": zenodo_runtime,
        },
        "pdf_order": list(PDF_ORDER),
        "default_preview": PDF_ORDER[0],
        "preflight": preflight_receipt,
        "public_access": "PASS",
        "anonymous_byte_readback": "PASS",
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    save_json(PUBLICATION_RECEIPT, final)
    final_public = upload_github_runtime_receipt(PUBLICATION_RECEIPT)
    final["publication_receipt_on_github"] = final_public
    print(json.dumps({"stage": "published_and_verified", **final}, ensure_ascii=False, indent=2), flush=True)
    return final


def status() -> dict[str, Any]:
    return {
        "version": VERSION,
        "github_receipt": json.loads(GITHUB_RECEIPT.read_bytes()) if GITHUB_RECEIPT.is_file() else None,
        "zenodo_intent": json.loads(ZENODO_INTENT.read_bytes()) if ZENODO_INTENT.is_file() else None,
        "zenodo_receipt": json.loads(ZENODO_RECEIPT.read_bytes()) if ZENODO_RECEIPT.is_file() else None,
        "publication_receipt": json.loads(PUBLICATION_RECEIPT.read_bytes()) if PUBLICATION_RECEIPT.is_file() else None,
    }


def main() -> int:
    global ZENODO_TOKEN_FILE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--token-file", type=Path,
        help="read the Zenodo credential from this runtime-only file (never persisted or printed)",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true", help="run all local/public read-only release gates")
    mode.add_argument("--publish", action="store_true", help="publish GitHub then the Zenodo successor and verify both")
    mode.add_argument("--status", action="store_true", help="show sanitized v2.1 release receipts")
    args = parser.parse_args()
    ZENODO_TOKEN_FILE = args.token_file
    try:
        if args.preflight:
            result = preflight(deep_scan=True)[0]
        elif args.publish:
            result = publish_all()
        else:
            result = status()
    except Exception as error:
        print(json.dumps({"stage": "failed", "error": safe_error_text(str(error))}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
