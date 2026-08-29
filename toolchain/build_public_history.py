#!/usr/bin/env python3
"""Build the public, privacy-scrubbed production history for the OLP edition.

The source logbooks remain untouched.  This tool copies only an explicit,
edition-relevant allow-list, removes private machine and transcript locators,
and writes a hash inventory plus a sanitization receipt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path


TEXT_FILES = (
    "00_control/TURKIC_CANON_FIRST_REBUILD_CURSOR.json",
    "00_control/TURKIC_CANON_FIRST_REBUILD_LOGBOOK.jsonl",
    "00_control/CURSOR.json",
    "00_control/DECISIONS.jsonl",
    "00_control/INTERLINGUISTIC_NOTEBOOK.md",
    "00_control/LOGBOOK.md",
    "00_control/SEMANTIC_CONFORMANCE_AUDIT_20260816.md",
    "00_control/TODO.tsv",
    "00_control/WORKFLOW.md",
    "00_control/ADVERSE.tsv",
    "00_control/PRODUCT_REQUIREMENTS.json",
    "00_control/PRODUCT_REQUIREMENTS.schema.json",
    "00_control/REQUIRED_PRODUCT_UNIVERSE_BUILD.json",
    "00_control/REQUIRED_PRODUCT_UNIVERSE.jsonl",
    "00_control/REQUIRED_PRODUCT_UNIVERSE_RECEIPT.schema.json",
    "00_control/REQUIRED_PRODUCT_UNIVERSE_ROW.schema.json",
    "00_control/build_canon_dependency_head.py",
    "00_control/build_canon_dependency_subjects.py",
    "00_control/build_required_product_universe.py",
    "00_control/canon_normative_contract.py",
    "00_control/test_canon_dependency_dag.py",
    "00_control/test_canon_dependency_head.py",
    "00_control/test_canon_dependency_subjects.py",
    "00_control/test_required_product_universe.py",
    "00_control/validate_canon_dependency_dag.py",
    "00_control/CANON_DEPENDENCY_HEAD.schema.json",
    "00_control/CANON_DEPENDENCY_SCOPE.schema.json",
    "00_control/CANON_DEPENDENCY_SUBJECT.schema.json",
    "00_control/CANON_DEPENDENCY.schema.json",
    "06_tests/VALIDATION_RECEIPT.json",
    "05_interlanguage/releases/canon_first_interturkic_olp0722_v02/publication_receipts/GITHUB_PUBLICATION_RECEIPT.json",
    "05_interlanguage/releases/canon_first_interturkic_olp0722_v02/publication_receipts/ZENODO_PUBLICATION_RECEIPT.json",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def sanitize(text: str, project_root: Path) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}

    def sub(label: str, pattern: str, replacement: str, value: str, flags: int = re.IGNORECASE) -> str:
        updated, count = re.subn(pattern, replacement, value, flags=flags)
        if count:
            counts[label] = counts.get(label, 0) + count
        return updated

    normalized_project = str(project_root.resolve()).replace("\\", "/")
    escaped_project = re.escape(normalized_project).replace("/", r"[/\\]+")
    text = sub("private_transcript_locator", r"(?:[A-Za-z]:[/\\]Users[/\\][^/\\]+|<USER_HOME>)[/\\]\.codex[/\\]attachments[/\\][^/\\\s\"']+[/\\]pasted-text\.txt", "<PRIVATE_TRANSCRIPT_REFERENCE>", text)
    text = sub("project_root", escaped_project, "<PROJECT_ROOT>", text)

    user_home = os.environ.get("USERPROFILE", "")
    if user_home:
        escaped_home = re.escape(user_home.replace("\\", "/")).replace("/", r"[/\\]+")
        text = sub("user_home", escaped_home, "<USER_HOME>", text)

    text = sub("windows_user_path", r"[A-Za-z]:[/\\]+Users[/\\]+[^/\\\s\"']+", "<USER_HOME>", text)
    text = sub("credential_file_locator", r"(?:<USER_HOME>|[A-Za-z]:[/\\][^\r\n\"']+)[/\\][^/\\\r\n\"']*zenodo[^/\\\r\n\"']*token[^/\\\r\n\"']*\.md", "<PRIVATE_CREDENTIAL_FILE>", text)

    username = os.environ.get("USERNAME", "").strip()
    if username and len(username) >= 3:
        text = sub("local_username", re.escape(username), "<USER>", text)

    text = text.replace("\\", "/")
    return text, counts


def assert_public_safe(path: Path, data: bytes) -> None:
    text = data.decode("utf-8")
    forbidden = {
        "absolute Windows user path": r"(?i)[A-Za-z]:[/\\]+Users[/\\]+",
        "private attachment locator": r"(?i)\.codex[/\\]attachments[/\\]",
        "credential filename": r"(?i)[^/\\\r\n\"']*zenodo[^/\\\r\n\"']*token[^/\\\r\n\"']*\.md",
        "authorization header value": r"(?i)Authorization\s*[:=]\s*(?:Bearer|token)\s+[A-Za-z0-9._~+/=-]{12,}",
        "signed URL credential": r"(?i)[?&](?:access_token|token|sig|signature|x-amz-credential|x-amz-signature)=[^&\s\"']+",
    }
    hits = [label for label, pattern in forbidden.items() if re.search(pattern, text)]
    if hits:
        raise ValueError(f"unsafe public history output {path}: {', '.join(hits)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--repo-root", type=Path)
    args = parser.parse_args()

    repo_root = (args.repo_root or Path(__file__).resolve().parents[1]).resolve()
    project_root = (args.project_root or repo_root.parents[3]).resolve()
    output_root = repo_root / "provenance" / "history"
    if output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True)

    inventory: list[dict[str, object]] = []
    aggregate_counts: dict[str, int] = {}
    missing: list[str] = []
    for relative in TEXT_FILES:
        source = project_root / Path(relative)
        if not source.is_file():
            missing.append(relative)
            continue
        source_bytes = source.read_bytes()
        try:
            source_text = source_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"allow-listed history file is not UTF-8: {relative}") from exc
        public_text, counts = sanitize(source_text, project_root)
        public_bytes = public_text.encode("utf-8")
        if relative.startswith("00_control/"):
            destination_relative = Path("state") / Path(relative).relative_to("00_control")
        elif relative == "06_tests/VALIDATION_RECEIPT.json":
            destination_relative = Path("state") / "HISTORICAL_PRE_RELEASE_VALIDATION_RECEIPT.public.json"
        else:
            destination_relative = Path("publication") / Path(relative).name
        destination = output_root / destination_relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        assert_public_safe(destination, public_bytes)
        destination.write_bytes(public_bytes)
        for key, value in counts.items():
            aggregate_counts[key] = aggregate_counts.get(key, 0) + value
        inventory.append(
            {
                "public_path": destination.relative_to(repo_root).as_posix(),
                "source_role": relative,
                "source_bytes": len(source_bytes),
                "source_sha256": sha256(source_bytes),
                "public_bytes": len(public_bytes),
                "public_sha256": sha256(public_bytes),
                "redactions": counts,
            }
        )

    if missing:
        raise FileNotFoundError("missing allow-listed history files: " + ", ".join(missing))

    inventory_doc = {
        "schema_version": "interturkic-olp-public-history-inventory-v1",
        "scope": "edition-relevant durable state, decisions, requirements, dependency tools, and sanitized publication receipts",
        "excluded": [
            "task or session transcripts and JSONLs",
            "private attachment contents",
            "credentials and credential locators",
            "unrelated coordination material",
            "temporary and visual-debug files",
        ],
        "files": inventory,
    }
    inventory_bytes = canonical_json(inventory_doc)
    (output_root / "PUBLIC_HISTORY_INVENTORY.json").write_bytes(inventory_bytes)
    assert_public_safe(output_root / "PUBLIC_HISTORY_INVENTORY.json", inventory_bytes)

    receipt = {
        "schema_version": "interturkic-olp-public-history-sanitization-receipt-v1",
        "result": "PASS",
        "files": len(inventory),
        "inventory_sha256": sha256(inventory_bytes),
        "redaction_counts": aggregate_counts,
        "privacy_checks": {
            "absolute_windows_user_paths": "PASS",
            "private_attachment_locators": "PASS",
            "credential_filename": "PASS",
            "authorization_header_values": "PASS",
            "signed_url_credentials": "PASS",
        },
        "history_boundary": "The public copy preserves edition-relevant durable records and source hashes. Private transcript bytes, credentials, unrelated coordination, and temporary files are deliberately excluded.",
    }
    receipt_bytes = canonical_json(receipt)
    (output_root / "SANITIZATION_RECEIPT.json").write_bytes(receipt_bytes)
    assert_public_safe(output_root / "SANITIZATION_RECEIPT.json", receipt_bytes)
    print(json.dumps({"result": "PASS", "files": len(inventory), "output": str(output_root), "inventory_sha256": sha256(inventory_bytes)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
