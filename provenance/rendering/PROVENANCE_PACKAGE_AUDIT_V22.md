# v2.2 provenance-package audit

Date: 2026-08-30  
Scope: read-only audit of the v2.1.0 release directory and the current v2.2 repair directory. Paths below are relative to `canon_first_interturkic_olp0722_v02/github_repo/` unless another root is stated.

## Finding

The linguistic and mathematical audit trail is substantial and should be preserved wholesale. It has three explicitly different evidence bands:

- OLP-0001–0113: 27,752 grouped reader choices have decision, occurrence, six-canon-lane, source-receipt, uncertainty, alternative, rollback, and Turkish-witness records. The v2 closure study classifies 3,212 groups as canon-closed and 24,540 as canon-open; it records 141,557 unknown canon slots. This is a complete audit trail of the investigation, not complete positive canon support for every choice.
- OLP-0114–0642: five validated JSONL shards cover all 529 records / 4,343 semantic units exactly once. They bind source, meaning, exact surface, formula sequence, lexicon/morpheme matches, and explicit residual uncertainty. Of 112,115 Latin lexical occurrences, 34,545 have exact register matches and 77,570 are explicitly residual. The receipt correctly says this is not item-level canon closure.
- OLP-0643–0722: 80 translation records cover all 1,167 units. Every inspected unit schema contains `motivation`, `alternatives`, `six_canon_basis`, `turkish_witness_use`, and `uncertainty`; a complete count found no missing required field.

Therefore v2.2 may accurately claim full durable traceability within the recorded evidence boundary. It must not claim that every reader-visible choice is canon-closed. Unknown and residual evidence is part of the provenance and must remain visible.

## P0: preserve unchanged as the linguistic/semantic authority package

Copy these exact files or complete subtrees from v2.1.0 before overlaying v2.2 rendering changes:

### Corpus, source identity, and script surfaces

- `provenance/source-closure/CLOSURE_0722.csv`
- `corpus/CANON_FIRST_CORPUS_DERIVATION_V01.manifest.json`
- `corpus/INTERTURKIC_SCRIPT_PROFILES_OLP0722.manifest.json`
- `corpus/OLP-0643-0722.extension.manifest.json`
- `corpus/semantics/` — 722 records
- `corpus/scripts/Latn/` — 722 records
- `corpus/scripts/Cyrl/` — 722 records
- `corpus/scripts/Arab/` — 722 records
- `corpus/receipts-v01/` — 642 construction receipts
- `corpus/structured-units-v01/` — 642 structured records
- `corpus/variants/V02-SPARSE-LX.MATHEMATICS/` — 22 records in each of Latn, Cyrl, and Arab
- `catalog/CANON_FIRST_CORPUS_DERIVATION_V01.latn.catalog.jsonl`
- `catalog/OLP-0643-0722.latn.catalog.jsonl`

### Register and architecture decisions

- `register/LEXICON.tsv`
- `register/MORPHEMES.tsv`
- `register/REGISTER_SPEC.md`
- `register/INTERLANGUAGE_PRECEDENT_BINDING_V02.json`
- `register/SCRIPT_PROFILES.tsv`
- `register/SCRIPT_PROFILES_V03.tsv`
- `register/SCRIPT_PROFILE_V03_DECISIONS.json`
- `provenance/decisions/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json`
- `provenance/decisions/REGISTER_ARCHITECTURE_FEASIBILITY_V02.worklist.json`
- `provenance/decisions/OLP0001_CANON_SELECTION_POLICY_V05.pending.json`
- `provenance/decisions/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json`
- `provenance/decisions/OLP0001_CANON_CHOICE_LEDGER_V06.summary.json`
- `provenance/decisions/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json`
- `provenance/decisions/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json`
- `provenance/decisions/INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.jsonl`
- `provenance/decisions/INTERLANGUAGE_PRECEDENT_UNIT_BINDINGS_OLP0722.manifest.json`

