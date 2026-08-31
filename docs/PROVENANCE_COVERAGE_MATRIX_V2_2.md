# v2.2 provenance qamtuw matrix-i · v2.2 provenance coverage matrix

[Provenance guide](PROVENANCE_GUIDE.md) · [Global seçim-lär · Global decisions](GLOBAL_DECISIONS.md) · [Render düzetiş-i · Rendering correction](RENDERING_CORRECTION_V2_2.md) · [Baş page · Home](../README.md)

## Bu matrix ne üçün? · What is this matrix for?

**Inter-Turkic (Latn).** Edition-nıñ 722 record-ı bir semantic corpus-dır, amma choice evidence-si history boyunca üç ayrı qamtuw band-ı-da record edil-gen. Bu matrix her band-da ne bar, ne prove edil-e bil-er ve ne iddia edil-e bil-mes soraw-ları-na exact cevap ber-ir.

**English.** The edition’s 722 records form one semantic corpus, but choice evidence was recorded in three coverage bands over the project’s history. This matrix states exactly what exists in each band, what it can prove, and what it cannot support.

> **Inter-Turkic (Latn).** Bu edition her genuine linguistic seçim canon-closed dep iddia et-mes.
>
> **English.** This edition does not claim that every genuine linguistic choice is canon-closed.

## Üç evidence band-ı · Three evidence bands

| Band | Durable qamtuw · Durable coverage | Ne-ni prove et-er? · What it proves | Ne-ni prove et-mes? · What it does not prove |
|---|---|---|---|
| **OLP-0001–0113** | 27,752 investigated groups: **3,212 canon-closed**, **24,540 canon-open** | The ledger preserves investigated choices and the closure study identifies the groups whose recorded canon evidence closes. | A ledger entry is not automatically six-canon closure. The 24,540 open groups remain open; missing canon slots are not implied support. |
| **OLP-0114–0642** | 529 records, 4,343 units, 112,115 lexical occurrences: **34,545 exact register matches**, **77,570 residual occurrences** | Every unit has a source locator, meaning binding, exact Latin surface, formula binding, match account, and explicit residual field. | A recoverable surface derivation is not item-level canon closure. Residual occurrences are not retroactively promoted to exact or canon-closed evidence. |
| **OLP-0643–0722** | 80 retained records, 1,167 units, with structured motivation, considered alternatives, six-canon basis, Turkish witness role, uncertainty, and source binding | Each retained unit has a structured explanation tied to its frozen source and declared selection method. | A detailed motivation does not erase unknown evidence, guarantee equal attestation in all six canons, or turn Turkish witness evidence into decision weight. |

## OLP-0001–0113 · Choice ledger ve canon closure

**Inter-Turkic (Latn).** [Choice ledger summary-si](../provenance/decisions/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json) 27,752 investigated group-nı qamtı-r. [Canon-closure summary-si](../provenance/decisions/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json) bunlarıñ 3,212-si-ni closed, 24,540-ı-nı open dep record et-er. Empty ya unknown canon slot majority, support ya closure dep sayıl-mas.

**English.** The [choice-ledger summary](../provenance/decisions/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json) covers 27,752 investigated groups. The [canon-closure summary](../provenance/decisions/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json) records 3,212 as closed and 24,540 as open. An empty or unknown canon slot is never counted as a majority, support, or closure.

**Audit files:**

- [`GLOBAL_READER_CHOICE_LEDGER_V01.summary.json`](../provenance/decisions/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json)
- [`GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json`](../provenance/decisions/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json)
- [`OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json`](../provenance/decisions/OLP0001_CANON_CHOICE_LEDGER_V06.inventory.json)
- [`OLP0001_CANON_SELECTION_POLICY_V05.pending.json`](../provenance/decisions/OLP0001_CANON_SELECTION_POLICY_V05.pending.json)

## OLP-0114–0642 · Unit-by-unit recoverable trace

**Inter-Turkic (Latn).** Bu band 529 record ve 4,343 unit taşır. Ledger 112,115 lexical occurrence-ni tekşür-er: 34,545 exact register match, 77,570 explicit residual occurrence. Residual demek “yanlış” ya “unrecorded” emes; exact registered match bulun-ma-ğan yerde uncertainty boundary-si-ni açık saqla-maq-dır.

**English.** This band contains 529 records and 4,343 units. The ledger examines 112,115 lexical occurrences: 34,545 exact register matches and 77,570 explicit residual occurrences. “Residual” does not mean “wrong” or “unrecorded”; it keeps the uncertainty boundary visible where no exact registered match was established.

**Audit files:**

- [Ledger manifest](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json)
- [Construction receipt](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_RECEIPT.json)
- [Independent validation receipt](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json)
- Ledger parts: [1](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.part-0001.jsonl), [2](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.part-0002.jsonl), [3](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.part-0003.jsonl), [4](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.part-0004.jsonl), [5](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.part-0005.jsonl)

## OLP-0643–0722 · Structured motivation records

**Inter-Turkic (Latn).** Frozen 722-file closure içinde, ordinary reader graph-ı dışı-da qal-ğan bu 80 record 1,167 unit taşır. Her `OLP-nnnn.translation.json` record-ı source binding, motivation, considered alternatives, six-canon basis, Türkçe witness role ve uncertainty-ni structured biçim-de saqla-r.

**English.** These 80 records, retained in the frozen 722-file closure outside the ordinary reader graph, contain 1,167 units. Each `OLP-nnnn.translation.json` record preserves its source binding, motivation, considered alternatives, six-canon basis, Turkish witness role, and uncertainty in structured form.

**Audit files:**

