#!/usr/bin/env python3
"""Build the autonomous no-human-gate 642-record canon-first corpus V01.

The builder is deliberately independent of draft_tooling.py and every legacy
status/verdict file.  For OLP-0001..0113 it treats one exact predecessor Latn
surface per OLP as a reversible candidate input under the current global-ledger
PROVISIONAL_RETAIN boundary.  For OLP-0114..0642 it requires the strict,
hash-bound catalog of actual interlanguage prose.  It derives three script
profiles from the Latn surface, replays every frozen SRC.MATH literal exactly,
and creates only the V02 LX.MATHEMATICS sparse overlay.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import shutil
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable

import jsonschema

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
OUTPUT_REL = Path("05_interlanguage/canon_first_corpus_v01")
CATALOG_REL = Path("05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.latn.catalog.jsonl")
CATALOG_SCHEMA_REL = Path("05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.latn_catalog_row.schema.json")
UNIT_SCHEMA_REL = Path("05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.unit.schema.json")
RECEIPT_SCHEMA_REL = Path("05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.receipt.schema.json")
MANIFEST_SCHEMA_REL = Path("05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.manifest.schema.json")
MANIFEST_REL = OUTPUT_REL / "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json"
LRI, RLI, FSI, PDI = "\u2066", "\u2067", "\u2068", "\u2069"

PINS: dict[str, tuple[int, str, str]] = {
    "01_authority/language_canons/GLOBAL_PUBLICATION_CURRENT.json": (794, "0ccf827e3d8ab7d2e0903a787ce092579baf83103eb68dafebda6a496369ea9b", "sole_authoritative_committed_v3_pointer"),
    "01_authority/language_canons/global_publications/turkic-global-canon-20260822-v3/GLOBAL_PUBLICATION_BUNDLE.json": (218501, "fdc6db239bb03925876205b5de0074795dfe5275d088356dbd1e76a3215735f0", "immutable_committed_v3_bundle"),
    "04_pipeline/OLP0001_CANON_SELECTION_POLICY_V05.pending.json": (22669, "d786c8f513d18547d71b19aebea0b6ca9def87af4aeff8e1fbd87d75bdbba2af", "active_no_human_gate_six_equal_canon_policy"),
    "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json": (10112103, "f9869d259d37c9392f9f9d059eb5023e13af42454499194c10e97a07ce68c992", "exact_99_subject_architecture_seed_inventory"),
    "04_pipeline/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json": (716840, "8d25ea78f4ac869c2dded9fe5f0b617b355946519bc2688f7e25c7616e177dac", "exact_99_subject_architecture_seed_summary"),
    "04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json": (33196, "38592ae71a4c5e032cc2ab8667934638c2c68dbf2c77aa165c43b5f441ee639e", "selected_H4_sparse_architecture"),
    "04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.worklist.json": (466437, "f9c95cb35693a83611f9e7e54611cc6fc2752ea78e58441ca8c10fc74a85f05a", "exact_99_subject_six_canon_architecture_worklist"),
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json": (10500, "6e1115475958ed6ea7fbdc151148802f24ccd11ab48ca06263428e80c20d0553", "current_partial_closure_global_ledger_summary"),
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.decisions.jsonl": (615139549, "f6fcc865d6b943ff53ca9cb5a4a49cbc9754ea1c41b2c29b43f3e74d57412f1d", "current_partial_closure_global_grouped_decisions"),
    "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_links.jsonl": (260227178, "128dd8ce3d881762e3f31ca3e222bf6af63b85ae81e40bd6184345fabde75911", "current_partial_closure_exact_occurrence_links"),
    "02_semantics/INTERLANGUAGE_UNIT_SCHEMA.json": (3530, "127603472ed82623beeaf78dd5391e44d36dd65e1483fa63d5ed95143d394b60", "frozen_English_typed_semantics_schema"),
}

MECHANICAL_PINS: dict[str, tuple[int, str, str]] = {
    "03_register/LEXICON.tsv": (123376, "c4ba1ff69dcf45eb729e4a9833fb51f02e1461763fe774c53c82e9529d4071ca", "mechanical_selected_lexeme_surface_table_not_independent_authority"),
    "03_register/MORPHEMES.tsv": (1574, "b42ec1f169c0c1869ea980af96ede1fa9faff9b30bef8f99ecd152f49c15ae41", "mechanical_selected_morpheme_surface_table_not_independent_authority"),
    "03_register/SCRIPT_PROFILES.tsv": (474, "3901e66d1f751bd14679d7a382828ac111ba3f113584b363760f1054d2d5d81a", "three_mechanical_script_profiles_not_linguistic_registers"),
}

CYRL = {
    "A":"А","a":"а","Ä":"Ә","ä":"ә","B":"Б","b":"б","C":"Ш","c":"ш","Ç":"Ч","ç":"ч",
    "D":"Д","d":"д","E":"Е","e":"е","F":"Ф","f":"ф","G":"Г","g":"г","Ğ":"Ғ","ğ":"ғ",
    "H":"Ҳ","h":"ҳ","I":"И","i":"и","İ":"И","ı":"ы","J":"Ж","j":"ж","K":"К","k":"к",
    "L":"Л","l":"л","M":"М","m":"м","N":"Н","n":"н","Ñ":"Ң","ñ":"ң","O":"О","o":"о",
    "Ö":"Ө","ö":"ө","P":"П","p":"п","Q":"Қ","q":"қ","R":"Р","r":"р","S":"С","s":"с",
    "Ş":"Ш","ş":"ш","T":"Т","t":"т","U":"У","u":"у","Ü":"Ү","ü":"ү","V":"В","v":"в",
    "W":"В","w":"в","X":"Х","x":"х","Y":"Й","y":"й","Z":"З","z":"з",
}
ARAB = {
    "a":"ا","ä":"ە","b":"ب","c":"چ","ç":"چ","d":"د","e":"ە","f":"ف","g":"گ","ğ":"غ",
    "h":"ھ","i":"ى","ı":"ى","j":"ج","k":"ك","l":"ل","m":"م","n":"ن","ñ":"ڭ","o":"و",
    "ö":"ۆ","p":"پ","q":"ق","r":"ر","s":"س","ş":"ش","t":"ت","u":"ۇ","ü":"ۈ","v":"ۋ",
    "w":"ۋ","x":"خ","y":"ي","z":"ز",
}
FORBIDDEN_STATE = re.compile(r"(?:OPEN_HOLD|HOLD_PENDING|AÇIQ/HOLD|HUMAN_REVIEW_REQUIRED|COMMUNITY_REVIEW_REQUIRED|COMPREHENSION_REQUIRED)", re.IGNORECASE)
DECISION_ID = re.compile(br'"decision_id":"(GRCL-V01-[A-Z]+-[0-9A-F]+)"')
MATH_BASE = re.compile(r"(?<!\w)matematika(?!\w)", re.IGNORECASE)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def emitted_json(value: Any) -> bytes:
    return canonical(value) + b"\n"


def payload(value: dict[str, Any], field: str) -> str:
    return sha(canonical({key: item for key, item in value.items() if key != field}))


def rel(path: Path, project: Path) -> str:
    return path.resolve().relative_to(project.resolve()).as_posix()


def binding(path: str, raw: bytes, role: str) -> dict[str, Any]:
    return {"path": path, "bytes": len(raw), "sha256": sha(raw), "role": role}


def read_pin(project: Path, path: str, expected: tuple[int, str, str]) -> bytes:
    raw = (project / path).read_bytes()
    if (len(raw), sha(raw)) != expected[:2]:
        raise RuntimeError(f"input pin mismatch: {path}")
    return raw


def verify_pin(project: Path, path: str, expected: tuple[int, str, str]) -> bytes:
    """Verify large pins without retaining multi-hundred-megabyte inputs."""
    target = project / path
    if target.stat().st_size != expected[0]:
        raise RuntimeError(f"input pin size mismatch: {path}")
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected[1]:
        raise RuntimeError(f"input pin hash mismatch: {path}")
    return target.read_bytes() if expected[0] <= 64 * 1024 * 1024 else b""


def validate_authority(project: Path) -> tuple[dict[str, bytes], list[dict[str, Any]], list[dict[str, Any]]]:
    raws: dict[str, bytes] = {}
    authorities: list[dict[str, Any]] = []
    mechanical: list[dict[str, Any]] = []
    for path, expected in PINS.items():
        raw = verify_pin(project, path, expected)
        raws[path] = raw
        authorities.append({"path": path, "bytes": expected[0], "sha256": expected[1], "role": expected[2]})
    for path, expected in MECHANICAL_PINS.items():
        raw = verify_pin(project, path, expected)
        raws[path] = raw
        mechanical.append({"path": path, "bytes": expected[0], "sha256": expected[1], "role": expected[2]})

    pointer = json.loads(raws["01_authority/language_canons/GLOBAL_PUBLICATION_CURRENT.json"])
    policy = json.loads(raws["04_pipeline/OLP0001_CANON_SELECTION_POLICY_V05.pending.json"])
    architecture = json.loads(raws["04_pipeline/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json"])
    global_summary = json.loads(raws["04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json"])
    if pointer.get("publication_id") != "turkic-global-canon-20260822-v3":
        raise RuntimeError("committed V3 pointer changed")
    if policy.get("policy_id") != "OLP0001-CANON-SELECTION-POLICY-V05":
        raise RuntimeError("V05 policy identity changed")
    canon = policy.get("canon_policy", {})
    if not canon.get("all_service_canons_equal") or [row.get("decision_weight") for row in canon.get("service_canons", [])] != [1] * 6:
        raise RuntimeError("six-equal-canon policy changed")
    if canon.get("turkish", {}).get("role") != "witness_only" or canon.get("turkish", {}).get("tie_break_authority") is not False:
        raise RuntimeError("Turkish witness-only boundary changed")
    if policy.get("human_evidence_policy", {}).get("human_gate") is not False:
        raise RuntimeError("human gate resurrected in V05")
    if policy.get("deterministic_gate_policy", {}).get("human_evidence_presence_is_a_gate") is not False:
        raise RuntimeError("human evidence gate resurrected")
    selected = architecture.get("selected_architecture", {})
    if selected.get("hypothesis_id") != "H4_SPARSE_ADAPTIVE_VARIANTS" or selected.get("linguistic_register_count") != 1:
        raise RuntimeError("selected architecture changed")
    if selected.get("script_profiles") != ["IL-Arab-v0.2", "IL-Cyrl-v0.2", "IL-Latn-v0.2"]:
        raise RuntimeError("architecture script-profile set changed")
    if selected.get("linguistic_variants") != [{"scope": "LX.MATHEMATICS", "variant_id": "V02-SPARSE-LX.MATHEMATICS"}]:
        raise RuntimeError("sparse-variant boundary changed")
    scope = global_summary.get("scope", {})
    if scope != {"first_olp":"OLP-0001", "future_first_olp":"OLP-0114", "future_last_olp":"OLP-0642", "future_unit_count":529, "future_units_covered_by_v01":False, "last_olp":"OLP-0113", "source_inventory_complete_for_scope":True, "unit_count":113}:
        raise RuntimeError("global ledger partial-closure boundary changed")
    counts = global_summary.get("counts", {})
    if counts.get("unmapped_linguistic_records") != 39546 or counts.get("human_dependent_gates") != 0 or counts.get("blocking_decisions") != 0:
        raise RuntimeError("global ledger count boundary changed")
    return raws, authorities, mechanical


def load_catalog_tool() -> Any:
    path = HERE / "CANON_FIRST_CORPUS_DERIVATION_V01.catalog_tool.py"
    spec = importlib.util.spec_from_file_location("canon_first_catalog_tool", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load catalog helper")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def protected_transform(text: str, plain_transform: Callable[[str], str]) -> str:
    out: list[str] = []
    plain: list[str] = []
    index = 0

    def flush() -> None:
        if plain:
            out.append(plain_transform("".join(plain)))
            plain.clear()

    while index < len(text):
        if text[index] in {LRI, RLI, FSI}:
            flush()
            start = index
            depth = 0
            while index < len(text):
                if text[index] in {LRI, RLI, FSI}:
                    depth += 1
                elif text[index] == PDI:
                    depth -= 1
                    if depth == 0:
                        index += 1
                        break
                index += 1
            if depth != 0:
                raise RuntimeError("unclosed bidi isolate")
            out.append(text[start:index])
        else:
            plain.append(text[index])
            index += 1
    flush()
    return "".join(out)


def to_cyrl(text: str) -> str:
    return protected_transform(text, lambda value: "".join(CYRL.get(char, char) for char in value))


def arab_plain(value: str) -> str:
    result: list[str] = []
    at_word_start = True
    initials = {"a":"ئا", "ä":"ئە", "e":"ئە", "i":"ئى", "ı":"ئى", "o":"ئو", "ö":"ئۆ", "u":"ئۇ", "ü":"ئۈ"}
    for char in value:
        lower = "i" if char == "İ" else "ı" if char == "I" else char.lower()
        if lower in ARAB:
            result.append(initials[lower] if at_word_start and lower in initials else ARAB[lower])
            at_word_start = False
        else:
            result.append({",":"،", ";":"؛", "?":"؟"}.get(char, char))
            if char == "-":
                at_word_start = False
            elif char.isspace() or char in "—–:;,.!?()[]{}«»“”":
                at_word_start = True
    return "".join(result)


def to_arab(text: str) -> str:
    return RLI + protected_transform(text, arab_plain) + PDI


def isolates_balanced(text: str) -> bool:
    depth = 0
    for char in text:
        if char in {LRI, RLI, FSI}:
            depth += 1
        elif char == PDI:
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def replace_sparse(text: str) -> tuple[str, int]:
    count = 0

    def transform(plain: str) -> str:
        nonlocal count
        def replace(match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            value = match.group(0)
            return "Riyaziyyat" if value[:1].isupper() else "riyaziyyat"
        return MATH_BASE.sub(replace, plain)

    return protected_transform(text, transform), count


def profile_texts(latn: str) -> dict[str, str]:
    texts = {"Latn": latn, "Cyrl": to_cyrl(latn), "Arab": to_arab(latn)}
    if any(not isolates_balanced(text) for text in texts.values()):
        raise RuntimeError("unbalanced bidi isolate after profile derivation")
    return texts


def formula_rows(unit: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for segment in unit.get("segments", []):
        for token in segment.get("tokens", []):
            token_id = token.get("token_id", "")
            if not token_id.startswith("SRC.MATH."):
                continue
            literal = token.get("literal")
            if not isinstance(literal, str):
                raise RuntimeError(f"{unit.get('unit_id')}/{token_id}: formula literal is not a string")
            raw = literal.encode("utf-8")
            rows.append({
                "token_id": token_id,
                "role": str(token.get("role") or "ordered_source_math_segment"),
                "literal": literal,
                "utf8_bytes": len(raw),
                "sha256": sha(raw),
                "utf8_hex": raw.hex(),
            })
    return rows


def append_formula_replay(latn: str, formulas: list[dict[str, Any]]) -> str:
    latn = unicodedata.normalize("NFC", latn.replace("\r\n", "\n").replace("\r", "\n")).rstrip()
    if formulas:
        visible = [LRI + row["literal"] + PDI for row in formulas]
        latn += "\n\nTam formula qayta-yazım:\n" + "\n".join(visible)
    return latn + "\n"


def predecessor_latn(project: Path, ordinal: int) -> tuple[Path, bytes, str]:
    olp_id = f"OLP-{ordinal:04d}"
    version = "v0.4-working-r2-full" if ordinal == 1 else "v0.4-working-r1"
    directory = project / "05_interlanguage" / "units" / olp_id / "drafts" / version / "scripts"
    candidates = sorted(directory.glob("*.Latn.txt"))
    if len(candidates) != 1:
        raise RuntimeError(f"{olp_id}: expected exactly one predecessor Latn candidate, found {len(candidates)}")
    path = candidates[0]
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    # The historical status phrase is not linguistic content and must never be
    # imported into the successor.  Preserve the actual non-solution meaning.
    text = text.replace("AÇIQ/HOLD qal-ar", "çözüm bu bölüm-de beril-me-ir")
    if FORBIDDEN_STATE.search(text):
        raise RuntimeError(f"{olp_id}: unhandled historical blocking-state phrase in predecessor surface")
    return path, raw, text


def catalog_rows_by_olp(project: Path) -> tuple[Path, bytes, dict[str, list[dict[str, Any]]]]:
    path = project / CATALOG_REL
    if not path.exists():
        raise RuntimeError(f"translation catalog not yet materialized; retry after exact file exists: {CATALOG_REL.as_posix()}")
    helper = load_catalog_tool()
    rows = helper.validate_catalog(project, path, require_full=True)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["olp_id"]].append(row)
    if len(rows) != 4343 or sorted(grouped) != [f"OLP-{ordinal:04d}" for ordinal in range(114, 643)]:
        raise RuntimeError("catalog full-range count/partition changed")
    return path, path.read_bytes(), grouped


def ledger_links(project: Path) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    decision_ids: set[str] = set()
    with (project / "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.decisions.jsonl").open("rb") as handle:
        for raw in handle:
            match = DECISION_ID.search(raw)
            if match:
                decision_ids.add(match.group(1).decode("ascii"))
    if len(decision_ids) != 27752:
        raise RuntimeError(f"global decision-id count mismatch: {len(decision_ids)}")
    decisions_by_olp: dict[str, set[str]] = defaultdict(set)
    links_by_olp: dict[str, list[str]] = defaultdict(list)
    with (project / "04_pipeline/GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_links.jsonl").open("rb") as handle:
        for line_number, raw in enumerate(handle, 1):
            row = json.loads(raw)
            decision_id = row.get("decision_id")
            link_id = row.get("occurrence_link_id")
            olp_id = row.get("occurrence", {}).get("olp_id")
            if (decision_id is not None and decision_id not in decision_ids) or not isinstance(link_id, str) or not isinstance(olp_id, str):
                raise RuntimeError(f"invalid global occurrence link at line {line_number}")
            if decision_id is not None:
                decisions_by_olp[olp_id].add(decision_id)
            links_by_olp[olp_id].append(link_id)
    if sum(map(len, links_by_olp.values())) != 160820:
        raise RuntimeError("global occurrence-link count mismatch")
    return ({key: sorted(value) for key, value in decisions_by_olp.items()}, {key: sorted(value) for key, value in links_by_olp.items()})


def parse_register(raws: dict[str, bytes]) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    def rows(path: str) -> list[dict[str, str]]:
        text = raws[path].decode("utf-8-sig")
        return list(csv.DictReader(text.splitlines(), delimiter="\t"))
    lexemes = rows("03_register/LEXICON.tsv")
    morphemes = rows("03_register/MORPHEMES.tsv")
    profiles = rows("03_register/SCRIPT_PROFILES.tsv")
    if [row["profile_id"] for row in profiles] != ["IL-Latn-v0.2", "IL-Cyrl-v0.2", "IL-Arab-v0.2"]:
        raise RuntimeError("script profile table changed")
    if not any(row.get("lexeme_id") == "LX.MATHEMATICS" and row.get("latn") == "matematika" for row in lexemes):
        raise RuntimeError("LX.MATHEMATICS base row changed")
    return lexemes, morphemes, profiles


def dependencies(latn: str, lexemes: list[dict[str, str]], morphemes: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    folded = unicodedata.normalize("NFKC", latn).casefold()
    lexeme_ids = sorted({row["lexeme_id"] for row in lexemes if row.get("latn") and unicodedata.normalize("NFKC", row["latn"]).casefold() in folded})
    morpheme_ids = sorted({row["morpheme_id"] for row in morphemes if row.get("latn") and row["latn"].casefold() in folded})
    return lexeme_ids, morpheme_ids


def set_hash(values: Iterable[Any]) -> str:
    return sha(canonical(list(values)))


def schema(project: Path, relpath: Path) -> dict[str, Any]:
    return json.loads((project / relpath).read_text(encoding="utf-8"))


def validate_formula_replay(texts: dict[str, str], formulas: list[dict[str, Any]], olp_id: str) -> None:
    for script, text in texts.items():
        for row in formulas:
            if row["literal"] and row["literal"] not in text:
                raise RuntimeError(f"{olp_id}/{script}: exact formula literal absent: {row['token_id']}")


def build_tree(project: Path) -> dict[str, bytes]:
    raws, authority_bindings, mechanical_bindings = validate_authority(project)
    catalog_path, catalog_raw, catalog = catalog_rows_by_olp(project)
    decisions_by_olp, links_by_olp = ledger_links(project)
    lexemes, morphemes, _ = parse_register(raws)
    unit_schema = schema(project, UNIT_SCHEMA_REL)
    receipt_schema = schema(project, RECEIPT_SCHEMA_REL)
    manifest_schema = schema(project, MANIFEST_SCHEMA_REL)
    unit_validator = jsonschema.Draft202012Validator(unit_schema)
    receipt_validator = jsonschema.Draft202012Validator(receipt_schema)
    manifest_validator = jsonschema.Draft202012Validator(manifest_schema)

    outputs: dict[str, bytes] = {}
    manifest_units: list[dict[str, Any]] = []
    semantic_bindings: list[dict[str, Any]] = []
    all_unit_ids: list[str] = []
    source_commits: set[str] = set()
    global_formula_rows: list[dict[str, Any]] = []
    total_semantic_units = 0
    total_formula_bytes = 0
    sparse_count = 0

    for ordinal in range(1, 643):
        olp_id = f"OLP-{ordinal:04d}"
        semantic_rel = f"02_semantics/units/{olp_id}.units.json"
        semantic_raw = (project / semantic_rel).read_bytes()
        semantics = json.loads(semantic_raw)
        if semantics.get("olp_id") != olp_id or not semantics.get("units"):
            raise RuntimeError(f"{olp_id}: semantic identity/topology invalid")
        semantic_binding = binding(semantic_rel, semantic_raw, "exact_frozen_English_typed_semantic_record")
        semantic_bindings.append(semantic_binding)
        source_commit = semantics.get("authority", {}).get("source_commit")
        if not isinstance(source_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", source_commit):
            raise RuntimeError(f"{olp_id}: frozen source commit missing")
        source_commits.add(source_commit)

        micro_rows: list[dict[str, Any]] = []
        formulas: list[dict[str, Any]] = []
        catalog_rows = catalog.get(olp_id, [])
        catalog_by_unit = {row["unit_id"]: row for row in catalog_rows}
        if ordinal >= 114 and list(catalog_by_unit) != [unit["unit_id"] for unit in semantics["units"]]:
            raise RuntimeError(f"{olp_id}: catalog/semantic unit topology mismatch")
        for unit in semantics["units"]:
            unit_id = unit["unit_id"]
            all_unit_ids.append(unit_id)
            unit_formulas = formula_rows(unit)
            formulas.extend(unit_formulas)
            global_formula_rows.extend({"olp_id": olp_id, "unit_id": unit_id, **row} for row in unit_formulas)
            total_formula_bytes += sum(row["utf8_bytes"] for row in unit_formulas)
            if ordinal >= 114:
                prose = catalog_by_unit[unit_id]["latn_prose"]
                prose_sha: str | None = sha(prose.encode("utf-8"))
            else:
                prose = None
                prose_sha = None
            micro_rows.append({
                "unit_id": unit_id,
                "source_locator": unit["source_locator"],
                "semantic_core_sha256": sha(unit["semantic_core"].encode("utf-8")),
                "unit_payload_sha256": sha(canonical(unit)),
                "latn_prose": prose,
                "latn_prose_sha256": prose_sha,
                "formula_inventory": unit_formulas,
                "formula_inventory_sha256": set_hash([{"token_id": row["token_id"], "sha256": row["sha256"]} for row in unit_formulas]),
            })
        total_semantic_units += len(micro_rows)

        if ordinal <= 113:
            candidate_path, candidate_raw, latn = predecessor_latn(project, ordinal)
            candidate_binding = binding(rel(candidate_path, project), candidate_raw, "reversible_predecessor_Latn_surface_candidate_not_status_or_verdict_authority")
            latn_inputs = [candidate_binding]
            catalog_hashes: list[str] = []
            mode = "EXACT_PREDECESSOR_LATN_CANDIDATE_REDERIVED"
            latn_origin = "exact_predecessor_surface_candidate_reselected_without_status_authority"
        else:
            latn = f"{olp_id}\n\n" + "\n\n".join(f"{index}. {row['latn_prose']}" for index, row in enumerate(catalog_rows, 1))
            candidate_binding = None
            latn_inputs = []
            catalog_hashes = [row["row_payload_sha256"] for row in catalog_rows]
            mode = "DIRECT_TYPED_SEMANTICS_LATN_CATALOG"
            latn_origin = "hash_bound_actual_interlanguage_translation_catalog"

        latn = append_formula_replay(latn, formulas)
        if FORBIDDEN_STATE.search(latn):
            raise RuntimeError(f"{olp_id}: forbidden historical blocking state reached successor surface")
        base_texts = profile_texts(latn)
        validate_formula_replay(base_texts, formulas, olp_id)
        variant_latn, trigger_count = replace_sparse(latn)
        variant_texts = profile_texts(variant_latn) if trigger_count else {}
        if variant_texts:
            validate_formula_replay(variant_texts, formulas, olp_id)
            sparse_count += 1

        base_bindings: list[dict[str, Any]] = []
        variant_bindings: list[dict[str, Any]] = []
        profile_objects: dict[str, Any] = {}
        profile_ids = {"Latn":"IL-Latn-v0.2", "Cyrl":"IL-Cyrl-v0.2", "Arab":"IL-Arab-v0.2"}
        for script in ("Latn", "Cyrl", "Arab"):
            path = (OUTPUT_REL / "scripts" / script / f"{olp_id}.txt").as_posix()
            raw = base_texts[script].encode("utf-8")
            outputs[path] = raw
            item = binding(path, raw, f"derived_{script}_script_profile_surface")
            base_bindings.append(item)
            profile_objects[script] = {
                "profile_id": profile_ids[script], "path": path, "bytes": len(raw), "sha256": sha(raw),
                "formula_literals_replayed": True, "formula_literal_count": len(formulas),
            }
            if trigger_count:
                variant_path = (OUTPUT_REL / "variants" / "V02-SPARSE-LX.MATHEMATICS" / script / f"{olp_id}.txt").as_posix()
                variant_raw = variant_texts[script].encode("utf-8")
                outputs[variant_path] = variant_raw
                variant_bindings.append(binding(variant_path, variant_raw, f"reversible_LX.MATHEMATICS_sparse_{script}_overlay"))

        lexeme_ids, morpheme_ids = dependencies(latn, lexemes, morphemes)
        unit_document: dict[str, Any] = {
            "$schema": "CANON_FIRST_CORPUS_DERIVATION_V01.unit.schema.json",
            "schema_version": "canon-first-corpus-derived-unit-v1",
            "olp_id": olp_id,
            "architecture": {
                "hypothesis_id": "H4_SPARSE_ADAPTIVE_VARIANTS", "linguistic_register_count": 1,
                "script_profiles": ["IL-Latn-v0.2", "IL-Cyrl-v0.2", "IL-Arab-v0.2"],
                "script_profiles_are_not_registers": True, "semantic_core_count": 1, "unknowns_are_nonblocking": True,
            },
            "semantic_record": semantic_binding,
            "derivation": {
                "mode": mode, "latn_input_bindings": latn_inputs, "catalog_row_payload_sha256s": catalog_hashes,
                "historical_status_or_verdict_authority": False,
                "formula_source": "exact_SRC.MATH_literals_from_frozen_English_typed_semantics",
            },
            "semantic_units": micro_rows,
            "profile_surfaces": profile_objects,
            "sparse_variant": {
                "variant_id": "V02-SPARSE-LX.MATHEMATICS", "subject_identifier": "LX.MATHEMATICS",
                "applicable": bool(trigger_count), "trigger_occurrence_count": trigger_count,
                "base_form": "matematika", "variant_form": "riyaziyyat",
                "overlays": [
                    {"profile_id": profile_ids[script], "path": item["path"], "bytes": item["bytes"], "sha256": item["sha256"], "formula_literals_replayed": True, "formula_literal_count": len(formulas)}
                    for script, item in zip(("Latn", "Cyrl", "Arab"), variant_bindings)
                ],
                "reversible": True,
            },
            "register_dependencies": {
                "lexeme_row_ids": lexeme_ids, "lexeme_row_set_sha256": set_hash(lexeme_ids),
                "morpheme_row_ids": morpheme_ids, "morpheme_row_set_sha256": set_hash(morpheme_ids),
                "script_profile_ids": ["IL-Latn-v0.2", "IL-Cyrl-v0.2", "IL-Arab-v0.2"],
                "mechanical_data_not_independent_selection_authority": True,
            },
            "claim_boundary": "Provisional actual interlanguage construction over exact frozen semantics. V3 source-body overlay and global-ledger extension for OLP-0114..0642 remain deterministic nonblocking successor work; no human validation, comprehension, finality, or exhaustive canon closure is claimed.",
        }
        unit_document["document_payload_sha256"] = payload(unit_document, "document_payload_sha256")
        unit_validator.validate(unit_document)
        unit_path = (OUTPUT_REL / "units" / f"{olp_id}.json").as_posix()
        unit_raw = emitted_json(unit_document)
        outputs[unit_path] = unit_raw
        unit_binding = binding(unit_path, unit_raw, "derived_structured_unit_record")

        decision_ids = decisions_by_olp.get(olp_id, []) if ordinal <= 113 else []
        occurrence_ids = links_by_olp.get(olp_id, []) if ordinal <= 113 else []
        receipt: dict[str, Any] = {
            "$schema": "CANON_FIRST_CORPUS_DERIVATION_V01.receipt.schema.json",
            "schema_version": "canon-first-corpus-unit-receipt-v1", "olp_id": olp_id,
            "state": "AUTONOMOUS_PROVISIONAL_CONSTRUCTION_COMPLETE", "human_gate": False,
            "source_receipt": {
                "semantic_record": semantic_binding, "semantic_unit_count": len(micro_rows),
                "semantic_unit_id_set_sha256": set_hash([row["unit_id"] for row in micro_rows]),
                "formula_literal_count": len(formulas),
                "formula_literal_inventory_sha256": set_hash([{"token_id": row["token_id"], "sha256": row["sha256"]} for row in formulas]),
                "latn_origin": latn_origin, "historical_status_authority": False,
            },
            "choice_receipt": {
                "policy_id": "OLP0001-CANON-SELECTION-POLICY-V05",
                "decision_state": "CURRENT_LEDGER_PROVISIONAL_RETAIN_REDERIVATION" if ordinal <= 113 else "NEW_CATALOG_PROVISIONAL_CONSTRUCTION_LEDGER_EXTENSION_PENDING_NONBLOCKING",
                "motivation": (
                    "Rederive the exact bound predecessor Latn candidate because the current global ledger provisionally retains its exact occurrence profiles and binds every affected decision/occurrence for OLP-0001..OLP-0113; discard all predecessor status/verdict claims and preserve an exact rollback."
                    if ordinal <= 113 else
                    "Construct actual Latn interlanguage prose directly from this unit's exact frozen typed semantics because the current global ledger explicitly does not cover OLP-0114..OLP-0642; preserve every semantic/formula identity, record the open source-body overlay, and choose the smallest reversible nonblocking successor rather than invent canon-closure credit."
                ),
                "uncertainty": (
                    "Per-choice six-canon closure remains partial exactly as recorded by the bound global-ledger decision IDs; unknown evidence has zero weight and does not block this provisional rederivation."
                    if ordinal <= 113 else
                    "The current global ledger has no disposition coverage for this OLP and the V02 source-body overlay is not yet bound; this is explicit versioned uncertainty, not a human or publication gate."
                ),
                "global_ledger_scope_covered": ordinal <= 113, "global_decision_ids": decision_ids,
                "global_decision_id_set_sha256": set_hash(decision_ids), "global_occurrence_link_ids": occurrence_ids,
                "global_occurrence_link_id_set_sha256": set_hash(occurrence_ids), "unknown_evidence_nonblocking": True,
                "source_body_overlay_bound": False, "final_canon_closure_claimed": False, "human_evidence_used": False,
            },
            "dependency_receipt": {
                "semantic_record_sha256": semantic_binding["sha256"], "lexeme_row_ids": lexeme_ids, "morpheme_row_ids": morpheme_ids,
                "profile_ids": ["IL-Latn-v0.2", "IL-Cyrl-v0.2", "IL-Arab-v0.2"],
                "base_surface_set_sha256": set_hash(base_bindings), "variant_surface_set_sha256": set_hash(variant_bindings),
            },
            "rollback_receipt": {
                "reversible": True, "base_rebuild_command": "python 05_interlanguage/CANON_FIRST_CORPUS_DERIVATION_V01.builder.py --project-root .",
                "unit_rebuild_scope": olp_id, "prior_latn_binding": candidate_binding,
                "catalog_row_payload_sha256s": catalog_hashes, "sparse_variant_removal_restores_base_sha256s": True,
            },
            "artifact_receipt": {"unit_record": unit_binding, "base_surfaces": base_bindings, "variant_surfaces": variant_bindings},
            "machine_qa": {
                "semantic_identity": True, "formula_byte_replay": True, "three_profile_derivation": True,
                "bidi_balance": True, "human_gate_absent": True, "historical_hold_state_absent": True, "result": "PASS",
            },
        }
        receipt["receipt_payload_sha256"] = payload(receipt, "receipt_payload_sha256")
        receipt_validator.validate(receipt)
        receipt_path = (OUTPUT_REL / "receipts" / f"{olp_id}.receipt.json").as_posix()
        receipt_raw = emitted_json(receipt)
        outputs[receipt_path] = receipt_raw
        receipt_binding = binding(receipt_path, receipt_raw, "per_unit_source_choice_dependency_rollback_receipt")
        artifacts = [unit_binding, receipt_binding, *base_bindings, *variant_bindings]
        manifest_units.append({
            "olp_id": olp_id, "semantic_record": semantic_binding, "unit_record": unit_binding, "receipt": receipt_binding,
            "base_surfaces": base_bindings, "variant_surfaces": variant_bindings,
            "semantic_unit_count": len(micro_rows), "formula_token_count": len(formulas), "catalog_row_count": len(catalog_rows),
            "derivation_mode": mode, "unit_artifact_set_sha256": set_hash(artifacts),
        })

    catalog_binding = binding(CATALOG_REL.as_posix(), catalog_raw, "hash_bound_actual_interlanguage_Latn_translation_catalog_OLP0114_0642")
    manifest: dict[str, Any] = {
        "$schema": "CANON_FIRST_CORPUS_DERIVATION_V01.manifest.schema.json",
        "schema_version": "canon-first-corpus-derivation-manifest-v1",
        "corpus_id": "CANON-FIRST-CORPUS-DERIVATION-V01",
        "state": "AUTONOMOUS_PROVISIONAL_CORPUS_MATERIALIZED_SOURCE_BODY_OVERLAY_PENDING_NONBLOCKING",
        "authority_bindings": authority_bindings, "mechanical_data_bindings": mechanical_bindings,
        "semantic_inventory": {
            "first_olp": "OLP-0001", "last_olp": "OLP-0642", "olp_count": 642,
            "semantic_unit_count": total_semantic_units, "record_binding_set_sha256": set_hash(semantic_bindings),
            "unit_id_set_sha256": set_hash(all_unit_ids), "source_commit_set": sorted(source_commits),
            "frozen_English_is_semantic_authority": True,
        },
        "translation_catalog": {
            "binding": catalog_binding, "first_olp": "OLP-0114", "last_olp": "OLP-0642", "olp_count": 529,
            "row_count": 4343, "row_payload_set_sha256": set_hash([row["row_payload_sha256"] for olp in sorted(catalog) for row in catalog[olp]]),
            "actual_interlanguage_prose": True, "English_fallback_permitted": False,
        },
        "architecture": {
            "hypothesis_id": "H4_SPARSE_ADAPTIVE_VARIANTS", "architecture_credit": "SEED_SCOPE_PROVISIONAL_ONLY",
            "linguistic_register_count": 1, "script_profile_count": 3,
            "script_profiles": ["IL-Latn-v0.2", "IL-Cyrl-v0.2", "IL-Arab-v0.2"],
            "variant_ids": ["V02-SPARSE-LX.MATHEMATICS"], "reversible": True, "human_action_required": False,
        },
        "global_ledger_boundary": {
            "covered_first_olp": "OLP-0001", "covered_last_olp": "OLP-0113", "covered_olp_count": 113,
            "future_first_olp": "OLP-0114", "future_last_olp": "OLP-0642", "future_olp_count": 529,
            "future_units_covered": False, "unmapped_linguistic_records": 39546, "source_body_overlay_bound": False,
            "recomputation_required": True, "unknowns_block": False,
        },
        "counts": {
            "olp_records": 642, "existing_candidates_rederived": 113, "new_olp_records_materialized": 529,
            "semantic_units": total_semantic_units, "base_script_surfaces": 1926,
            "sparse_variant_olp_records": sparse_count, "sparse_variant_script_surfaces": sparse_count * 3,
            "receipts": 642, "human_gates": 0, "blocking_unknowns": 0, "final_canon_closure_claims": 0,
        },
        "formula_preservation": {
            "source_formula_token_count": len(global_formula_rows), "source_formula_literal_bytes": total_formula_bytes,
            "source_formula_inventory_sha256": set_hash([
                {"olp_id": row["olp_id"], "unit_id": row["unit_id"], "token_id": row["token_id"], "sha256": row["sha256"]}
                for row in global_formula_rows
            ]),
            "each_base_profile_replays_every_literal": True, "variants_preserve_formula_bytes": True,
        },
        "units": manifest_units,
        "generation_contract": {
            "canonical_json": "utf8-sort-keys-compact-no-ascii-escapes-lf-v1", "jsonl": "one-canonical-object-per-LF-line-v1",
            "write_rule": "atomic_replace_generated_successor_tree_only", "two_build_identity_required": True,
            "catalog_rebinding": "exact_path_bytes_sha256_and_per-row-payload",
            "source_body_overlay_rebinding": "additive_successor_version_recompute_same_642_semantic_identities",
        },
        "claim_boundary": "This is a reversible actual-prose corpus derivation over the exact frozen English semantic inventory. The current global ledger closes inventory only through OLP-0113 and leaves 39,546 linguistic records unmapped; no final/exhaustive canon closure is claimed before the V02 source-body overlay and additive global-ledger extension. Those unknowns are explicit and nonblocking. Turkish is witness-only, six service canons are equal, scripts are profiles rather than registers, and no human review, measurement, approval, or action gates construction or publication.",
        "readiness": {
            "construction_complete": True, "machine_QA_required": True, "human_review_required": False,
            "publication_may_be_blocked_by_human_action": False, "source_body_overlay_absence_blocks_publication": False,
            "final_canon_closure": False,
        },
    }
    manifest["document_payload_sha256"] = payload(manifest, "document_payload_sha256")
    manifest_validator.validate(manifest)
    outputs[MANIFEST_REL.as_posix()] = emitted_json(manifest)
    return outputs


def tree_hash(outputs: dict[str, bytes]) -> str:
    return set_hash([{"path": path, "bytes": len(raw), "sha256": sha(raw)} for path, raw in sorted(outputs.items())])


def write_tree(project: Path, output_root: Path, outputs: dict[str, bytes]) -> None:
    output_root = output_root.resolve()
    expected_default = (project / OUTPUT_REL).resolve()
    if output_root == project.resolve() or project.resolve() not in output_root.parents:
        raise RuntimeError("output root must be a narrow descendant of the project")
    output_root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="canon-first-corpus-v01-", dir=output_root.parent) as temporary:
        stage = Path(temporary) / "tree"
        stage.mkdir()
        prefix = OUTPUT_REL.as_posix() + "/"
        for path, raw in outputs.items():
            if not path.startswith(prefix):
                raise RuntimeError(f"unexpected generated path: {path}")
            target = stage / path[len(prefix):]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        if output_root.exists():
            if output_root != expected_default and "canon_first_corpus" not in output_root.name:
                raise RuntimeError("refusing to replace an unrecognized output directory")
            shutil.rmtree(output_root)
        shutil.move(str(stage), str(output_root))


def compare_tree(project: Path, outputs: dict[str, bytes]) -> None:
    root = project / OUTPUT_REL
    expected = {path[len(OUTPUT_REL.as_posix()) + 1:]: raw for path, raw in outputs.items()}
    actual_files = sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []
    actual_names = [path.relative_to(root).as_posix() for path in actual_files]
    if actual_names != sorted(expected):
        raise RuntimeError("generated tree file inventory differs")
    for path in actual_files:
        name = path.relative_to(root).as_posix()
        if path.read_bytes() != expected[name]:
            raise RuntimeError(f"generated tree byte mismatch: {name}")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    result.add_argument("--project-root", default=str(PROJECT))
    result.add_argument("--output-dir")
    result.add_argument("--check", action="store_true")
    return result


def main() -> int:
    args = parser().parse_args()
    project = Path(args.project_root).resolve()
    outputs = build_tree(project)
    digest = tree_hash(outputs)
    if args.check:
        if args.output_dir:
            raise RuntimeError("--check and --output-dir are mutually exclusive")
        compare_tree(project, outputs)
        verb = "CHECK"
    else:
        output = Path(args.output_dir).resolve() if args.output_dir else project / OUTPUT_REL
        write_tree(project, output, outputs)
        verb = "BUILD"
    manifest = json.loads(outputs[MANIFEST_REL.as_posix()])
    print(
        f"PASS {verb} corpus={manifest['counts']['olp_records']} semantic_units={manifest['counts']['semantic_units']} "
        f"formulas={manifest['formula_preservation']['source_formula_token_count']} variants={manifest['counts']['sparse_variant_olp_records']} "
        f"files={len(outputs)} tree_sha256={digest} manifest_payload={manifest['document_payload_sha256']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