The `.pending.json` names encode autonomous, reversible, evidence-bounded selections; they are not human-review holds and should not be silently renamed to imply stronger evidentiary closure.

### Per-unit decisions and source partitions

- `provenance/decisions/OLP-0114-0642/` — schema, manifest, construction receipt, independent validation receipt, and all five ordered ledger shards
- `provenance/decisions/OLP-0643-0722/` — all 80 `OLP-nnnn.translation.json` files
- `provenance/exact-source-partitions/OLP-0643-0722/` — all 80 `OLP-nnnn.scaffold.json` files

### Canon and interlanguage precedent evidence

- `provenance/canon/README.md`
- `provenance/canon/GLOBAL_PUBLICATION_CURRENT.json`
- `provenance/canon/turkic-global-canon-20260822-v3/GLOBAL_PUBLICATION_BUNDLE.public.json`
- `provenance/interlanguage-precedents/PRECEDENT-PAN-TURKIC/` — `CANON_REVIEWS.jsonl`, `MANIFEST.jsonl`, `PRECEDENT_ASSERTIONS.jsonl`
- `provenance/interlanguage-precedents/PRECEDENT-PAN-TURKIC-SUCCESSOR-20260821/` — `BUILD_RECEIPT.json`, `CANON_REVIEWS.jsonl`, `MANIFEST.jsonl`, `PRECEDENT_ASSERTIONS.jsonl`

### Durable public history

Preserve all 32 members listed in `provenance/history/PUBLIC_HISTORY_INVENTORY.json`, including, in particular:

- `provenance/history/state/TURKIC_CANON_FIRST_REBUILD_LOGBOOK.jsonl`
- `provenance/history/state/TURKIC_CANON_FIRST_REBUILD_CURSOR.json`
- `provenance/history/state/DECISIONS.jsonl`
- `provenance/history/state/INTERLINGUISTIC_NOTEBOOK.md`
- `provenance/history/state/LOGBOOK.md`
- `provenance/history/state/PRODUCT_REQUIREMENTS.json`
- `provenance/history/state/REQUIRED_PRODUCT_UNIVERSE.jsonl`
- `provenance/history/state/SEMANTIC_CONFORMANCE_AUDIT_20260816.md`
- the schemas, builders, validators, and tests in `provenance/history/state/`
- `provenance/history/PUBLIC_HISTORY_INVENTORY.json`
- `provenance/history/SANITIZATION_RECEIPT.json`
- `provenance/history/publication/GITHUB_PUBLICATION_RECEIPT.json`
- `provenance/history/publication/ZENODO_PUBLICATION_RECEIPT.json`

The v2.1 publication receipts must remain historical receipts. Add new v2.2 receipts rather than overwriting their bytes or presenting them as proof of the new release.

## P0: preserve the full-choice evidence that is absent from the repository tree

The public repository contains summaries for OLP-0001–0113, but the raw grouped-choice and occurrence ledgers are stored only in the v2.1 complete-provenance archive. A v2.2 provenance package is incomplete without them.

Preserve the exact predecessor archive as an input and rebuild a v2.2 successor archive that includes these `full-choice-evidence/04_pipeline/` members:

- `GLOBAL_READER_CHOICE_LEDGER_V01.decisions.jsonl`
- `GLOBAL_READER_CHOICE_LEDGER_V01.occurrence_links.jsonl`
- the two corresponding schemas, builder, validator, hostile tests, summary JSON, and summary Markdown
- `GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.overlays.jsonl`
- `GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.source_receipts.jsonl`
- the two corresponding schemas, builder, validator, hostile tests, summary JSON, and summary Markdown
- `OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json`
- `OLP0001_CANON_CHOICE_LEDGER_V06.summary.json`
- `OLP0001_CANON_FIRST_DISPOSITIONS.json`
- `OLP0001_CANON_SELECTION_POLICY_V05.pending.json`
- `PROVISIONAL_READER_CHOICE_INVENTORY_V01.jsonl`
- `PROVISIONAL_READER_CHOICE_INVENTORY_V01.summary.json`
- `full-choice-evidence/SANITIZATION_MANIFEST.json`