- [`OLP-0643.translation.json`](../provenance/decisions/OLP-0643-0722/OLP-0643.translation.json) — first retained record
- [`OLP-0680.translation.json`](../provenance/decisions/OLP-0643-0722/OLP-0680.translation.json) — middle sample
- [`OLP-0722.translation.json`](../provenance/decisions/OLP-0643-0722/OLP-0722.translation.json) — final retained record
- [`OLP-0643–0722` directory](../provenance/decisions/OLP-0643-0722/) — all 80 structured records

<a id="formula-and-rendering-evidence"></a>

## Formula ve render evidence-si · Formula and rendering evidence

**Inter-Turkic (Latn).** Üç linguistic band üstüne formula fidelity-si ayrıca prove edil-ir. Her script inventory-si barça 722 record boyunca exact 40,123 source formula literal-ı saqla-r. Intentional exception inventory-lär-i yalnız qasden code olaraq körsetil-gen incomplete source directive-lär-i listeler. Reader PDF-ları notation-nı typeset et-er.

**English.** Formula fidelity is proved separately across the three linguistic bands. Each script inventory preserves exactly 40,123 source formula literals across all 722 records. The intentional-exception inventories list only the incomplete source directives deliberately shown as code. The reader PDFs typeset the notation.

| Yazuw · Script | Formula literals | Intentional source-code exceptions |
|---|---|---|
| Latin | [`FORMULA_LITERAL_INVENTORY_LATN.json`](../provenance/qa/FORMULA_LITERAL_INVENTORY_LATN.json) | [`INTENTIONAL_SOURCE_CODE_EXCEPTIONS_LATN.json`](../provenance/qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_LATN.json) |
| Kiril · Cyrillic | [`FORMULA_LITERAL_INVENTORY_CYRL.json`](../provenance/qa/FORMULA_LITERAL_INVENTORY_CYRL.json) | [`INTENTIONAL_SOURCE_CODE_EXCEPTIONS_CYRL.json`](../provenance/qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_CYRL.json) |
| Arab · Arabic | [`FORMULA_LITERAL_INVENTORY_ARAB.json`](../provenance/qa/FORMULA_LITERAL_INVENTORY_ARAB.json) | [`INTENTIONAL_SOURCE_CODE_EXCEPTIONS_ARAB.json`](../provenance/qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_ARAB.json) |

**Inter-Turkic (Latn).** Formula inventory linguistic canon closure-ni prove et-mes; ol frozen source formula identity-si-ni ve script edition-lar arası exact qamtuw-nı prove et-er.

**English.** A formula inventory does not prove linguistic canon closure; it proves frozen-source formula identity and exact coverage across the script editions.

## Tam audit yolu · Complete audit path

1. **Source membership.** Find the OLP ID and frozen locator in [`CLOSURE_0722.csv`](../provenance/source-closure/CLOSURE_0722.csv).
2. **Semantic record.** Open `corpus/semantics/OLP-nnnn.units.json` to inspect unit boundaries, discourse roles, concepts, semantic core, and formulas.
3. **Coverage-band evidence.** Use the OLP-0001–0113 choice/closure summaries, the OLP-0114–0642 unit ledger, or the OLP-0643–0722 translation record as appropriate.
4. **Register evidence.** Compare the selected lexeme and grammatical features in [`LEXICON.tsv`](../register/LEXICON.tsv), [`MORPHEMES.tsv`](../register/MORPHEMES.tsv), the [register specification](../register/REGISTER_SPEC.md), and the [precedent binding](../register/INTERLANGUAGE_PRECEDENT_BINDING_V02.json).
5. **Script projection.** Compare `corpus/scripts/Latn/`, `corpus/scripts/Cyrl/`, and `corpus/scripts/Arab/`; inspect the sparse [`riyaziyyat` variant](../corpus/variants/V02-SPARSE-LX.MATHEMATICS/) where `LX.MATHEMATICS` applies.
6. **Formula/rendering evidence.** Compare the script formula inventory and intentional-exception inventory with the OLP bookmark in the corresponding typeset PDF.
7. **Release identity.** Verify file size and SHA-256 in [`RELEASE_MANIFEST.json`](../RELEASE_MANIFEST.json) and [`SHA256SUMS`](../SHA256SUMS), then consult the deterministic and visual QA receipts.
8. **Public-byte identity.** Compare the anonymously downloaded GitHub and Zenodo artifacts with the same manifest and checksums.

**Inter-Turkic (Latn).** Bu yol source-dan public reader-ge qadar durable bağ-nı göster-ir. Bir step-de unknown bar bolsa, audit onu unknown olaraq saqla-r; later step onu sessiz closed qıl-mas.

**English.** This path exposes the durable chain from source to public reader. If one step contains an unknown, the audit preserves it as unknown; a later step does not silently convert it into closure.

## Qısqa claim boundary-si · Concise claim boundary

**Inter-Turkic (Latn).** 722 record ve 6,443 unit qamtuw-ı deterministic prove edil-gen. Her script-de 40,123 exact source formula literal-ı qamtuw-ı deterministic prove edil-gen. Amma linguistic evidence-niñ closure level-i band ve item-ge göre değiş-er: 3,212 closed group bar, 24,540 open group bar; 34,545 exact match bar, 77,570 residual occurrence bar; son 1,167 unit-de structured motivation bar. Bunlar bir-biri yerine qoyul-mas.

**English.** Deterministic checks prove coverage of 722 records and 6,443 units. They also prove 40,123 exact source formula literals in each script inventory. Linguistic closure, however, varies by band and item: 3,212 groups are closed and 24,540 open; 34,545 occurrences have exact matches and 77,570 remain residual; the final 1,167 units have structured motivations. These forms of evidence are not interchangeable.
