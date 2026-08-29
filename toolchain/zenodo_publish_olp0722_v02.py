#!/usr/bin/env python3
"""Create, publish, and anonymously verify the additive OLP-0722 Zenodo version."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
ARTIFACTS = HERE / "artifacts"
RECEIPTS = HERE / "publication_receipts"
INTENT = RECEIPTS / "ZENODO_INTENT.json"
FINAL = RECEIPTS / "ZENODO_PUBLICATION_RECEIPT.json"
TOKEN_FILE: Path | None = None
API = "https://zenodo.org/api"
PREDECESSOR = 22104593
CONCEPT = 22104592
CONCEPT_DOI = "10.5281/zenodo.22104592"
GITHUB = "https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic"
NEW_NAMES = (
    "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip",
    "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
    "PUBLICATION_ASSET_MANIFEST.json",
    "SHA256SUMS",
    "GITHUB_PUBLICATION_RECEIPT.json",
)
INHERITED = {
    "CANON-FIRST-CORPUS-DERIVATION-V01.zip": PROJECT / "05_interlanguage" / "releases" / "canon_first_corpus_v01" / "CANON-FIRST-CORPUS-DERIVATION-V01.zip",
    "RELEASE_RECEIPT.json": PROJECT / "05_interlanguage" / "releases" / "canon_first_corpus_v01" / "RELEASE_RECEIPT.json",
}

DESCRIPTION = f"""<p><strong>Open first:</strong> the Latin, Cyrillic, or Arabic reader PDF in the files panel. Each PDF covers OLP-0001 through OLP-0722, has clickable contents and outlines, embeds selectable text and fonts, and separates the 642 reader-reachable records from the 80 retained closure records.</p>
<p>This is a controlled constructed <strong>Inter-Turkic</strong> edition, not Turkish and not an edition of any one named language. Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur are equal service canons. Turkish is witness-only and is never pivot, default, weight, or tie-break. Latin, Cyrillic, and Arabic are synchronized script profiles of one linguistic surface. V03 applies the canon-selected lexeme and morpheme target forms where unambiguous, then an exhaustive documented residual projection; the Cyrillic and Arabic prose contain no accidental Latin-script residue, while formulas remain exact LTR islands.</p>
<p>Frozen English Open Logic bytes at commit <code>9620cc73f9c8e0ad003c514a5d3748f29611c4c0</code> are the sole semantic authority. The source/provenance archive includes 722 semantic records, all readable surfaces, controlled-register tables, linguistic motivations and alternatives, six-canon basis notes, exact source-closure bindings, manifests, hashes, and deterministic builders. A separate comprehensive decision-provenance archive includes the canonical large per-choice ledgers, occurrence links, canon-closure overlays, source-search receipts, schemas, builders, and validators.</p>
<p>This additive version preserves the V01 corpus archive and receipt while correcting the earlier 642-record cutoff and adding the reader-facing PDFs. Public source repository: <a href=\"{GITHUB}\">{GITHUB}</a>.</p>
<p>Adapted from the Open Logic Project under CC BY 4.0. This adaptation does not imply endorsement by the original project.</p>"""

METADATA = {
    "title": "Canon-First Inter-Turkic Open Logic: Complete 722-Record Reader Edition",
    "upload_type": "dataset",
    "publication_date": "2026-08-29",
    "description": DESCRIPTION,
    "creators": [{"name": "Open Interlanguage Project"}],
    "access_right": "open",
    "license": "cc-by-4.0",
    "version": "2.0.0",
    "keywords": [
        "Inter-Turkic", "Turkic interlanguage", "Open Logic Project", "formal logic",
        "controlled natural language", "multiscript corpus", "Latin script",
        "Cyrillic script", "Arabic script", "reproducible corpus",
    ],
    "related_identifiers": [
        {
            "identifier": "https://github.com/OpenLogicProject/OpenLogic/tree/9620cc73f9c8e0ad003c514a5d3748f29611c4c0",
            "relation": "isDerivedFrom",
            "scheme": "url",
        },
        {"identifier": GITHUB, "relation": "isSupplementedBy", "scheme": "url"},
    ],
}

_TOKEN: str | None = None


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def pretty(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def token() -> str:
    global _TOKEN
    if _TOKEN is None:
        environment_value = os.environ.get("ZENODO_TOKEN", "").strip()
        if environment_value:
            candidates = [environment_value]
        elif TOKEN_FILE is not None:
            text = TOKEN_FILE.read_text(encoding="utf-8")
            candidates = sorted(set(match.group(0) for match in re.finditer(r"[A-Za-z0-9_-]{40,}", text)))
        else:
            raise RuntimeError("Zenodo credential is absent; use ZENODO_TOKEN or --token-file")
        if len(candidates) != 1 or re.fullmatch(r"[A-Za-z0-9_-]{40,}", candidates[0]) is None:
            raise RuntimeError("Zenodo credential selection is not unique")
        _TOKEN = candidates[0]
    return _TOKEN


def request(method: str, url: str, *, body: Any | None = None, raw: bytes | None = None, auth: bool = True, expected: tuple[int, ...] = (200,), timeout: int = 600) -> tuple[int, Any]:
    headers = {"User-Agent": "Codex-InterTurkic-OLP0722-v02"}
    if auth:
        headers["Authorization"] = f"Bearer {token()}"
    if body is not None and raw is not None:
        raise RuntimeError("HTTP request has both JSON and raw body")
    data = None
    if body is not None:
        data = canonical(body)
        headers["Content-Type"] = "application/json"
    elif raw is not None:
        data = raw
        headers["Content-Type"] = "application/octet-stream"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=timeout) as response:
            payload = response.read()
            status = response.status
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:3000]
        raise RuntimeError(f"Zenodo {method} HTTP {error.code}: {detail}") from None
    if status not in expected:
        raise RuntimeError(f"Zenodo {method} returned HTTP {status}, expected {expected}")
    if not payload:
        return status, None
    return status, json.loads(payload) if "json" in content_type else payload


def upload_file(url: str, path: Path, expected: tuple[int, ...] = (200, 201)) -> None:
    """Upload one large asset without materializing it in memory."""
    headers = {
        "User-Agent": "Codex-InterTurkic-OLP0722-v02",
        "Authorization": f"Bearer {token()}",
        "Content-Type": "application/octet-stream",
        "Content-Length": str(path.stat().st_size),
    }
    try:
        with path.open("rb") as handle, urllib.request.urlopen(
            urllib.request.Request(url, data=handle, headers=headers, method="PUT"), timeout=1800
        ) as response:
            status = response.status
            response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:3000]
        raise RuntimeError(f"Zenodo PUT HTTP {error.code}: {detail}") from None
    if status not in expected:
        raise RuntimeError(f"Zenodo PUT returned HTTP {status}, expected {expected}")


def anonymous_download(url: str, target: Path) -> tuple[int, str]:
    """Stream one public Zenodo file to disk and hash it during readback."""
    headers = {"User-Agent": "Codex-InterTurkic-OLP0722-v02-public-readback"}
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=1800) as response, target.open("wb") as handle:
            while True:
                chunk = response.read(8 * 1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:3000]
        raise RuntimeError(f"anonymous Zenodo GET HTTP {error.code}: {detail}") from None
    return size, digest.hexdigest()


def json_get(url: str, auth: bool = True) -> dict[str, Any]:
    value = request("GET", url, auth=auth)[1]
    if not isinstance(value, dict):
        raise RuntimeError("expected Zenodo JSON object")
    return value


def save(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pretty(value))


def draft_candidates() -> list[dict[str, Any]]:
    query = urllib.parse.quote(f"conceptrecid:{CONCEPT}")
    value = request("GET", f"{API}/deposit/depositions?status=draft&all_versions=true&size=100&q={query}")[1]
    if not isinstance(value, list):
        raise RuntimeError("unexpected Zenodo draft search response")
    return [
        item for item in value
        if not item.get("submitted")
        and str(item.get("conceptrecid") or item.get("metadata", {}).get("conceptrecid")) == str(CONCEPT)
    ]


def reserve() -> dict[str, Any]:
    if INTENT.exists():
        intent = json.loads(INTENT.read_bytes())
        return intent
    drafts = draft_candidates()
    if len(drafts) > 1:
        raise RuntimeError("multiple open drafts in the target Zenodo concept lineage")
    if drafts:
        draft = drafts[0]
    else:
        _, value = request("POST", f"{API}/deposit/depositions/{PREDECESSOR}/actions/newversion", expected=(201, 202))
        if not isinstance(value, dict):
            raise RuntimeError("new-version action returned no deposition")
        latest = value.get("links", {}).get("latest_draft")
        draft = json_get(latest) if latest else value
    draft_id = int(draft["id"])
    reserved = draft.get("metadata", {}).get("prereserve_doi", {}).get("doi")
    if not reserved:
        refreshed = json_get(f"{API}/deposit/depositions/{draft_id}")
        reserved = refreshed.get("metadata", {}).get("prereserve_doi", {}).get("doi")
    if not reserved:
        raise RuntimeError("Zenodo did not reserve a DOI for the new version")
    intent = {
        "schema_version": "interturkic-olp0722-zenodo-intent-v1",
        "concept_record_id": CONCEPT,
        "concept_doi": CONCEPT_DOI,
        "predecessor_record_id": PREDECESSOR,
        "draft_id": draft_id,
        "reserved_doi": reserved,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    save(INTENT, intent)
    print(json.dumps({"stage": "reserved", "draft_id": draft_id, "doi": reserved}), flush=True)
    return intent


def local_files() -> dict[str, Path]:
    files = dict(INHERITED)
    for name in NEW_NAMES:
        files[name] = ARTIFACTS / name
    for name, path in files.items():
        if not path.is_file():
            raise RuntimeError(f"publication file missing: {name}")
    return files


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def deposit_files(deposit: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result = {}
    for item in deposit.get("files", []):
        name = item.get("key", item.get("filename"))
        if name:
            result[str(name)] = item
    return result


def prepare() -> dict[str, Any]:
    intent = reserve()
    draft_id = intent["draft_id"]
    deposit = json_get(f"{API}/deposit/depositions/{draft_id}")
    if deposit.get("submitted"):
        return deposit
    request("PUT", f"{API}/deposit/depositions/{draft_id}", body={"metadata": METADATA})
    deposit = json_get(f"{API}/deposit/depositions/{draft_id}")
    current = deposit_files(deposit)
    bucket = str(deposit.get("links", {}).get("bucket", "")).rstrip("/")
    if not bucket:
        raise RuntimeError("Zenodo draft has no upload bucket")
    files = local_files()
    # New-version drafts inherit V01 files. Verify them and add only new assets.
    for name, path in files.items():
        existing = current.get(name)
        if existing:
            checksum = str(existing.get("checksum", "")).lower().removeprefix("md5:")
            size = int(existing.get("filesize", existing.get("size", -1)))
            if (size, checksum) != (path.stat().st_size, md5(path)):
                raise RuntimeError(f"Zenodo draft file differs from intended bytes: {name}")
            continue
        if name in INHERITED:
            raise RuntimeError(f"new-version draft did not preserve inherited file: {name}")
        upload = bucket + "/" + urllib.parse.quote(name, safe="")
        upload_file(upload, path)
        deposit = json_get(f"{API}/deposit/depositions/{draft_id}")
        current = deposit_files(deposit)
        observed = current.get(name)
        if not observed:
            raise RuntimeError(f"Zenodo upload not visible: {name}")
        checksum = str(observed.get("checksum", "")).lower().removeprefix("md5:")
        size = int(observed.get("filesize", observed.get("size", -1)))
        if (size, checksum) != (path.stat().st_size, md5(path)):
            raise RuntimeError(f"Zenodo upload mismatch: {name}")
        print(json.dumps({"stage": "uploaded", "name": name, "bytes": size}), flush=True)
    deposit = json_get(f"{API}/deposit/depositions/{draft_id}")
    if set(deposit_files(deposit)) != set(files):
        raise RuntimeError(f"Zenodo draft inventory differs: {sorted(deposit_files(deposit))}")
    print(json.dumps({"stage": "prepared", "draft_id": draft_id, "files": len(files)}), flush=True)
    return deposit


def verify_public(record_id: int, doi: str) -> dict[str, Any]:
    files = local_files()
    deadline = time.time() + 180
    record: dict[str, Any] | None = None
    while time.time() < deadline:
        try:
            candidate = json_get(f"{API}/records/{record_id}", auth=False)
            if candidate.get("doi") == doi:
                record = candidate
                break
        except Exception:
            pass
        time.sleep(3)
    if record is None:
        raise RuntimeError("published Zenodo record did not become anonymously readable")
    if record.get("conceptdoi") != CONCEPT_DOI or record.get("metadata", {}).get("access_right") != "open":
        raise RuntimeError("public concept/access state differs")
    observed = {item["key"]: item for item in record.get("files", [])}
    if set(observed) != set(files):
        raise RuntimeError("public Zenodo file inventory differs")
    rows = []
    for name, path in sorted(files.items()):
        url = observed[name].get("links", {}).get("self")
        if not url:
            raise RuntimeError(f"public download URL absent: {name}")
        expected_sha = sha256(path)
        target = RECEIPTS / f".readback-{name}"
        try:
            observed_bytes, observed_sha = anonymous_download(url, target)
        finally:
            if target.exists():
                target.unlink()
        if (observed_bytes, observed_sha) != (path.stat().st_size, expected_sha):
            raise RuntimeError(f"public byte readback mismatch: {name}")
        rows.append({"filename": name, "bytes": observed_bytes, "sha256": expected_sha, "download_url": url})
        print(json.dumps({"stage": "public_readback", "name": name, "bytes": observed_bytes, "sha256": expected_sha}), flush=True)
    receipt = {
        "schema_version": "interturkic-olp0722-zenodo-publication-receipt-v1",
        "record_id": record_id,
        "version_doi": doi,
        "concept_record_id": CONCEPT,
        "concept_doi": CONCEPT_DOI,
        "record_url": f"https://zenodo.org/records/{record_id}",
        "access": "open",
        "anonymous_readback": "PASS",
        "files": rows,
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    save(FINAL, receipt)
    return receipt


def publish() -> dict[str, Any]:
    intent = reserve()
    deposit = prepare()
    draft_id = intent["draft_id"]
    if not deposit.get("submitted"):
        _, deposit = request("POST", f"{API}/deposit/depositions/{draft_id}/actions/publish", expected=(201, 202))
        if not isinstance(deposit, dict):
            deposit = json_get(f"{API}/deposit/depositions/{draft_id}")
    record_id = int(deposit.get("record_id") or deposit.get("id") or draft_id)
    doi = deposit.get("doi") or deposit.get("metadata", {}).get("doi") or intent["reserved_doi"]
    receipt = verify_public(record_id, doi)
    print(json.dumps({"stage": "published_and_verified", "record_id": record_id, "doi": doi}), flush=True)
    return receipt


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def status() -> dict[str, Any]:
    return {
        "intent": json.loads(INTENT.read_bytes()) if INTENT.exists() else None,
        "final": json.loads(FINAL.read_bytes()) if FINAL.exists() else None,
        "artifacts_ready": all((ARTIFACTS / name).is_file() for name in NEW_NAMES),
    }


def main() -> int:
    global TOKEN_FILE
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--token-file", type=Path,
        help="read the Zenodo credential from this runtime-only file (never persisted or printed)",
    )
    parser.add_argument("mode", choices=("reserve", "prepare", "publish", "status"))
    args = parser.parse_args()
    TOKEN_FILE = args.token_file
    try:
        value = reserve() if args.mode == "reserve" else prepare() if args.mode == "prepare" else publish() if args.mode == "publish" else status()
    except Exception as error:
        message = str(error)
        if TOKEN_FILE is not None:
            message = message.replace(str(TOKEN_FILE), "<token-file>")
        if _TOKEN:
            message = message.replace(_TOKEN, "<redacted>")
        print(json.dumps({"stage": "failed", "error": message[:2000]}), file=sys.stderr)
        return 1
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
