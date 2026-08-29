#!/usr/bin/env python3
"""Create, validate, and merge genuine Latn translation-catalog rows.

This helper has no dependency on the historical draft machinery.  It binds each
prose translation to one exact typed semantic unit and rejects English replay,
formula placeholders, token-label output, human gates, duplicate identities,
and non-canonical row bytes.  Formula replay belongs to the corpus builder.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

import jsonschema

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
SCHEMA_NAME = "CANON_FIRST_CORPUS_DERIVATION_V01.latn_catalog_row.schema.json"
SCHEMA_PATH = HERE / SCHEMA_NAME
FULL_FIRST = 114
FULL_LAST = 642
FORBIDDEN = re.compile(
    r"(?:OPEN_HOLD|HOLD_PENDING|HUMAN_REVIEW_REQUIRED|COMMUNITY_REVIEW_REQUIRED|"
    r"COMPREHENSION_REQUIRED|\[\s*en\s*:|\bTODO\b|\bSRC\.|\bNORM\.|\bLX\.|\bM\.)",
    re.IGNORECASE,
)
FORMULA_OR_PLACEHOLDER = re.compile(
    r"(?:\{\{\s*(?:FORMULA|MATH)|\\(?:begin|end|frac|forall|exists|Gamma|Delta|varphi|psi)\b|\$[^$]+\$|[⁦⁧⁨⁩])"
)
WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-žʻ’]+", re.UNICODE)
ENGLISH_FUNCTION_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "both", "but", "by",
    "can", "each", "either", "every", "for", "from", "has", "have", "if", "in",
    "into", "is", "it", "its", "no", "not", "of", "on", "or", "so", "such",
    "than", "that", "the", "their", "then", "there", "these", "this", "those",
    "to", "two", "when", "where", "which", "while", "with", "without"
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def row_payload(row: dict[str, Any]) -> str:
    return sha(canonical({key: value for key, value in row.items() if key != "row_payload_sha256"}))


def olp_number(olp_id: str) -> int:
    match = re.fullmatch(r"OLP-(\d{4})", olp_id)
    if not match:
        raise ValueError(f"invalid OLP id: {olp_id}")
    return int(match.group(1))


def semantic_path(project: Path, olp_id: str) -> Path:
    return project / "02_semantics" / "units" / f"{olp_id}.units.json"


def load_semantics(project: Path, olp_id: str) -> tuple[Path, bytes, dict[str, Any]]:
    path = semantic_path(project, olp_id)
    raw = path.read_bytes()
    value = json.loads(raw)
    if value.get("olp_id") != olp_id:
        raise ValueError(f"semantic OLP identity mismatch: {path}")
    return path, raw, value


def prose_tokens(value: str) -> list[str]:
    return [token.casefold() for token in WORD.findall(value)]


def assert_actual_prose(prose: str, semantic_core: str, identity: str) -> None:
    if prose != unicodedata.normalize("NFC", prose) or not prose.strip():
        raise ValueError(f"{identity}: Latn prose must be nonempty NFC")
    if FORBIDDEN.search(prose):
        raise ValueError(f"{identity}: forbidden state, fallback, or token-label marker")
    if FORMULA_OR_PLACEHOLDER.search(prose):
        raise ValueError(f"{identity}: formula bytes/placeholders belong to the builder")
    if prose.strip().casefold() == semantic_core.strip().casefold():
        raise ValueError(f"{identity}: copied English semantic_core")
    source = prose_tokens(semantic_core)
    target = prose_tokens(prose)
    if not target:
        raise ValueError(f"{identity}: no alphabetic interlanguage prose")
    # Reject any long contiguous English replay while permitting names and
    # international technical terms shared by the controlled register.
    if len(source) >= 5 and len(target) >= 5:
        source_5 = {tuple(source[index:index + 5]) for index in range(len(source) - 4)}
        if any(tuple(target[index:index + 5]) in source_5 for index in range(len(target) - 4)):
            raise ValueError(f"{identity}: copied five-word English run")
    if len(target) >= 5:
        function_count = sum(token in ENGLISH_FUNCTION_WORDS for token in target)
        if function_count * 2 >= len(target):
            raise ValueError(f"{identity}: English function-word skeleton")


def build_row(project: Path, olp_id: str, unit_id: str, prose: str) -> dict[str, Any]:
    if not FULL_FIRST <= olp_number(olp_id) <= FULL_LAST:
        raise ValueError("translation catalog is exactly OLP-0114..OLP-0642")
    path, semantic_raw, semantics = load_semantics(project, olp_id)
    matches = [unit for unit in semantics["units"] if unit.get("unit_id") == unit_id]
    if len(matches) != 1:
        raise ValueError(f"{olp_id}/{unit_id}: semantic unit missing or duplicated")
    unit = matches[0]
    semantic_core = unit.get("semantic_core")
    if not isinstance(semantic_core, str) or not semantic_core:
        raise ValueError(f"{olp_id}/{unit_id}: semantic_core missing")
    assert_actual_prose(prose, semantic_core, f"{olp_id}/{unit_id}")
    if re.search(r"(?<!\w)riyaziyyat(?!\w)", prose, re.IGNORECASE):
        raise ValueError(f"{olp_id}/{unit_id}: sparse form belongs only to the builder overlay")
    mathematics_subject = (
        "META.MATHEMATICS" in unit.get("concepts", [])
        or re.search(r"(?<!\w)mathematics(?!\w)", semantic_core, re.IGNORECASE) is not None
    )
    if mathematics_subject and re.search(r"(?<!\w)matematika(?!\w)", prose, re.IGNORECASE) is None:
        raise ValueError(f"{olp_id}/{unit_id}: LX.MATHEMATICS must use exact shared-base form matematika")
    rel = path.relative_to(project).as_posix()
    row: dict[str, Any] = {
        "$schema": SCHEMA_NAME,
        "schema_version": "canon-first-corpus-latn-catalog-row-v1",
        "olp_id": olp_id,
        "unit_id": unit_id,
        "semantic_binding": {
            "path": rel,
            "bytes": len(semantic_raw),
            "sha256": sha(semantic_raw),
            "source_locator": unit["source_locator"],
            "semantic_core_sha256": sha(semantic_core.encode("utf-8")),
            "unit_payload_sha256": sha(canonical(unit)),
        },
        "latn_prose": prose,
        "construction": {
            "state": "ACTUAL_INTERLANGUAGE_PROVISIONAL",
            "method": "direct_typed_semantics_to_shared_latn_register",
            "linguistic_register_count": 1,
            "script_profiles_are_not_registers": True,
            "unknown_evidence_nonblocking": True,
            "human_gate": False,
        },
        "formula_contract": {
            "catalog_text_contains_formula_bytes": False,
            "builder_replays_exact_source_formula_inventory": True,
        },
        "source_body_overlay": {
            "bound": False,
            "rebind_required": True,
            "blocks_construction_or_publication": False,
        },
        "rollback": {
            "reversible": True,
            "unit_id_preserved": True,
            "rebuild_scope": "single_semantic_unit",
        },
    }
    row["row_payload_sha256"] = row_payload(row)
    return row


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def iter_rows(path: Path) -> Iterable[tuple[int, bytes, dict[str, Any]]]:
    with path.open("rb") as handle:
        for line_number, raw in enumerate(handle, 1):
            if not raw.endswith(b"\n") or raw in {b"\n", b"\r\n"}:
                raise ValueError(f"{path}:{line_number}: each nonblank row must end with LF")
            if raw.endswith(b"\r\n"):
                raise ValueError(f"{path}:{line_number}: CRLF is not canonical JSONL")
            value = json.loads(raw)
            if raw != canonical(value) + b"\n":
                raise ValueError(f"{path}:{line_number}: row bytes are not canonical compact JSON + LF")
            yield line_number, raw, value


def validate_row(project: Path, row: dict[str, Any], schema: dict[str, Any]) -> tuple[str, str]:
    jsonschema.Draft202012Validator(schema).validate(row)
    identity = (row["olp_id"], row["unit_id"])
    if row["row_payload_sha256"] != row_payload(row):
        raise ValueError(f"{identity}: row payload mismatch")
    rebuilt = build_row(project, row["olp_id"], row["unit_id"], row["latn_prose"])
    if row != rebuilt:
        raise ValueError(f"{identity}: semantic binding or fixed contract differs from exact replay")
    return identity


def validate_catalog(project: Path, path: Path, require_full: bool) -> list[dict[str, Any]]:
    schema = load_schema()
    rows: list[dict[str, Any]] = []
    identities: list[tuple[str, str]] = []
    for _, _, row in iter_rows(path):
        identities.append(validate_row(project, row, schema))
        rows.append(row)
    if identities != sorted(identities):
        raise ValueError("catalog rows are not sorted by OLP/unit identity")
    if len(set(identities)) != len(identities):
        raise ValueError("duplicate catalog unit identity")
    if require_full:
        expected: list[tuple[str, str]] = []
        for ordinal in range(FULL_FIRST, FULL_LAST + 1):
            olp_id = f"OLP-{ordinal:04d}"
            _, _, semantics = load_semantics(project, olp_id)
            expected.extend((olp_id, unit["unit_id"]) for unit in semantics["units"])
        if identities != expected:
            missing = sorted(set(expected) - set(identities))
            extra = sorted(set(identities) - set(expected))
            raise ValueError(f"catalog partition mismatch: missing={missing[:3]} extra={extra[:3]}")
    return rows


def command_wrap(args: argparse.Namespace) -> None:
    project = Path(args.project_root).resolve()
    output = Path(args.output).resolve()
    rows: list[dict[str, Any]] = []
    with Path(args.input).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if set(item) != {"olp_id", "unit_id", "latn_prose"}:
                raise ValueError(f"input line {line_number}: expected only olp_id/unit_id/latn_prose")
            rows.append(build_row(project, item["olp_id"], item["unit_id"], item["latn_prose"]))
    identities = [(row["olp_id"], row["unit_id"]) for row in rows]
    if identities != sorted(identities) or len(identities) != len(set(identities)):
        raise ValueError("wrapped input must be sorted and unique")
    output.write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
    validate_catalog(project, output, require_full=False)
    print(f"PASS wrap rows={len(rows)} bytes={output.stat().st_size} sha256={sha(output.read_bytes())}")


def command_validate(args: argparse.Namespace) -> None:
    project = Path(args.project_root).resolve()
    path = Path(args.catalog).resolve()
    rows = validate_catalog(project, path, require_full=args.full)
    print(f"PASS catalog rows={len(rows)} bytes={path.stat().st_size} sha256={sha(path.read_bytes())} full={args.full}")


def command_merge(args: argparse.Namespace) -> None:
    project = Path(args.project_root).resolve()
    output = Path(args.output).resolve()
    rows: list[dict[str, Any]] = []
    for item in args.inputs:
        rows.extend(validate_catalog(project, Path(item).resolve(), require_full=False))
    rows.sort(key=lambda row: (row["olp_id"], row["unit_id"]))
    identities = [(row["olp_id"], row["unit_id"]) for row in rows]
    if len(identities) != len(set(identities)):
        raise ValueError("duplicate unit across catalog batches")
    output.write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
    validate_catalog(project, output, require_full=True)
    print(f"PASS merge rows={len(rows)} bytes={output.stat().st_size} sha256={sha(output.read_bytes())}")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    sub = result.add_subparsers(dest="command", required=True)
    wrap = sub.add_parser("wrap", help="bind simple olp_id/unit_id/latn_prose JSONL rows")
    wrap.add_argument("--project-root", default=str(PROJECT))
    wrap.add_argument("--input", required=True)
    wrap.add_argument("--output", required=True)
    wrap.set_defaults(function=command_wrap)
    validate = sub.add_parser("validate")
    validate.add_argument("--project-root", default=str(PROJECT))
    validate.add_argument("--catalog", required=True)
    validate.add_argument("--full", action="store_true")
    validate.set_defaults(function=command_validate)
    merge = sub.add_parser("merge")
    merge.add_argument("--project-root", default=str(PROJECT))
    merge.add_argument("--output", required=True)
    merge.add_argument("inputs", nargs="+")
    merge.set_defaults(function=command_merge)
    return result


def main() -> int:
    args = parser().parse_args()
    args.function(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
