# v2.1.0 — Oquw ve provenance düzetiş-i · Reader and provenance revision

[Latin PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [Kiril PDF · Cyrillic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [Arab PDF · Arabic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf) · [Zenodo DOI](https://doi.org/10.5281/zenodo.22104592)

## Ne özgertildi? · What changed?

**Inter-Turkic (Latn).** v2.1.0 corpus meaning-ni özgert-mes. Ol edition-ni oquw ve anlama-nı asan et-er: PDF-lar ilk körin-er; README, edition izah-ı, global seçim-lär, register qayda-ları ve provenance guide-ı Inter-Turkic ile İngiliz-ni aynı page-də ber-ir. Zenodo preview sırası Latin, Kiril, sonra Arab PDF-dir.

**English.** v2.1.0 does not change the meaning of the corpus. It makes the edition easier to read and understand: PDFs come first, while the README, edition account, global decisions, register specification, and provenance guide place Inter-Turkic and English on the same page. Zenodo previews the Latin PDF first, followed by Cyrillic and Arabic.

## v2.0.0 claim-i düzeltildi · The v2.0.0 claim is corrected

**Inter-Turkic (Latn).** v2.0.0 “complete per-unit motivations” dep artıq geniş iddia et-ti. Gerçekte qamtuw üç band edi: OLP-0001–0113-de geniş choice ledger bar, amma köp canon slot açıq qal-ar; OLP-0114–0642-de 4,343 unit yalnız generic not men qal-ğan edi; OLP-0643–0722-deki 1,167 unit daha ayrıntılı motivation, alternativ, altı-canon basis, Türkçe witness role ve uncertainty record-ları-na sahip.

**English.** v2.0.0 overreached by claiming “complete per-unit motivations.” Coverage actually had three bands: OLP-0001–0113 has a large choice ledger, but many canon slots remain open; the 4,343 units in OLP-0114–0642 had only a generic note; and the 1,167 units in OLP-0643–0722 have more detailed records of motivation, alternatives, six-canon basis, Turkish witness use, and uncertainty.

[Üç band izahı · Explanation of the three bands](docs/PROVENANCE_GUIDE.md)

## OLP-0114–0642 izah-ı · The OLP-0114–0642 account

**Inter-Turkic (Latn).** v2.1.0 şol 529 record ve 4,343 unit üçün [decision ledger](provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json) ve [independent validation receipt](provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json) qos-ar. Her unit source locator, meaning record-ı, Latin surface-i, formula-lar, lexicon ve morpheme match-ları ve residual uncertainty men bağlan-ar. 112,115 lexical occurrence-niñ 34,545-i exact register match men qamtıl-ğan; qal-ğan 77,570 occurrence explicit residual uncertainty taşır. Bu recoverable trace-dir, item-level canon closure iddia-sı emes.

**English.** v2.1.0 adds a [decision ledger](provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER.manifest.json) and an [independent validation receipt](provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_VALIDATION_RECEIPT.json) for all 529 records and 4,343 units. Each unit is tied to its source location, meaning record, Latin surface, formulas, lexicon and morpheme matches, and residual uncertainty. Of 112,115 lexical occurrences, 34,545 have exact register matches; the remaining 77,570 are explicitly marked as residual and uncertain. This is a recoverable trace, not a claim of item-level canon closure.

## Public history · Public history

**Inter-Turkic (Latn).** [Public history inventory](provenance/history/PUBLIC_HISTORY_INVENTORY.json) material project seçim-lär-i, notebook-lar, logbook-lar, qayta qurma araç-ları ve eski publication receipt-lär-i-ni izlen-e-bilir biçim-de listeler. [Sanitization receipt](provenance/history/SANITIZATION_RECEIPT.json) private correspondence, credential ve local environment detail-lär-i-niñ çıxarıl-ğan-ın doğrula-r. Her public file byte count ve SHA-256 men tanımlan-ar.

**English.** The [public history inventory](provenance/history/PUBLIC_HISTORY_INVENTORY.json) lists the material project decisions, notebooks, logbooks, rebuild tools, and earlier publication receipts in a traceable form. The [sanitization receipt](provenance/history/SANITIZATION_RECEIPT.json) confirms that private correspondence, credentials, and local environment details were removed. Every public file is identified by byte count and SHA-256.

## Corpus ve authority · Corpus and authority

**Inter-Turkic (Latn).** Üç reader aynı 722 record-nı qamtı-r: reader graph içindeki 642 record ve frozen closure-daki 80 retained record. Latin, Kiril ve Arab edition-lar bir linguistic surface-niñ synchronized view-larıdır. Semantic authority Open Logic commit `9620cc73f9c8e0ad003c514a5d3748f29611c4c0`-daki frozen İngiliz source-dır. Altı service canon teñ-dir; Türkçe yalnız witness-dir. Bir base register, 22-record seyreks `riyaziyyat` variant-ı ve üç script profile saqlan-ar.

**English.** All three readers contain the same 722 records: 642 in the reader graph and 80 additional records in the frozen closure. Latin, Cyrillic, and Arabic are synchronized views of one linguistic surface. Semantic authority remains the frozen English source at Open Logic commit `9620cc73f9c8e0ad003c514a5d3748f29611c4c0`. The six service canons remain equal, and Turkish remains witness-only. The edition retains one base register, a sparse 22-record `riyaziyyat` alternative, and three script profiles.
