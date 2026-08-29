# Provenance-ni oquw guide-ı · How to read the provenance

[Latin PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [Kiril PDF · Cyrillic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [Arab PDF · Arabic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf) · [Baş page · Home](../README.md)

**Inter-Turkic (Latn).** Bu guide bir form, cümle ya formula-nı source-dan reader-ge qadar nasıl izlemek-ni göster-ir. Public provenance reader-de körin-gen seçim-lär-ni, qullanıl-ğan qayda-lar-nı, source locator-lar-nı ve uncertainty-ni qamtı-r. Ol yalnız durable record men prove edil-e-bilir nerseler-ni iddia et-er.

**English.** This guide explains how to trace a form, sentence, or formula from source to reader. Public provenance covers the choices visible in the reader, the rules applied, source locations, and uncertainty. It claims only what durable records can prove.

## Üç qamtuw band-ı · Three coverage bands

### OLP-0001–0113 — choice ledger

**Inter-Turkic (Latn).** [Choice ledger](../provenance/decisions/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json) 27,752 investigated group-nı qamtı-r. [Canon-closure study](../provenance/decisions/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json) bunlarıñ 3,212-si-ni closed, 24,540-ı-nı open dep record et-er. “Ledger-de bar” demek “barça canon evidence tapıl-dı” demek emes. Unknown slot-lar unknown qal-ar; boş evidence majority ya support dep sayıl-mas.

**English.** The [choice ledger](../provenance/decisions/GLOBAL_READER_CHOICE_LEDGER_V01.summary.json) covers 27,752 investigated groups. The [canon-closure study](../provenance/decisions/GLOBAL_READER_CHOICE_CANON_CLOSURE_V02.summary.json) records 3,212 as closed and 24,540 as open. Presence in the ledger does not mean that all canon evidence was found. Unknown slots remain unknown; missing evidence is not counted as a majority or as implied support.

### OLP-0114–0642 — 4,343-unit surface derivation ledger

**Inter-Turkic (Latn).** Orta band 529 record ve 4,343 unit taşır. v2.0.0-da generic not exact surface choice-lar-nı yeterli izah et-mes edi. v2.1.0 [unit-by-unit ledger](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json), [construction receipt](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_RECEIPT.json) ve [independent validation receipt](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json) qos-ar. Her unit source locator, meaning record-ı, exact Latin surface, formula-lar, lexicon ve morpheme match-ları ve residual uncertainty men bağlan-ar.

**English.** The middle band contains 529 records and 4,343 units. In v2.0.0 a generic note did not adequately explain the actual surface choices. v2.1.0 adds a [unit-by-unit ledger](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json), [construction receipt](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_RECEIPT.json), and [independent validation receipt](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json). Each unit is tied to its source location, meaning record, exact Latin surface, formulas, lexicon and morpheme matches, and residual uncertainty.

**Inter-Turkic (Latn).** 112,115 lexical occurrence-niñ 34,545-i exact register match men qamtıl-ğan. Qal-ğan 77,570 occurrence residual olaraq ve explicit uncertainty men record edil-gen; onlar sonradan canon-closed dep uydurıl-ma-ğan. Receipt 4,343 unit-niñ exactly once qamtıl-ğan-ın ve source, surface ve formula bağları-nı doğrula-r.

**English.** Of 112,115 lexical occurrences, 34,545 have exact register matches. The remaining 77,570 are recorded as residual and explicitly uncertain rather than retroactively invented as canon-closed. The receipt confirms exactly-once coverage of all 4,343 units and verifies their source, surface, and formula bindings.

### OLP-0643–0722 — retained-closure translation records

**Inter-Turkic (Latn).** Son band graph dışı-da qal-ğan 80 retained record-dır ve 1,167 unit taşır. Her unit-de motivation, considered alternatives, six-canon basis, Türkçe witness role, uncertainty ve source binding bar. Bu strong record unknown evidence-ni yox et-mes; o, selection-niñ evidence sınır-ı-nı açık saqlay-ar.

**English.** The final band consists of 80 retained records outside the ordinary reader graph and contains 1,167 units. Each unit records its motivation, considered alternatives, six-canon basis, Turkish witness role, uncertainty, and source binding. A strong record does not erase unknown evidence; it keeps the evidentiary boundary of the selection visible.

## Formula provenance-i · Formula provenance

**Inter-Turkic (Latn).** Formula prose translation-ı içinde yeniden yazıl-ğan decoration emes. Meaning record-ı source formula string-i-ni ve locator-ı-nı saqlay-ar; decision record formula inventory ya hash men şol text-ge bağlan-ar. Üç yazuw da formula-nı left-to-right isolate içinde taşır. Validation source, meaning record-ı ve reader arasındaki protected formula sıra-sı-nı karşılaştır-ar.

**English.** A formula is not decorative text rewritten during prose translation. The meaning record retains the source formula string and location; the decision record binds to that text through a formula inventory or hash. All three scripts carry formulas inside left-to-right isolates. Validation compares protected formula sequences across the source, meaning record, and reader.

**Inter-Turkic (Latn).** Reader-facing correction gerek-se, frozen source byte-ları özgertil-mes. Source form, diagnosed problem, smallest repair ve reader result ayrı record-lan-ar. Buna göre matematikçi “source ne dedi?” ile “readable edition ne gösterdi?” soraw-ları-na ayrı cevap tap-a bil-er.

**English.** When a reader-facing correction is necessary, the frozen source bytes are not overwritten. The source form, diagnosed problem, smallest repair, and reader result are recorded separately. A mathematician can therefore answer “What did the source say?” independently of “What does the readable edition show?”

## Sanitized production history-si · Sanitized production history

**Inter-Turkic (Latn).** [Public history](../provenance/history/PUBLIC_HISTORY_INVENTORY.json) material project selection-lär-i, notebook-lar, logbook-lar, requirements, qayta qurma araç-ları ve publication receipt-lär-i-ni listeler. [Sanitization receipt](../provenance/history/SANITIZATION_RECEIPT.json) private correspondence, credential ve local environment detail-lär-i-niñ çıxarıl-ğan-ın doğrula-r. Inventory her file-ni byte count ve SHA-256 men tanımla-r.

**English.** The [public history](../provenance/history/PUBLIC_HISTORY_INVENTORY.json) lists material project decisions, notebooks, logbooks, requirements, rebuild tools, and publication receipts. The [sanitization receipt](../provenance/history/SANITIZATION_RECEIPT.json) confirms that private correspondence, credentials, and local environment details were removed. The inventory identifies every file by byte count and SHA-256.

## Bir linguistic unit-ni izlemek · Following one linguistic unit

**Inter-Turkic (Latn).** Bir reader form-ı-nı audit et-mek üçün şu sıra-nı qullan:

1. [`CLOSURE_0722.csv`](../provenance/source-closure/CLOSURE_0722.csv)-dan OLP ID ve frozen source locator-ı-nı tap.
2. `corpus/semantics/OLP-nnnn.units.json`-da unit ID, discourse role, concept-lär, semantic core ve formula-lar-nı oqu.
3. Unit hangi band-da bolsa, ilgili choice ledger ya translation decision record-ı-na keç.
4. Selected lexeme ID-ni [`LEXICON.tsv`](../register/LEXICON.tsv)-da; grammatical feature-ni [`MORPHEMES.tsv`](../register/MORPHEMES.tsv)-da karşılaştır.
5. `corpus/scripts/Latn/`, `Cyrl/`, `Arab/` surface-lär-i-ni karşılaştır. `LX.MATHEMATICS` applicable bolsa, [`V02-SPARSE-LX.MATHEMATICS`](../corpus/variants/V02-SPARSE-LX.MATHEMATICS/) variant-ı-nı da tekşür.
6. İlgili validation receipt-den qamtuw ve identity-ni doğrula.

**English.** To audit one reader form, follow this order:

1. Find the OLP ID and frozen source locator in [`CLOSURE_0722.csv`](../provenance/source-closure/CLOSURE_0722.csv).
2. Open `corpus/semantics/OLP-nnnn.units.json` and read the unit ID, discourse role, concepts, semantic core, and formulas.
3. Move to the appropriate choice ledger or translation-decision record for that coverage band.
4. Compare the selected lexeme ID in [`LEXICON.tsv`](../register/LEXICON.tsv) and the grammatical feature in [`MORPHEMES.tsv`](../register/MORPHEMES.tsv).
5. Compare the surfaces under `corpus/scripts/Latn/`, `Cyrl/`, and `Arab/`. If `LX.MATHEMATICS` applies, also inspect the [`V02-SPARSE-LX.MATHEMATICS`](../corpus/variants/V02-SPARSE-LX.MATHEMATICS/) alternative.
6. Use the relevant validation receipt to verify coverage and file identity.

## Bir mathematical unit-ni izlemek · Following one mathematical unit

**Inter-Turkic (Latn).** Bir theorem, definition ya proof step-ni audit et-mek üçün:

1. Source closure locator-ı ile exact frozen source block-nı identify et.
2. Semantic JSON-da scope, object/type, discourse role, existence/uniqueness ve formula inventory-ni oqu.
3. Protected formula-lar-nı source ve reader-de byte/order bakımından karşılaştır.
4. Reader repair bar bolsa, source form ve repair justification-nı ayrı tekşür; silent correction assumed et-me.
5. Üç script surface-niñ aynı semantic unit ve formula sequence-ni taşı-ğan-ın doğrula.
6. PDF outline-dan OLP ID-ge keç ve human-facing rendering-ni structured record men karşılaştır.

**English.** To audit a theorem, definition, or proof step:

1. Use the source-closure locator to identify the exact frozen source block.
2. Read scope, object/type information, discourse role, existence and uniqueness, and the formula inventory in the semantic JSON.
3. Compare protected formulas in the source and reader for byte and order identity.
4. If a reader repair exists, inspect the source form and repair justification separately; do not assume a silent correction.
5. Verify that all three script surfaces carry the same semantic unit and formula sequence.
6. Follow the OLP ID in the PDF outline and compare the human-facing rendering with the structured record.

## Neler qasden public emes? · What is deliberately excluded?

**Inter-Turkic (Latn).** Public provenance package şu private ya irrelevant material-lar-nı qamtı-mas:

- credential ve authentication secret-ları;
- private correspondence, transcript ve attachment-lar;
- local identity, private path ve unrelated project state-i;
- doğrulan-a-may-ğan private deliberation;
- temporary ya duplicate build file-ları.

**English.** The public provenance package excludes private or irrelevant material:

- credentials and authentication secrets;
- private correspondence, transcripts, and attachments;
- local identities, private paths, and unrelated project state;
- unverifiable private deliberation;
- temporary or duplicate build files.

**Inter-Turkic (Latn).** Source identity, durable selection-lär, declared rule-lar, uncertainty, qayta qurma araç-ları, validation netice-lär-i ve public inventory audit üçün açık qal-ar.

**English.** Source identity, durable choices, declared rules, uncertainty, rebuild tools, validation results, and the public inventory remain available for audit.

## Claim boundary-si · Claim boundary

**Inter-Turkic (Latn).** Public claim durable record-nıñ prove et-gen scope-ı men sınır-lı-dır. “Unknown” failure emes; known evidence-niñ sınır-ıdır. Recoverable surface trace per-choice canon closure emes. Üç script üç linguistic translation emes.

**English.** Every public claim is limited to the scope proved by durable records. “Unknown” is not a failure; it marks the boundary of known evidence. A recoverable surface trace is not per-choice canon closure. Three scripts are not three linguistic translations.
