# Canon-First Inter-Turkic Open Logic

This repository preserves a complete 722-record reader edition of the Open Logic Project in a controlled constructed Inter-Turkic register.

- [Latin reader PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf)
- [Cyrillic reader PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf)
- [Arabic reader PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf)
- [Zenodo concept DOI](https://doi.org/10.5281/zenodo.22104592)

## What is here

- `corpus/scripts/`: readable OLP-0001 through OLP-0722 base surfaces in Latin, clean Cyrillic, and clean Arabic profiles.
- `corpus/variants/V02-SPARSE-LX.MATHEMATICS/`: the canon-supported sparse mathematics lexical variant for its 22 applicable records in all three scripts.
- `corpus/semantics/`: 722 exact-source semantic records. Frozen English bytes are the sole semantic authority.
- `corpus/structured-units-v01/`: the validated predecessor unit and receipt records for OLP-0001 through OLP-0642.
- `catalog/`: the Latin linguistic catalogs for the 642-reader predecessor and the 80-record retained closure extension.
- `provenance/decisions/`: register selection, architecture, per-unit linguistic motivations, alternatives, equal-six-canon basis notes, witness use, uncertainty, and an exact precedent-method binding for every semantic unit.
- `provenance/source-closure/`: the exact 722-row source inventory.
- `register/`: the controlled register, lexicon, morphemes, and script profiles.
- `toolchain/`: deterministic extension, corpus, PDF, and release builders/validators.

## Scope

OLP-0001 through OLP-0642 are the 642 modules reachable from the ordinary Open Logic reader graph. OLP-0643 through OLP-0722 are 80 retained modules outside that graph. Both groups belong to the frozen 722-file source closure and are included in every PDF.

## Language authority

The Inter-Turkic wording is not Turkish and is not an edition of any single named Turkic language. Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur are equal service canons. Turkish is witness-only and is never a pivot, default, weight, or tie-break. Latin, Cyrillic, and Arabic are synchronized projections of the same linguistic surface, not separate semantic translations. V03 uses explicit canon-selected lexeme and morpheme target forms when unambiguous, then an exhaustive documented residual mapping; protected formulas remain byte-exact LTR islands.

The semantic authority is the exact English source at Open Logic commit `9620cc73f9c8e0ad003c514a5d3748f29611c4c0`. Formula strings are preserved byte-for-byte as searchable TeX source text in the structured reader.

## Reproducibility

The release assets include a source/provenance ZIP, a separate comprehensive decision-provenance ZIP containing the canonical large choice ledgers and occurrence links, a SHA-256 inventory, three searchable PDFs with clickable contents and outlines, and sanitized publication receipts. Temporary partial files, credentials, task transcripts, and private machine paths are not published.

## License and attribution

This adaptation is distributed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). The original material is attributed to the Open Logic Project. This adaptation does not imply endorsement by the original project.
