#!/usr/bin/env python3
"""Build the three reader-facing OLP-0001..0722 Inter-Turkic PDFs.

The reader uses the validated V03 base surfaces for OLP-0001..0722 and exposes
the selected sparse mathematics lexical variant in each of its 22 applicable
records.  It does not typeset the Open Logic TeX modules themselves: it presents
the structured Inter-Turkic prose and replays every protected formula literal
as exact, searchable TeX source text.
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
OUTPUT = PROJECT / "output" / "pdf"
SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
CONCEPT_DOI = "10.5281/zenodo.22104592"
VERSION_DOI = "10.5281/zenodo.22143428"
REPOSITORY_URL = "https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic"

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


def tex_escape_isolates(value: str) -> str:
    """Render bidi-isolated literals as explicit LTR/RTL source-text islands."""
    openers = {"\u2066": "InlineFormula", "\u2067": "InlineRTL", "\u2068": "InlineFormula"}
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
        payload = strip_controls(value[index + 1 : end - 1])
        out.append(rf"\{openers[opener]}{{{tex_escape(payload, breakable=True, preserve_dashes=True)}}}")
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
        formulas = formula_payloads("\n".join(lines[split + 1 :]), path)
    else:
        body = lines
        formulas = []
    paragraphs = paragraph_blocks(body, path)
    return paragraphs, formulas


def preamble(script: str) -> str:
    cfg = SCRIPT_CONFIG[script]
    arabic = script == "Arab"
    main_language = "arabic" if arabic else "english"
    main_font = "NotoNaskhArabic-Regular.ttf" if arabic else "NotoSerif-Regular.ttf"
    main_bold = "NotoNaskhArabic-Bold.ttf" if arabic else "NotoSerif-Bold.ttf"
    direction_setup = r"""
