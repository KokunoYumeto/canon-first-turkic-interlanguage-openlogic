#!/usr/bin/env python3
"""Canon-bound, formula-safe script projections for the Inter-Turkic reader.

Latin is the linguistic source surface.  Unambiguous selected forms from
LEXICON.tsv and MORPHEMES.tsv are projected through their explicit Cyrl/Arab
columns first.  Residual prose is then projected character by character.
Existing bidi isolates and newly detected formula/code spans are byte-preserved.

This module does not use Turkish text.  The six service canons informed the
register tables; Turkish remains a separately bound witness only.
"""
from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
REGISTER = PROJECT / "03_register"
LRI, RLI, FSI, PDI = "\u2066", "\u2067", "\u2068", "\u2069"
LATN_FORMULA_HEADING = "Tam formula qayta-yazım:"


CYRL = {
    "A": "А", "a": "а", "Ä": "Ә", "ä": "ә", "Â": "А", "â": "а",
    "B": "Б", "b": "б", "C": "Ж", "c": "ж", "Ç": "Ч", "ç": "ч",
    "D": "Д", "d": "д", "E": "Е", "e": "е", "É": "Е", "é": "е",
    "F": "Ф", "f": "ф", "G": "Г", "g": "г", "Ğ": "Ғ", "ğ": "ғ",
    "Ġ": "Ғ", "ġ": "ғ", "H": "Ҳ", "h": "ҳ", "I": "И", "i": "и",
    "İ": "И", "ı": "ы", "J": "Ж", "j": "ж", "K": "К", "k": "к",
    "L": "Л", "l": "л", "Ł": "Л", "ł": "л", "M": "М", "m": "м",
    "N": "Н", "n": "н", "Ñ": "Ң", "ñ": "ң", "Ň": "Ң", "ň": "ң",
    "Ŋ": "Ң", "ŋ": "ң", "O": "О", "o": "о", "Ö": "Ө", "ö": "ө",
    "P": "П", "p": "п", "Q": "Қ", "q": "қ", "R": "Р", "r": "р",
    "S": "С", "s": "с", "Ş": "Ш", "ş": "ш", "T": "Т", "t": "т",
    "U": "У", "u": "у", "Ü": "Ү", "ü": "ү", "V": "В", "v": "в",
    "W": "В", "w": "в", "X": "Х", "x": "х", "Y": "Й", "y": "й",
    "Ý": "Й", "ý": "й", "Z": "З", "z": "з", "Ə": "Ә", "ə": "ә",
}

ARAB = {
    "a": "ا", "ä": "ە", "â": "ا", "b": "ب", "c": "ج", "ç": "چ",
    "d": "د", "e": "ە", "é": "ې", "ə": "ە", "f": "ف", "g": "گ",
    "ğ": "غ", "ġ": "غ", "h": "ھ", "i": "ى", "ı": "ى", "j": "ج",
    "k": "ك", "l": "ل", "ł": "ل", "m": "م", "n": "ن", "ñ": "ڭ",
    "ň": "ڭ", "ŋ": "ڭ", "o": "و", "ö": "ۆ", "p": "پ", "q": "ق",
    "r": "ر", "s": "س", "ş": "ش", "t": "ت", "u": "ۇ", "ü": "ۈ",
    "v": "ۋ", "w": "ۋ", "x": "خ", "y": "ي", "ý": "ي", "z": "ز",
}

ARAB_INITIAL = {
    "a": "ئا", "ä": "ئە", "â": "ئا", "e": "ئە", "é": "ئې", "ə": "ئە",
    "i": "ئى", "ı": "ئى", "o": "ئو", "ö": "ئۆ", "u": "ئۇ", "ü": "ئۈ",
}

_FORMULA_PATTERNS = [
    re.compile(
        r"(?s)\\begin\{(?:equation\*?|align\*?|displaymath|gather\*?|multline\*?)\}"
        r".*?\\end\{(?:equation\*?|align\*?|displaymath|gather\*?|multline\*?)\}"
    ),
    re.compile(r"(?s)\\\(.*?\\\)|\\\[.*?\\\]"),
    re.compile(r"(?s)(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$(?!\$).*?(?<!\\)\$"),
    re.compile(r"\\[A-Za-z@]+\*?(?:\[[^\]\n]*\])?(?:\{[^{}\n]*\})*"),
    re.compile(r"(?<![\w])[^\s,;:()\[\]{}]+[₀-₉ₐₑₒₓᵢⱼₖₗₘₙₚᵣₛᵤᵥ]+[^\s,;:()\[\]{}]*"),
]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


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