Exact predecessor identities:

- `canon_first_interturkic_olp0722_v02/artifacts/CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip`: 322,579,211 bytes; 4,541 members; SHA-256 `0cc1d2e10ee1212c3410d15da09dff91272a4abe8008d9b9cd1f4064be18792a`.
- `canon_first_interturkic_olp0722_v02/artifacts/CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip`: 51,704,650 bytes; 4,513 members; SHA-256 `9be2d6c6c4a75ab1ea7b3cc7fad6f67a0b75752ef1b4dbf32d433b66ab10e323`.
- `canon_first_interturkic_olp0722_v02/artifacts/PROVENANCE_ARCHIVE_RECEIPT_V2.1.0.json`: SHA-256 `46d6515ea821a235c69f1a31e9c0af3e678f5997d3792a60271686a64059f353`.

Do not use the predecessor archive's PDF visual-QA member as v2.2 evidence. Preserve it only as invalidated historical evidence because it is part of the documented v2.1 rendering failure.

## P0: v2.2 rendering provenance that must be added

The current v2.2 directory already contains useful raw material:

- `RENDERING_REPAIR_LOGBOOK.jsonl`
- `RENDERING_REPAIR_CURSOR.json`
- `ZENODO_DRAFT_RESERVATION.json`
- `qa/FORMULA_LITERAL_INVENTORY_{LATN,CYRL,ARAB}.json` — 722 records and 40,123 literals per script
- `qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_{LATN,CYRL,ARAB}.json` — 395 classified source directives/cross-references per script
- `qa/TYPESETTING_GRAMMAR_{LATN,CYRL,ARAB}.json`

Before publication, add or finalize all of the following:

1. `toolchain/build_reader_pdfs_olp0722_v22.py` and its exact final SHA-256, copied from the active builder only after the last successful three-script build.
2. `toolchain/validate_reader_pdfs_olp0722_v22.py`, with deterministic checks for 722 outline records, embedded fonts, zero missing glyphs, zero undefined references, zero unintended raw TeX, formula-inventory identity, DOI identity, and script-direction invariants.
3. `provenance/rendering/RENDERING_DECISION_LEDGER_V22.jsonl`. It must enumerate every non-identity transform in the builder, not only the OLP-0718 repair. Required rule families include:
   - executable-environment allowlist and incomplete-source-directive classification;
   - Unicode mathematical symbol, subscript, and superscript normalization;
   - OLP-0718 `!!^a` glossary markup rendered as Open Logic atomic metavariable `!A`, with frozen source bytes retained;
   - protected-text repairs such as Kőnig normalization, text-in-math, and display-size placement;
   - source cross-reference mapping rather than execution;
   - suppression of formula-replay appendices and the legacy OLP-0006 NORM audit appendix from reader prose while retaining them in provenance;
   - promotion of unit markers to headings;
   - Arabic RTL prose / English-and-math LTR island policy, font bindings, and fallback policy;
   - sparse mathematics variant insertion and exact formula-equality check.