\babelprovide[import,main]{arabic}
\babelprovide[import]{english}
\babelfont[arabic]{rm}[Path={C:/Windows/Fonts/},UprightFont=NotoNaskhArabic-Regular.ttf,BoldFont=NotoNaskhArabic-Bold.ttf,Renderer=HarfBuzz,RawFeature={fallback=interturkictext},Scale=1.12]{NotoNaskhArabic-Regular.ttf}
\babelfont[arabic]{sf}[Path={C:/Windows/Fonts/},UprightFont=NotoSansArabic-Regular.ttf,BoldFont=NotoSansArabic-Bold.ttf,Renderer=HarfBuzz,RawFeature={fallback=interturkictext},Scale=1.05]{NotoSansArabic-Regular.ttf}
\babelfont[english]{rm}[Path={C:/Windows/Fonts/},UprightFont=NotoSerif-Regular.ttf,BoldFont=NotoSerif-Bold.ttf,RawFeature={fallback=interturkictext}]{NotoSerif-Regular.ttf}
\babelfont[english]{sf}[Path={C:/Windows/Fonts/},UprightFont=NotoSans-Regular.ttf,BoldFont=NotoSans-Bold.ttf,RawFeature={fallback=interturkictext}]{NotoSans-Regular.ttf}
\newcommand{\ILID}[1]{\babelsublr{\textsf{#1}}}
\newenvironment{ILProse}{\begin{flushright}\raggedleft\setlength{\parindent}{0pt}}{\end{flushright}}
\newenvironment{EditionMeta}{\begin{otherlanguage}{english}}{\end{otherlanguage}}
""" if arabic else r"""
\babelprovide[import,main]{english}
\newcommand{\ILID}[1]{\textsf{#1}}
\newenvironment{ILProse}{\begin{flushleft}\raggedright\setlength{\parindent}{0pt}}{\end{flushleft}}
\newenvironment{EditionMeta}{}{}
"""
    title = f"Open Logic - Canon-First Inter-Turkic Reader - {cfg['label']}"
    return rf"""\documentclass[11pt,openany]{{article}}
\usepackage[a4paper,margin=24mm,headheight=15pt]{{geometry}}
\usepackage{{fontspec}}
\defaultfontfeatures{{Ligatures=TeX,Renderer=HarfBuzz}}
\directlua{{luaotfload.add_fallback("interturkictext", {{"DejaVu Sans:mode=harf;", "DejaVu Math TeX Gyre:mode=harf;"}})}}
\setmainfont[Path={{C:/Windows/Fonts/}},UprightFont={main_font},BoldFont={main_bold},RawFeature={{fallback=interturkictext}}]{{{main_font}}}
\setsansfont[Path={{C:/Windows/Fonts/}},UprightFont=NotoSans-Regular.ttf,BoldFont=NotoSans-Bold.ttf,RawFeature={{fallback=interturkictext}}]{{NotoSans-Regular.ttf}}
\setmonofont[Path={{C:/Windows/Fonts/}},UprightFont=DejaVuSansMono.ttf,BoldFont=DejaVuSansMono-Bold.ttf,Scale=0.82]{{DejaVuSansMono.ttf}}
\directlua{{luaotfload.add_fallback("interturkicformula", {{"DejaVu Math TeX Gyre:mode=harf;"}})}}
\newfontfamily\FormulaFont[Path={{C:/Windows/Fonts/}},UprightFont=DejaVuSansMono.ttf,RawFeature={{fallback=interturkicformula}},Scale=0.82]{{DejaVuSansMono.ttf}}
\usepackage[provide=*,bidi=basic]{{babel}}
{direction_setup}
\usepackage{{microtype}}
\usepackage{{fvextra}}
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
\fancyhead[L]{{\small\sffamily Open Logic - Inter-Turkic}}
\fancyhead[R]{{\small\sffamily {tex_escape(cfg['label'])}}}
\fancyfoot[C]{{\thepage}}
\newcommand{{\FormulaLine}}[1]{{\par\noindent\begingroup\ttfamily\footnotesize\color{{black!85}}\babelsublr{{#1}}\par\endgroup}}
\newcommand{{\InlineFormula}}[1]{{\babelsublr{{{{\FormulaFont\footnotesize #1}}}}}}
\newcommand{{\InlineRTL}}[1]{{\babelsubrl{{#1}}}}
\newenvironment{{FormulaBlock}}{{\begin{{quote}}\color{{black!85}}\small}}{{\end{{quote}}}}
\begin{{document}}
"""


def front_matter(script: str) -> str:
    cfg = SCRIPT_CONFIG[script]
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
Version DOI:& \href{{https://doi.org/{VERSION_DOI}}}{{{VERSION_DOI}}}\\
Repository:& \href{{{REPOSITORY_URL}}}{{canon-first-turkic-interlanguage-openlogic}}\\
\end{{tabular}}
\vfill
{{\small Open Interlanguage Project - CC BY 4.0\par}}
\end{{titlepage}}

\section*{{Edition statement}}
This is a reader-facing edition of a controlled constructed Inter-Turkic register. It is not Turkish, is not an edition of any single named Turkic language, and does not claim that a naturally occurring pan-Turkic standard already exists. Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur are equal service canons. Turkish is recorded only as a witness and never as pivot, default, weight, or tie-break.

The frozen English files at Open Logic commit \texttt{{{SOURCE_COMMIT}}} are the sole semantic authority. Latin, Cyrillic, and Arabic are synchronized script profiles of the same linguistic surface, not three separate translations. V03 first applies the canon-selected lexeme and morpheme tables where the Latn form is unambiguous, then applies a documented residual projection. Turkish supplies no projection text. Every protected formula literal is replayed below as exact searchable TeX source text; the surrounding numbered prose is the readable Inter-Turkic rendering.

This release contains all 722 records in the frozen closure. OLP-0001 through OLP-0642 form the ordinary reader-reachable graph. OLP-0643 through OLP-0722 are retained source modules outside that graph and are included so the edition's declared source universe is complete.

The architecture is one base Inter-Turkic reader plus one reversible sparse mathematics lexical variant, not a Turkish base and not a second semantic translation. The variant appears directly inside each of its 22 applicable OLP sections in all three scripts. It changes only the selected mathematics-register wording; it shares the same semantic record and exact formula replay with the base surface.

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
    heading_visible = rf"\babelsublr{{{tex_escape(identity)} - {tex_escape(title_from_path(source_path))}}}" if script == "Arab" else rf"\ILID{{{tex_escape(identity)}}} - {tex_escape(title_from_path(source_path))}"
    out: list[str] = [
        r"\Needspace{7\baselineskip}",
        rf"\section{{\texorpdfstring{{{heading_visible}}}{{{tex_escape(label)}}}}}",
        rf"{{\footnotesize\color{{black!60}}\babelsublr{{\textsf{{{tex_escape(source_path)}}}}}\par}}",
        r"\begin{ILProse}",
    ]
    for paragraph in paragraphs:
        out.append(tex_escape_isolates(paragraph) + r"\par")
    out.append(r"\end{ILProse}")
    variant_path = variant_surface_path(script, number)
    if variant_path.is_file():
        variant_paragraphs, variant_formulas = parse_surface(variant_path, script)
        if variant_formulas != formulas:
            raise RuntimeError(f"{identity}/{script}: sparse variant formula replay differs from base")
        out.extend(
            [
                r"\medskip",
                r"\noindent\textbf{\babelsublr{Sparse mathematics lexical variant:}}",
                r"\begin{ILProse}",
            ]
        )
        for paragraph in variant_paragraphs:
            out.append(tex_escape_isolates(paragraph) + r"\par")
        out.append(r"\end{ILProse}")
    if formulas:
        heading = "Exact formula replay"
        out.extend([rf"\textbf{{{heading}:}}", r"\begin{FormulaBlock}"])
        formula_file = TMP / f"formula-{script}-{identity}.txt"
        formula_file.write_text("\n".join(formulas) + "\n", encoding="utf-8", newline="\n")
        out.append(
            rf"\VerbatimInput[breaklines=true,breakanywhere=true,breaksymbolleft={{}},"
            rf"fontsize=\footnotesize,formatcom=\FormulaFont]{{{formula_file.name}}}"
        )
        out.append(r"\end{FormulaBlock}")
    return "\n".join(out) + "\n"


def generate_tex(script: str) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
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
    parts.append(r"\part{Reader-reachable corpus: OLP-0001--0642}" + "\n")
    for number, row in enumerate(rows[:642], 1):
        parts.append(record_tex(script, row, number))
    parts.append(r"\clearpage\part{Retained closure supplement: OLP-0643--0722}" + "\n")
    for number, row in enumerate(rows[642:], 643):
        parts.append(record_tex(script, row, number))
    parts.append(r"\end{document}" + "\n")
    path = TMP / f"reader-{script}.tex"
    path.write_text("".join(parts), encoding="utf-8", newline="\n")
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
