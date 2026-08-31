#!/usr/bin/env python3
"""Build deterministic v2.2 rendering provenance without invoking TeX.

This generator binds the active reader builder, its already-generated QA
inventories, the frozen Open Logic style closure, and the immutable v2.1.0
publication receipts.  It deliberately does not read credentials, invoke a
TeX engine, inspect PDFs, mutate Git state, or publish anything.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping


HERE = Path(__file__).resolve().parent
RELEASE_ROOT = HERE.parent
INTERLANGUAGE_ROOT = RELEASE_ROOT.parents[1]
PROJECT_ROOT = RELEASE_ROOT.parents[2]
WORKING_TRANSLATIONS = PROJECT_ROOT.parent
ACTIVE_BUILDER = INTERLANGUAGE_ROOT / "build_reader_pdfs_olp0722_v22.py"
V02_ROOT = RELEASE_ROOT.parent / "canon_first_interturkic_olp0722_v02"
OPEN_LOGIC_REPO = WORKING_TRANSLATIONS / "open_logic" / "olp_tr_9620cc7" / "repo"
OUTPUT_ROOT = RELEASE_ROOT / "provenance" / "rendering"

SOURCE_COMMIT = "9620cc73f9c8e0ad003c514a5d3748f29611c4c0"
CONCEPT_DOI = "10.5281/zenodo.22104592"
PREDECESSOR_VERSION = "2.1.0"
PREDECESSOR_VERSION_DOI = "10.5281/zenodo.22165409"
CORRECTIVE_VERSION = "2.2.0"

SCRIPTS = ("LATN", "CYRL", "ARAB")
PDF_NAMES = (
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
)

STYLE_DEPENDENCIES: tuple[tuple[str, str, str], ...] = (
    ("sty/open-logic.sty", "master Open Logic package", "builder usepackage target"),
    ("open-logic-locale.sty", "default English localization", "unconditional input from master"),
    ("sty/open-logic-referencing.sty", "reference macros", "unconditional input from master"),
    ("sty/open-logic-formulas.sty", "formula macros", "unconditional input from master"),
    ("sty/open-logic-tokenize.sty", "token and capitalization macros", "unconditional input from master"),
    ("sty/open-logic-selective.sty", "selective-content macros", "unconditional input from master"),
    ("sty/bussproofs-extra.sty", "Open Logic proof-tree extensions", "unconditional input from master"),
    ("sty/ptolemaicastronomy.sty", "astronomy notation macros", "unconditional input from master"),
    ("open-logic-config.sty", "default notation configuration", "unconditional input from master"),
    ("open-logic-envs.sty", "default theorem and exercise environments", "default input when no job override exists"),
)

MANDATORY_BUILDER_MARKERS = (
    "EXECUTABLE_ENVIRONMENTS",
    "SOURCE_COMMANDS",
    'payload = payload.replace("!!^a", "!A")',
    'payload.replace(r"K\\H{o}nig", "Kőnig").replace("~$", "\\u00a0$")',
    'r"π([₀₁₂₃₄₅₆₇₈₉]+)"',
    'payload.startswith("$$") and payload.endswith("$$")',
    'text = raw.decode("utf-8-sig").replace("\\r\\n", "\\n").replace("\\r", "\\n")',
    'text = text[1:-1]',
    'lines.pop(0)  # profile-projected OLP identifier; heading is generated here.',
    'paragraph.startswith("### ")',
    'if variant_formulas != formulas:',
    'body = body[: max(audit_starts)]',
    'FORMULA_LITERAL_INVENTORY_',
)


class ProvenanceError(RuntimeError):
    """Fail-closed error for provenance generation or validation."""


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def require_file(path: Path, label: str | None = None) -> Path:
    if not path.is_file():
        raise ProvenanceError(f"missing {label or 'required file'}: {path}")
    return path


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(require_file(path).read_text(encoding="utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ProvenanceError(f"invalid JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ProvenanceError(f"JSON input is not an object: {path}")
    return value


def portable_input(path: Path) -> str:
    """Return a release-portable logical identity, never a workstation path."""
    try:
        return path.relative_to(RELEASE_ROOT).as_posix()
    except ValueError:
        pass
    try:
        relative = path.relative_to(V02_ROOT).as_posix()
        return f"predecessor-v2.1.0/{relative}"
    except ValueError:
        pass
    try:
        relative = path.relative_to(OPEN_LOGIC_REPO).as_posix()
        return f"open-logic@{SOURCE_COMMIT}/{relative}"
    except ValueError:
        pass
    try:
        relative = path.relative_to(INTERLANGUAGE_ROOT).as_posix()
        return f"project/{relative}"
    except ValueError as exc:
        raise ProvenanceError(f"input cannot be expressed portably: {path}") from exc


def input_row(path: Path) -> dict[str, Any]:
    path = require_file(path)
    return {
        "path": portable_input(path),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def ast_assignment(tree: ast.Module, name: str) -> ast.AST:
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
                return node.value
    raise ProvenanceError(f"active builder lacks assignment {name}")


def literal_set(tree: ast.Module, name: str) -> set[str]:
    value = ast.literal_eval(ast_assignment(tree, name))
    if not isinstance(value, set) or not all(isinstance(item, str) for item in value):
        raise ProvenanceError(f"active builder assignment {name} is not a string set")
    return value


def literal_dict(tree: ast.Module, name: str) -> dict[str, str]:
    value = ast.literal_eval(ast_assignment(tree, name))
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and isinstance(item, str) for key, item in value.items()
    ):
        raise ProvenanceError(f"active builder assignment {name} is not a string map")
    return value


def maketrans_pair(tree: ast.Module, name: str) -> tuple[str, str]:
    node = ast_assignment(tree, name)
    if not (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "str"
        and node.func.attr == "maketrans"
        and len(node.args) == 2
    ):
        raise ProvenanceError(f"active builder assignment {name} is not str.maketrans(a,b)")
    left = ast.literal_eval(node.args[0])
    right = ast.literal_eval(node.args[1])
    if not isinstance(left, str) or not isinstance(right, str) or len(left) != len(right):
        raise ProvenanceError(f"active builder assignment {name} has invalid translation strings")
    return left, right


def normalize_math(
    payload: str,
    math_unicode: Mapping[str, str],
    subscript_map: Mapping[int, str],
    superscript_map: Mapping[int, str],
) -> str:
    """Independent replay of the builder's notation-preserving normalizer."""
    payload = payload.replace("!!^a", "!A")
    payload = payload.replace("Richard-nıñ qarındaşı", r"\text{Richard-nıñ qarındaşı}")
    payload = payload.replace("—", r"\text{—}")
    if re.match(r"^\\\[\s*\\small\b", payload) and re.search(r"\\\]\s*$", payload):
        payload = re.sub(r"^\\\[\s*\\small\b", r"{\\small\n\\[", payload, count=1)
        payload = re.sub(r"\\\]\s*$", r"\\]\n}", payload, count=1)
    subscript_chars = set("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₔₕₖₗₘₙₚₛₜⱼᵢ")
    superscript_chars = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵏ")
    out: list[str] = []
    index = 0
    while index < len(payload):
        char = payload[index]
        if char in subscript_chars:
            end = index + 1
            while end < len(payload) and payload[end] in subscript_chars:
                end += 1
            out.append("_{" + payload[index:end].translate(subscript_map) + "}")
            index = end
            continue
        if char in superscript_chars:
            end = index + 1
            while end < len(payload) and payload[end] in superscript_chars:
                end += 1
            normalized = payload[index:end].replace("ᵏ", "k").translate(superscript_map)
            out.append("^{" + normalized + "}")
            index = end
            continue
        out.append(math_unicode.get(char, char))
        index += 1
    return "".join(out)


