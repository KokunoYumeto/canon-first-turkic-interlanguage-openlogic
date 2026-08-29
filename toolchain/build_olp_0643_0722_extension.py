#!/usr/bin/env python3
"""Build the missing OLP-0643..0722 canon-first Inter-Turkic extension.

The frozen English files at Open Logic commit 9620cc7 are the sole semantic
authority.  The existing Turkish files are recorded as witness-only bindings;
they are never copied into the Inter-Turkic surface or used as a default.

Workflow:
  scaffold  - verify the 722-row manifest and emit exact English source blocks
  build     - validate completed linguistic translation files and emit typed
              semantic records, a canonical catalog, and three script profiles
  validate  - independently replay all hashes, source partitions, formulas,
              translations, profile projections, and the extension manifest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

import jsonschema


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
WORK = HERE / "olp_0643_0722_extension"
SCAFFOLDS = WORK / "scaffolds"
TRANSLATIONS = WORK / "translations"
OUTPUT = WORK / "built"
CATALOG = OUTPUT / "OLP-0643-0722.latn.catalog.jsonl"
MANIFEST = OUTPUT / "OLP-0643-0722.extension.manifest.json"
SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
FIRST = 643
LAST = 722
SERVICE_CANONS = ["CANON-UZ", "CANON-KK", "CANON-KY", "CANON-AZ", "CANON-TK", "CANON-UG"]
PRECEDENT_BINDING = PROJECT / "03_register" / "INTERLANGUAGE_PRECEDENT_BINDING_V02.json"

TURKISH_PROJECT = (
    PROJECT.parent / "open_logic" / "olp_tr_9620cc7" / "repo"
)
TRANSLATION_MANIFEST = TURKISH_PROJECT.parent / "control" / "CLOSURE_0722.csv"

LRI, RLI, FSI, PDI = "\u2066", "\u2067", "\u2068", "\u2069"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def emitted(value: Any) -> bytes:
    return canonical(value) + b"\n"


def payload(value: dict[str, Any], field: str) -> str:
    return sha(canonical({key: item for key, item in value.items() if key != field}))


def binding(path: str, raw: bytes, role: str) -> dict[str, Any]:
    return {"path": path, "bytes": len(raw), "sha256": sha(raw), "role": role}


def olp_id(number: int) -> str:
    return f"OLP-{number:04d}"


def load_tail_manifest() -> list[dict[str, str]]:
    rows = list(csv.DictReader(TRANSLATION_MANIFEST.open("r", encoding="utf-8-sig", newline="")))
    identities = [row["closure_id"] for row in rows]
    expected_all = [olp_id(number) for number in range(1, LAST + 1)]
    if identities != expected_all:
        raise RuntimeError("Turkish/Open Logic manifest is not the exact ordered OLP-0001..0722 inventory")
    tail = rows[FIRST - 1 :]
    if [row["closure_id"] for row in tail] != [olp_id(number) for number in range(FIRST, LAST + 1)]:
        raise RuntimeError("tail manifest partition differs from OLP-0643..0722")
    for row in tail:
        source = TURKISH_PROJECT / row["source_path"]
        target = TURKISH_PROJECT / row["target_path"]
        source_raw = source.read_bytes()
        target_raw = target.read_bytes()
        if (len(source_raw), sha(source_raw)) != (int(row["source_bytes"]), row["source_sha256"]):
            raise RuntimeError(f"{row['closure_id']}: frozen English binding mismatch")
        if (len(target_raw), sha(target_raw)) != (int(row["target_bytes"]), row["target_sha256"]):
            raise RuntimeError(f"{row['closure_id']}: Turkish witness binding mismatch")
    return tail


def line_number_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def source_blocks(raw: bytes) -> list[dict[str, Any]]:
    text = raw.decode("utf-8-sig")
    # A unit ends after a run of blank lines.  Delimiters remain inside the
    # preceding exact token, so concatenating all tokens reproduces every byte.
    boundaries = [match.end() for match in re.finditer(r"(?:\r?\n)[ \t]*(?:\r?\n)+", text)]
    blocks: list[str] = []
    start = 0
    for end in boundaries:
        if end > start:
            blocks.append(text[start:end])
            start = end
    if start < len(text):
        blocks.append(text[start:])
    if not blocks:
        blocks = [text]
    if "".join(blocks).encode("utf-8") != raw.lstrip(b"\xef\xbb\xbf"):
        raise RuntimeError("source block partition is not byte exact")
    result: list[dict[str, Any]] = []
    cursor = 0
    for ordinal, block in enumerate(blocks, 1):
        begin = line_number_at(text, cursor)
        end_offset = cursor + len(block)
        end = line_number_at(text, max(cursor, end_offset - 1))
        plain = plain_english(block)
        result.append(
            {
                "ordinal": ordinal,
                "source_lines": str(begin) if begin == end else f"{begin}-{end}",
                "kind_hint": kind_hint(block, plain),
                "plain_english_hint": plain,
                "exact_source": block,
                "exact_source_sha256": sha(block.encode("utf-8")),
            }
        )
        cursor = end_offset
    return result


def plain_english(tex: str) -> str:
    value = re.sub(r"(?m)^\s*%.*$", " ", tex)
    value = re.sub(r"\\(?:label|ref|pageref|cite|index|tag)\*?(?:\[[^\]]*\])?\{[^{}]*\}", " ", value)
    value = re.sub(r"\\(?:begin|end)\{[^{}]*\}", " ", value)
    value = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", " ", value)
    value = value.replace("{", " ").replace("}", " ").replace("~", " ")
    value = re.sub(r"\$[^$]*\$|\\\([^)]*\\\)|\\\[[^]]*\\\]", " [formula] ", value, flags=re.S)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def kind_hint(tex: str, plain: str) -> str:
    if re.search(r"\\(?:olchapter|chapter|olsection|section|subsection|paragraph)\b", tex):
        return "heading"
    if re.search(r"\\(?:begin\{proof\}|olproof|proof)\b", tex, re.I):
        return "proof_step"
    if re.search(r"\\item\b", tex):
        return "list_item"
    if len(re.findall(r"[A-Za-z]{3,}", plain)) < 3:
        return "metadata"
    return "prose"


def command_scaffold(_: argparse.Namespace) -> None:
    SCAFFOLDS.mkdir(parents=True, exist_ok=True)
    rows = load_tail_manifest()
    total_blocks = 0
    for row in rows:
        identity = row["closure_id"]
        source_raw = (TURKISH_PROJECT / row["source_path"]).read_bytes()
        blocks = source_blocks(source_raw)
        for block in blocks:
            block["unit_id"] = identity.replace("-", "") + f"-U{block['ordinal']:03d}"
        total_blocks += len(blocks)
        document = {
            "schema_version": "olp-0643-0722-translation-scaffold-v1",
            "olp_id": identity,
            "authority": {
                "source_commit": SOURCE_COMMIT,
                "english": {
                    "path": row["source_path"],
                    "bytes": int(row["source_bytes"]),
                    "sha256": row["source_sha256"],
                    "role": "sole_semantic_authority",
                },
                "turkish": {
                    "path": row["target_path"],
                    "bytes": int(row["target_bytes"]),
                    "sha256": row["target_sha256"],
                    "role": "witness_only_never_pivot_default_weight_or_tie_break",
                },
            },
            "service_canons": SERVICE_CANONS,
            "blocks": blocks,
        }
        path = SCAFFOLDS / f"{identity}.scaffold.json"
        path.write_bytes(emitted(document))
    print(f"PASS scaffold files={len(rows)} blocks={total_blocks} path={SCAFFOLDS}")


def load_profile_module() -> Any:
    path = HERE / "INTERTURKIC_SCRIPT_PROFILES_V03.py"
    spec = importlib.util.spec_from_file_location("interturkic_script_profiles_v03", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load Inter-Turkic V03 script-profile implementation")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mask_tex_comments(text: str) -> str:
    """Replace unescaped TeX comments with spaces while preserving offsets."""
    output: list[str] = []
    for line in text.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        ending = line[len(content) :]
        cut = len(content)
        for index, char in enumerate(content):
            if char != "%":
                continue
            backslashes = 0
            left = index - 1
            while left >= 0 and content[left] == "\\":
                backslashes += 1
                left -= 1
            if backslashes % 2 == 0:
                cut = index
                break
        output.append(content[:cut] + (" " * (len(content) - cut)) + ending)
    return "".join(output)


def iter_math(block: str, identity: str, start_ordinal: int) -> tuple[list[dict[str, Any]], int]:
    patterns = [
        (r"(?s)\\begin\{(?:equation\*?|align\*?|displaymath|gather\*?|multline\*?)\}.*?\\end\{(?:equation\*?|align\*?|displaymath|gather\*?|multline\*?)\}", "display_environment"),
        (r"(?s)\\\(.*?\\\)|\\\[.*?\\\]", "display"),
        (r"(?s)(?<!\\)\$(?!\$).*?(?<!\\)\$", "inline"),
    ]
    masked = mask_tex_comments(block)
    candidates: list[tuple[int, int, str, str]] = []
    for pattern, delimiter in patterns:
        for match in re.finditer(pattern, masked):
            candidates.append((match.start(), match.end(), block[match.start() : match.end()], delimiter))
    candidates.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    rows: list[dict[str, Any]] = []
    ordinal = start_ordinal
    bare = identity.replace("-", "")
    for _, _, literal, delimiter in candidates:
        ordinal += 1
        rows.append(
            {
                "token_id": f"SRC.MATH.{bare}.{ordinal:04d}",
                "role": "ordered_source_math_segment",
                "features": {"math_occurrence": ordinal, "delimiter": delimiter, "source_authority": True},
                "literal": literal,
            }
        )
    return rows, ordinal


def load_translation(identity: str, scaffold: dict[str, Any]) -> dict[str, Any]:
    path = TRANSLATIONS / f"{identity}.translation.json"
    raw = path.read_bytes()
    value = json.loads(raw)
    if value.get("schema_version") != "olp-0643-0722-linguistic-translation-v1" or value.get("olp_id") != identity:
        raise RuntimeError(f"{identity}: translation identity/schema mismatch")
    expected_ids = [block["unit_id"] for block in scaffold["blocks"]]
    units = value.get("units")
    if not isinstance(units, list) or [unit.get("unit_id") for unit in units] != expected_ids:
        raise RuntimeError(f"{identity}: translation/scaffold unit topology mismatch")
    substantive_surfaces: dict[str, str] = {}
    for block, unit in zip(scaffold["blocks"], units):
        required = {
            "unit_id", "semantic_core", "latn_prose", "discourse_role", "concepts",
            "motivation", "alternatives", "six_canon_basis", "turkish_witness_use", "uncertainty",
        }
        if set(unit) != required:
            raise RuntimeError(f"{identity}/{unit.get('unit_id')}: translation fields differ from contract")
        for key in ("semantic_core", "latn_prose", "discourse_role", "motivation", "six_canon_basis", "turkish_witness_use", "uncertainty"):
            if not isinstance(unit[key], str) or not unit[key].strip():
                raise RuntimeError(f"{identity}/{unit['unit_id']}: empty {key}")
        if unit["latn_prose"] != unicodedata.normalize("NFC", unit["latn_prose"]):
            raise RuntimeError(f"{identity}/{unit['unit_id']}: Latn prose is not NFC")
        if unit["latn_prose"].casefold() == unit["semantic_core"].casefold():
            raise RuntimeError(f"{identity}/{unit['unit_id']}: copied English semantic core")
        if "·" in unit["semantic_core"]:
            raise RuntimeError(f"{identity}/{unit['unit_id']}: semantic_core is not an English proposition")
        if re.search(
            r"\b(?:the|and|which|that|with|from|into|therefore|clear|such|since|each|any|proof|rule|true|false|let|then|where|place|generalization)\b",
            unit["latn_prose"],
            re.I,
        ):
            raise RuntimeError(f"{identity}/{unit['unit_id']}: English function word in Inter-Turkic prose")
        folded_prose = re.sub(r"\s+", " ", unit["latn_prose"].strip().casefold())
        if folded_prose.count("gösterilgen formula") > 5:
            raise RuntimeError(
                f"{identity}/{unit['unit_id']}: repeated generic formula placeholder replaces reader-bearing roles"
            )
        if re.search(r"(?:\b[obu]\s+dır\b|bolsın\s+gösterilgen\s+formula\s+bolmaq|\bispat\s+-niñ\b)", folded_prose):
            raise RuntimeError(f"{identity}/{unit['unit_id']}: English-order machine gloss is not readable Inter-Turkic")
        if not isinstance(unit["concepts"], list) or not unit["concepts"]:
            raise RuntimeError(f"{identity}/{unit['unit_id']}: concepts missing")
        if not isinstance(unit["alternatives"], list) or not unit["alternatives"]:
            raise RuntimeError(f"{identity}/{unit['unit_id']}: alternatives missing")
        if "witness" not in unit["turkish_witness_use"].casefold() or "pivot" not in unit["turkish_witness_use"].casefold():
            raise RuntimeError(f"{identity}/{unit['unit_id']}: Turkish witness boundary not explicit")
        if block["kind_hint"] in {"prose", "proof_step", "list_item"}:
            authority_words = re.findall(r"[A-Za-z]{2,}", block["plain_english_hint"])
            source_words = re.findall(r"[A-Za-z]{2,}", unit["semantic_core"])
            target_words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-žʻ’]{2,}", unit["latn_prose"])
            semantic_minimum = max(3, (len(authority_words) * 4 + 4) // 5)
            if len(source_words) < semantic_minimum:
                raise RuntimeError(
                    f"{identity}/{unit['unit_id']}: English semantic core is too compressed for the exact source block "
                    f"({len(source_words)} words, minimum {semantic_minimum} of {len(authority_words)})"
                )
            minimum = max(3, (len(authority_words) * 2 + 4) // 5)
            if len(target_words) < minimum:
                raise RuntimeError(
                    f"{identity}/{unit['unit_id']}: substantive Latn prose is too compressed for the exact source block "
                    f"({len(target_words)} words, minimum {minimum} of {len(authority_words)})"
                )
            key = folded_prose
            prior = substantive_surfaces.get(key)
            if prior is not None:
                raise RuntimeError(f"{identity}/{unit['unit_id']}: substantive prose duplicates {prior}")
            substantive_surfaces[key] = unit["unit_id"]
            if re.search(r"haqında\s+.*(?:izah|eskertpe)\s+ber-il-ir", key) and len(source_words) >= 18:
                raise RuntimeError(f"{identity}/{unit['unit_id']}: generic topic sentence substitutes for substantive translation")
    if value.get("authority", {}).get("english_sha256") != scaffold["authority"]["english"]["sha256"]:
        raise RuntimeError(f"{identity}: translation English authority binding mismatch")
    if value.get("authority", {}).get("turkish_role") != "witness_only_never_pivot_default_weight_or_tie_break":
        raise RuntimeError(f"{identity}: Turkish role changed")
    if value.get("service_canons") != SERVICE_CANONS:
        raise RuntimeError(f"{identity}: six equal canon list changed")
    return value


def structure_tokens(block: dict[str, Any], identity: str, counters: dict[str, int]) -> list[dict[str, Any]]:
    tokens: list[dict[str, Any]] = [
        {
            "token_id": f"SRC.TEXT.{identity.replace('-', '')}.{block['ordinal']:03d}",
            "role": "ordered_reader_bearing_source_block",
            "features": {
                "source_lines": block["source_lines"],
                "ordinal": block["ordinal"],
                "exact_literal_replay": True,
                "source_authority": True,
            },
            "literal": block["exact_source"],
        }
    ]
    first_line = int(block["source_lines"].split("-")[0])
    for offset, line in enumerate(block["exact_source"].splitlines()):
        commands = sorted(set(re.findall(r"\\([A-Za-z@]+|.)", line)))
        if commands:
            counters["struct"] += 1
            tokens.append(
                {
                    "token_id": f"SRC.STRUCT.{identity.replace('-', '')}.{counters['struct']:04d}",
                    "role": "ordered_source_structure_line",
                    "features": {"source_line": first_line + offset, "commands": commands, "source_authority": True},
                    "literal": line,
                }
            )
    math, counters["math"] = iter_math(block["exact_source"], identity, counters["math"])
    tokens.extend(math)
    return tokens


def semantic_document(row: dict[str, str], scaffold: dict[str, Any], translation: dict[str, Any]) -> dict[str, Any]:
    identity = row["closure_id"]
    counters = {"math": 0, "struct": 0}
    units: list[dict[str, Any]] = []
    for block, linguistic in zip(scaffold["blocks"], translation["units"]):
        tokens = structure_tokens(block, identity, counters)
        start = block["source_lines"].split("-")[0]
        end = block["source_lines"].split("-")[-1]
        unit = {
            "unit_id": linguistic["unit_id"],
            "source_locator": f"{row['source_path']}:{block['source_lines']}",
            "discourse_role": linguistic["discourse_role"],
            "concepts": linguistic["concepts"],
            "semantic_core": linguistic["semantic_core"],
            "semantic_frame": {
                "schema": "typed-semantic-frame-v1",
                "semantic_type": "proposition" if block["kind_hint"] != "metadata" else "metadata",
                "logical_force": "structural" if block["kind_hint"] in {"metadata", "heading"} else "assertive_or_directive_as_stated",
                "proposition": linguistic["semantic_core"],
                "concept_arguments": linguistic["concepts"],
                "exact_formula_carrier_role": "ordered_source_math_segment",
                "source_authority": False,
            },
            "proof_disposition": {
                "status": "source_proof_content_preserved" if block["kind_hint"] == "proof_step" else "not_applicable",
                "source_span": block["source_lines"],
                "exact_source_preserved": True,
                "source_defect_count": 0,
            },
            "segments": [{"segment_id": linguistic["unit_id"] + "-SRC", "kind": block["kind_hint"], "tokens": tokens}],
            "contrast_evidence": {
                "tr": {
                    "status": "witness_only",
                    "semantic_authority": False,
                    "pivot_default_weight_or_tie_break": False,
                    "note": linguistic["turkish_witness_use"],
                },
                "uz": {"status": "equal_service_canon", "semantic_authority": False},
                "kk": {"status": "equal_service_canon", "semantic_authority": False},
                "ug": {"status": "equal_service_canon", "semantic_authority": False},
            },
            "unresolved": [],
        }
        units.append(unit)
    english_raw = (TURKISH_PROJECT / row["source_path"]).read_bytes()
    replay = "".join(
        token["literal"]
        for unit in units
        for segment in unit["segments"]
        for token in segment["tokens"]
        if token["role"] == "ordered_reader_bearing_source_block"
    ).encode("utf-8")
    if replay != english_raw.lstrip(b"\xef\xbb\xbf"):
        raise RuntimeError(f"{identity}: semantic source replay differs")
    document = {
        "$schema": "../INTERLANGUAGE_UNIT_SCHEMA.json",
        "olp_id": identity,
        "artifact_status": "typed semantic micro-units with exact frozen-source replay; no Turkish pivot",
        "authority": {
            "source_commit": SOURCE_COMMIT,
            "source_path": row["source_path"],
            "source_sha256": row["source_sha256"],
            "source_bytes": int(row["source_bytes"]),
            "turkish_path": row["target_path"],
            "turkish_sha256": row["target_sha256"],
            "turkish_bytes": int(row["target_bytes"]),
            "semantic_authority": "Only exact frozen English tokens are source authority; typed frames are auditable interpretations; Turkish is witness-only.",
        },
        "register_version": "semantic-extraction-v3-olp722-exact-source; canon-first Latn catalog separate",
        "semantic_policy": {
            "typed_frames_are_source_authority": False,
            "english_exact_stream_is_semantic_authority": True,
            "turkish_is_witness_only": True,
            "service_canons_equal": SERVICE_CANONS,
        },
        "units": units,
        "script_profiles": {
            "Latn": {"status": "realized_in_extension_catalog"},
            "Cyrl": {"status": "derived_from_same_Latn_semantic_core"},
            "Arab": {"status": "derived_from_same_Latn_semantic_core", "formula_direction": "LTR_isolate"},
        },
        "qa": {
            "semantic_roundtrip": f"byte-identical frozen-source replay across {len(units)} contiguous units",
            "formula_replay": f"{counters['math']} ordered exact source math segments",
            "structure_replay": f"{counters['struct']} ordered command-bearing source lines",
            "script_replay": "performed by extension builder from the separately bound Latn linguistic catalog",
        },
        "source_defects": [],
    }
    expected_math = int(row.get("math_segment_count", counters["math"]))
    if counters["math"] != expected_math:
        raise RuntimeError(f"{identity}: active formula census {counters['math']} differs from closure {expected_math}")
    return document


def catalog_row(identity: str, semantic_raw: bytes, unit: dict[str, Any], linguistic: dict[str, Any]) -> dict[str, Any]:
    row = {
        "schema_version": "olp-0643-0722-canon-first-catalog-row-v1",
        "olp_id": identity,
        "unit_id": unit["unit_id"],
        "semantic_binding": {
            "path": f"02_semantics/units/{identity}.units.json",
            "bytes": len(semantic_raw),
            "sha256": sha(semantic_raw),
            "source_locator": unit["source_locator"],
            "semantic_core_sha256": sha(unit["semantic_core"].encode("utf-8")),
            "unit_payload_sha256": sha(canonical(unit)),
        },
        "latn_prose": linguistic["latn_prose"],
        "decision": {
            "motivation": linguistic["motivation"],
            "alternatives": linguistic["alternatives"],
            "six_canon_basis": linguistic["six_canon_basis"],
            "precedent_binding": {
                "binding_id": "INTERTURKIC-PRECEDENT-BINDING-V02",
                "finding_ids": [
                    "PRECEDENT-METHOD-AUDITABLE-LAYERS",
                    "PRECEDENT-STYLE-TRANSPARENT",
                    "PRECEDENT-ADVERSE-NO-DEMOGRAPHIC-WEIGHT",
                    "PRECEDENT-ADVERSE-NO-TURKISH-BASE",
                    "PRECEDENT-NO-FORMAL-LOGIC-WORDING",
                ],
                "unit_finding": "No precedent record supplies this unit's formal-logic wording; method, transparent-style, and adverse non-dominance findings apply, while exact selection remains bound to the six equal service canons.",
            },
            "turkish_witness_use": linguistic["turkish_witness_use"],
            "uncertainty": linguistic["uncertainty"],
            "human_gate": False,
            "reversible": True,
        },
    }
    row["row_payload_sha256"] = payload(row, "row_payload_sha256")
    return row


def build_outputs() -> dict[Path, bytes]:
    rows = load_tail_manifest()
    schema = json.loads((PROJECT / "02_semantics" / "INTERLANGUAGE_UNIT_SCHEMA.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    profile = load_profile_module()
    outputs: dict[Path, bytes] = {}
    catalog_rows: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    formula_count = 0
    for row in rows:
        identity = row["closure_id"]
        scaffold_path = SCAFFOLDS / f"{identity}.scaffold.json"
        scaffold_raw = scaffold_path.read_bytes()
        scaffold = json.loads(scaffold_raw)
        source_raw = (TURKISH_PROJECT / row["source_path"]).read_bytes()
        if scaffold["authority"]["english"]["sha256"] != sha(source_raw):
            raise RuntimeError(f"{identity}: scaffold/source mismatch")
        translation_path = TRANSLATIONS / f"{identity}.translation.json"
        translation_raw = translation_path.read_bytes()
        translation = load_translation(identity, scaffold)
        semantics = semantic_document(row, scaffold, translation)
        validator.validate(semantics)
        semantic_raw = emitted(semantics)
        semantic_path = Path("semantics") / f"{identity}.units.json"
        outputs[semantic_path] = semantic_raw
        formulas: list[dict[str, Any]] = []
        reader_parts: list[str] = []
        for number, (unit, linguistic) in enumerate(zip(semantics["units"], translation["units"]), 1):
            local_formulas = profile.formula_rows(unit)
            formulas.extend(local_formulas)
            reader_parts.append(f"{number}. {linguistic['latn_prose']}")
            for local_number, formula in enumerate(local_formulas, 1):
                # Unit-local ordered formula witnesses make the prose usable
                # without forcing a reader to infer positions from the global
                # appendix.  The literal remains an exact LTR isolate.
                reader_parts.append(
                    f"{number}.F{local_number} {LRI}{formula['literal']}{PDI}"
                )
        formula_count += len(formulas)
        for unit, linguistic in zip(semantics["units"], translation["units"]):
            catalog_rows.append(catalog_row(identity, semantic_raw, unit, linguistic))
        latn = identity + "\n\n" + "\n\n".join(reader_parts)
        latn = profile.append_formula_replay(latn, formulas)
        texts = profile.profile_texts(latn)
        profile.validate_formula_replay(texts, formulas, identity)
        surface_bindings: list[dict[str, Any]] = []
        for script in ("Latn", "Cyrl", "Arab"):
            raw = texts[script].encode("utf-8")
            path = Path("scripts") / script / f"{identity}.txt"
            outputs[path] = raw
            surface_bindings.append(binding(path.as_posix(), raw, f"derived_{script}_profile"))
        inventory.append(
            {
                "olp_id": identity,
                "english": scaffold["authority"]["english"],
                "turkish_witness": scaffold["authority"]["turkish"],
                "scaffold": binding(scaffold_path.relative_to(PROJECT).as_posix(), scaffold_raw, "exact_source_partition"),
                "translation": binding(translation_path.relative_to(PROJECT).as_posix(), translation_raw, "six_canon_interturkic_linguistic_work"),
                "semantic_record": binding(semantic_path.as_posix(), semantic_raw, "typed_exact_source_semantics"),
                "unit_count": len(semantics["units"]),
                "formula_count": len(formulas),
                "surfaces": surface_bindings,
            }
        )
    catalog_raw = b"".join(emitted(row) for row in catalog_rows)
    outputs[Path("OLP-0643-0722.latn.catalog.jsonl")] = catalog_raw
    manifest = {
        "schema_version": "olp-0643-0722-canon-first-extension-manifest-v1",
        "scope": {"first": "OLP-0643", "last": "OLP-0722", "olp_records": 80, "semantic_units": len(catalog_rows)},
        "authority": {
            "source_commit": SOURCE_COMMIT,
            "frozen_english_is_sole_semantic_authority": True,
            "service_canons": SERVICE_CANONS,
            "service_canon_weights": [1, 1, 1, 1, 1, 1],
            "turkish_role": "witness_only_never_pivot_default_weight_or_tie_break",
            "interlanguage_precedent": binding(
                PRECEDENT_BINDING.relative_to(PROJECT).as_posix(),
                PRECEDENT_BINDING.read_bytes(),
                "canon_integrated_method_style_and_adverse_evidence_only",
            ),
        },
        "script_profiles": {
            "profile_ids": ["IL-Latn-v0.3", "IL-Cyrl-v0.3", "IL-Arab-v0.3"],
            "implementation": binding(
                (HERE / "INTERTURKIC_SCRIPT_PROFILES_V03.py").relative_to(PROJECT).as_posix(),
                (HERE / "INTERTURKIC_SCRIPT_PROFILES_V03.py").read_bytes(),
                "formula_safe_table_first_deterministic_projection",
            ),
            "turkish_projection_input": False,
        },
        "catalog": binding("OLP-0643-0722.latn.catalog.jsonl", catalog_raw, "actual_interturkic_latn_catalog"),
        "counts": {
            "olp_records": 80,
            "semantic_units": len(catalog_rows),
            "formula_tokens": formula_count,
            "unit_local_formula_witnesses": formula_count,
            "global_formula_replay_literals": formula_count,
            "script_surfaces": 240,
            "human_gates": 0,
        },
        "records": inventory,
        "readiness": {"construction_complete": True, "machine_QA_required": True, "human_review_required": False, "publication_may_be_blocked_by_human_action": False},
    }
    manifest["document_payload_sha256"] = payload(manifest, "document_payload_sha256")
    outputs[Path("OLP-0643-0722.extension.manifest.json")] = emitted(manifest)
    return outputs


def write_outputs(outputs: dict[Path, bytes]) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    expected = {path.as_posix() for path in outputs}
    for path, raw in outputs.items():
        target = OUTPUT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    actual = {path.relative_to(OUTPUT).as_posix() for path in OUTPUT.rglob("*") if path.is_file()}
    extras = actual - expected
    if extras:
        raise RuntimeError(f"unrecognized extension outputs already present: {sorted(extras)[:5]}")


def validate_outputs(outputs: dict[Path, bytes]) -> None:
    expected_names = sorted(path.as_posix() for path in outputs)
    actual_paths = sorted(path for path in OUTPUT.rglob("*") if path.is_file())
    actual_names = [path.relative_to(OUTPUT).as_posix() for path in actual_paths]
    if actual_names != expected_names:
        raise RuntimeError("extension output inventory differs")
    for path, name in zip(actual_paths, actual_names):
        if path.read_bytes() != outputs[Path(name)]:
            raise RuntimeError(f"extension byte replay differs: {name}")
    manifest = json.loads((OUTPUT / "OLP-0643-0722.extension.manifest.json").read_bytes())
    if manifest["document_payload_sha256"] != payload(manifest, "document_payload_sha256"):
        raise RuntimeError("extension manifest payload mismatch")


def tree_hash(outputs: dict[Path, bytes]) -> str:
    rows = [
        {"path": path.as_posix(), "bytes": len(raw), "sha256": sha(raw)}
        for path, raw in sorted(outputs.items(), key=lambda item: item[0].as_posix())
    ]
    return sha(canonical(rows))


def command_build(_: argparse.Namespace) -> None:
    outputs = build_outputs()
    write_outputs(outputs)
    validate_outputs(outputs)
    manifest = json.loads(outputs[Path("OLP-0643-0722.extension.manifest.json")])
    print(
        f"PASS build olps=80 units={manifest['counts']['semantic_units']} formulas={manifest['counts']['formula_tokens']} "
        f"files={len(outputs)} tree_sha256={tree_hash(outputs)}"
    )


def command_validate(_: argparse.Namespace) -> None:
    outputs = build_outputs()
    validate_outputs(outputs)
    print(f"PASS validate files={len(outputs)} tree_sha256={tree_hash(outputs)}")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    sub = result.add_subparsers(dest="command", required=True)
    sub.add_parser("scaffold").set_defaults(function=command_scaffold)
    sub.add_parser("build").set_defaults(function=command_build)
    sub.add_parser("validate").set_defaults(function=command_validate)
    return result


def main() -> int:
    args = parser().parse_args()
    args.function(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