4. Each rendering-ledger row should identify a stable rule ID, affected record/unit/script or occurrence count, source literal/hash, output form/hash, motivation, authority basis, semantic-impact classification, and rollback/reversibility rule.
5. `provenance/rendering/OPEN_LOGIC_STYLE_BINDING_V22.json`, binding commit `9620cc73f9c8e0ad003c514a5d3748f29611c4c0` to relative style paths and SHA-256 identities for every transitive style dependency. Include a redistributable dependency snapshot or a deterministic fetch-and-hash recipe.
6. `provenance/rendering/V2_1_0_RENDERING_QA_INVALIDATION.json`, binding the old PDF hashes/DOI, raw-TeX defect counts, defective builder hash, and hard-coded-QA root cause to the v2.2 corrective release.
7. Final, generated `provenance/qa/PDF_QA_V2.2.0.json` and `provenance/qa/PDF_VISUAL_QA_V2.2.0.json`. The visual receipt must record actual rendered page/image hashes and findings; it must not be a hard-coded PASS writer.
8. `provenance/qa/RENDERING_DELTA_V2.2.0.json`, proving that the semantic corpus/surface/formula inventories are unchanged while only reader rendering and presentation changed.
9. A final sanitized repair logbook and terminal cursor/release receipt, including every rejected build and the exact accepted PDF hashes. The active cursor should not be shipped as if it were terminal state.
10. Fresh `PUBLIC_HISTORY_INVENTORY.json`, `SANITIZATION_RECEIPT.json`, `RELEASE_MANIFEST.json`, `PUBLICATION_ASSET_MANIFEST.json`, and `SHA256SUMS` generated only after the final package is immutable.
11. Fresh GitHub and Zenodo publication receipts plus anonymous public-download readback receipts with URL, byte count, and SHA-256 for every PDF and provenance archive.

## Current v2.2 provenance defects to correct before packaging

- `RENDERING_REPAIR_LOGBOOK.jsonl` names builder SHA-256 `ae839ebd...`, while the current active builder hashes to `99634f05a850437025821a90861dadec7005a0f9252c445c07d08646847e7ba1`. The log therefore identifies a superseded builder and needs another checkpoint after the final build.
- `RENDERING_REPAIR_CURSOR.json` still says to rebuild Latin and then build Cyrillic/Arabic, although all three PDF filenames already exist. The cursor is stale relative to the directory inventory.
- The logbook contains no accepted-build checkpoint for the current Cyrillic or Arabic artifacts and no final three-script QA checkpoint.
- Every current formula inventory embeds an absolute local user path in `surface_path`; every current typesetting-grammar file embeds an absolute local Open Logic style path. Replace these with repository-relative paths before public packaging, regenerate the JSON, and rerun the privacy scan.
- `TYPESETTING_GRAMMAR_*.json` records a generated-TeX hash but the generated TeX is not in the v2.2 directory. Either archive the final generated TeX or prove byte-identical deterministic regeneration from fully included inputs.
- The v2.1 files under `provenance/qa/` certify the defective PDFs. In v2.2 they must be moved or copied under an explicitly superseded historical namespace and replaced by genuine v2.2 receipts; they must not remain the apparent current QA result.

## Human-readable provenance pages required for v2.2

Update these same-page Inter-Turkic (Latn) + English documents rather than replacing them with machine-only manifests:

- `README.md`
- `docs/ABOUT_THE_EDITION.md`
- `docs/GLOBAL_DECISIONS.md`
- `docs/PROVENANCE_GUIDE.md`
- `RELEASE_NOTES.md`
- `ZENODO_DESCRIPTION_BILINGUAL.html`

Add `docs/RENDERING_CORRECTION_V2_2.md` and a compact `docs/PROVENANCE_COVERAGE_MATRIX_V2_2.md`. The latter should state, in plain language, what is proved for each of the three evidence bands, what remains open or residual, where the exact record lives, and how to reproduce or roll back the decision. It should link the three final PDFs first and explicitly identify v2.2 as a rendering correction that leaves the 722-record / 6,443-unit linguistic corpus and 40,123 protected formula literals unchanged.

## Packaging rule

Build the v2.2 source-provenance and complete-decision-provenance archives from the finalized v2.2 public tree plus the preserved full-choice evidence. Verify archive opening, member count, per-member hashes, privacy scan, and deterministic manifest replay. Publish the final PDFs first in preview order (Latn, Cyrl, Arab), followed by the complete decision archive, source archive, archive receipt, asset manifest, and checksums. The prior v2.1 DOI remains the immutable defective predecessor; its bytes and receipts are historical evidence, not current release assets.