def load_formula_inventories() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    inventories: dict[str, dict[str, Any]] = {}
    entries: list[dict[str, Any]] = []
    stream_hashes: set[str] = set()
    for script in SCRIPTS:
        path = RELEASE_ROOT / "qa" / f"FORMULA_LITERAL_INVENTORY_{script}.json"
        value = read_json(path)
        rows = value.get("records_inventory")
        if value.get("source_commit") != SOURCE_COMMIT:
            raise ProvenanceError(f"formula inventory {script} has the wrong source commit")
        if value.get("records") != 722 or value.get("literal_count") != 40_123:
            raise ProvenanceError(f"formula inventory {script} has the wrong census")
        if not isinstance(rows, list) or len(rows) != 722:
            raise ProvenanceError(f"formula inventory {script} lacks 722 record rows")
        expected_records = [f"OLP-{number:04d}" for number in range(1, 723)]
        if [row.get("record") for row in rows if isinstance(row, dict)] != expected_records:
            raise ProvenanceError(f"formula inventory {script} is not ordered OLP-0001..0722")
        stream: list[str] = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("literals"), list):
                raise ProvenanceError(f"formula inventory {script} contains a malformed record")
            literals = row["literals"]
            if row.get("count") != len(literals) or not all(isinstance(item, str) for item in literals):
                raise ProvenanceError(f"formula inventory {script}/{row.get('record')} count differs")
            stream.extend(literals)
            for ordinal, literal in enumerate(literals, 1):
                entries.append(
                    {
                        "script": script,
                        "record": row["record"],
                        "ordinal": ordinal,
                        "literal": literal,
                    }
                )
        if len(stream) != 40_123:
            raise ProvenanceError(f"formula inventory {script} does not contain 40,123 literals")
        stream_hash = sha256_bytes(("\n".join(stream) + "\n").encode("utf-8"))
        stream_hashes.add(stream_hash)
        inventories[script] = {
            "path": portable_input(path),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "ordered_literal_stream_sha256": stream_hash,
            "records": 722,
            "literal_count": 40_123,
            "record_index_sha256": canonical_sha256(
                [
                    {
                        "record": row["record"],
                        "surface_path": row.get("surface_path"),
                        "surface_sha256": row.get("surface_sha256"),
                        "count": row.get("count"),
                        "ordered_sha256": row.get("ordered_sha256"),
                    }
                    for row in rows
                ]
            ),
        }
    if len(stream_hashes) != 1:
        raise ProvenanceError("the three exact formula-literal streams are not identical")
    return inventories, entries


def load_typesetting_grammar() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, int]]]:
    bindings: dict[str, dict[str, Any]] = {}
    counts: dict[str, dict[str, int]] = {}
    for script in SCRIPTS:
        path = RELEASE_ROOT / "qa" / f"TYPESETTING_GRAMMAR_{script}.json"
        value = read_json(path)
        render_counts = value.get("render_counts")
        if value.get("open_logic_source_commit") != SOURCE_COMMIT:
            raise ProvenanceError(f"typesetting grammar {script} has the wrong source commit")
        if not isinstance(render_counts, dict) or not all(
            isinstance(key, str) and isinstance(item, int) and item >= 0
            for key, item in render_counts.items()
        ):
            raise ProvenanceError(f"typesetting grammar {script} has malformed render counts")
        if sorted(value.get("executable_environments", [])) != [
            "align",
            "align*",
            "derivation",
            "enumerate",
            "gather*",
            "multline*",
            "prooftree",
        ]:
            raise ProvenanceError(f"typesetting grammar {script} has an unexpected environment allowlist")
        bindings[script] = {
            "path": portable_input(path),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "generated_tex_sha256": value.get("generated_tex_sha256"),
        }
        counts[script] = dict(sorted(render_counts.items()))
    return bindings, counts


def load_source_exceptions() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    bindings: dict[str, dict[str, Any]] = {}
    entries: list[dict[str, Any]] = []
    for script in SCRIPTS:
        path = RELEASE_ROOT / "qa" / f"INTENTIONAL_SOURCE_CODE_EXCEPTIONS_{script}.json"
        value = read_json(path)
        rows = value.get("exceptions")
        if not isinstance(rows, list) or value.get("count") != len(rows):
            raise ProvenanceError(f"source-code exception inventory {script} has a count mismatch")
        for ordinal, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise ProvenanceError(f"source-code exception inventory {script} is malformed")
            payload = row.get("payload")
            if not isinstance(payload, str) or row.get("sha256") != sha256_bytes(payload.encode("utf-8")):
                raise ProvenanceError(f"source-code exception {script}/{ordinal} has a bad payload hash")
            item = dict(row)
            item["script"] = script
            item["ordinal"] = ordinal
            entries.append(item)
        bindings[script] = {
            "path": portable_input(path),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "count": len(rows),
        }
    return bindings, entries


def script_counts(grammar: Mapping[str, Mapping[str, int]], key: str) -> dict[str, int]:
    return {script: int(grammar[script].get(key, 0)) for script in SCRIPTS}


