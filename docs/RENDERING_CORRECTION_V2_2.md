# v2.2 render düzetiş-i · v2.2 rendering correction

[**Latin PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [**Kiril · Cyrillic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [**Arab · Arabic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf) · [Baş page · Home](../README.md)

## Neden v2.1.0 reject edil-di? · Why was v2.1.0 rejected?

**Inter-Turkic (Latn).** v2.1.0 reader builder-i inline matematika-nı escaped TeX text-i-ne çevirdi ve formula block-ları-nı verbatim source olaraq page-ge qoydı. Netice-de reader formula-nı notation olaraq oqu-maq yerine `\command`, brace ve dollar delimiter-lär-i-ni kördi. Screenshot bar-lığı-na bağlı eski visual receipt bu defect-ni tap-ma-dı. Bu sebep-ten v2.1.0 PDF-ları human reader artifact-ı olaraq reject edil-di ve superseded-dir.

**English.** The v2.1.0 reader builder converted inline mathematics into escaped TeX text and placed formula blocks on the page as verbatim source. Readers therefore saw `\command`, braces, and dollar delimiters instead of mathematical notation. The old visual receipt checked only for the existence of screenshots and did not detect the defect. The v2.1.0 PDFs were therefore rejected as human reader artifacts and are superseded.

## v2.2 ne-ni typeset et-er? · What does v2.2 typeset?

**Inter-Turkic (Latn).** v2.2 builder-i frozen Open Logic style ve macro-ları-nı qullan-ıp aşağıdaki structure-lar-nı actual notation olaraq typeset et-er:

**English.** The v2.2 builder uses the frozen Open Logic styles and macros to typeset the following structures as actual notation:

- inline and display mathematics;
- aligned equations, gathered displays, cases, and multiline formulas;
- derivations and proof trees;
- logic, set-theory, model-theory, and proof-notation macros;
- structural mathematical environments carried by the frozen source.

**Inter-Turkic (Latn).** Reader-də formula prose kibi escape edil-mes ve full formula inventory-si page-lär-e dump edil-mes. Typeset notation oquw üçün-dir; exact literal inventory-si source identity-si ve audit üçün-dir.

**English.** Formulas are neither escaped as prose nor replaced by a page dump of the complete formula inventory. The typeset notation is for reading; the exact literal inventory is for source identity and audit.

## Source formula-sı ve reader notation-ı · Source formula and reader notation

**Inter-Turkic (Latn).** Edition iki object-ni qasden ayrı saqla-r:

**English.** The edition deliberately keeps two objects distinct:

1. **Source identity.** Each script inventory preserves exactly **40,123 source formula literals** across the same 722 OLP records.
2. **Reader rendering.** The PDFs typeset the mathematical structure so that a person can read formulas, derivations, and proof trees as notation.

| Yazuw · Script | Exact formula inventory | Typeset reader |
|---|---|---|
| Latin | [`FORMULA_LITERAL_INVENTORY_LATN.json`](../provenance/qa/FORMULA_LITERAL_INVENTORY_LATN.json) | [Latin PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) |
| Kiril · Cyrillic | [`FORMULA_LITERAL_INVENTORY_CYRL.json`](../provenance/qa/FORMULA_LITERAL_INVENTORY_CYRL.json) | [Cyrillic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) |
| Arab · Arabic | [`FORMULA_LITERAL_INVENTORY_ARAB.json`](../provenance/qa/FORMULA_LITERAL_INVENTORY_ARAB.json) | [Arabic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf) |

**Inter-Turkic (Latn).** Frozen source byte-ları reader convenience-i üçün sessiz özgertil-mes. Source-deki bounded repair gerek-se, original literal inventory-de qal-ar ve reader-facing repair ayrıca record edil-ir.

**English.** Frozen source bytes are never silently altered for reader convenience. If a bounded reader repair is necessary, the original literal remains in the inventory and the reader-facing repair is recorded separately.

## Qasden code olaraq qal-ğan exception-lar · Deliberate source-code exceptions

**Inter-Turkic (Latn).** Bazen frozen source complete executable formula emes, incomplete directive ya teaching example-i taşır. v2.2 bunu formula olaraq execute et-mes ve unlabeled raw TeX olaraq da qoy-mas. Reader açık `Source directive` label-ı ber-ir; exact item intentional exception inventory-si-ne gir-er.

**English.** The frozen source sometimes contains an incomplete directive or teaching example rather than a complete executable formula. v2.2 neither executes it as mathematics nor leaves it as unlabelled raw TeX. The reader adds the explicit label `Source directive`, and the exact item enters the intentional-exception inventory.

- [Latin intentional exceptions](../provenance/qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_LATN.json)
- [Cyrillic intentional exceptions](../provenance/qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_CYRL.json)
- [Arabic intentional exceptions](../provenance/qa/INTENTIONAL_SOURCE_CODE_EXCEPTIONS_ARAB.json)

**Inter-Turkic (Latn).** Bu list-de yoq visible control sequence, delimiter dump ya formula-source block-ı QA failure-dir.

**English.** A visible control sequence, delimiter dump, or formula-source block absent from these inventories is a QA failure.

## Arab yazuw-ı ve bidi · Arabic script and bidirectionality

**Inter-Turkic (Latn).** Arab edition-da Inter-Turkic prose right-to-left flow içinde-dir. Formula, OLP ID, URL, source path ve intentional code excerpt-lär-i explicit left-to-right island-lar-dır. Arab harf-lär-i Arab font men, Latin identifier-lär appropriate Latin font men render edil-ir.

**English.** In the Arabic edition, Inter-Turkic prose follows a right-to-left flow. Formulas, OLP identifiers, URLs, source paths, and intentional code excerpts are explicit left-to-right islands. Arabic letters render in an Arabic font and Latin identifiers in an appropriate Latin font.

**Inter-Turkic (Latn).** Missing Arabic glyph, blank body text, reversed heading, formula-nıñ RTL-ge çevril-mesi ya LTR source path-nıñ parçalan-ması release gate-ni fail et-er.

**English.** A missing Arabic glyph, blank body text, reversed heading, formula forced into right-to-left order, or broken left-to-right source path fails the release gate.

## Deterministic QA gate-lär-i · Deterministic QA gates

| Gate | Pass condition |
|---|---|
| Corpus identity | 722 records and 6,443 semantic units in every script edition |
| Formula identity | 40,123 exact source formula literals in each script inventory, in record order |
| Navigation | Complete OLP outline/bookmark coverage and working internal navigation |
| Typesetting | No unintended raw TeX; every visible source-code exception is inventoried |
| Fonts | Fonts embedded; no missing-glyph report |
| References | No unresolved reference or fatal typesetting diagnostic |
| Extraction | Selectable text retains OLP identifiers and reader prose; no formula-inventory dump |
| Layout | No clipping, overlap, blank body, reversed head, or broken proof structure on adversarial pages |
| Arabic bidi | RTL prose with explicit LTR mathematics, identifiers, URLs, and source excerpts |
| Public bytes | GitHub and Zenodo downloads match `RELEASE_MANIFEST.json` and `SHA256SUMS` by byte count and SHA-256 |

**Public receipts:** [deterministic PDF QA](../provenance/qa/PDF_QA_V2.2.0.json) · [rendered-page visual QA](../provenance/qa/PDF_VISUAL_QA_V2.2.0.json) · [final package validation](../provenance/qa/VALIDATION_RECEIPT_V2.2.0.json)

**Inter-Turkic (Latn).** Screenshot bar olması visual QA emes. v2.2 seçil-gen adversarial page-lär-ni — inline matematika, aligned display, proof tree, model notation, retained record ve Arab bidi case-lär-i — render edip actual page image-si üzerinde tekşür-er.

**English.** The existence of a screenshot is not visual QA. v2.2 renders selected adversarial pages—including inline mathematics, aligned displays, proof trees, model notation, retained records, and Arabic bidirectional cases—and inspects the actual page image.

## Public artifact ve identity izi · Public artifacts and identity trail

| Public artifact | Role | Identity record |
|---|---|---|
| `OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf` | Front-facing Latin reader | [`RELEASE_MANIFEST.json`](../RELEASE_MANIFEST.json), [`SHA256SUMS`](../SHA256SUMS), [QA receipt](../provenance/qa/PDF_QA_V2.2.0.json) |
| `OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf` | Synchronized Cyrillic reader | [`RELEASE_MANIFEST.json`](../RELEASE_MANIFEST.json), [`SHA256SUMS`](../SHA256SUMS), [QA receipt](../provenance/qa/PDF_QA_V2.2.0.json) |
| `OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf` | Synchronized Arabic reader | [`RELEASE_MANIFEST.json`](../RELEASE_MANIFEST.json), [`SHA256SUMS`](../SHA256SUMS), [QA receipt](../provenance/qa/PDF_QA_V2.2.0.json) |

**Inter-Turkic (Latn).** Latin PDF release inventory-si ve Zenodo preview order-ı-da birinci qoyul-ar. Kiril ve Arab edition-lar aynı public page-də direct link men qal-ar. Publication-dan sonra her new artifact anonymous download edil-ip byte count, SHA-256, PDF render-i, DOI ve Git ref yeniden tekşüril-ir.

**English.** The Latin PDF is placed first in the release inventory and Zenodo preview order. The Cyrillic and Arabic editions remain direct downloads on the same public page. After publication, every new artifact is downloaded anonymously and rechecked for byte count, SHA-256, PDF rendering, DOI, and Git reference.

[Version DOI 10.5281/zenodo.22167937](https://doi.org/10.5281/zenodo.22167937) · [Concept DOI 10.5281/zenodo.22104592](https://doi.org/10.5281/zenodo.22104592) · [Release notes](../RELEASE_NOTES.md) · [Provenance guide](PROVENANCE_GUIDE.md)

## Qısqa netice · Bottom line

**Inter-Turkic (Latn).** v2.2 source provenance-ni reader page-si-ne dök-mes. Ol exact formula literal-ları-nı audit üçün saqla-r ve matematika-nı insan oquw-ı üçün haqiqiy notation olaraq typeset et-er.

**English.** v2.2 does not dump source provenance onto reader pages. It preserves exact formula literals for audit and typesets the mathematics as genuine notation for human reading.
