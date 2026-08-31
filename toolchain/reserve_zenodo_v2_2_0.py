#!/usr/bin/env python3
"""Reserve and verify the Zenodo v2.2.0 successor without publishing it."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
RELEASE_ROOT = SCRIPT_DIR.parent
RECEIPT_DIR = RELEASE_ROOT / "publication_receipts" / "v2.2.0"
RECEIPT = RECEIPT_DIR / "ZENODO_RESERVATION_RECEIPT.json"
INTENT = RECEIPT_DIR / "ZENODO_INTENT.json"

API = "https://zenodo.org/api"
VERSION = "2.2.0"
CONCEPT_RECORD_ID = 22104592
CONCEPT_DOI = "10.5281/zenodo.22104592"
PREDECESSOR_RECORD_ID = 22165409
PREDECESSOR_DOI = "10.5281/zenodo.22165409"

_TOKEN: str | None = None
_TOKEN_FILE: Path | None = None


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def pretty(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def credential() -> str:
    global _TOKEN
    if _TOKEN is not None:
        return _TOKEN
    environment_value = os.environ.get("ZENODO_TOKEN", "").strip()
    if environment_value:
        candidates = [environment_value]
    elif _TOKEN_FILE is not None:
        raw = _TOKEN_FILE.read_text(encoding="utf-8")
        candidates = sorted(set(match.group(0) for match in re.finditer(r"[A-Za-z0-9_-]{40,}", raw)))
    else:
        raise RuntimeError("Zenodo credential is absent")
    if len(candidates) != 1 or re.fullmatch(r"[A-Za-z0-9_-]{40,}", candidates[0]) is None:
        raise RuntimeError("Zenodo credential selection is not unique")
    _TOKEN = candidates[0]
    return _TOKEN


def request(
    method: str,
    url: str,
    *,
    body: Any | None = None,
    auth: bool = True,
    expected: tuple[int, ...] = (200,),
) -> Any:
    headers = {"User-Agent": "Codex-InterTurkic-OLP0722-v2.2-reservation"}
    if auth:
        headers["Authorization"] = f"Bearer {credential()}"
    data = None
    if body is not None:
        data = canonical(body)
        headers["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, data=data, headers=headers, method=method), timeout=120
        ) as response:
            status = response.status
            payload = response.read()
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:2000]
        raise RuntimeError(f"Zenodo {method} HTTP {error.code}: {detail}") from None
    if status not in expected:
        raise RuntimeError(f"Zenodo {method} returned HTTP {status}, expected {expected}")
    if not payload:
        return None
    return json.loads(payload) if "json" in content_type else payload


def public_record(record_id: int) -> dict[str, Any]:
    value = request("GET", f"{API}/records/{record_id}", auth=False)
    if not isinstance(value, dict):
        raise RuntimeError("Zenodo public-record endpoint returned no JSON object")
    return value


def deposition(url_or_id: str | int) -> dict[str, Any]:
    url = str(url_or_id) if str(url_or_id).startswith("https://") else f"{API}/deposit/depositions/{url_or_id}"
    value = request("GET", url)
    if not isinstance(value, dict):
        raise RuntimeError("Zenodo deposition endpoint returned no JSON object")
    return value


def concept_id(value: dict[str, Any]) -> str:
    return str(value.get("conceptrecid") or value.get("metadata", {}).get("conceptrecid") or "")


def draft_candidates() -> list[dict[str, Any]]:
    query = urllib.parse.quote(f"conceptrecid:{CONCEPT_RECORD_ID}")
    value = request(
        "GET",
        f"{API}/deposit/depositions?status=draft&all_versions=true&size=100&q={query}",
    )
    if not isinstance(value, list):
        raise RuntimeError("Zenodo draft search returned no JSON list")
    return [
        item
        for item in value
        if not item.get("submitted") and concept_id(item) == str(CONCEPT_RECORD_ID)
    ]


def validate_public_predecessor() -> dict[str, Any]:
    record = public_record(PREDECESSOR_RECORD_ID)
    metadata = record.get("metadata", {})
    observed = {
        "record_id": int(record.get("id", -1)),
        "doi": str(record.get("doi", "")),
        "concept_doi": str(record.get("conceptdoi", "")),
        "version": str(metadata.get("version", "")),
        "access_right": str(metadata.get("access_right", "")),
    }
    expected = {
        "record_id": PREDECESSOR_RECORD_ID,
        "doi": PREDECESSOR_DOI,
        "concept_doi": CONCEPT_DOI,
        "version": "2.1.0",
        "access_right": "open",
    }
    if observed != expected:
        raise RuntimeError(f"public predecessor identity differs: {observed}")
    return observed


def reserve() -> dict[str, Any]:
    predecessor = validate_public_predecessor()
    drafts = draft_candidates()
    if len(drafts) > 1:
        raise RuntimeError("multiple open drafts exist in the target Zenodo concept lineage")
    created_from_predecessor = False
    if drafts:
        draft = deposition(int(drafts[0]["id"]))
    else:
        created = request(
            "POST",
            f"{API}/deposit/depositions/{PREDECESSOR_RECORD_ID}/actions/newversion",
            expected=(201, 202),
        )
        if not isinstance(created, dict):
            raise RuntimeError("Zenodo new-version action returned no deposition object")
        latest_draft = created.get("links", {}).get("latest_draft")
        draft = deposition(latest_draft) if latest_draft else deposition(int(created["id"]))
        created_from_predecessor = True

    draft_id = int(draft.get("id", -1))
    draft_concept = concept_id(draft)
    submitted = bool(draft.get("submitted"))
    reserved_doi = str(draft.get("metadata", {}).get("prereserve_doi", {}).get("doi") or "")
    if draft_id <= 0 or draft_concept != str(CONCEPT_RECORD_ID) or submitted:
        raise RuntimeError("reserved deposition is not an open draft in the target concept lineage")
    if not reserved_doi:
        raise RuntimeError("Zenodo did not return a pre-reserved DOI")
    expected_reserved_doi = f"10.5281/zenodo.{draft_id}"
    if reserved_doi != expected_reserved_doi:
        raise RuntimeError("pre-reserved DOI does not match the draft record identity")

    now = datetime.now(timezone.utc).isoformat()
    receipt = {
        "schema_version": "interturkic-olp0722-zenodo-reservation-receipt-v1",
        "version": VERSION,
        "state": "DRAFT_RESERVED_NOT_PUBLISHED",
        "concept_record_id": CONCEPT_RECORD_ID,
        "concept_doi": CONCEPT_DOI,
        "predecessor_record_id": PREDECESSOR_RECORD_ID,
        "predecessor_doi": PREDECESSOR_DOI,
        "draft_id": draft_id,
        "reserved_doi": reserved_doi,
        "draft_concept_record_id": int(draft_concept),
        "draft_submitted": submitted,
        "created_from_named_predecessor_in_this_run": created_from_predecessor,
        "public_predecessor": predecessor,
        "lineage_verification": "PASS",
        "credential_material_persisted": False,
        "verified_at": now,
    }
    intent = {
        "schema_version": "interturkic-olp0722-zenodo-intent-v3",
        "version": VERSION,
        "concept_record_id": CONCEPT_RECORD_ID,
        "concept_doi": CONCEPT_DOI,
        "predecessor_record_id": PREDECESSOR_RECORD_ID,
        "predecessor_doi": PREDECESSOR_DOI,
        "draft_id": draft_id,
        "reserved_doi": reserved_doi,
        "created_at": now,
    }
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT.write_bytes(pretty(receipt))
    INTENT.write_bytes(pretty(intent))
    return receipt


def safe_error_text(error: BaseException) -> str:
    value = str(error)
    if _TOKEN_FILE is not None:
        value = value.replace(str(_TOKEN_FILE), "<token-file>")
    if _TOKEN:
        value = value.replace(_TOKEN, "<redacted>")
    return value[:2000]


def main() -> int:
    global _TOKEN_FILE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path)
    args = parser.parse_args()
    _TOKEN_FILE = args.token_file
    try:
        receipt = reserve()
    except Exception as error:
        print(json.dumps({"stage": "failed", "error": safe_error_text(error)}), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "stage": "reserved_and_verified",
                "draft_id": receipt["draft_id"],
                "reserved_doi": receipt["reserved_doi"],
                "concept_doi": receipt["concept_doi"],
                "receipt": str(RECEIPT),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
