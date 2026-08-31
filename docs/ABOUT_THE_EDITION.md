# Edition haqqında · About the edition

[**Latin PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [**Kiril · Cyrillic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [**Arab · Arabic PDF**](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/download/v2.2.0/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf)

[Version DOI 10.5281/zenodo.22167937](https://doi.org/10.5281/zenodo.22167937) · [Concept DOI 10.5281/zenodo.22104592](https://doi.org/10.5281/zenodo.22104592) · [Baş page · Home](../README.md)

## İçindekiler · Contents

- [Maqsad · Purpose](#purpose)
- [v2.2-de ne özgertildi? · What changed in v2.2?](#v22-correction)
- [Qamtuw ve source · Scope and source](#scope)
- [“Inter-Turkic” bu yerde ne demek? · What does “Inter-Turkic” mean here?](#inter-turkic)
- [Tilşinas ne kör-er? · What will a linguist find?](#linguists)
- [Matematikçi ne kör-er? · What will a mathematician find?](#mathematicians)
- [Neden bir base register? · Why one base register?](#architecture)
- [Ab nihilo mı? · Was it built ab nihilo?](#precedents)
- [Provenance-ni nasıl oqumalı? · How should the provenance be read?](#provenance)
- [Qayta qulla-nıw · Reuse](#reuse)

<a id="purpose"></a>

## Maqsad · Purpose

**Inter-Turkic (Latn).** Bu project-niñ asıl produkt-ı oqula-bilir Open Logic reader-dir. PDF-lar direct oquw üçün-dir. Repo isə üç sorawğa açık cevap ber-ir: ne tercüme edil-di, neden bu form-lar seçil-di, edition nasıl qayta qurıl-ar?

**English.** The principal product is a readable Open Logic reader. The PDFs are for direct use. The repository answers three questions plainly: What was translated? Why were these forms chosen? How can the edition be rebuilt?

<a id="v22-correction"></a>

## v2.2-de ne özgertildi? · What changed in v2.2?

**Inter-Turkic (Latn).** v2.1.0 PDF-ları formula-lar-nı typeset etmek yerine raw TeX-ni oquw prose-si ve verbatim block olaraq göster-gen edi. v2.2.0 şol reader-lar-nı haqiqiy mathematical typesetting men almas-tır-ar: inline ve display matematika, aligned equation-lar, derivation-lar, proof tree-lar ve structural environment-lar endi oqula-bilir biçim-de render edil-ir.

**English.** The v2.1.0 PDFs showed raw TeX as reader prose and verbatim blocks instead of typesetting the mathematics. v2.2.0 replaces those readers with genuine mathematical typesetting: inline and display mathematics, aligned equations, derivations, proof trees, and structural environments now render as readable notation.

**Inter-Turkic (Latn).** Düzetiş semantic translation-nı özgert-mes. Her script inventory-si 40,123 exact source formula literal-ı saqla-r; PDF şol source structure-nıñ typeset körünüş-i-dir. Incomplete source directive qasden code olaraq qal-sa, açık `Source directive` label-ı al-ar. Arab prose right-to-left, formula ve source excerpt-lär-i left-to-right qal-ar.

**English.** The correction does not change the semantic translation. Each script inventory preserves 40,123 exact source formula literals; the PDF is the typeset view of that source structure. An incomplete source directive that deliberately remains as code receives an explicit `Source directive` label. Arabic prose runs right-to-left while formulas and source excerpts remain left-to-right.

See [Rendering correction v2.2](RENDERING_CORRECTION_V2_2.md) for the before/after account and the deterministic checks.

<a id="scope"></a>

## Qamtuw ve source · Scope and source

**Inter-Turkic (Latn).** Edition OLP-0001–0722-niñ barça 722 record-ı ve 6,443 semantic unit-ı-nı qamtı-r. Birinci 642 record ordinary reader graph-ı içinde; son 80 record dondurılğan source closure içinde, graph dışı-da saqlan-ğan material-dır. Exact source list-i [`CLOSURE_0722.csv`](../provenance/source-closure/CLOSURE_0722.csv)-da. Semantic authority yalnız Open Logic commit [`9620cc73f9c8e0ad003c514a5d3748f29611c4c0`](https://github.com/OpenLogicProject/OpenLogic/commit/9620cc73f9c8e0ad003c514a5d3748f29611c4c0)-daki exact İngiliz metin-dir.

**English.** The edition contains all 722 records and 6,443 semantic units in OLP-0001–0722. The first 642 belong to the ordinary reader graph; the final 80 are retained material in the frozen source closure outside that graph. The exact source list is [`CLOSURE_0722.csv`](../provenance/source-closure/CLOSURE_0722.csv). The sole semantic authority is the exact English text at Open Logic commit [`9620cc73f9c8e0ad003c514a5d3748f29611c4c0`](https://github.com/OpenLogicProject/OpenLogic/commit/9620cc73f9c8e0ad003c514a5d3748f29611c4c0).

<a id="inter-turkic"></a>

## “Inter-Turkic” bu yerde ne demek? · What does “Inter-Turkic” mean here?

**Inter-Turkic (Latn).** Bu ad bir naturally existing standard-nı bildirmes. Register qasden qurıl-ğan: bir meaning layer, ID-li concept ve lexeme-lär, kiçik açıq grammatika ve üç synchronized yazuw profile-i. Özbek, Qazaq, Qırğız, Azerbaycan, Türkmen ve Uyğur equal service canons-dır. Türkçe yalnız independent witness-dir; pivot, default, weight ya tie-break emes. Buna göre reader Türkçe tercüme emes ve bir named Turkic language-niñ edition-ı da emes.

**English.** The name does not identify a naturally existing standard. The register is deliberately constructed from a meaning layer, identified concepts and lexemes, a small explicit grammar, and three synchronized script profiles. Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur serve as equal canons. Turkish is an independent witness only, never a pivot, default, weight, or tie-breaker. The reader is therefore neither a Turkish translation nor an edition in any other single named Turkic language.

<a id="linguists"></a>

## Tilşinas ne kör-er? · What will a linguist find?

**Inter-Turkic (Latn).** [`LEXICON.tsv`](../register/LEXICON.tsv) reader-visible kök ve cue bundle-lar-nı concept ID-ge bağla-r. [`MORPHEMES.tsv`](../register/MORPHEMES.tsv) invariant plural, case, possession, polarity ve clause form-lar-nı açık göster-ir. `toʻplam·jıyın·küme` kibi bundle branch-lar arası signal-lar-nı bir yerde tut-ar; ol named-language word dep iddia edil-mes. Orta nokta bundle boundary-si, hyphen ise morfema boundary-si-dir. Script profile-lar aynı linguistic surface-ni göster-ir ve semantic evidence sayıl-mas.

**English.** [`LEXICON.tsv`](../register/LEXICON.tsv) binds reader-visible roots and cue bundles to concept IDs. [`MORPHEMES.tsv`](../register/MORPHEMES.tsv) exposes invariant markers for number, case, possession, polarity, and clause form. A bundle such as `toʻplam·jıyın·küme` keeps useful cross-branch cues together without claiming to be a word in a named language. The middle dot marks a bundle boundary; the hyphen marks visible morphology. Script profiles display the same linguistic surface and do not count as separate linguistic evidence.

**Inter-Turkic (Latn).** Toliq surface contract [register specification](../register/REGISTER_SPEC.md)-da.

**English.** The full surface contract is in the [register specification](../register/REGISTER_SPEC.md).

<a id="mathematicians"></a>

## Matematikçi ne kör-er? · What will a mathematician find?

**Inter-Turkic (Latn).** Formula, quantifier scope, existence, uniqueness, proof direction ve object/type ayrım-ı reader prose-den önce qorun-ar. Exact source formula literal-ları structured corpus-da saqlan-ar; reader-de matematika raw TeX emes, typeset notation olaraq körin-er. Arab profile-da da formula left-to-right isolate olaraq qal-ar. Bir descriptive label exact anlayış-nı tek başına taşımay-a bil-se, formula ve ta'rif guardrail bol-ar: `element-teñlik prinsip-i` extensionality-ni izah et-er, amma mandatory biconditional exact content-ni belgile-ir.

**English.** Formulas, quantifier scope, existence, uniqueness, proof direction, and object/type distinctions are protected before stylistic fluency. Exact source formula literals remain in the structured corpus; the reader displays typeset notation rather than raw TeX. Even in the Arabic profile, formulas remain left-to-right isolates. When a descriptive label cannot carry the exact concept by itself, its definition and formula act as guardrails: `element-teñlik prinsip-i` explains extensionality, while the required biconditional fixes its content.

**Inter-Turkic (Latn).** [OLP-0005](../corpus/scripts/Latn/OLP-0005.txt) konkret misal ber-ir: eki inclusion yön-i birlik-de `A = B` netice-si-ni ber-ir. Aynı record `∃≤1 S ∀x (x ∈ S ⇔ φ(x))` bir-teklik iddia-sı ile `∃S ∀x (x ∈ S ⇔ φ(x))` varlıq iddia-sı-nı ayrı tut-ar. Böylece smooth prose üçün existence-ni extensionality-dan sessiz türet-mes.

**English.** [OLP-0005](../corpus/scripts/Latn/OLP-0005.txt) gives a concrete example: the two inclusion directions together yield `A = B`. The same record distinguishes the at-most-one claim `∃≤1 S ∀x (x ∈ S ⇔ φ(x))` from the existence claim `∃S ∀x (x ∈ S ⇔ φ(x))`. The edition therefore does not silently derive existence from extensionality merely to make the prose smoother.

**Inter-Turkic (Latn).** Edition exercise-ni sessiz çöz-mes, itkin proof uydur-mas, ya historical attribution-nı endorsed theorem-ge çevirmes. Source text ve reader-facing repair ayrı izlen-er.

**English.** The edition does not silently finish an exercise, invent a missing proof, or convert a historical attribution into an endorsed theorem. Source text and any reader-facing repair remain separately traceable.

<a id="architecture"></a>

## Neden bir base register? · Why one base register?

**Inter-Turkic (Latn).** Architecture study dört seçenek-ni sına-dı: bir shared register; eki full register; üç full register; ya shared register men subject-scope variant-lar. Tekşüril-gen evidence içinde tekrarlan-ğan eki-ya üç-yollı canon partition tapıl-ma-dı. Exact conflict matematika label-ı çevre-si-də qaldı: base `matematika`, Azerbaycan canon evidence-si men `riyaziyyat`. En kiçik reversible seçim bu sebep-ten bir base register ve 22 applicable record üçün seyreks variant-dır.

**English.** The architecture study tested four options: one shared register; two full registers; three full registers; or a shared register with subject-scoped variants. In the tested evidence it found no recurring two-way or three-way canon partition. The exact conflict was confined to the mathematics label: base `matematika`, with `riyaziyyat` supported by Azerbaijani canon evidence. The smallest reversible selection is therefore one base register and a sparse alternative for the 22 applicable records.

**Inter-Turkic (Latn).** Bu version-lı evidence seçimi-dir, ikinci reader register heç zaman faydalı bol-mas dep declaration emes. [Architecture study](../provenance/decisions/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json) ve [generated alternativ-lär](../corpus/variants/V02-SPARSE-LX.MATHEMATICS/) public-dir.

**English.** This is a versioned evidence-based choice, not a declaration that a second reader register could never be useful. The [architecture study](../provenance/decisions/REGISTER_ARCHITECTURE_FEASIBILITY_V02.pending.json) and [generated alternatives](../corpus/variants/V02-SPARSE-LX.MATHEMATICS/) are public.

<a id="precedents"></a>

## Ab nihilo mı? · Was it built ab nihilo?

**Inter-Turkic (Latn).** Tam olaraq yoq. Ortatürk, Gaspıralı-nıñ common-literary practice-i, Öztürk, averaged-language method-lar, ve başqa pan-Turkic işler research canon-a bağlan-dı. Ortatürk qatlam-lı audit ve multiscript method üçün; Gaspıralı qısqa, şeffaf sintaksis üçün precedent ber-di. Population weighting, variety enumeration ve Turkey-Turkish base kibi precedent-lär ise ne yapıl-ma-ma-sı üçün adverse evidence ber-di.

**English.** Not entirely. Ortatürk, Gaspıralı’s common-literary practice, Öztürk, averaged-language methods, and other pan-Turkic work were bound into the research canon. Ortatürk informed the layered audit and multiscript method; Gaspıralı supported short, transparent syntax. Precedents based on population weighting, enumerated varieties, or a Turkey-Turkish base supplied adverse evidence about what not to do.

**Inter-Turkic (Latn).** Amma bound precedent-lär-niñ heç biri Open Logic source block-ları üçün exact formal Inter-Turkic cümle ber-me-di. Bu edition-nıñ wording-i therefore dondurılğan source, altı equal canon, formula-lar ve her parça-nıñ formal structure-ı-dan yeni qurıl-dı. Precedent method ve caution ber-di; wording authority-si ber-me-di.

**English.** But none of the bound precedents supplied exact formal Inter-Turkic sentences for the Open Logic source passages. The edition’s wording was therefore constructed anew from the frozen source, the six equal canons, formulas, and the formal structure of each passage. Precedent supplied method and cautions, not wording authority.

**Inter-Turkic (Latn).** Exact bağ [precedent evidence record](../register/INTERLANGUAGE_PRECEDENT_BINDING_V02.json)-da.

**English.** The exact binding is in the [precedent evidence record](../register/INTERLANGUAGE_PRECEDENT_BINDING_V02.json).

<a id="provenance"></a>

## Provenance-ni nasıl oqumalı? · How should the provenance be read?

**Inter-Turkic (Latn).** Public provenance reader-de körin-gen durable seçim-lär-ni, kullanılan rule-lar-nı, competitor-lär-ni, evidence-ni, uncertainty-ni ve revision yol-ı-nı record et-er. Private correspondence, credential ve doğrulan-a-may-ğan private deliberation edition evidence-si emes ve public package-ga kirmes.

**English.** Public provenance records the durable choices visible in the reader, the rules used, competitors, evidence, uncertainty, and the revision path. Private correspondence, credentials, and unverifiable private deliberation are neither edition evidence nor part of the public package.

**Inter-Turkic (Latn).** Qamtuw üç band-dır. OLP-0001–0113-de 3,212 investigated group canon-closed, 24,540 group canon-open olaraq record-lan-ğan. OLP-0114–0642-de 34,545 lexical occurrence exact register match tap-ar, 77,570 occurrence residual ve uncertain qal-ar. OLP-0643–0722-deki 1,167 unit structured motivation, alternativ, six-canon basis, Türkçe witness role, uncertainty ve source binding record-ları-na sahip.

**English.** Coverage has three bands. In OLP-0001–0113, 3,212 investigated groups are recorded as canon-closed and 24,540 as canon-open. In OLP-0114–0642, 34,545 lexical occurrences have exact register matches and 77,570 remain residual and uncertain. The 1,167 units in OLP-0643–0722 have structured records of motivation, alternatives, six-canon basis, Turkish witness use, uncertainty, and source binding.

**Inter-Turkic (Latn).** Buna göre public archive every choice canon-closed dep iddia et-mes. Recoverable trace full six-canon closure yerine qoyul-mas.

**English.** The public archive therefore does not claim that every choice is canon-closed. A recoverable trace is not substituted for full six-canon closure.

See the [v2.2 provenance coverage matrix](PROVENANCE_COVERAGE_MATRIX_V2_2.md) for the exact claim boundary.

**Inter-Turkic (Latn).** v2.0.0-da OLP-0114–0642 üçün per-unit izah yeterli emes edi. v2.1.0-da qosıl-ğan ve v2.2.0-da saqlan-ğan [validated ledger](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_RECEIPT.json) şol 529 record ve 4,343 unit-nı qamtı-r. Ol 34,545 exact register match men 77,570 residual occurrence-ni ayrı göster-ir; unknown evidence-ni item-level canon closure dep sun-mas.

**English.** v2.0.0 did not adequately explain the choices in OLP-0114–0642 unit by unit. The [validated ledger](../provenance/decisions/OLP-0114-0642/SURFACE_DECISION_LEDGER_RECEIPT.json), added in v2.1.0 and retained in v2.2.0, covers all 529 records and 4,343 units. It separates 34,545 exact register matches from 77,570 residual occurrences and does not present unknown evidence as item-level canon closure.

<a id="reuse"></a>

## Qayta qulla-nıw · Reuse

**Inter-Turkic (Latn).** Reader prose-ni tikeley oquw üçün PDF-ni aç. Bir linguistic form-ni izlemek üçün lexicon, morpheme table ve ilgili decision record-ı-nı birlikte oqu. Bir mathematical claim-ni izlemek üçün OLP record-ı, meaning record-ı ve source locator-ı-nı birlikte oqu. Yeni evidence bir seçim-ni özgert-se, source meaning saqlan-ıp yalnız affected parça-lar qayta qurıl-a bil-er.

**English.** Open a PDF to read the edition directly. To trace a linguistic form, read the lexicon, morpheme table, and relevant decision record together. To trace a mathematical claim, read the OLP record, meaning record, and source locator together. If new evidence changes a choice, the source meaning remains fixed while only the affected passages are rebuilt.

**Inter-Turkic (Latn).** Adaptatsiya [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) altında yayınlan-ar; repo [license ve attribution](../LICENSE.md)-ın oqu.

**English.** The adaptation is released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); see the repository [license and attribution](../LICENSE.md).
