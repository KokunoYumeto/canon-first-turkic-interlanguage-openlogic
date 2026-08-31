#!/usr/bin/env python3
"""Build the genuinely typeset v2.2.0 OLP-0001..0722 Inter-Turkic PDFs.

The reader uses the validated V03 base surfaces and the sparse mathematics
lexical variant.  Reader-body mathematical isolates are executed through the
frozen Open Logic macro stack.  The 40,123 exact protected literals remain in
the provenance inventory and are deliberately *not* dumped into the reader.
Only source directives that the prose explicitly discusses are shown as code.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PROFILED = HERE / "canon_first_corpus_olp0722" / "scripts"
VARIANTS = HERE / "canon_first_corpus_olp0722" / "variants" / "V02-SPARSE-LX.MATHEMATICS"
PROFILE_MODULE = HERE / "INTERTURKIC_SCRIPT_PROFILES_V03.py"
AUTHORITY_MANIFEST = (
    PROJECT.parent / "open_logic" / "olp_tr_9620cc7" / "control" / "CLOSURE_0722.csv"
)
TMP = PROJECT / "tmp" / "pdfs"
RELEASE_ROOT = HERE / "releases" / "canon_first_interturkic_olp0722_v03"
OUTPUT = RELEASE_ROOT / "artifacts"
QA_ROOT = RELEASE_ROOT / "qa"
TMP = PROJECT / "tmp" / "pdfs" / "olp0722_v22"
OPEN_LOGIC_REPO = PROJECT.parent / "open_logic" / "olp_tr_9620cc7" / "repo"
OPEN_LOGIC_STYLE = OPEN_LOGIC_REPO / "sty" / "open-logic"
DOI_RESERVATION = RELEASE_ROOT / "ZENODO_DRAFT_RESERVATION.json"
SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
CONCEPT_DOI = "10.5281/zenodo.22104592"
REPOSITORY_URL = "https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic"

EXECUTABLE_ENVIRONMENTS = {
    "align",
    "align*",
    "derivation",
    "enumerate",
    "gather*",
    "multline*",
    "prooftree",
}

# These are literal source directives discussed by the translated prose.  They
# must be visibly intentional code, never accidentally executed or counted as
# leaked mathematics.  Proof constructors outside a complete proof-tree block
# are likewise source snippets rather than standalone mathematical expressions.
SOURCE_COMMANDS = {
    "AxiomC",
    "BinaryInfC",
    "DeduceC",
    "DisplayProof",
    "OLEndChapterHook",
    "OLEndPartHook",
    "RightLabel",
    "UnaryInfC",
    "begin",
    "citet",
    "citep",
    "documentclass",
    "end",
    "iftag",
    "noLine",
    "olasset",
    "olchapter",
    "olfileid",
    "oliflabeldef",
    "olimport",
    "ollabel",
    "olref",
    "olsection",
    "tagendprob",
    "tagitem",
    "tagprob",
    "usetoken",
}

SOURCE_CODE_EXCEPTIONS: list[dict[str, str]] = []
FORMULA_INVENTORY: list[dict[str, Any]] = []
RENDER_COUNTS: Counter[str] = Counter()

SCRIPT_CONFIG = {
    "Latn": {
        "label": "Latin script profile",
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
        "lang": "und-Latn",
        "rtl": False,
    },
    "Cyrl": {
        "label": "Cyrillic script profile",
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
        "lang": "und-Cyrl",
        "rtl": False,
    },
    "Arab": {
        "label": "Arabic script profile",
        "filename": "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
        "lang": "und-Arab",
        "rtl": True,
    },
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def closure_rows() -> list[dict[str, str]]:
    rows = list(csv.DictReader(AUTHORITY_MANIFEST.open("r", encoding="utf-8-sig", newline="")))
    expected = [f"OLP-{number:04d}" for number in range(1, 723)]
    ids = [row.get("closure_id") or row.get("olp_id") for row in rows]
    if ids != expected:
        raise RuntimeError("authority closure is not exact OLP-0001..0722")
    return rows


@lru_cache(maxsize=1)
def profile_module() -> Any:
    spec = importlib.util.spec_from_file_location("interturkic_script_profiles_v03", PROFILE_MODULE)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load V03 profile module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def surface_path(script: str, number: int) -> Path:
    return PROFILED / script / f"OLP-{number:04d}.txt"


def variant_surface_path(script: str, number: int) -> Path:
    return VARIANTS / script / f"OLP-{number:04d}.txt"


def tex_escape(value: str, breakable: bool = False, preserve_dashes: bool = False) -> str:
    if not preserve_dashes:
        value = value.translate({ord("‐"): "-", ord("‑"): "-", ord("–"): "-", ord("—"): "-", ord("−"): "-"})
    mapping = {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "$": r"\$",
        "&": r"\&",
        "#": r"\#",
        "%": r"\%",
        "_": r"\_",
        "^": r"\textasciicircum{}",
        "~": r"\textasciitilde{}",
    }
    pieces: list[str] = []
    for char in value:
        pieces.append(mapping.get(char, char))
        if breakable and char in {"\\", "{", "}", ",", ";", "=", "/", "-"}:
            # A zero-width space is robust inside bidi/font commands and still
            # gives TeX a legal wrap point. \allowbreak can expose internal
            # penalties to babel's direction wrapper for very long literals.
            pieces.append(r"\hspace{0pt}")
    return "".join(pieces)


def strip_controls(value: str) -> str:
    return value.replace("\u2066", "").replace("\u2067", "").replace("\u2068", "").replace("\u2069", "")


def version_doi() -> str:
    """Read the sanitized DOI reservation; final PDFs never carry a stale DOI."""
    if not DOI_RESERVATION.is_file():
        return "10.5281/zenodo.PENDING"
    data = json.loads(DOI_RESERVATION.read_text(encoding="utf-8"))
    doi = str(data.get("doi", ""))
    if not re.fullmatch(r"10\.5281/zenodo\.\d+", doi):
        raise RuntimeError(f"invalid reserved DOI in {DOI_RESERVATION}")
    return doi


def source_command(payload: str) -> str | None:
    candidate = payload.lstrip("{% ")
    match = re.match(r"\\([A-Za-z@]+)", candidate)
    if match and match.group(1) in SOURCE_COMMANDS:
        return match.group(1)
    return None


def looks_like_math(payload: str) -> bool:
    """Conservative classification for undelimited protected formula islands."""
    if re.search(r"\\[A-Za-z@]+|\\[^A-Za-z\s]", payload):
        return True
    if any(char in payload for char in "=<>∈∉⊂⊆⊈⊊∅∀∃∧∨¬⇒⇔→↔×≤≥≠∴⊢⊨⊤⊥∞∩∪{}^₀₁₂₃₄₅₆₇₈₉"):
        return True
    if re.fullmatch(r"[A-Z](?:_[A-Za-z0-9]+)?", payload):
        return True
    if re.fullmatch(r"[A-Za-z]\([^)]*\)", payload):
        return True
    if "_" in payload and not re.fullmatch(r"[a-z_]+", payload):
        return True
    return False


def looks_like_natural_prose(payload: str) -> bool:
    words = re.findall(r"[A-Za-zÀ-ž]{2,}", payload)
    formula_lead = re.match(r"^\s*(?:[A-Z][A-Z_]+|[A-Za-z])\s*(?:\(|=|:|\\)", payload)
    return len(words) >= 4 and not formula_lead and "\\" not in payload


SUBSCRIPT_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₔₕₖₗₘₙₚₛₜⱼᵢ", "0123456789+-=()aeoxəhklmnpstji")
SUPERSCRIPT_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾", "0123456789+-=()")
MATH_UNICODE = {
    "∈": r"\in ",
    "∉": r"\notin ",
    "⇒": r"\Rightarrow ",
    "⇔": r"\Longleftrightarrow ",
    "→": r"\to ",
    "↔": r"\leftrightarrow ",
    "∧": r"\land ",
    "∨": r"\lor ",
    "¬": r"\lnot ",
    "∀": r"\forall ",
    "∃": r"\exists ",
    "⟨": r"\langle ",
    "⟩": r"\rangle ",
    "≤": r"\le ",
    "≥": r"\ge ",
    "≠": r"\neq ",
    "×": r"\times ",
    "⊆": r"\subseteq ",
    "⊈": r"\not\subseteq ",
    "⊊": r"\subsetneq ",
    "⊂": r"\subset ",
    "∅": r"\emptyset ",
    "∪": r"\cup ",
    "∩": r"\cap ",
    "∖": r"\setminus ",
    "⊢": r"\vdash ",
    "⊨": r"\vDash ",
    "⊥": r"\bot ",
    "⊤": r"\top ",
    "∞": r"\infty ",
    "⋯": r"\dots ",
    "…": r"\dots ",
    "′": "'",
    "−": "-",
    "ℕ": r"\mathbb{N}",
    "ℤ": r"\mathbb{Z}",
    "𝒫": r"\mathcal{P}",
    "⊑": r"\sqsubseteq ",
    "≼": r"\preccurlyeq ",
    "∤": r"\nmid ",
    "⋢": r"\not\sqsubseteq ",
    "≮": r"\nless ",
    "φ": r"\phi ",
    "π": r"\pi ",
    "Γ": r"\Gamma ",
}


def normalize_math_tex(payload: str) -> str:
    """Convert Unicode mathematical notation to the legacy Open Logic stack."""
    # The frozen OLP-0718 source writes glossary markup ``!!^a`` inside math,
    # where it cannot be executed as glossary prose.  In each occurrence the
    # surrounding sentence identifies the intended atomic-formula metavariable
    # as A; preserve the source bytes in provenance and render that notation as
    # the Open Logic formula token ``!A``.
    payload = payload.replace("!!^a", "!A")
    payload = payload.replace("Richard-nıñ qarındaşı", r"\text{Richard-nıñ qarındaşı}")
    payload = payload.replace("—", r"\text{—}")
    if re.match(r"^\\\[\s*\\small\b", payload) and re.search(r"\\\]\s*$", payload):
        payload = re.sub(r"^\\\[\s*\\small\b", r"{\\small\n\\[", payload, count=1)
        payload = re.sub(r"\\\]\s*$", r"\\]\n}", payload, count=1)
    out: list[str] = []
    index = 0
    subscript_chars = set("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₔₕₖₗₘₙₚₛₜⱼᵢ")
    superscript_chars = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵏ")
    while index < len(payload):
        char = payload[index]
        if char in subscript_chars:
            end = index + 1
            while end < len(payload) and payload[end] in subscript_chars:
                end += 1
            out.append("_{" + payload[index:end].translate(SUBSCRIPT_MAP) + "}")
            index = end
            continue
        if char in superscript_chars:
            end = index + 1
            while end < len(payload) and payload[end] in superscript_chars:
                end += 1
            normalized = payload[index:end].replace("ᵏ", "k").translate(SUPERSCRIPT_MAP)
            out.append("^{" + normalized + "}")
            index = end
            continue
        out.append(MATH_UNICODE.get(char, char))
        index += 1
    return "".join(out)


def protected_text_tex(script: str, payload: str) -> str:
    """Render protected LTR prose, typesetting any embedded $...$ mathematics."""
    payload = payload.replace(r"K\H{o}nig", "Kőnig").replace("~$", "\u00a0$")
    payload = re.sub(
        r"π([₀₁₂₃₄₅₆₇₈₉]+)",
        lambda match: "$\\pi_{" + match.group(1).translate(SUBSCRIPT_MAP) + "}$",
        payload,
    )
    pieces: list[str] = []
    cursor = 0
    for match in re.finditer(r"\$(.+?)\$", payload, flags=re.DOTALL):
        pieces.append(tex_escape(payload[cursor : match.start()], preserve_dashes=True))
        pieces.append("$" + match.group(1) + "$")
        cursor = match.end()
    pieces.append(tex_escape(payload[cursor:], preserve_dashes=True))
    rendered = "".join(pieces)
    return rf"\ProtectedText{{{rendered}}}" if script == "Arab" else rendered


def formula_tex(script: str, payload: str, block: bool) -> str:
    payload = normalize_math_tex(payload)
    if block:
        RENDER_COUNTS["display_math"] += 1
        if script == "Arab":
            return "\n\\begin{EditionFormula}\n" + payload + "\n\\end{EditionFormula}\n"
        return "\n" + payload + "\n"
    RENDER_COUNTS["inline_math"] += 1
    return rf"\InlineMath{{{payload[1:-1]}}}" if script == "Arab" and payload.startswith("$") else (
        rf"\InlineMath{{{payload[2:-2]}}}" if script == "Arab" and payload.startswith(r"\(") else payload
    )


def source_reference_tex(script: str, payload: str, identity: str) -> str:
    command = source_command(payload) or "source-reference"
    fields = [left or right for left, right in re.findall(r"\[([^]]*)\]|\{([^}]*)\}", payload) if (left or right)]
    label = " / ".join(fields) if fields else "unresolved source label"
    RENDER_COUNTS["mapped_source_reference"] += 1
    SOURCE_CODE_EXCEPTIONS.append(
        {
            "record": identity,
            "script": script,
            "command": command,
            "payload": payload,
            "sha256": sha(payload.encode("utf-8")),
            "reader_rendering": f"source cross-reference: {label}",
        }
    )
    rendered = rf"\textsf{{[source cross-reference: {tex_escape(label)}]}}"
    return rf"\ProtectedText{{{rendered}}}" if script == "Arab" else rendered


def render_isolates(value: str, script: str, identity: str) -> str:
    """Render protected reader islands as math, prose, URL, or audited code."""
    openers = {"\u2066", "\u2067", "\u2068"}
    out: list[str] = []
    plain: list[str] = []
    index = 0

    def flush() -> None:
        if plain:
            out.append(tex_escape("".join(plain)))
            plain.clear()

    while index < len(value):
        opener = value[index]
        if opener not in openers:
            if opener == "\u2069":
                raise RuntimeError("orphan PDI in reader paragraph")
            plain.append(opener)
            index += 1
            continue
        flush()
        depth = 1
        end = index + 1
        while end < len(value) and depth:
            if value[end] in openers:
                depth += 1
            elif value[end] == "\u2069":
                depth -= 1
            end += 1
        if depth:
            raise RuntimeError("unclosed bidi isolate in reader paragraph")
        payload = strip_controls(value[index + 1 : end - 1]).strip()
        environment = re.match(r"\\begin\{([^}]+)\}", payload)
        complete_environment = bool(
            environment
            and re.search(rf"\\end\{{{re.escape(environment.group(1))}\}}\s*$", payload)
        )
        inline_inner = None
        if payload.startswith("$") and payload.endswith("$") and not payload.startswith("$$"):
            inline_inner = payload[1:-1]
        elif payload.startswith(r"\(") and payload.endswith(r"\)"):
            inline_inner = payload[2:-2]
        if inline_inner is not None and source_command(inline_inner) == "olref":
            out.append(source_reference_tex(script, inline_inner, identity))
        elif payload.startswith("$$") and payload.endswith("$$"):
            out.append(formula_tex(script, r"\[" + payload[2:-2] + r"\]", True))
        elif payload.startswith(r"\[") and payload.endswith(r"\]"):
            out.append(formula_tex(script, payload, True))
        elif complete_environment and environment and environment.group(1) in EXECUTABLE_ENVIRONMENTS:
            out.append(formula_tex(script, payload, True))
            RENDER_COUNTS[f"environment:{environment.group(1)}"] += 1
        elif payload.startswith("$") and payload.endswith("$"):
            out.append(formula_tex(script, payload, False))
        elif payload.startswith(r"\(") and payload.endswith(r"\)"):
            out.append(formula_tex(script, payload, False))
        elif payload.startswith("http://") or payload.startswith("https://"):
            RENDER_COUNTS["url"] += 1
            out.append(rf"\ProtectedURL{{{payload}}}")
        elif source_command(payload) == "olref":
            out.append(source_reference_tex(script, payload, identity))
        elif source_command(payload) or (environment and (not complete_environment or environment.group(1) not in EXECUTABLE_ENVIRONMENTS)):
            command = source_command(payload) or f"environment:{environment.group(1)}"
            RENDER_COUNTS["intentional_source_code"] += 1
            SOURCE_CODE_EXCEPTIONS.append(
                {
                    "record": identity,
                    "script": script,
                    "command": command,
                    "payload": payload,
                    "sha256": sha(payload.encode("utf-8")),
                }
            )
            escaped = tex_escape(payload, breakable=True, preserve_dashes=True)
            out.append(rf"\SourceSnippet{{{escaped}}}")
        elif "$" in payload or re.fullmatch(r"[A-Za-z]+\\H\{[A-Za-z]\}[A-Za-z]+", payload) or re.fullmatch(r"π[₀₁₂₃₄₅₆₇₈₉]+-[^\s]+", payload) or looks_like_natural_prose(payload):
            RENDER_COUNTS["protected_text_with_notation"] += 1
            out.append(protected_text_tex(script, payload))
        elif looks_like_math(payload):
            out.append(formula_tex(script, "$" + payload + "$", False))
            RENDER_COUNTS["inferred_bare_math"] += 1
        else:
            RENDER_COUNTS["protected_text"] += 1
            out.append(protected_text_tex(script, payload))
        index = end
    flush()
    return "".join(out)


def title_from_path(path: str) -> str:
    stem = Path(path).stem.replace("-", " ").replace("_", " ")
    return " ".join(part.upper() if len(part) <= 3 and any(c.isupper() for c in part) else part.capitalize() for part in stem.split())


def paragraph_blocks(lines: list[str], path: Path) -> list[str]:
    """Split prose on blank lines without splitting a multiline bidi isolate."""
    paragraphs: list[str] = []
    current: list[str] = []
    depth = 0
    openers = {"\u2066", "\u2067", "\u2068"}
    for line in lines:
        if not line.strip() and depth == 0:
            if current:
                paragraphs.append("\n".join(current).strip())
                current = []
            continue
        current.append(line.rstrip())
        for char in line:
            if char in openers:
                depth += 1
            elif char == "\u2069":
                depth -= 1
                if depth < 0:
                    raise RuntimeError(f"orphan PDI in reader surface: {path}")
    if depth:
        raise RuntimeError(f"unclosed bidi isolate in reader surface: {path}")
    if current:
        paragraphs.append("\n".join(current).strip())
    return [item for item in paragraphs if item]


def formula_payloads(text: str, path: Path) -> list[str]:
    """Extract complete top-level protected formula literals, including newlines."""
    openers = {"\u2066", "\u2067", "\u2068"}
    rows: list[str] = []
    index = 0
    while index < len(text):
        if text[index] not in openers:
            index += 1
            continue
        start = index + 1
        depth = 1
        index += 1
        while index < len(text) and depth:
            if text[index] in openers:
                depth += 1
            elif text[index] == "\u2069":
                depth -= 1
            index += 1
        if depth:
            raise RuntimeError(f"unclosed formula isolate in reader appendix: {path}")
        rows.append(strip_controls(text[start : index - 1]))
    residue = re.sub(r"[\u2066\u2067\u2068\u2069\s]", "", text)
    for row in rows:
        residue = residue.replace(re.sub(r"[\u2066\u2067\u2068\u2069\s]", "", row), "", 1)
    if residue:
        raise RuntimeError(f"unprotected formula-appendix text remains: {path}")
    return rows


def parse_surface(path: Path, script: str) -> tuple[list[str], list[str]]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if script == "Arab":
        if not (text.startswith("\u2067") and text.endswith("\u2069")):
            raise RuntimeError(f"Arabic surface lacks one outer RTL isolate: {path}")
        text = text[1:-1]
    lines = text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        raise RuntimeError(f"empty reader surface: {path}")
    lines.pop(0)  # profile-projected OLP identifier; heading is generated here.
    heading = profile_module().formula_heading(script)
    heading_indices = [index for index, line in enumerate(lines) if strip_controls(line.strip()) == heading]
    if len(heading_indices) > 1:
        raise RuntimeError(f"multiple formula appendix headings: {path}")
    if heading_indices:
        split = heading_indices[0]
        body = lines[:split]
        # OLP-0006 carries an older NORM audit appendix before the complete
        # formula-replay appendix.  It is provenance, not reader prose.  Keep
        # its source bytes and literals in the inventory, but do not print a
        # second formula-source dump in the reader.
        audit_starts = [
            index
            for index, line in enumerate(body)
            if line.startswith("### ")
            and any("NORM.FORMULA." in strip_controls(candidate) for candidate in body[index + 1 :])
        ]
        if audit_starts:
            body = body[: max(audit_starts)]
        formulas = formula_payloads("\n".join(lines[split + 1 :]), path)
    else:
        body = lines
        formulas = []
    paragraphs = paragraph_blocks(body, path)
    return paragraphs, formulas


def preamble(script: str) -> str:
    cfg = SCRIPT_CONFIG[script]
    arabic = script == "Arab"
    main_font = "NotoNaskhArabic-Regular.ttf" if arabic else "NotoSerif-Regular.ttf"
    main_bold = "NotoNaskhArabic-Bold.ttf" if arabic else "NotoSerif-Bold.ttf"
    # LuaTeX microtype probes a Latin protrusion table against every Arabic
    # font during each pass.  Those probes are irrelevant to the RTL edition,
    # generate thousands of misleading "Character is missing" info messages,
    # and substantially increase build time.  Arabic shaping and line breaking
    # remain active; only microtype's Latin protrusion/expansion layer is off.
    microtype_setup = (
        r"\usepackage{microtype}" + "\n" + r"\microtypesetup{protrusion=false,expansion=false}"
        if arabic
        else r"\usepackage{microtype}"
    )
    direction_setup = r"""