def protected_transform(text: str, plain_transform: Callable[[str], str]) -> str:
    """Transform only text outside existing nested bidi isolates."""
    if not isolates_balanced(text):
        raise RuntimeError("unbalanced bidi isolate before script projection")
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


def _protect_plain_formulas(value: str) -> str:
    candidates: list[tuple[int, int]] = []
    for pattern in _FORMULA_PATTERNS:
        candidates.extend((match.start(), match.end()) for match in pattern.finditer(value))
    candidates.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    chosen: list[tuple[int, int]] = []
    cursor = -1
    for start, end in candidates:
        if start < cursor or start == end:
            continue
        chosen.append((start, end))
        cursor = end
    if not chosen:
        return value
    out: list[str] = []
    cursor = 0
    for start, end in chosen:
        out.extend((value[cursor:start], LRI, value[start:end], PDI))
        cursor = end
    out.append(value[cursor:])
    return "".join(out)


def add_formula_isolates(text: str) -> str:
    """Add LTR isolates around unisolated TeX/code/math spans without changing visible text."""
    enhanced = protected_transform(text, _protect_plain_formulas)
    if not isolates_balanced(enhanced):
        raise RuntimeError("formula isolation produced unbalanced controls")
    return enhanced


def _read_table(filename: str) -> list[dict[str, str]]:
    with (REGISTER / filename).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _upper_first(value: str) -> str:
    chars = list(value)
    for index, char in enumerate(chars):
        if char.isalpha():
            chars[index] = char.upper()
            break
    return "".join(chars)


@lru_cache(maxsize=2)
def _table_rules(script: str) -> tuple[tuple[re.Pattern[str], dict[str, str]], tuple[tuple[str, str], ...], tuple[str, ...]]:
    column = script.casefold()
    if column not in {"cyrl", "arab"}:
        raise ValueError(script)
    grouped: dict[str, set[str]] = {}
    originals: dict[str, str] = {}
    for row in _read_table("LEXICON.tsv"):
        source = unicodedata.normalize("NFC", row["latn"].strip())
        target = unicodedata.normalize("NFC", row[column].strip())
        if not source or not target:
            continue
        key = source.casefold()
        originals.setdefault(key, source)
        grouped.setdefault(key, set()).add(target)
    conflicts = tuple(sorted(key for key, values in grouped.items() if len(values) != 1))
    unique = {key: next(iter(values)) for key, values in grouped.items() if len(values) == 1}
    mapping: dict[str, str] = {}
    for key, target in unique.items():
        source = originals[key]
        mapping[source] = target
        titled = _upper_first(source)
        if titled != source:
            mapping[titled] = _upper_first(target) if script == "Cyrl" else target
    alternatives = sorted(mapping, key=lambda item: (-len(item), item))
    if alternatives:
        pattern = re.compile(
            r"(?<![\wʻ’])(" + "|".join(re.escape(item) for item in alternatives) + r")(?![\wʻ’])",
        )
    else:
        pattern = re.compile(r"(?!)")
    morphemes: dict[str, str] = {}
    for row in _read_table("MORPHEMES.tsv"):
        source = unicodedata.normalize("NFC", row["latn"].strip())
        target = unicodedata.normalize("NFC", row[column].strip())
        if source and target:
            if source in morphemes and morphemes[source] != target:
                raise RuntimeError(f"conflicting morpheme projection: {source}")
            morphemes[source] = target
    morph_rules = tuple(sorted(morphemes.items(), key=lambda item: (-len(item[0]), item[0])))
    return (pattern, mapping), morph_rules, conflicts


def table_conflicts(script: str) -> tuple[str, ...]:
    return _table_rules(script)[2]


def _apply_tables(value: str, script: str) -> str:
    (pattern, mapping), morphemes, _ = _table_rules(script)

    def replace_lexeme(match: re.Match[str]) -> str:
        source = match.group(0)
        return mapping[source]

    value = pattern.sub(replace_lexeme, value)
    for source, target in morphemes:
        value = value.replace(source, target)
    return value


