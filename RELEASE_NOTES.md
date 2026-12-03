# v2.2.1 — About this edition (3 December 2026)

[**Latin PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.1/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [**Kiril · Cyrillic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.1/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [**Arab · Arabic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.1/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf)

**English.** Each reader PDF now has, after its title page, a one-page notice: what the edition is (a semi-constructed
Turkic language, built on purpose), which model made it and at which setting (GPT-5.6 Sol (OpenAI), in Codex, at
reasoning effort ultra, August 2026), and a brief sketch of the method. The README opens with the same notice. Nothing
else in the PDFs changed: the pages of v2.2.0 follow the notice as they were, and the outline (724 entries), the named
destinations and the internal links point to the same pages as before (checked for all three PDFs). The notice page was
typeset on its own (LuaLaTeX, Noto Serif, A4 like the readers) and inserted with pikepdf.

| Script | Pages | SHA-256 |
|---|---|---|
| Latin | 903 | `2ba6c2b97dbe7d267ccd13f389968f4e854861935f10d5f6aafaa77838886ffd` |
| Cyrillic | 949 | `4b070038e16ba238b2365a2a4b84e2ccaafa7727d25999ab1d78ce91a6571642` |
| Arabic | 1,106 | `2f33de72c75a86337a61fdb4793e09e2e4b128232209c32401f15a93639a43c5` |

`SHA256SUMS` and `RELEASE_MANIFEST.json` remain the record of the v2.2.0 release tree. The title pages still show the
two DOIs of the v2.2.0 deposit, whose records no longer exist; the next full rebuild of the readers removes them.

---

# v2.2.0 — Typeset reader düzetiş-i · Typeset reader correction

[**Latin PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [**Kiril · Cyrillic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [**Arab · Arabic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf)

[v2.2 render izah-ı · Rendering note](docs/RENDERING_CORRECTION_V2_2.md)

## Ne düzeltildi? · What was corrected?

**Inter-Turkic (Latn).** v2.1.0 reader PDF-ları formula prose-si içinde escaped TeX-ni ve formula block-ları üçün verbatim source-ni göster-gen edi. Bu human reader edition-ı üçün qabul edil-e-bilir render emes edi. v2.2.0 şol üç PDF-ni actual mathematical typesetting men tam almas-tır-ar.

**English.** The v2.1.0 reader PDFs exposed escaped TeX inside prose and printed formula blocks as verbatim source. That was not acceptable rendering for a human reader edition. v2.2.0 completely replaces those three PDFs with actual mathematical typesetting.

**Inter-Turkic (Latn).** Inline ve display formula-lar, aligned equation-lar, derivation-lar, proof tree-lar ve structural environment-lar endi reader-də typeset edil-ir. Incomplete source directive qasden code misal-ı olaraq qal-sa, ol `Source directive` dep açık label al-ar; executable matematika kibi sunıl-mas. Arab prose right-to-left, formula ve source isolate-ları left-to-right qal-ar.

**English.** Inline and display formulas, aligned equations, derivations, proof trees, and structural environments are now typeset in the reader. When an incomplete source directive deliberately remains as a code example, it is explicitly labelled `Source directive`; it is never presented as executable mathematics. Arabic prose runs right-to-left, while formulas and source excerpts remain left-to-right.

## Ne özgertil-me-di? · What did not change?

**Inter-Turkic (Latn).** Semantic content, OLP-0001–0722 qamtuw-ı, 722 record, 6,443 semantic unit ve frozen English authority özgertil-me-di. Semantic authority Open Logic commit [`9620cc73f9c8e0ad003c514a5d3748f29611c4c0`](https://github.com/OpenLogicProject/OpenLogic/commit/9620cc73f9c8e0ad003c514a5d3748f29611c4c0)-dır.

**English.** Semantic content, OLP-0001–0722 coverage, 722 records, 6,443 semantic units, and the frozen English authority are unchanged. Semantic authority remains Open Logic commit [`9620cc73f9c8e0ad003c514a5d3748f29611c4c0`](https://github.com/OpenLogicProject/OpenLogic/commit/9620cc73f9c8e0ad003c514a5d3748f29611c4c0).

**Inter-Turkic (Latn).** Özbek, Qazaq, Qırğız, Azerbaycan, Türkmen ve Uyğur altı teñ service canon olaraq qal-ar. Türkçe yalnız witness-dir. Bir base register, 22-record seyreks `riyaziyyat` variant-ı ve üç synchronized script profile architecture-sı saqlan-ar.

**English.** Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur remain six equally weighted service canons. Turkish remains witness-only. The architecture remains one base register, a sparse 22-record `riyaziyyat` alternative, and three synchronized script profiles.

## Almas-tırıl-ğan public artifact-lar · Replaced public artifacts

| Yazuw · Script | v2.2.0 reader | Exact byte identity |
|---|---|---|
| Latin | `OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf` | [`RELEASE_MANIFEST.json`](RELEASE_MANIFEST.json) and [`SHA256SUMS`](SHA256SUMS) |
| Kiril · Cyrillic | `OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf` | [`RELEASE_MANIFEST.json`](RELEASE_MANIFEST.json) and [`SHA256SUMS`](SHA256SUMS) |
| Arab · Arabic | `OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf` | [`RELEASE_MANIFEST.json`](RELEASE_MANIFEST.json) and [`SHA256SUMS`](SHA256SUMS) |

**Inter-Turkic (Latn).** Latin PDF public inventory ve preview sırası-da birinci-dir; Kiril ve Arab PDF-ları aynı release page-də direct link men beril-ir. Exact public SHA-256 hash-lar hand-written prose-da emes, release manifest ve checksum file-ı-da saqlan-ar.

**English.** The Latin PDF is listed first in the public inventory and preview order; the Cyrillic and Arabic PDFs remain direct downloads on the same release page. Exact public SHA-256 hashes live in the release manifest and checksum file rather than in hand-maintained prose.

## Formula fidelity-si · Formula fidelity

**Inter-Turkic (Latn).** Her script provenance inventory-si **40,123 exact source formula literal-ı** saqla-r. Bu literal-lar reader page-lär-i-ne raw TeX dump olaraq qoyul-mas; onlar source identity-si ve audit üçün structured record-lar-da qal-ar. PDF reader-de şol structure-nıñ oqula-bilir typeset netice-si körin-er.

**English.** Each script provenance inventory preserves **40,123 exact source formula literals**. Those literals are not dumped into reader pages as raw TeX; they remain in structured records for source identity and audit. The PDFs show the readable typeset result of that structure.

[Latin inventory](provenance/qa/FORMULA_LITERAL_INVENTORY_LATN.json) · [Cyrillic inventory](provenance/qa/FORMULA_LITERAL_INVENTORY_CYRL.json) · [Arabic inventory](provenance/qa/FORMULA_LITERAL_INVENTORY_ARAB.json)

## Provenance qamtuw-ı · Provenance coverage

**Inter-Turkic (Latn).** v2.2.0 evidence sınır-ı-nı özgert-mes ya gizle-mes. OLP-0001–0113 study-si 3,212 investigated group-nı canon-closed, 24,540 group-nı canon-open dep record et-er. OLP-0114–0642 ledger-i 34,545 exact register match ve 77,570 residual occurrence-ni ayrı göster-ir. OLP-0643–0722 üçün structured motivation, alternativ, six-canon basis, Turkish witness role, uncertainty ve source binding record-ları qal-ar.

**English.** v2.2.0 neither changes nor hides the evidentiary boundary. The OLP-0001–0113 study records 3,212 investigated groups as canon-closed and 24,540 as canon-open. The OLP-0114–0642 ledger separates 34,545 exact register matches from 77,570 residual occurrences. OLP-0643–0722 retains structured records of motivation, alternatives, six-canon basis, Turkish witness use, uncertainty, and source binding.

**Inter-Turkic (Latn).** Bu release her seçim canon-closed dep iddia et-mes.

**English.** This release does not claim that every choice is canon-closed.

See the [provenance coverage matrix](docs/PROVENANCE_COVERAGE_MATRIX_V2_2.md) and [provenance guide](docs/PROVENANCE_GUIDE.md).

## Validation ve correction izi · Validation and correction trail

**Inter-Turkic (Latn).** v2.2 QA record count, unit count, formula inventory-si, PDF outline-lar, reference-lär, font embedding, missing glyph-lar, text extraction, raw-TeX leakage, Arab bidi ve seçil-gen adversarial page-lär-ni tekşür-er. Public release exact manifest, checksum ve sanitized receipt-lär men doğrulan-ar.

**English.** v2.2 QA checks record and unit counts, formula inventories, PDF outlines, references, font embedding, missing glyphs, text extraction, raw-TeX leakage, Arabic bidirectionality, and selected adversarial pages. The public release is verified through exact manifests, checksums, and sanitized receipts.

The full human-readable account is in [Rendering correction v2.2](docs/RENDERING_CORRECTION_V2_2.md). Public evidence is in the [deterministic PDF QA](provenance/qa/PDF_QA_V2.2.0.json), [rendered-page visual QA](provenance/qa/PDF_VISUAL_QA_V2.2.0.json), and [final package validation](provenance/qa/VALIDATION_RECEIPT_V2.2.0.json).
