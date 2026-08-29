#!/usr/bin/env python3
"""Emit a privacy-safe projection of the bound global canon bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sanitize_text(text: str, project_root: Path) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}

    def replace(label: str, pattern: str, replacement: str, value: str) -> str:
        updated, count = re.subn(pattern, replacement, value, flags=re.IGNORECASE)
        if count:
            counts[label] = counts.get(label, 0) + count
        return updated

    project_pattern = re.escape(str(project_root.resolve()).replace("\\", "/")).replace("/", r"[/\\]+")
    text = replace("project_root", project_pattern, "<PROJECT_ROOT>", text)
    user_home = os.environ.get("USERPROFILE", "")
    if user_home:
        home_pattern = re.escape(user_home.replace("\\", "/")).replace("/", r"[/\\]+")
        text = replace("user_home", home_pattern, "<USER_HOME>", text)
    text = replace("windows_user_path", r"[A-Za-z]:[/\\]+Users[/\\]+[^/\\\s\"']+", "<USER_HOME>", text)
    username = os.environ.get("USERNAME", "").strip()
    if username and len(username) >= 3:
        text = replace("local_username", re.escape(username), "<USER>", text)
    return text.replace("\\", "/"), counts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--repo-root", type=Path)
    args = parser.parse_args()
    repo_root = (args.repo_root or Path(__file__).resolve().parents[1]).resolve()
    project_root = (args.project_root or repo_root.parents[3]).resolve()
    source = project_root / "01_authority" / "language_canons" / "global_publications" / "turkic-global-canon-20260822-v3" / "GLOBAL_PUBLICATION_BUNDLE.json"
    destination = repo_root / "provenance" / "canon" / "turkic-global-canon-20260822-v3" / "GLOBAL_PUBLICATION_BUNDLE.public.json"

    source_bytes = source.read_bytes()
    source_text = source_bytes.decode("utf-8")
    sanitized_text, counts = sanitize_text(source_text, project_root)
    sanitized_bundle = json.loads(sanitized_text)
    wrapper = {
        "schema_version": "turkic-global-canon-public-projection-v1",
        "authority_boundary": "This file is a privacy-safe projection for public inspection. The exact immutable canonical byte identity remains the source SHA-256 below and the committed global pointer; this projection is not a replacement authority bundle.",
        "canonical_source_identity": {
            "publication_id": "turkic-global-canon-20260822-v3",
            "bytes": len(source_bytes),
            "sha256": digest(source_bytes),
        },
        "sanitization": {
            "private_machine_locators_replaced": counts,
            "semantic_and_evidence_fields_removed": 0,
            "credential_values_present": False,
        },
        "bundle": sanitized_bundle,
    }
    output = (json.dumps(wrapper, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    unsafe_patterns = (
        rb"(?i)[A-Za-z]:[/\\]+Users[/\\]+",
        rb"(?i)\.codex[/\\]attachments",
        rb"(?i)Authorization\s*[:=]\s*(?:Bearer|token)\s+[A-Za-z0-9._~+/=-]{12,}",
    )
    for pattern in unsafe_patterns:
        if re.search(pattern, output):
            raise ValueError(f"unsafe public canon projection: {pattern!r}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(output)
    print(json.dumps({"result": "PASS", "source_sha256": digest(source_bytes), "public_bytes": len(output), "public_sha256": digest(output), "redactions": counts}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