def formula_family(
    entries: Iterable[Mapping[str, Any]],
    matcher: Callable[[str], int],
    transform: Callable[[str], str],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    occurrences_by_script = {script: 0 for script in SCRIPTS}
    affected_by_script = {script: 0 for script in SCRIPTS}
    for entry in entries:
        literal = str(entry["literal"])
        count = matcher(literal)
        if count <= 0:
            continue
        script = str(entry["script"])
        output = transform(literal)
        occurrences_by_script[script] += count
        affected_by_script[script] += 1
        rows.append(
            {
                "script": script,
                "record": entry["record"],
                "ordinal": entry["ordinal"],
                "match_count": count,
                "source_literal_sha256": sha256_bytes(literal.encode("utf-8")),
                "normalized_literal_sha256": sha256_bytes(output.encode("utf-8")),
            }
        )
    return {
        "occurrences_by_script": occurrences_by_script,
        "affected_literals_by_script": affected_by_script,
        "source_selection_sha256": canonical_sha256(
            [
                {
                    "script": row["script"],
                    "record": row["record"],
                    "ordinal": row["ordinal"],
                    "match_count": row["match_count"],
                    "sha256": row["source_literal_sha256"],
                }
                for row in rows
            ]
        ),
        "output_selection_sha256": canonical_sha256(
            [
                {
                    "script": row["script"],
                    "record": row["record"],
                    "ordinal": row["ordinal"],
                    "match_count": row["match_count"],
                    "sha256": row["normalized_literal_sha256"],
                }
                for row in rows
            ]
        ),
    }


def stable_identity(rule_id: str, material: Any) -> dict[str, str]:
    return {
        "algorithm": "SHA-256 over canonical UTF-8 JSON",
        "sha256": canonical_sha256({"rule_id": rule_id, "material": material}),
    }


def make_row(
    rule_id: str,
    family: str,
    scope: Mapping[str, Any],
    occurrence_count: Any,
    source_material: Any,
    output_material: Any,
    motivation: str,
    authority: Mapping[str, Any],
    semantic_impact: Mapping[str, Any],
    uncertainty: Mapping[str, Any],
    rollback: str,
    builder_sha256: str,
    evidence: Iterable[str],
) -> dict[str, Any]:
    return {
        "schema_version": "canon-first-interturkic.rendering-decision-ledger-row.v2",
        "rule_id": rule_id,
        "rule_family": family,
        "scope": dict(scope),
        "occurrence_count": occurrence_count,
        "source_identity": stable_identity(rule_id, source_material),
        "output_identity": stable_identity(rule_id, output_material),
        "motivation": motivation,
        "authority": dict(authority),
        "semantic_impact": dict(semantic_impact),
        "uncertainty": dict(uncertainty),
        "rollback": rollback,
        "builder_binding": {
            "path": "toolchain/build_reader_pdfs_olp0722_v22.py",
            "sha256": builder_sha256,
        },
        "evidence": list(evidence),
    }


def build_style_binding(builder_sha256: str) -> dict[str, Any]:
    dependencies: list[dict[str, Any]] = []
    for relative, role, loaded_via in STYLE_DEPENDENCIES:
        path = require_file(OPEN_LOGIC_REPO / Path(relative), f"Open Logic dependency {relative}")
        dependencies.append(
            {
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "role": role,
                "loaded_via": loaded_via,
            }
        )
    master = (OPEN_LOGIC_REPO / "sty" / "open-logic.sty").read_text(encoding="utf-8-sig")
    for required in (
        "open-logic-locale.sty",
        "open-logic-referencing.sty",
        "open-logic-formulas.sty",
        "open-logic-tokenize.sty",
        "open-logic-selective.sty",
        "bussproofs-extra.sty",
        "ptolemaicastronomy.sty",
        "open-logic-config.sty",
        "open-logic-envs.sty",
    ):
        if required not in master:
            raise ProvenanceError(f"master Open Logic style no longer names {required}")

    external: dict[str, set[tuple[str, str]]] = defaultdict(set)
    package_pattern = re.compile(r"\\RequirePackage(?:\[([^]]*)\])?\{([^}]+)\}")
    for row in dependencies:
        relative = row["path"]
        text = (OPEN_LOGIC_REPO / relative).read_text(encoding="utf-8-sig")
        for options, package_list in package_pattern.findall(text):
            for package in package_list.split(","):
                package = package.strip()
                if package:
                    external[package].add((relative, options.strip()))
    external_rows = [
        {
            "package": package,
            "declarations": [
                {"path": path, "options": options or None}
                for path, options in sorted(declarations)
            ],
            "identity_note": "TeX-distribution dependency; not part of the Open Logic Git commit hash closure.",
        }
        for package, declarations in sorted(external.items())
    ]
    aggregate = canonical_sha256(
        [{"path": row["path"], "bytes": row["bytes"], "sha256": row["sha256"]} for row in dependencies]
    )
    return {
        "schema_version": "canon-first-interturkic.open-logic-style-binding.v2",
        "source_repository": "https://github.com/OpenLogicProject/OpenLogic.git",
        "source_commit": SOURCE_COMMIT,
        "builder_binding": {
            "path": "toolchain/build_reader_pdfs_olp0722_v22.py",
            "sha256": builder_sha256,
            "package_target": "sty/open-logic",
        },
        "closure_policy": {
            "kind": "repository-owned transitive TeX inputs loaded by the v2.2 reader builder",
            "language_branch": "default English localization; the builder does not define \\ollangid",
            "job_override_policy": "reader-<script>-config.sty and reader-<script>-envs.sty are forbidden build-directory overrides; their absence is a final build QA invariant",
            "repository_owned_files": len(dependencies),
            "aggregate_sha256": aggregate,
        },
        "dependencies": dependencies,
        "external_tex_packages": external_rows,
        "fetch_recipe": {
            "purpose": "deterministically fetch the frozen repository and verify every repository-owned dependency hash",
            "commands_argv": [
                ["git", "init", "open-logic-frozen"],
                [
                    "git",
                    "-C",
                    "open-logic-frozen",
                    "fetch",
                    "--depth",
                    "1",
                    "https://github.com/OpenLogicProject/OpenLogic.git",
                    SOURCE_COMMIT,
                ],
                ["git", "-C", "open-logic-frozen", "checkout", "--detach", "FETCH_HEAD"],
                ["git", "-C", "open-logic-frozen", "rev-parse", "HEAD"],
            ],
            "expected_head": SOURCE_COMMIT,
            "hash_algorithm": "SHA-256",
            "hash_verification": "For each dependencies[].path, compare bytes and SHA-256; then recompute closure_policy.aggregate_sha256 from canonical path/bytes/hash rows.",
        },
        "semantic_impact": {
            "classification": "notation implementation binding",
            "claim": "The style closure implements rendering macros; frozen English source files remain sole semantic authority.",
        },
    }


def build_invalidation(builder_sha256: str) -> dict[str, Any]:
    asset_manifest_path = V02_ROOT / "artifacts" / "PUBLICATION_ASSET_MANIFEST.json"
    zenodo_path = V02_ROOT / "publication_receipts" / "v2.1.0" / "ZENODO_PUBLICATION_RECEIPT.json"
    github_path = V02_ROOT / "publication_receipts" / "v2.1.0" / "GITHUB_PUBLICATION_RECEIPT.json"
    old_builder_path = V02_ROOT / "github_repo" / "toolchain" / "build_reader_pdfs_olp0722.py"
    old_visual_writer = V02_ROOT / "github_repo" / "toolchain" / "write_pdf_visual_qa_receipt.py"
    old_structural_qa = V02_ROOT / "github_repo" / "provenance" / "qa" / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json"
    old_visual_qa = V02_ROOT / "github_repo" / "provenance" / "qa" / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json"
    logbook_path = RELEASE_ROOT / "RENDERING_REPAIR_LOGBOOK.jsonl"

    manifest = read_json(asset_manifest_path)
    zenodo = read_json(zenodo_path)
    github = read_json(github_path)
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        raise ProvenanceError("v2.1.0 publication asset manifest lacks assets")
    pdf_rows = [row for row in assets if isinstance(row, dict) and row.get("filename") in PDF_NAMES]
    if len(pdf_rows) != 3:
        raise ProvenanceError("v2.1.0 publication asset manifest lacks exactly three reader PDFs")
    pdf_rows.sort(key=lambda row: PDF_NAMES.index(str(row["filename"])))
    zenodo_files = {
        row.get("filename"): row
        for row in zenodo.get("files", [])
        if isinstance(row, dict) and row.get("filename") in PDF_NAMES
    }
    for row in pdf_rows:
        receipt_row = zenodo_files.get(row["filename"])
        if not receipt_row or receipt_row.get("sha256") != row.get("sha256") or receipt_row.get("bytes") != row.get("bytes"):
            raise ProvenanceError(f"v2.1.0 Zenodo receipt differs for {row['filename']}")
    if zenodo.get("version") != PREDECESSOR_VERSION or zenodo.get("version_doi") != PREDECESSOR_VERSION_DOI:
        raise ProvenanceError("v2.1.0 Zenodo receipt has an unexpected version identity")
    if github.get("version") != PREDECESSOR_VERSION or github.get("tag") != "v2.1.0":
        raise ProvenanceError("v2.1.0 GitHub receipt has an unexpected version identity")

    first_log_line = require_file(logbook_path).read_text(encoding="utf-8-sig").splitlines()[0]
    checkpoint = json.loads(first_log_line)
    if checkpoint.get("checkpoint_id") != "CHECKPOINT-20260830T000734Z-DEFECT-CONFIRMED":
        raise ProvenanceError("rendering-repair logbook does not start with the defect-confirmation checkpoint")
    defect_evidence = checkpoint.get("defect_evidence")
    if not isinstance(defect_evidence, dict):
        raise ProvenanceError("defect-confirmation checkpoint lacks defect evidence")

    visual_writer_text = require_file(old_visual_writer).read_text(encoding="utf-8-sig")
    required_constant_passes = (
        '"no_clipped_or_overlapping_text_in_inspected_renders": "PASS"',
        '"no_black_squares_or_unreadable_glyph_runs_in_inspected_renders": "PASS"',
        '"rtl_arabic_direction_and_margins_in_inspected_renders": "PASS"',
        '"section_transition_and_final_page_continuity": "PASS"',
    )
    if not all(marker in visual_writer_text for marker in required_constant_passes):
        raise ProvenanceError("v2.1.0 visual writer no longer proves the recorded hard-coded-PASS root cause")
    old_builder_text = require_file(old_builder_path).read_text(encoding="utf-8-sig")
    if "tex_escape_isolates" not in old_builder_text or "\\VerbatimInput" not in old_builder_text:
        raise ProvenanceError("v2.1.0 builder no longer proves escaped-isolate/VerbatimInput root cause")

    reservation = read_json(RELEASE_ROOT / "ZENODO_DRAFT_RESERVATION.json")
    corrective_doi = reservation.get("doi") or reservation.get("version_doi")
    if not isinstance(corrective_doi, str) or not re.fullmatch(r"10\.5281/zenodo\.\d+", corrective_doi):
        raise ProvenanceError("v2.2.0 DOI reservation is invalid")

    return {
        "schema_version": "canon-first-interturkic.v2.1.0-rendering-qa-invalidation.v2",
        "status": "INVALIDATED_AS_CURRENT_RENDERING_QA",
        "scope": {
            "invalidated": "v2.1.0 reader-PDF rendering correctness and the QA claims that certified those PDFs",
            "not_invalidated": "the frozen English authority, 722 semantic records, 6,443 semantic units, 40,123 protected formula literals per script, linguistic provenance, or immutable public history",
        },
        "predecessor_release": {
            "version": PREDECESSOR_VERSION,
            "github_tag": "v2.1.0",
            "github_commit": github.get("commit"),
            "github_release_url": github.get("release_url"),
            "zenodo_record_id": 22165409,
            "version_doi": PREDECESSOR_VERSION_DOI,
            "concept_doi": CONCEPT_DOI,
            "public_access_remains": True,
        },
        "defective_pdfs": [
            {"filename": row["filename"], "bytes": row["bytes"], "sha256": row["sha256"]}
            for row in pdf_rows
        ],
        "raw_tex_defect_counts": defect_evidence,
        "defective_builder": {
            "path": "toolchain/build_reader_pdfs_olp0722.py",
            "bytes": old_builder_path.stat().st_size,
            "sha256": sha256_file(old_builder_path),
            "root_causes": [
                "Protected reader isolates were passed through TeX escaping, so intended mathematical controls became visible source text.",
                "Each exact formula-replay appendix was emitted with VerbatimInput, printing protected TeX literals instead of typesetting mathematics.",
            ],
        },
        "invalidated_qa_evidence": {
            "structural_qa": input_row(old_structural_qa),
            "visual_qa": input_row(old_visual_qa),
            "visual_qa_writer": {
                **input_row(old_visual_writer),
                "root_cause": "The writer checked that named PNG/contact-sheet files existed and hashed them, then emitted hard-coded PASS values without inspecting whether formulas were visibly raw TeX.",
                "constant_pass_field_count": 4,
            },
            "publication_asset_manifest": input_row(asset_manifest_path),
            "zenodo_publication_receipt": input_row(zenodo_path),
            "github_publication_receipt": input_row(github_path),
            "defect_checkpoint": {
                "path": portable_input(logbook_path),
                "checkpoint_id": checkpoint["checkpoint_id"],
                "sha256": sha256_bytes(first_log_line.encode("utf-8")),
            },
        },
        "corrective_release": {
            "version": CORRECTIVE_VERSION,
            "version_doi": corrective_doi,
            "concept_doi": CONCEPT_DOI,
            "active_builder_sha256": builder_sha256,
            "required_effect": "genuinely typeset formula, environment, derivation, and proof-tree notation with deterministic raw-TeX leakage failure",
        },
        "rollback": "The invalidation is additive historical evidence. Never alter or remove the public v2.1.0 bytes; roll back a v2.2 presentation rule only by rebuilding a new, hash-bound successor from the preserved semantic and formula authorities.",
    }


def build_ledger(
    builder_source: str,
    builder_sha256: str,
    formula_bindings: Mapping[str, Mapping[str, Any]],
    formula_entries: list[dict[str, Any]],
    grammar_bindings: Mapping[str, Mapping[str, Any]],
    grammar_counts: Mapping[str, Mapping[str, int]],
    exception_bindings: Mapping[str, Mapping[str, Any]],
    exceptions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    tree = ast.parse(builder_source, filename="build_reader_pdfs_olp0722_v22.py")
    executable_environments = sorted(literal_set(tree, "EXECUTABLE_ENVIRONMENTS"))
    source_commands = sorted(literal_set(tree, "SOURCE_COMMANDS"))
    math_unicode = literal_dict(tree, "MATH_UNICODE")
    sub_left, sub_right = maketrans_pair(tree, "SUBSCRIPT_MAP")
    sup_left, sup_right = maketrans_pair(tree, "SUPERSCRIPT_MAP")
    subscript_map = str.maketrans(sub_left, sub_right)
    superscript_map = str.maketrans(sup_left, sup_right)
    normalize = lambda value: normalize_math(value, math_unicode, subscript_map, superscript_map)

    formula_source = {
        script: formula_bindings[script]["ordered_literal_stream_sha256"] for script in SCRIPTS
    }
    qa_evidence = [
        *(formula_bindings[script]["path"] for script in SCRIPTS),
        *(grammar_bindings[script]["path"] for script in SCRIPTS),
        *(exception_bindings[script]["path"] for script in SCRIPTS),
    ]
    base_authority = {
        "semantic_authority": f"Open Logic commit {SOURCE_COMMIT}",
        "rendering_authority": "toolchain/build_reader_pdfs_olp0722_v22.py",
        "formula_authority": "qa/FORMULA_LITERAL_INVENTORY_<SCRIPT>.json",
    }
    presentation_only = {
        "classification": "presentation-only",
        "meaning_change": False,
        "source_bytes_mutated": False,
    }
    notation_preserving = {
        "classification": "notation-preserving typesetting normalization",
        "meaning_change": False,
        "source_bytes_mutated": False,
    }
    exact = {"level": "none known", "bounded_by": "exact builder and QA input hashes"}

    unicode_chars = set(math_unicode)
    subscript_chars = set(sub_left)
    superscript_chars = set(sup_left) | {"ᵏ"}
    families = {
        "unicode": formula_family(
            formula_entries,
            lambda value: sum(value.count(char) for char in unicode_chars),
            normalize,
        ),
        "subscript": formula_family(
            formula_entries,
            lambda value: sum(value.count(char) for char in subscript_chars),
            normalize,
        ),
        "superscript": formula_family(
            formula_entries,
            lambda value: sum(value.count(char) for char in superscript_chars),
            normalize,
        ),
        "olp0718": formula_family(
            formula_entries,
            lambda value: value.count("!!^a"),
            normalize,
        ),
        "richard_text": formula_family(
            formula_entries,
            lambda value: value.count("Richard-nıñ qarındaşı"),
            normalize,
        ),
        "math_dash": formula_family(
            formula_entries,
            lambda value: value.count("—"),
            normalize,
        ),
        "display_small": formula_family(
            formula_entries,
            lambda value: int(bool(re.match(r"^\\\[\s*\\small\b", value) and re.search(r"\\\]\s*$", value))),
            normalize,
        ),
        "nbsp_dollar": formula_family(
            formula_entries,
            lambda value: value.count("~$"),
            lambda value: value.replace("~$", "\u00a0$"),
        ),
        "pi_subscript": formula_family(
            formula_entries,
            lambda value: len(re.findall(r"π[₀₁₂₃₄₅₆₇₈₉]+", value)),
            lambda value: re.sub(
                r"π([₀₁₂₃₄₅₆₇₈₉]+)",
                lambda match: "$\\pi_{" + match.group(1).translate(subscript_map) + "}$",
                value,
            ),
        ),
        "double_dollar": formula_family(
            formula_entries,
            lambda value: len(re.findall(r"\$\$", value)) // 2,
            lambda value: (r"\[" + value[2:-2] + r"\]") if value.startswith("$$") and value.endswith("$$") else value,
        ),
        "konig": formula_family(
            formula_entries,
            lambda value: value.count(r"K\H{o}nig"),
            lambda value: value.replace(r"K\H{o}nig", "Kőnig"),
        ),
    }

    source_code_rows = [row for row in exceptions if "reader_rendering" not in row]
    cross_reference_rows = [row for row in exceptions if "reader_rendering" in row]
    exception_counts = {
        script: sum(1 for row in source_code_rows if row["script"] == script) for script in SCRIPTS
    }
    cross_reference_counts = {
        script: sum(1 for row in cross_reference_rows if row["script"] == script) for script in SCRIPTS
    }
    escaped_specials = {script: 0 for script in SCRIPTS}
    inserted_breaks = {script: 0 for script in SCRIPTS}
    for row in source_code_rows:
        script = str(row["script"])
        payload = str(row["payload"])
        escaped_specials[script] += len(re.findall(r"[\\{}$&#%_^~]", payload))
        inserted_breaks[script] += sum(payload.count(char) for char in "\\{},;=/-")
    exception_source_hash = canonical_sha256(
        [
            {"script": row["script"], "record": row.get("record"), "ordinal": row["ordinal"], "sha256": row["sha256"]}
            for row in source_code_rows
        ]
    )
    reference_source_hash = canonical_sha256(
        [
            {"script": row["script"], "record": row.get("record"), "ordinal": row["ordinal"], "sha256": row["sha256"]}
            for row in cross_reference_rows
        ]
    )
    reference_output_hash = canonical_sha256(
        [
            {"script": row["script"], "record": row.get("record"), "ordinal": row["ordinal"], "rendering": row["reader_rendering"]}
            for row in cross_reference_rows
        ]
    )

    rows: list[dict[str, Any]] = []

    def add(
        rule_id: str,
        family: str,
        scope: Mapping[str, Any],
        occurrence_count: Any,
        source_material: Any,
        output_material: Any,
        motivation: str,
        semantic_impact: Mapping[str, Any],
        uncertainty: Mapping[str, Any] = exact,
        rollback: str = "Disable this rule in a successor builder and regenerate from the preserved source and formula inventories; never rewrite the frozen inputs.",
        evidence: Iterable[str] = qa_evidence,
        authority: Mapping[str, Any] = base_authority,
    ) -> None:
        rows.append(
            make_row(
                rule_id,
                family,
                scope,
                occurrence_count,
                source_material,
                output_material,
                motivation,
                authority,
                semantic_impact,
                uncertainty,
                rollback,
                builder_sha256,
                evidence,
            )
        )

    add(
        "RND-V22-001-UTF8-BOM-NEWLINE-NORMALIZATION",
        "input decoding and newline/BOM normalization",
        {"scripts": list(SCRIPTS), "base_records_per_script": 722, "sparse_variant_records_per_script": 22},
        {"surface_file_loads": 2_232, "normalization_passes_per_file": 1},
        {"encoding": "UTF-8 with optional BOM", "newline_forms": ["CRLF", "CR", "LF"], "formula_streams": formula_source},
        {"encoding": "Unicode text", "bom": "removed by utf-8-sig decode", "newline": "LF"},
        "Give every script/profile input one deterministic text representation before paragraph and isolate parsing.",
        presentation_only,
    )
    add(
        "RND-V22-002-ARABIC-OUTER-BIDI-WRAPPER-REMOVAL",
        "Arabic bidi-wrapper removal",
        {"script": "Arab", "input_contract": "exactly one outer RLI...PDI pair per base and sparse-variant surface"},
        {"validated_and_removed_pairs": 744, "base_records": 722, "variant_records": 22},
        {"outer_wrapper": ["U+2067 RIGHT-TO-LEFT ISOLATE", "U+2069 POP DIRECTIONAL ISOLATE"]},
        {"outer_wrapper": "removed after validation; direction is re-established by explicit Arabic environments"},
        "Avoid nesting a whole-file Unicode isolate inside babel's structured RTL/LTR environments while retaining exact inner-isolate validation.",
        presentation_only,
        rollback="Restore the preserved outer isolate pair only in a successor parser that does not also impose babel document direction; compare Arabic bidi QA before release.",
    )
    add(
        "RND-V22-003-GENERATED-RECORD-IDENTITIES-AND-TITLES",
        "generated identities/titles",
        {"scripts": list(SCRIPTS), "ordered_records": "OLP-0001..OLP-0722"},
        {"generated_record_headings": 2_166, "generated_outline_titles": 2_166, "discarded_profile_identity_lines": 2_166},
        {"record_index_sha256": {script: formula_bindings[script]["record_index_sha256"] for script in SCRIPTS}, "source_title_rule": "closure source path stem"},
        {"identity_rule": "OLP-{number:04d}", "title_rule": "path stem; hyphen/underscore to space; stable capitalization"},
        "Make record identities and navigation deterministic instead of trusting profile-projected heading text.",
        presentation_only,
    )
    add(
        "RND-V22-004-TEX-METACHARACTER-ESCAPING",
        "dash/TeX escaping",
        {"scripts": list(SCRIPTS), "reader_domains": ["plain prose", "metadata", "source snippets", "labels"]},
        {"audited_source_snippets": exception_counts, "escaped_special_characters_in_source_snippets": escaped_specials},
        {"source_exception_selection_sha256": exception_source_hash, "specials": ["\\", "{", "}", "$", "&", "#", "%", "_", "^", "~"]},
        {"rendering": "TeX-safe textual glyph macros; mathematical islands are excluded and executed separately"},
        "Prevent prose and intentional code examples from being accidentally executed as TeX while leaving classified mathematics executable.",
        presentation_only,
    )
    add(
        "RND-V22-005-DASH-NORMALIZATION-AND-PRESERVATION",
        "dash/TeX escaping",
        {"scripts": list(SCRIPTS), "normalizing_contexts": ["metadata", "plain prose", "labels"], "preserving_contexts": ["protected text", "source snippets"]},
        {"audited_formula_and_exception_matches": 0, "rule_codepoints": 5},
        {"codepoints": ["U+2010", "U+2011", "U+2013", "U+2014", "U+2212"]},
        {"normalizing_output": "ASCII hyphen-minus", "preserving_output": "original dash when preserve_dashes=True"},
        "Use a stable searchable dash for identifiers/metadata while preserving linguistically or mathematically intentional protected dashes.",
        presentation_only,
        uncertainty={"level": "bounded", "note": "Current QA literal inventories contain no matching dash in the audited formula/source-exception domains; ordinary prose occurrences are governed but not separately countered."},
    )
    add(
        "RND-V22-006-SOURCE-CODE-BREAK-OPPORTUNITIES",
        "intentional source-code presentation",
        {"scripts": list(SCRIPTS), "source_snippet_class": True},
        {"source_snippets": exception_counts, "inserted_zero_width_break_opportunities": inserted_breaks},
        {"source_exception_selection_sha256": exception_source_hash},
        {"break_macro": "\\hspace{0pt}", "payload_glyphs": "unchanged after TeX escaping"},
        "Let long literal directives wrap without exposing babel direction-wrapper penalties or executing the directive.",
        presentation_only,
    )
    add(
        "RND-V22-007-INLINE-MATH-EXECUTION",
        "math execution",
        {"scripts": list(SCRIPTS), "accepted_delimiters": ["$...$", "\\(...\\)", "inferred bare protected math"]},
        {"inline_math": script_counts(grammar_counts, "inline_math"), "inferred_bare_math": script_counts(grammar_counts, "inferred_bare_math")},
        {"formula_streams": formula_source},
        {"output": "genuinely typeset inline mathematics through the frozen Open Logic stack"},
        "Correct the v2.1.0 defect that displayed intended formula controls as escaped source text.",
        notation_preserving,
    )
    add(
        "RND-V22-008-DOUBLE-DOLLAR-DISPLAY-CONVERSION",
        "math execution",
        {"scripts": list(SCRIPTS), "source_form": "$$...$$", "output_form": "\\[...\\]"},
        families["double_dollar"]["occurrences_by_script"],
        families["double_dollar"]["source_selection_sha256"],
        families["double_dollar"]["output_selection_sha256"],
        "Convert a complete protected double-dollar display into the unambiguous display form accepted by the Open Logic/LaTeX stack.",
        notation_preserving,
        uncertainty={"level": "none in current inventory", "note": "The rule is active but the current 40,123-literal streams contain zero complete $$ displays."},
    )
    environment_counts = {
        environment: script_counts(grammar_counts, f"environment:{environment}")
        for environment in executable_environments
    }
    add(
        "RND-V22-009-EXECUTABLE-ENVIRONMENT-ALLOWLIST",
        "environment/source-directive classification",
        {"scripts": list(SCRIPTS), "allowlist": executable_environments},
        environment_counts,
        {"allowlist_sha256": canonical_sha256(executable_environments), "formula_streams": formula_source},
        {"environment_execution_counts": environment_counts},
        "Execute only complete, explicitly supported mathematics/proof environments; keep incomplete or unknown directives inert.",
        notation_preserving,
    )
    add(
        "RND-V22-010-INCOMPLETE-SOURCE-DIRECTIVE-CLASSIFICATION",
        "environment/source-directive classification",
        {"scripts": list(SCRIPTS), "source_commands": source_commands, "unknown_or_incomplete_environments": "styled code, never executed"},
        {"intentional_source_code": exception_counts},
        {"source_exception_selection_sha256": exception_source_hash, "command_allowlist_sha256": canonical_sha256(source_commands)},
        {"reader_output": "Source directive: <escaped literal>", "output_policy_sha256": canonical_sha256(["Source directive", "escaped", "inert"])},
        "The translated prose sometimes discusses TeX/Open Logic source directives. Those examples must remain readable code without becoming leaked formula rendering or executable input.",
        presentation_only,
    )
    add(
        "RND-V22-011-SOURCE-CROSS-REFERENCE-MAPPING",
        "source cross-reference mapping",
        {"scripts": list(SCRIPTS), "command": "olref", "execution": False},
        {"mapped_source_cross_references": cross_reference_counts},
        {"source_selection_sha256": reference_source_hash},
        {"reader_label_selection_sha256": reference_output_hash},
        "A source-level cross-reference cannot resolve inside the standalone reader; show its human-readable fields rather than executing a broken reference command.",
        presentation_only,
        uncertainty={"level": "explicit", "note": "The output is a source cross-reference label, not a claim that the original target exists in this reader."},
    )
    add(
        "RND-V22-012-UNICODE-MATH-SYMBOL-NORMALIZATION",
        "Unicode math normalization",
        {"scripts": list(SCRIPTS), "map_entries": len(math_unicode)},
        {"symbol_occurrences": families["unicode"]["occurrences_by_script"], "affected_literals": families["unicode"]["affected_literals_by_script"]},
        families["unicode"]["source_selection_sha256"],
        families["unicode"]["output_selection_sha256"],
        "Bind Unicode mathematical glyphs to the equivalent legacy Open Logic/LaTeX control sequences expected by the frozen style stack.",
        notation_preserving,
    )
    add(
        "RND-V22-013-UNICODE-SUBSCRIPT-NORMALIZATION",
        "Unicode math normalization",
        {"scripts": list(SCRIPTS), "supported_source_characters": sub_left},
        {"subscript_character_occurrences": families["subscript"]["occurrences_by_script"], "affected_literals": families["subscript"]["affected_literals_by_script"]},
        families["subscript"]["source_selection_sha256"],
        families["subscript"]["output_selection_sha256"],
        "Convert Unicode subscript runs into explicit TeX subscript groups without changing their ordered content.",
        notation_preserving,
    )
    add(
        "RND-V22-014-UNICODE-SUPERSCRIPT-NORMALIZATION",
        "Unicode math normalization",
        {"scripts": list(SCRIPTS), "supported_source_characters": sup_left + "ᵏ"},
        {"superscript_character_occurrences": families["superscript"]["occurrences_by_script"], "affected_literals": families["superscript"]["affected_literals_by_script"]},
        families["superscript"]["source_selection_sha256"],
        families["superscript"]["output_selection_sha256"],
        "Convert Unicode superscript runs into explicit TeX superscript groups without changing their ordered content.",
        notation_preserving,
    )
    add(
        "RND-V22-015-OLP-0718-GLOSSARY-ATOMIC-METAVARIABLE",
        "OLP-0718 glossary repair",
        {"record": "OLP-0718", "scripts": list(SCRIPTS), "source_literal": "!!^a", "output_literal": "!A"},
        {"matches": families["olp0718"]["occurrences_by_script"], "affected_literals": families["olp0718"]["affected_literals_by_script"]},
        {"selection_sha256": families["olp0718"]["source_selection_sha256"], "literal_sha256": sha256_bytes("!!^a".encode("utf-8"))},
        {"selection_sha256": families["olp0718"]["output_selection_sha256"], "literal_sha256": sha256_bytes("!A".encode("utf-8"))},
        "The frozen source places glossary markup inside math where it cannot execute; its surrounding English sentence identifies the intended atomic-formula metavariable as A.",
        {"classification": "bounded source-notation repair", "meaning_change": False, "source_bytes_mutated": False},
        uncertainty={"level": "bounded and recorded", "note": "The source literal is retained exactly in all three formula inventories; the reader output follows the sentence-level frozen English authority."},
        rollback="Restore visible !!^a only as source code, or change the reader notation in a successor, while retaining the exact frozen literal and this decision row.",
    )
    add(
        "RND-V22-016-TEXT-IN-MATH-RICHARD-KINSHIP",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_literal": "Richard-nıñ qarındaşı"},
        {"matches": families["richard_text"]["occurrences_by_script"]},
        families["richard_text"]["source_selection_sha256"],
        families["richard_text"]["output_selection_sha256"],
        "Place the natural-language kinship phrase in a TeX text node when it occurs inside mathematics.",
        notation_preserving,
    )
    add(
        "RND-V22-017-TEXT-IN-MATH-EM-DASH",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_literal": "U+2014 EM DASH"},
        {"matches": families["math_dash"]["occurrences_by_script"]},
        families["math_dash"]["source_selection_sha256"],
        families["math_dash"]["output_selection_sha256"],
        "Render an em dash occurring inside a formula as textual punctuation rather than asking the math font to interpret it as an operator.",
        notation_preserving,
    )
    add(
        "RND-V22-018-DISPLAY-SMALL-SCOPE-GROUPING",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_pattern": "\\[ \\small ... \\]"},
        {"matches": families["display_small"]["occurrences_by_script"]},
        families["display_small"]["source_selection_sha256"],
        families["display_small"]["output_selection_sha256"],
        "Move the display-size declaration outside the display delimiters and group it so the mathematical body remains legal TeX with local size scope.",
        notation_preserving,
    )
    add(
        "RND-V22-019-KONIG-PROTECTED-TEXT-NORMALIZATION",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_literal": r"K\H{o}nig", "output_literal": "Kőnig"},
        {"matches_in_formula_inventories": families["konig"]["occurrences_by_script"], "protected_text_evaluations": script_counts(grammar_counts, "protected_text_with_notation")},
        {"selection_sha256": families["konig"]["source_selection_sha256"], "literal_sha256": sha256_bytes(r"K\H{o}nig".encode("utf-8"))},
        {"selection_sha256": families["konig"]["output_selection_sha256"], "literal_sha256": sha256_bytes("Kőnig".encode("utf-8"))},
        "Use the intended Unicode spelling in protected prose instead of executing a TeX accent command in a text island.",
        presentation_only,
        uncertainty={"level": "bounded", "note": "The exact formula inventories have zero matches; the rule applies to classified protected reader text, whose aggregate evaluation counts are bound above."},
    )
    add(
        "RND-V22-020-NONBREAKING-SPACE-BEFORE-INLINE-MATH",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_literal": "~$", "output_literal": "U+00A0 followed by $"},
        {"matches_in_exact_literal_inventory": families["nbsp_dollar"]["occurrences_by_script"]},
        families["nbsp_dollar"]["source_selection_sha256"],
        families["nbsp_dollar"]["output_selection_sha256"],
        "Treat source ~ before an inline formula as a nonbreaking space instead of leaving a TeX active-space token inside protected prose.",
        presentation_only,
    )
    add(
        "RND-V22-021-PI-SUBSCRIPT-PROTECTED-TEXT-REWRITE",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_pattern": "π followed by Unicode subscript digits", "output_pattern": "$\\pi_{digits}$"},
        {"matches_in_exact_literal_inventory": families["pi_subscript"]["occurrences_by_script"], "protected_text_evaluations": script_counts(grammar_counts, "protected_text_with_notation")},
        families["pi_subscript"]["source_selection_sha256"],
        families["pi_subscript"]["output_selection_sha256"],
        "Promote compact π-subscript notation embedded in protected text to an explicit inline math island.",
        notation_preserving,
        uncertainty={"level": "bounded", "note": "The exact formula inventories have zero matches; the implemented reader-text rule remains hash-bound for any protected prose occurrence."},
    )
    add(
        "RND-V22-022-FORMULA-REPLAY-APPENDIX-SUPPRESSION",
        "reader appendix suppression",
        {"scripts": list(SCRIPTS), "records_per_script": 722, "retention_location": "qa/FORMULA_LITERAL_INVENTORY_<SCRIPT>.json"},
        {"suppressed_reader_replay_literals": {script: 40_123 for script in SCRIPTS}, "inventory_records_retained": {script: 722 for script in SCRIPTS}},
        {"formula_streams": formula_source},
        {"reader_output": "appendix omitted", "provenance_formula_streams": formula_source},
        "The exact formula replay is provenance, not reader prose. Suppression removes the v2.1.0 source dump while retaining every literal and its order for audit.",
        presentation_only,
        rollback="Reintroduce formula literals only in provenance or a separately labeled source appendix; never substitute raw replay text for genuinely typeset reader mathematics.",
    )
    add(
        "RND-V22-023-OLP-0006-NORM-AUDIT-APPENDIX-SUPPRESSION",
        "reader appendix suppression",
        {"record": "OLP-0006", "scripts": list(SCRIPTS), "marker": "NORM.FORMULA."},
        {"suppressed_legacy_audit_appendices": 3},
        {"formula_streams": formula_source, "builder_rule": "body truncated at max(audit_starts) before reader rendering"},
        {"reader_output": "legacy NORM audit appendix omitted; source/formula evidence retained"},
        "Prevent a legacy provenance audit block from appearing as duplicate reader content before the complete formula-replay appendix.",
        presentation_only,
    )
    add(
        "RND-V22-024-UNIT-MARKER-HEADING-PROMOTION",
        "unit heading promotion",
        {"scripts": list(SCRIPTS), "source_prefix": "### ", "output": "unnumbered subsection heading"},
        {"record_evaluation_scopes": 2_166, "sparse_variant_record_evaluation_scopes": 66},
        {"builder_rule_sha256": canonical_sha256("paragraph.startswith('### ')")},
        {"builder_rule_sha256": canonical_sha256("\\subsection*{\\ILHeading{...}}")},
        "Turn durable semantic-unit markers into navigable visual hierarchy instead of exposing Markdown-like marker syntax.",
        presentation_only,
        uncertainty={"level": "bounded", "note": "Current typesetting grammar counters do not separately enumerate matched unit-marker paragraphs; the rule evaluation scope and builder implementation are exact."},
    )
    add(
        "RND-V22-025-ARABIC-RTL-LTR-FONT-POLICY",
        "Arabic bidi policy",
        {"script": "Arab", "rtl_domains": ["reader prose", "unit headings"], "ltr_domains": ["English metadata", "identifiers", "URLs", "source code", "mathematics"]},
        {
            "base_record_bodies": 722,
            "sparse_variant_bodies": 22,
            "inline_math_islands": grammar_counts["ARAB"].get("inline_math", 0),
            "display_math_islands": grammar_counts["ARAB"].get("display_math", 0),
            "protected_ltr_text_islands": grammar_counts["ARAB"].get("protected_text", 0) + grammar_counts["ARAB"].get("protected_text_with_notation", 0),
            "url_islands": grammar_counts["ARAB"].get("url", 0),
        },
        {"source_formula_stream_sha256": formula_source["ARAB"], "direction_policy": "structured babel environments"},
        {
            "direction": "Arabic prose RTL; English/math/code/URL LTR",
            "fonts": {
                "arabic_rm": "NotoNaskhArabic-Regular/Bold",
                "arabic_sf": "NotoSansArabic-Regular/Bold",
                "english_rm": "NotoSerif-Regular/Bold",
                "english_sf": "NotoSans-Regular/Bold",
                "mono": "DejaVuSansMono-Regular/Bold",
                "fallback": ["DejaVu Sans", "DejaVu Math TeX Gyre"],
            },
        },
        "Preserve Arabic shaping and reading order while preventing English identifiers, source directives, URLs, and formulas from reversing.",
        presentation_only,
        rollback="Change direction or font bindings only in a successor after deterministic glyph/bidi QA; the Arabic source and formula bytes remain untouched.",
    )
    add(
        "RND-V22-026-ARABIC-MICROTYPE-LAYER-DISABLE",
        "Arabic bidi policy",
        {"script": "Arab", "disabled_layers": ["protrusion", "expansion"], "retained": ["HarfBuzz shaping", "line breaking"]},
        {"document_builds_affected": 1},
        {"policy": "microtype Latin protrusion/expansion probes enabled by default"},
        {"policy": "protrusion=false, expansion=false for Arab only"},
        "Avoid irrelevant Latin protrusion probes against Arabic fonts and misleading missing-character diagnostics without disabling Arabic shaping.",
        presentation_only,
    )
    add(
        "RND-V22-027-SPARSE-MATHEMATICS-VARIANT-INSERTION",
        "sparse variant formula equality",
        {"scripts": list(SCRIPTS), "variant": "V02-SPARSE-LX.MATHEMATICS", "records_per_script": 22},
        {"inserted_variant_sections": 66, "formula_equality_checks": 66},
        {"base_formula_streams": formula_source, "variant_record_names_required_equal_across_scripts": True},
        {"reader_output": "variant prose follows its base record", "formula_replay_relation": "variant_formulas == base_formulas"},
        "Expose the reversible mathematics-register wording where applicable without creating a second semantic translation or changing protected formulas.",
        {"classification": "linguistic surface variant insertion with formula identity", "meaning_change": False, "formula_change": False, "source_bytes_mutated": False},
        rollback="Omit the labeled sparse-variant paragraphs in a successor; the base reader and exact formulas remain complete and unchanged.",
    )
    add(
        "RND-V22-028-PROTECTED-ISOLATE-CLASSIFICATION",
        "environment/source-directive classification",
        {"scripts": list(SCRIPTS), "classes": ["display math", "inline math", "complete environment", "URL", "source directive", "protected prose", "inferred bare math"]},
        {script: grammar_counts[script] for script in SCRIPTS},
        {"formula_streams": formula_source, "exception_inventory_sha256": {script: exception_bindings[script]["sha256"] for script in SCRIPTS}},
        {"grammar_inventory_sha256": {script: grammar_bindings[script]["sha256"] for script in SCRIPTS}},
        "Every protected Unicode isolate must enter one explicit, audited reader-rendering class; orphaned or unclosed isolates fail the build.",
        notation_preserving,
    )
    add(
        "RND-V22-029-URL-LTR-WRAPPING",
        "protected-text repair",
        {"scripts": list(SCRIPTS), "source_prefixes": ["http://", "https://"]},
        {"wrapped_urls": script_counts(grammar_counts, "url")},
        {"url_classification": "protected isolate with explicit URL prefix"},
        {"reader_output": "ProtectedURL wrapper; English/LTR in Arabic edition"},
        "Keep URLs clickable/readable and left-to-right, especially inside the Arabic edition.",
        presentation_only,
    )
    add(
        "RND-V22-030-PARAGRAPH-BLOCK-NORMALIZATION",
        "input decoding and newline/BOM normalization",
        {"scripts": list(SCRIPTS), "rule": "blank lines split paragraphs only at bidi depth zero; internal lines remain in the same block"},
        {"surface_file_evaluation_scopes": 2_232},
        {"newline": "normalized LF", "bidi_depth_contract": "balanced"},
        {"output": "paragraph blocks; TeX collapses internal prose newlines to spaces"},
        "Preserve multiline protected isolates and reject orphaned/unclosed directional controls while creating deterministic reader paragraphs.",
        presentation_only,
    )
    add(
        "RND-V22-031-READER-PARTS-FRONT-MATTER-NAVIGATION",
        "generated identities/titles",
        {"scripts": list(SCRIPTS), "generated_domains": ["front matter", "title", "DOIs", "repository link", "contents", "two corpus parts", "722 sections"]},
        {"front_matters": 3, "part_headings": 6, "record_sections": 2_166},
        {"record_index_sha256": {script: formula_bindings[script]["record_index_sha256"] for script in SCRIPTS}, "concept_doi": CONCEPT_DOI},
        {"navigation_contract": "two ordered parts and all 722 record sections per script"},
        "Provide a human-readable, clickable reader shell around the unchanged corpus rather than machine-oriented formula dumps.",
        presentation_only,
    )
    add(
        "RND-V22-032-FORMULA-INVENTORY-IDENTITY-GATE",
        "sparse variant formula equality",
        {"scripts": list(SCRIPTS), "records_per_script": 722, "literal_count_per_script": 40_123},
        {"validated_records": {script: 722 for script in SCRIPTS}, "validated_literals": {script: 40_123 for script in SCRIPTS}},
        {"formula_inventory_bindings": formula_bindings},
        {"cross_script_ordered_literal_stream_sha256": next(iter(set(formula_source.values())))},
        "Fail closed unless the three reader profiles retain the exact ordered protected-formula authority while reader rendering changes.",
        {"classification": "identity validation gate", "meaning_change": False, "formula_change": False, "source_bytes_mutated": False},
        rollback="There is no semantic rollback that weakens this gate. A successor must either preserve the exact stream or declare, justify, and version a new semantic authority.",
    )

    rows.sort(key=lambda row: row["rule_id"])
    return rows


def validate_outputs(ledger_path: Path, style_path: Path, invalidation_path: Path) -> dict[str, Any]:
    ledger_rows: list[dict[str, Any]] = []
    for number, line in enumerate(ledger_path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ProvenanceError(f"invalid ledger JSONL line {number}: {exc}") from exc
        if not isinstance(row, dict):
            raise ProvenanceError(f"ledger line {number} is not an object")
        ledger_rows.append(row)
    expected_ids = [f"RND-V22-{number:03d}" for number in range(1, 33)]
    observed_ids = [str(row.get("rule_id", ""))[:11] for row in ledger_rows]
    if observed_ids != expected_ids:
        raise ProvenanceError(f"ledger stable rule prefix sequence differs: {observed_ids}")
    full_ids = [row.get("rule_id") for row in ledger_rows]
    if len(full_ids) != len(set(full_ids)):
        raise ProvenanceError("ledger contains duplicate rule IDs")
    for row in ledger_rows:
        for key in (
            "rule_id",
            "scope",
            "occurrence_count",
            "source_identity",
            "output_identity",
            "motivation",
            "authority",
            "semantic_impact",
            "uncertainty",
            "rollback",
        ):
            if key not in row:
                raise ProvenanceError(f"ledger row {row.get('rule_id')} lacks {key}")
        for identity_key in ("source_identity", "output_identity"):
            digest = row[identity_key].get("sha256")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ProvenanceError(f"ledger row {row['rule_id']} has a malformed {identity_key}")

    ledger_text = "\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in ledger_rows).casefold()
    required_markers = (
        "environment/source-directive classification",
        "unicode math normalization",
        "olp-0718 glossary repair",
        "protected-text repair",
        "source cross-reference mapping",
        "formula replay",
        "olp-0006",
        "unit heading promotion",
        "arabic bidi policy",
        "sparse variant formula equality",
        "dash/tex escaping",
        "newline/bom normalization",
        "bidi-wrapper removal",
        "generated identities/titles",
        "~$",
        "π",
        "$$",
    )
    for marker in required_markers:
        if marker not in ledger_text:
            raise ProvenanceError(f"ledger lacks required transform marker: {marker}")

    style = read_json(style_path)
    dependency_rows = style.get("dependencies")
    if style.get("source_commit") != SOURCE_COMMIT or not isinstance(dependency_rows, list):
        raise ProvenanceError("style binding has the wrong commit or dependency structure")
    if [row.get("path") for row in dependency_rows] != [row[0] for row in STYLE_DEPENDENCIES]:
        raise ProvenanceError("style binding does not contain the exact transitive repository-owned dependency list")
    for row in dependency_rows:
        if not re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256", ""))):
            raise ProvenanceError(f"style dependency is not hash-bound: {row.get('path')}")
    recomputed_style_hash = canonical_sha256(
        [{"path": row["path"], "bytes": row["bytes"], "sha256": row["sha256"]} for row in dependency_rows]
    )
    if style.get("closure_policy", {}).get("aggregate_sha256") != recomputed_style_hash:
        raise ProvenanceError("style binding aggregate hash differs")

    invalidation = read_json(invalidation_path)
    defective = invalidation.get("defective_pdfs")
    if invalidation.get("status") != "INVALIDATED_AS_CURRENT_RENDERING_QA" or not isinstance(defective, list) or len(defective) != 3:
        raise ProvenanceError("v2.1.0 invalidation has the wrong status or PDF census")
    if [row.get("filename") for row in defective] != list(PDF_NAMES):
        raise ProvenanceError("v2.1.0 invalidation PDF order differs")
    if invalidation.get("predecessor_release", {}).get("version_doi") != PREDECESSOR_VERSION_DOI:
        raise ProvenanceError("v2.1.0 invalidation has the wrong predecessor DOI")

    for path in (ledger_path, style_path, invalidation_path):
        raw = path.read_text(encoding="utf-8-sig")
        if re.search(r"(?i)[A-Z]:[/\\]Users[/\\]", raw):
            raise ProvenanceError(f"non-portable workstation path leaked into {path.name}")
        if re.search(r"(?i)(access[_-]?token|bearer\s+[A-Za-z0-9._-]{12,}|api[_-]?key)\s*[:=]", raw):
            raise ProvenanceError(f"credential-like material leaked into {path.name}")

    return {
        "status": "PASS",
        "ledger_rows": len(ledger_rows),
        "style_dependencies": len(dependency_rows),
        "invalidated_pdfs": len(defective),
    }


def atomic_write(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(raw)
    os.replace(temporary, path)


def main() -> int:
    builder_path = require_file(ACTIVE_BUILDER, "active v2.2 reader builder")
    builder_raw = builder_path.read_bytes()
    builder_sha256 = sha256_bytes(builder_raw)
    builder_source = builder_raw.decode("utf-8-sig")
    for marker in MANDATORY_BUILDER_MARKERS:
        if marker not in builder_source:
            raise ProvenanceError(f"active builder lacks required rendering rule: {marker}")

    formula_bindings, formula_entries = load_formula_inventories()
    grammar_bindings, grammar_counts = load_typesetting_grammar()
    exception_bindings, exceptions = load_source_exceptions()

    for script in SCRIPTS:
        classified = grammar_counts[script].get("intentional_source_code", 0) + grammar_counts[script].get("mapped_source_reference", 0)
        if classified != exception_bindings[script]["count"]:
            raise ProvenanceError(f"{script} grammar and source-exception counts differ")

    input_paths: list[Path] = [
        builder_path,
        RELEASE_ROOT / "PROVENANCE_PACKAGE_AUDIT.md",
        RELEASE_ROOT / "RENDERING_REPAIR_LOGBOOK.jsonl",
        RELEASE_ROOT / "ZENODO_DRAFT_RESERVATION.json",
        *(RELEASE_ROOT / "qa" / f"FORMULA_LITERAL_INVENTORY_{script}.json" for script in SCRIPTS),
        *(RELEASE_ROOT / "qa" / f"TYPESETTING_GRAMMAR_{script}.json" for script in SCRIPTS),
        *(RELEASE_ROOT / "qa" / f"INTENTIONAL_SOURCE_CODE_EXCEPTIONS_{script}.json" for script in SCRIPTS),
        *(OPEN_LOGIC_REPO / Path(relative) for relative, _, _ in STYLE_DEPENDENCIES),
        V02_ROOT / "artifacts" / "PUBLICATION_ASSET_MANIFEST.json",
        V02_ROOT / "publication_receipts" / "v2.1.0" / "ZENODO_PUBLICATION_RECEIPT.json",
        V02_ROOT / "publication_receipts" / "v2.1.0" / "GITHUB_PUBLICATION_RECEIPT.json",
        V02_ROOT / "github_repo" / "toolchain" / "build_reader_pdfs_olp0722.py",
        V02_ROOT / "github_repo" / "toolchain" / "write_pdf_visual_qa_receipt.py",
        V02_ROOT / "github_repo" / "provenance" / "qa" / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-QA.json",
        V02_ROOT / "github_repo" / "provenance" / "qa" / "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-PDF-VISUAL-QA.json",
    ]
    before = {path: sha256_file(require_file(path)) for path in input_paths}

    ledger_rows = build_ledger(
        builder_source,
        builder_sha256,
        formula_bindings,
        formula_entries,
        grammar_bindings,
        grammar_counts,
        exception_bindings,
        exceptions,
    )
    style_binding = build_style_binding(builder_sha256)
    invalidation = build_invalidation(builder_sha256)

    after = {path: sha256_file(path) for path in input_paths}
    if before != after:
        changed = [portable_input(path) for path in input_paths if before[path] != after[path]]
        raise ProvenanceError(f"inputs changed during generation; refusing mixed-state outputs: {changed}")

    ledger_path = OUTPUT_ROOT / "RENDERING_DECISION_LEDGER_V22.jsonl"
    style_path = OUTPUT_ROOT / "OPEN_LOGIC_STYLE_BINDING_V22.json"
    invalidation_path = OUTPUT_ROOT / "V2_1_0_RENDERING_QA_INVALIDATION.json"
    ledger_raw = (
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in ledger_rows)
    ).encode("utf-8")
    style_raw = (json.dumps(style_binding, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    invalidation_raw = (json.dumps(invalidation, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    atomic_write(ledger_path, ledger_raw)
    atomic_write(style_path, style_raw)
    atomic_write(invalidation_path, invalidation_raw)

    validation = validate_outputs(ledger_path, style_path, invalidation_path)
    receipt = {
        "status": validation["status"],
        "builder_sha256": builder_sha256,
        "outputs": [input_row(path) for path in (ledger_path, style_path, invalidation_path)],
        "ledger_rows": validation["ledger_rows"],
        "style_dependencies": validation["style_dependencies"],
        "invalidated_pdfs": validation["invalidated_pdfs"],
    }
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