\babelprovide[import,main]{arabic}
\babelprovide[import]{english}
\babelfont[arabic]{rm}[Path={C:/Windows/Fonts/},UprightFont=NotoNaskhArabic-Regular.ttf,BoldFont=NotoNaskhArabic-Bold.ttf,Renderer=HarfBuzz,RawFeature={fallback=interturkictext},Scale=1.12]{NotoNaskhArabic-Regular.ttf}
\babelfont[arabic]{sf}[Path={C:/Windows/Fonts/},UprightFont=NotoSansArabic-Regular.ttf,BoldFont=NotoSansArabic-Bold.ttf,Renderer=HarfBuzz,RawFeature={fallback=interturkictext},Scale=1.05]{NotoSansArabic-Regular.ttf}
\babelfont[english]{rm}[Path={C:/Windows/Fonts/},UprightFont=NotoSerif-Regular.ttf,BoldFont=NotoSerif-Bold.ttf,RawFeature={fallback=interturkictext}]{NotoSerif-Regular.ttf}
\babelfont[english]{sf}[Path={C:/Windows/Fonts/},UprightFont=NotoSans-Regular.ttf,BoldFont=NotoSans-Bold.ttf,RawFeature={fallback=interturkictext}]{NotoSans-Regular.ttf}
\newcommand{\ILID}[1]{\foreignlanguage{english}{\babelsublr{\textsf{#1}}}}
\newcommand{\ILHeading}[1]{\foreignlanguage{arabic}{#1}}
\newenvironment{ILProse}{\begin{otherlanguage}{arabic}\begin{flushright}\raggedleft\setlength{\parindent}{0pt}}{\end{flushright}\end{otherlanguage}}
\newenvironment{EditionMeta}{\begin{otherlanguage}{english}}{\end{otherlanguage}}
\newenvironment{EditionFormula}{\begin{otherlanguage}{english}}{\end{otherlanguage}}
\newcommand{\ProtectedText}[1]{\foreignlanguage{english}{\babelsublr{#1}}}
\newcommand{\ProtectedURL}[1]{\foreignlanguage{english}{\babelsublr{\url{#1}}}}
\newcommand{\InlineMath}[1]{\foreignlanguage{english}{\babelsublr{\ensuremath{#1}}}}
""" if arabic else r"""
\babelprovide[import,main]{english}
\newcommand{\ILID}[1]{\textsf{#1}}
\newcommand{\ILHeading}[1]{#1}
\newenvironment{ILProse}{\begin{flushleft}\raggedright\setlength{\parindent}{0pt}}{\end{flushleft}}
\newenvironment{EditionMeta}{}{}
\newenvironment{EditionFormula}{}{}
\newcommand{\ProtectedText}[1]{#1}
\newcommand{\ProtectedURL}[1]{\url{#1}}
\newcommand{\InlineMath}[1]{\ensuremath{#1}}
"""
    title = f"Open Logic - Canon-First Inter-Turkic Reader - {cfg['label']}"
    babel_options = "arabic,english,provide=*,bidi=basic" if arabic else "english,provide=*,bidi=basic"
    return rf"""\documentclass[11pt,openany]{{book}}
\usepackage[a4paper,margin=24mm,headheight=15pt]{{geometry}}
\usepackage{{fontspec}}
\defaultfontfeatures{{Ligatures=TeX,Renderer=HarfBuzz}}
\directlua{{luaotfload.add_fallback("interturkictext", {{"DejaVu Sans:mode=harf;", "DejaVu Math TeX Gyre:mode=harf;"}})}}
\setmainfont[Path={{C:/Windows/Fonts/}},UprightFont={main_font},BoldFont={main_bold},RawFeature={{fallback=interturkictext}}]{{{main_font}}}
\setsansfont[Path={{C:/Windows/Fonts/}},UprightFont=NotoSans-Regular.ttf,BoldFont=NotoSans-Bold.ttf,RawFeature={{fallback=interturkictext}}]{{NotoSans-Regular.ttf}}
\setmonofont[Path={{C:/Windows/Fonts/}},UprightFont=DejaVuSansMono.ttf,BoldFont=DejaVuSansMono-Bold.ttf,Scale=0.82]{{DejaVuSansMono.ttf}}
\usepackage{{tocloft}}
\newlength{{\cftsectionnumwidth}}
\PassOptionsToPackage{{{babel_options}}}{{babel}}
\def\olpath{{{OPEN_LOGIC_REPO.as_posix()}}}
\usepackage{{{OPEN_LOGIC_STYLE.as_posix()}}}
{direction_setup}
{microtype_setup}
\usepackage{{needspace}}
\usepackage{{xcolor}}
\usepackage{{fancyhdr}}
\usepackage{{hyperref}}
\usepackage{{bookmark}}
\hypersetup{{unicode=true,colorlinks=true,linkcolor=blue!45!black,urlcolor=blue!55!black,pdftitle={{{tex_escape(title)}}},pdfauthor={{Open Interlanguage Project}},pdfsubject={{Complete 722-record controlled Inter-Turkic Open Logic reader}},pdflang={{{cfg['lang']}}}}}
\setcounter{{secnumdepth}}{{0}}
\setcounter{{tocdepth}}{{1}}
\setlength{{\parskip}}{{0.55em}}
\setlength{{\parindent}}{{0pt}}
\emergencystretch=3em
\pagestyle{{fancy}}
\fancyhf{{}}
\fancyhead[L]{{\small\sffamily\ProtectedText{{Open Logic - Inter-Turkic}}}}
\fancyhead[R]{{\small\sffamily\ProtectedText{{{tex_escape(cfg['label'])}}}}}
\fancyfoot[C]{{\thepage}}
\newcommand{{\SourceSnippet}}[1]{{\begingroup\color{{black!68}}\footnotesize\sffamily\ProtectedText{{Source directive:\nobreakspace\texttt{{#1}}}}\endgroup}}
\begin{{document}}
{r"\selectlanguage{arabic}" if arabic else r"\selectlanguage{english}"}
"""


def front_matter(script: str) -> str:
    cfg = SCRIPT_CONFIG[script]
    reserved_doi = version_doi()
    return rf"""
\begin{{EditionMeta}}
\begin{{titlepage}}
\centering
\vspace*{{2.2cm}}
{{\Huge\bfseries\sffamily Open Logic Project\par}}
\vspace{{0.7cm}}
{{\LARGE\bfseries Canon-First Inter-Turkic Reader\par}}
\vspace{{0.5cm}}
{{\Large {tex_escape(cfg['label'])}\par}}
\vspace{{1.2cm}}
{{\large Complete source closure: OLP-0001 through OLP-0722\par}}
\vspace{{0.7cm}}
{{\normalsize 642 reader-reachable records plus 80 retained closure records\par}}
\vspace{{1.5cm}}
\begin{{tabular}}{{rl}}
Frozen English authority:& \texttt{{9620cc73f9c8e0ad003c514a5d3748f29611c4c0}}\\
Semantic records:& 722\\
Script profile:& {tex_escape(script)}\\
Concept DOI:& \href{{https://doi.org/{CONCEPT_DOI}}}{{{CONCEPT_DOI}}}\\
Version DOI:& \href{{https://doi.org/{reserved_doi}}}{{{reserved_doi}}}\\
Repository:& \href{{{REPOSITORY_URL}}}{{canon-first-turkic-interlanguage-openlogic}}\\
\end{{tabular}}
\vfill
{{\small Open Interlanguage Project - CC BY 4.0\par}}
\end{{titlepage}}

\section*{{Edition statement}}
This is a reader-facing edition of a controlled constructed Inter-Turkic register. It is not Turkish, is not an edition of any single named Turkic language, and does not claim that a naturally occurring pan-Turkic standard already exists. Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur are equal service canons. Turkish is recorded only as a witness and never as pivot, default, weight, or tie-break.

The frozen English files at Open Logic commit \texttt{{{SOURCE_COMMIT}}} are the sole semantic authority. Latin, Cyrillic, and Arabic are synchronized script profiles of the same linguistic surface, not three separate translations. V03 first applies the canon-selected lexeme and morpheme tables where the Latn form is unambiguous, then applies a documented residual projection. Turkish supplies no projection text. Mathematical expressions, aligned displays, derivations, and proof trees are genuinely typeset through the frozen Open Logic macro stack. The exact 40,123-literal formula inventory remains byte-auditable in the release provenance rather than being printed as a source-code appendix.

This release contains all 722 records in the frozen closure. OLP-0001 through OLP-0642 form the ordinary reader-reachable graph. OLP-0643 through OLP-0722 are retained source modules outside that graph and are included so the edition's declared source universe is complete.

The architecture is one base Inter-Turkic reader plus one reversible sparse mathematics lexical variant, not a Turkish base and not a second semantic translation. The variant appears directly inside each of its 22 applicable OLP sections in all three scripts. It changes only selected mathematics-register wording and shares the same semantic record and protected formulas with the base surface.

\section*{{Rendering correction in v2.2.0}}
This version supersedes the v2.1.0 reader PDFs, which escaped mathematical commands and printed formula appendices as raw TeX. The underlying corpus and frozen authority are unchanged. This corrected edition executes the intended mathematics and proof notation, keeps genuine source directives visibly styled as code, and uses deterministic leakage checks that fail when unintended TeX syntax reaches a reader page.

\section*{{Navigation}}
The contents entries, section headings, DOI, and repository address are clickable. The PDF outline contains the two corpus divisions and all 722 OLP records. Text is embedded and selectable; fonts are embedded by the LuaLaTeX build.

\clearpage
\tableofcontents
\clearpage
\end{{EditionMeta}}
"""


def record_tex(script: str, row: dict[str, str], number: int) -> str:
    identity = f"OLP-{number:04d}"
    source_path = row.get("source_path", "")
    label = f"{identity} - {title_from_path(source_path)}"
    paragraphs, formulas = parse_surface(surface_path(script, number), script)
    heading_visible = rf"\ProtectedText{{{tex_escape(identity)} - {tex_escape(title_from_path(source_path))}}}" if script == "Arab" else rf"\ILID{{{tex_escape(identity)}}} - {tex_escape(title_from_path(source_path))}"
    out: list[str] = [
        r"\Needspace{7\baselineskip}",
        rf"\section{{\texorpdfstring{{{heading_visible}}}{{{tex_escape(label)}}}}}",
        rf"{{\footnotesize\color{{black!60}}\ProtectedText{{\textsf{{{tex_escape(source_path)}}}}}\par}}",
    ]
    FORMULA_INVENTORY.append(
        {
            "record": identity,
            "script": script,
            "surface_path": surface_path(script, number).relative_to(HERE).as_posix(),
            "surface_sha256": sha(surface_path(script, number).read_bytes()),
            "count": len(formulas),
            "ordered_sha256": sha(("\n".join(formulas) + ("\n" if formulas else "")).encode("utf-8")),
            "literals": formulas,
        }
    )
    for paragraph in paragraphs:
        if paragraph.startswith("### "):
            out.append(rf"\subsection*{{\ILHeading{{{render_isolates(paragraph[4:], script, identity)}}}}}")
        else:
            out.extend(
                [
                    r"\begin{ILProse}",
                    render_isolates(paragraph, script, identity) + r"\par",
                    r"\end{ILProse}",
                ]
            )
    variant_path = variant_surface_path(script, number)
    if variant_path.is_file():
        variant_paragraphs, variant_formulas = parse_surface(variant_path, script)
        if variant_formulas != formulas:
            raise RuntimeError(f"{identity}/{script}: sparse variant formula replay differs from base")
        out.extend(
            [
                r"\medskip",
                r"\noindent\textbf{\ProtectedText{Sparse mathematics lexical variant:}}",
            ]
        )
        for paragraph in variant_paragraphs:
            if paragraph.startswith("### "):
                out.append(rf"\subsection*{{\ILHeading{{{render_isolates(paragraph[4:], script, identity)}}}}}")
            else:
                out.extend(
                    [
                        r"\begin{ILProse}",
                        render_isolates(paragraph, script, identity) + r"\par",
                        r"\end{ILProse}",
                    ]
                )
    return "\n".join(out) + "\n"


def generate_tex(script: str) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    QA_ROOT.mkdir(parents=True, exist_ok=True)
    SOURCE_CODE_EXCEPTIONS.clear()
    FORMULA_INVENTORY.clear()
    RENDER_COUNTS.clear()
    rows = closure_rows()
    for number in range(1, 723):
        path = surface_path(script, number)
        if not path.is_file() or not path.read_bytes():
            raise RuntimeError(f"missing reader surface: {path}")
    variant_names = {path.name for path in (VARIANTS / script).glob("OLP-*.txt")}
    if len(variant_names) != 22:
        raise RuntimeError(f"{script}: sparse mathematics variant inventory is not exactly 22 records")
    if script != "Latn":
        latn_variant_names = {path.name for path in (VARIANTS / "Latn").glob("OLP-*.txt")}
        if variant_names != latn_variant_names:
            raise RuntimeError(f"{script}: sparse mathematics variant identities differ from Latn")
    parts: list[str] = [preamble(script), front_matter(script)]
    reader_part = "Reader-reachable corpus: OLP-0001--0642"
    supplement_part = "Retained closure supplement: OLP-0643--0722"
    parts.append(rf"\part{{\texorpdfstring{{\ProtectedText{{{reader_part}}}}}{{{reader_part}}}}}" + "\n")
    for number, row in enumerate(rows[:642], 1):
        parts.append(record_tex(script, row, number))
    parts.append(rf"\clearpage\part{{\texorpdfstring{{\ProtectedText{{{supplement_part}}}}}{{{supplement_part}}}}}" + "\n")
    for number, row in enumerate(rows[642:], 643):
        parts.append(record_tex(script, row, number))
    parts.append(r"\end{document}" + "\n")
    path = TMP / f"reader-{script}.tex"
    path.write_text("".join(parts), encoding="utf-8", newline="\n")
    formula_count = sum(item["count"] for item in FORMULA_INVENTORY)
    if len(FORMULA_INVENTORY) != 722 or formula_count != 40123:
        raise RuntimeError(
            f"{script}: exact formula provenance is not 722 records / 40,123 literals: "
            f"{len(FORMULA_INVENTORY)} / {formula_count}"
        )
    (QA_ROOT / f"FORMULA_LITERAL_INVENTORY_{script.upper()}.json").write_text(
        json.dumps(
            {
                "schema": "canon-first-interturkic.formula-literal-inventory.v1",
                "script": script,
                "source_commit": SOURCE_COMMIT,
                "records": 722,
                "literal_count": formula_count,
                "records_inventory": FORMULA_INVENTORY,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (QA_ROOT / f"INTENTIONAL_SOURCE_CODE_EXCEPTIONS_{script.upper()}.json").write_text(
        json.dumps(
            {
                "schema": "canon-first-interturkic.intentional-source-code.v1",
                "script": script,
                "count": len(SOURCE_CODE_EXCEPTIONS),
                "rule": "Only literal source directives explicitly discussed by the reader prose are displayed as code.",
                "exceptions": SOURCE_CODE_EXCEPTIONS,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (QA_ROOT / f"TYPESETTING_GRAMMAR_{script.upper()}.json").write_text(
        json.dumps(
            {
                "schema": "canon-first-interturkic.typesetting-grammar.v1",
                "script": script,
                "render_counts": dict(sorted(RENDER_COUNTS.items())),
                "executable_environments": sorted(EXECUTABLE_ENVIRONMENTS),
                "open_logic_style": "open_logic@9620cc73f9c8e0ad003c514a5d3748f29611c4c0:sty/open-logic",
                "open_logic_source_commit": SOURCE_COMMIT,
                "generated_tex_sha256": sha(path.read_bytes()),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


def compile_pdf(script: str, tex_path: Path) -> Path:
    cfg = SCRIPT_CONFIG[script]
    job = f"reader-{script}"
    command = [
        "lualatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        f"-jobname={job}",
        tex_path.name,
    ]
    # An interrupted pass can leave a truncated bookmark/TOC stream that makes
    # the next otherwise-correct build fail before page 1. Each build begins
    # from its generated TeX and regenerates only this job's auxiliaries.
    for suffix in (".aux", ".out", ".toc", ".log", ".pdf"):
        auxiliary = TMP / f"{job}{suffix}"
        if auxiliary.exists():
            auxiliary.unlink()
    # Pass 1 writes the contents/bookmark auxiliaries; pass 2 resolves them.
    for _ in range(2):
        result = subprocess.run(command, cwd=TMP, text=True, encoding="utf-8", errors="replace", capture_output=True)
        if result.returncode:
            log = TMP / f"{job}.log"
            tail = log.read_text(encoding="utf-8", errors="replace")[-12000:] if log.exists() else result.stdout[-12000:]
            raise RuntimeError(f"LuaLaTeX failed for {script}:\n{tail}")
    source = TMP / f"{job}.pdf"
    if not source.is_file():
        raise RuntimeError(f"LuaLaTeX produced no PDF for {script}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    target = OUTPUT / cfg["filename"]
    shutil.copyfile(source, target)
    return target


def inventory(pdf: Path, script: str) -> dict[str, Any]:
    raw = pdf.read_bytes()
    return {"script": script, "path": pdf.as_posix(), "bytes": len(raw), "sha256": sha(raw)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", choices=["Latn", "Cyrl", "Arab", "all"], default="all")
    parser.add_argument("--generate-only", action="store_true")
    args = parser.parse_args()
    scripts = list(SCRIPT_CONFIG) if args.script == "all" else [args.script]
    results: list[dict[str, Any]] = []
    for script in scripts:
        tex = generate_tex(script)
        if args.generate_only:
            results.append({"script": script, "tex": tex.as_posix(), "bytes": tex.stat().st_size, "sha256": sha(tex.read_bytes())})
        else:
            results.append(inventory(compile_pdf(script, tex), script))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
