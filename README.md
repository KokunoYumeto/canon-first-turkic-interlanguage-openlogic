# Inter-Türkik Açıq Mantiq · Inter-Turkic Open Logic

> **About this edition.** This is the Open Logic text in Inter-Turkic, a semi-constructed Turkic language. It is not a
> natural language, not Turkish and not any other single Turkic language: it was built on purpose as one written
> register that readers of the Turkic languages can follow. It was made by AI: GPT-5.6 Sol (OpenAI), in Codex, at
> reasoning effort ultra, in August 2026. No person translated or checked it. In brief: the English text of Open Logic
> (commit `9620cc73`) fixes the meaning; words were chosen from their usage in six languages of equal weight (Uzbek,
> Kazakh, Kyrgyz, Azerbaijani, Turkmen and Uyghur), Turkish serving only to test candidate words; a small explicit
> grammar and a vocabulary list fix the forms; the same text is written in Latin, Cyrillic and Arabic script; formulas
> are kept exactly; independent AI model review and automated tests checked the text, native speakers did not. Not every
> choice is yet settled against all six languages; the decision records say which are. Each PDF opens with this notice.

**Inter-Turkic (Latn).** Open Logic Project-niñ OLP-0001–0722 tolıq oquw edition-ı: 722 record, 6,443 semantic unit ve
bir Inter-Turkic register-niñ üç senkron yazuw-ı.

**English.** A complete reader edition of the Open Logic Project's texts OLP-0001–0722 (722 records, 6,443 semantic
units) in a constructed Inter-Turkic register, written in three synchronized scripts: Latin, Cyrillic and Arabic.

## Oquw-nı başla · Read the edition

[**Latin PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.1/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [**Kiril · Cyrillic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.1/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [**Arab · Arabic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.1/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf)

**Inter-Turkic (Latn).** Oquwşı üç PDF arasında yalnız yazuw-nı seç-er: lexical ve grammatical content aynı-dır. Arab
edition-da prose right-to-left, formula ve source isolate-ları left-to-right qal-ar.

**English.** The three PDFs differ only in script: words and grammar are the same. In the Arabic edition, prose runs
right to left while formulas and source excerpts stay left to right.

## Til qanday qurıl-dı? · How it was made

**Inter-Turkic (Latn).** Register, tercüme ve reader-lar AI men qurıl-dı: GPT-5.6 Sol (OpenAI), Codex-da, reasoning effort ultra. Özbek, Qazaq, Qırğız,
Azerbaycan, Türkmen ve Uyğur — altı teñ service canon-dır. Türkçe yalnız şahid-dir: candidate-ni tekşür-e bil-er, amma
seçim-ge ağırlıq ber-mes. Tekşür-lär independent AI model review ve deterministic test-lär-dir; release native speaker
review-ge bağlı emes edi. Formula-lar, derivation-lar, proof tree-lar ve structural matematika haqiqiy typeset edil-gen;
her yazuw üçün exact 40,123 source formula literal-ı structured provenance inventory-si içinde saqlan-ar.

**English.** The register, the translation and the readers were made by AI, GPT-5.6 Sol (OpenAI) in Codex at reasoning
effort ultra, from the English text of
Open Logic at commit [`9620cc73`](https://github.com/OpenLogicProject/OpenLogic/commit/9620cc73f9c8e0ad003c514a5d3748f29611c4c0), which alone fixes the meaning. Words were chosen from the usage of six languages
with equal weight: Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen and Uyghur. Turkish was used only to test candidate
words, never to decide between them. The text was checked by independent AI model review and by reproducible automated
tests; release did not depend on review by native speakers. Formulas, derivations and proof trees are typeset, and for
each script an inventory keeps the 40,123 source formulas exactly as written.

## Status

**Inter-Turkic (Latn).** Edition OLP-0001–0722-niñ barça 722 record-ı ve 6,443 semantic unit-ı-nı qamtı-r. Birinci 642
record ordinary reader graph-ı içinde; son 80 record dondurılğan source closure içinde, graph dışı-da saqlan-ğan
material-dır. Bu edition her linguistic seçim-ni canon-closed dep iddia et-mes. Unknown evidence unknown qal-ar.

**English.** Version 2.2.0 (31 August 2026) covers all 722 records; version 2.2.1 (3 December 2026) adds the notice
above as the second page of each PDF and changes nothing else. The first 642 follow the ordinary reading order of
Open Logic; the last 80 are further source files of the same commit, kept outside that order. Not every word choice has
been settled against all six languages; the decision records say which choices are settled and which remain open.

## İçindekiler · Contents

- [Edition haqqında · About the edition](docs/ABOUT_THE_EDITION.md), [Global seçim-lär · Global decisions](docs/GLOBAL_DECISIONS.md)
  and the [v2.2 rendering note](docs/RENDERING_CORRECTION_V2_2.md).
- [Provenance guide](docs/PROVENANCE_GUIDE.md): how to trace a word, sentence or formula from the English source to the
  reader, with a worked example; the [coverage matrix](docs/PROVENANCE_COVERAGE_MATRIX_V2_2.md) says what the decision
  records of each part of the edition show.
- [`register/`](register/): vocabulary ([`LEXICON.tsv`](register/LEXICON.tsv)), grammar
  ([`MORPHEMES.tsv`](register/MORPHEMES.tsv)), script profiles and the [register specification](register/REGISTER_SPEC.md).
- [`corpus/`](corpus/): the meaning records (`corpus/semantics/`) and the texts in the three scripts (`corpus/scripts/`);
  [`reader-pdfs/`](reader-pdfs/): the three PDFs.
- [`provenance/`](provenance/): source binding, decision records and check results; [`toolchain/`](toolchain/): build
  and validation scripts.
- [Release notes](RELEASE_NOTES.md), [`RELEASE_MANIFEST.json`](RELEASE_MANIFEST.json) and `SHA256SUMS`. The
  [v2.2.0 release](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/tag/v2.2.0) also holds the source and decision provenance archives.

## Source and credits

- Open Logic Project, English text at commit [`9620cc73f9c8e0ad003c514a5d3748f29611c4c0`](https://github.com/OpenLogicProject/OpenLogic/commit/9620cc73f9c8e0ad003c514a5d3748f29611c4c0).
- Earlier pan-Turkic language work, among them Ortatürk, Gaspıralı's common literary language and Öztürk, informed the
  method; the [precedent record](register/INTERLANGUAGE_PRECEDENT_BINDING_V02.json) lists what was taken from each. The
  wording of this edition is new.
- This edition is listed in the [Open Logic translations catalogue](https://github.com/KokunoYumeto/OpenLogic-translations).

## Litsenziya · Licence

**Inter-Turkic (Latn).** Adaptatsiya [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) altında yayınlan-ar ve
Open Logic Project-ge attribution ber-ir. Bu adaptatsiya asıl project-niñ endorsement-ı dep tüşünil-mes.

**English.** The adaptation is released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with
attribution to the Open Logic Project; it does not imply endorsement by the Open Logic Project. See
[LICENSE.md](LICENSE.md).