def cyrl_plain(value: str) -> str:
    value = _apply_tables(value, "Cyrl")
    return "".join(CYRL.get(char, char) for char in value)


def arab_plain(value: str) -> str:
    value = _apply_tables(value, "Arab")
    result: list[str] = []
    at_word_start = True
    for char in value:
        lower = "i" if char == "İ" else "ı" if char == "I" else char.lower()
        if lower in ARAB:
            result.append(ARAB_INITIAL.get(lower, ARAB[lower]) if at_word_start else ARAB[lower])
            at_word_start = False
            continue
        result.append({",": "،", ";": "؛", "?": "؟"}.get(char, char))
        name = unicodedata.name(char, "")
        if "ARABIC" in name and unicodedata.category(char).startswith("L"):
            at_word_start = False
        elif char == "-":
            at_word_start = False
        elif char.isspace() or char in "—–:;,.!?()[]{}«»“”/":
            at_word_start = True
    return "".join(result)


def profile_texts(latn: str) -> dict[str, str]:
    # Normalize only prose.  Protected source formulas may intentionally carry
    # CRLF or a non-NFC literal and must remain byte-identical.
    normalized = protected_transform(
        latn,
        lambda value: unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n")),
    )
    enhanced = add_formula_isolates(normalized)
    cyrl = protected_transform(enhanced, cyrl_plain)
    arab_inner = protected_transform(enhanced, arab_plain)
    texts = {
        "Latn": enhanced,
        "Cyrl": cyrl,
        "Arab": RLI + arab_inner + PDI,
    }
    for script, text in texts.items():
        if not isolates_balanced(text):
            raise RuntimeError(f"{script}: unbalanced bidi isolates after projection")
    for script, text in (("Latn", enhanced), ("Cyrl", cyrl), ("Arab", arab_inner)):
        def require_plain_nfc(value: str) -> str:
            if value != unicodedata.normalize("NFC", value):
                raise RuntimeError(f"{script}: projected prose is not NFC")
            return value
        protected_transform(text, require_plain_nfc)
    return texts


def formula_heading(script: str) -> str:
    return strip_controls(profile_texts(LATN_FORMULA_HEADING)[script]).strip()


def strip_controls(value: str) -> str:
    return value.translate({ord(LRI): None, ord(RLI): None, ord(FSI): None, ord(PDI): None})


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
            rows.append(
                {
                    "token_id": token_id,
                    "role": str(token.get("role") or "ordered_source_math_segment"),
                    "literal": literal,
                    "utf8_bytes": len(raw),
                    "sha256": sha(raw),
                    "utf8_hex": raw.hex(),
                }
            )
    return rows


def append_formula_replay(latn: str, formulas: list[dict[str, Any]]) -> str:
    latn = unicodedata.normalize("NFC", latn.replace("\r\n", "\n").replace("\r", "\n")).rstrip()
    if formulas:
        visible = [LRI + row["literal"] + PDI for row in formulas]
        latn += "\n\n" + LATN_FORMULA_HEADING + "\n" + "\n".join(visible)
    return latn + "\n"


def validate_formula_replay(texts: dict[str, str], formulas: list[dict[str, Any]], identity: str) -> None:
    for script, text in texts.items():
        for row in formulas:
            marker = LRI + row["literal"] + PDI
            if marker not in text:
                raise RuntimeError(f"{identity}/{script}/{row['token_id']}: exact formula replay missing")
        if not isolates_balanced(text):
            raise RuntimeError(f"{identity}/{script}: isolate imbalance")


def unisolated_latin_letters(text: str, script: str) -> list[tuple[int, str]]:
    """Return Latin letters in prose, excluding formula/identifier LTR islands."""
    if script == "Arab":
        if not (text.startswith(RLI) and text.endswith(PDI)):
            raise RuntimeError("Arabic profile lacks one outer RTL isolate")
        text = text[1:-1]
    depth = 0
    findings: list[tuple[int, str]] = []
    for index, char in enumerate(text):
        if char in {LRI, RLI, FSI}:
            depth += 1
        elif char == PDI:
            depth -= 1
        elif depth == 0 and "LATIN" in unicodedata.name(char, "") and unicodedata.category(char).startswith("L"):
            findings.append((index, char))
    return findings
