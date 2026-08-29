# Qontrol-lı register specification v0.3 · Controlled register specification v0.3

[Latin PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf) · [Kiril PDF · Cyrillic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf) · [Arab PDF · Arabic PDF](https://github.com/KokunoYumeto/canon-first-turkic-interlanguage-openlogic/releases/latest/download/OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf) · [Baş page · Home](../README.md)

**Inter-Turkic (Latn).** Canonical interlanguage Türkçe, averaged word list ya üç ayrı translation emes. Her passage underlying meaning record-ı-na bağlan-ar: concept ve lexeme-lär, açıq grammatical feature-lär, formula-lar ve discourse relation-lar. Üç human-readable script şol bir record-nı göster-ir.

**English.** The canonical interlanguage is not Turkish, an averaged word list, or three separate translations. Each passage is tied to an underlying meaning record: its concepts and lexemes, explicit grammatical features, formulas, and discourse relations. All three readable scripts display that same record.

## Baş invariant-lar · Initial invariants

**Inter-Turkic (Latn).** Barça construction ve revision şu invariant-lar-nı saqlay-ar:

- Mathematical formula, scope, proof direction, quantifier force, uniqueness/existence ve object/type distinction exact qorun-ar.
- Concept ve lexeme ID-lär sabit-dir. Surface word özgere bil-er; semantic change ancak declared migration men bol-ar.
- Qısqa shared form ambiguous bolsa, opaque inherited inflection yerine açıq grammatical relation seçil-ir. Case, number, possession, polarity, evidentiality ve clause relation profile analytic göster-se de feature olaraq saqlan-ar.
- Definition, theorem, example, problem, proof step, warning ve historical narrative ayrı discourse role-lar olaraq qal-ar.
- Formula island-lar her script profile-da left-to-right qal-ar. Prose direction script profile-ge ait; semantic record-ge emes.
- Evidence disagreement construction-nı toqtat-mas. Competitor, risk ve en kiçik reversible seçim record edil-ir.

**English.** Every construction and revision preserves these invariants:

- Preserve mathematical formulas, scope, proof direction, quantifier force, uniqueness and existence, and object/type distinctions exactly.
- Use stable concept and lexeme IDs. A surface word may change without changing semantics; a semantic change requires a declared migration.
- Prefer explicit grammatical relations over opaque inherited inflection when a compact shared form would be ambiguous. Store case, number, possession, polarity, evidentiality, and clause relation as features even if a profile realizes them analytically.
- Keep definition, theorem, example, problem, proof step, warning, and historical narrative as distinct discourse roles.
- Keep formula islands left-to-right in every script profile. Prose direction belongs to the script profile, not the semantic record.
- Evidence disagreement does not stop construction. Record competitors, risk, and the smallest reversible choice.

## Evidence authority-si · Evidence authority

**Inter-Turkic (Latn).** Özbek, Qazaq, Qırğız, Azerbaycan, Türkmen ve Uyğur equal service canons-dır. Her canon evidence-si frozen source semantics-dan bağımsız türetil-ir. Agreement faydalı candidate göster-e bil-er, amma “truth” ya majority weight emes. Türkçe yalnız witness-dir ve heç bir tie-break authority-si yoq. Uyğur Arab-script evidence-si bidi ve Karluk overgeneralization-nı tekşür-er. Additional Oghur ve Siberian lane-lar family-width üçün adverse check bol-a bil-er; onlar service canon slot-ı-nı doldur-mas. Unknown lane unknown olaraq qal-ar ve uydurıl-mas.

**English.** Uzbek, Kazakh, Kyrgyz, Azerbaijani, Turkmen, and Uyghur are equal service canons. Evidence from each canon is derived independently from the frozen source semantics. Agreement may identify a useful candidate, but it is neither truth nor majority weight. Turkish is witness-only and has no tie-breaking authority. Uyghur Arabic-script evidence tests bidirectional behavior and Karluk overgeneralization. Additional Oghur and Siberian lanes may act as adverse family-width checks; they do not fill a service-canon slot. An unknown lane remains unknown and is never imputed.

**Inter-Turkic (Latn).** Population, state, prestige, source volume, tooling, family label ve Türkçe-ge similarity decisive weight emes. Heç bir named lane exact source-semantic rendering-ni veto et-e bil-mes.

**English.** Population, statehood, prestige, source volume, tooling, family label, and similarity to Turkish carry no decisive weight. No named lane can veto an exact source-semantic rendering.

## Versiya ve evolution · Versioning and evolution

**Inter-Turkic (Latn).** Lexicon, morphosyntax ve script mapping-lar version-lan-ar. Register choice özgert-se, affected unit-lär açık migration men qayta qurıl-ar. Corpus boyu regularity early rule-nı replace et-e bil-er. Later feedback ordinary new evidence-dir; earlier version-ni sessiz özgert-mes.

**English.** The lexicon, morphosyntax, and script mappings are versioned. When a register choice changes, the affected units are rebuilt through an explicit migration. Corpus-wide regularities may replace an earlier rule. Later feedback counts as new evidence; it does not silently alter an earlier version.

## Seçil-gen canonical surface v0.3 · Selected canonical surface v0.3

**Inter-Turkic (Latn).** Birinci production surface qasden qontrol-lı mathematical register-dir; naturally occurring pan-Turkic standard dep iddia emes. Lossless form JSON token ID ve feature-lär-dir. Readable form şu rule-lar-nı qullan-ar:

- Basic order topic–qualifier–object–predicate-dir. Definition ve proof obligation `:=`, `⇔`, `⇒`, `∀`, `∃`, `∈`, `⊆` kibi standard operator-lar-nı qullan-a bil-er; delicate scope bir language-specific connective içine zorlan-mas.
- Content lexeme-lär [`LEXICON.tsv`](LEXICON.tsv)-dan gel-ir. Bir kök bir branch-nı üstün et-se ya known collision yarat-sa, `·` men ayrıl-ğan indivisible cue bundle qullanıl-a bil-er.
- `LX.SET` Latin profile-da `toʻplam·jıyın·küme` üç-lane bundle-ıdır; Kiril ve Arab tablolar-ında profile-specific order bar. Heç component universal ya named-language word dep iddia edil-mes. `MATH.SET` concept handle-i canonical metadata-dır; cue bundle ve exact set formula-lar reader disambiguation-nı ber-ir. Undocumented reader-visible `[SET]` marker assumed emes.
- Inflection kiçik, invariant ve hyphen men körin-er. [`MORPHEMES.tsv`](MORPHEMES.tsv) selected grammar-dır; Türkçe grammatika copy-si emes ve named-language vowel harmony-si-ni model et-mes. Grammatical authority suffix string-de emes, structured record-da.
- Strict relations record-ları her reader segment-ge en az bir explicit controlled morpheme bağla-r. Source-warning, non-source-formula, correction ve active-branch cue-lar visible controlled token ve automatically verified `reader_annotations` binding men gösteril-ir. Critical formula-free prose meaning hash ve explicit reader-token coverage binding taşır.
- Lexicalized technical compound derivational hyphen-ni saqlay-a bil-er; productive number, case, possession, polarity ve discourse marking selected word içinde gizlen-mes. Older row baked productive morphology taşı-sa, strict record uninflected typed head qullan-ıp ilgili `M.*` ID-ni ayrıca bağla-r.
- Grammatical gender ya article generate edil-mes. Number ancak semantically active bolsa körsetil-ir. Logical force, polarity, binding, existence ve uniqueness prose repetitive körin-se de explicit qal-ar.
- Selected cue later versioned migration men özgere bil-er. Bu concept ID-ni özgert-mes ve source meaning-ni sessiz rewrite et-mes.

**English.** The first production surface is deliberately a controlled mathematical register, not a claim that a naturally occurring pan-Turkic standard already exists. Its lossless form is JSON token IDs plus features. The readable form follows these rules:

- Basic order is topic–qualifier–object–predicate. Definitions and proof obligations may use `:=`, `⇔`, `⇒`, `∀`, `∃`, `∈`, `⊆`, and other standard operators instead of forcing delicate scope into a language-specific connective.
- Content lexemes come from [`LEXICON.tsv`](LEXICON.tsv). When one root would privilege a branch or create a known collision, one indivisible cue bundle may carry useful roots separated by `·`.
- `LX.SET` is the three-lane bundle `toʻplam·jıyın·küme` in the Latin profile, with profile-specific ordering in the Cyrillic and Arabic tables. No component is claimed to be universal or a named-language word. The `MATH.SET` concept handle is canonical metadata; the bundle and exact set formulas provide reader disambiguation. No undocumented reader-visible `[SET]` marker is assumed.
- Inflection is small, invariant, and visibly segmented by hyphens. [`MORPHEMES.tsv`](MORPHEMES.tsv) is the selected grammar; it is not copied Turkish grammar and does not model a named language’s vowel harmony. Grammatical authority resides in the structured record, not the suffix string.
- Relations records in strict mode attach at least one explicit controlled morpheme to every reader segment. Source-warning, non-source-formula, correction, and active-branch cues use visible controlled tokens and an automatically verified `reader_annotations` binding. Critical formula-free prose carries a meaning hash and an explicit reader-token coverage binding.
- Lexicalized technical compounds may retain derivational hyphens, but productive number, case, possession, polarity, and discourse marking must not be hidden inside a selected reader form. If an older row contains baked productive morphology, strict records use an uninflected typed head and attach the relevant `M.*` ID separately.
- No grammatical gender or articles are generated. Number is expressed only when semantically active. Logical force, polarity, binding, existence, and uniqueness remain explicit even when the prose sounds repetitive.
- A selected cue may later change by versioned migration. This never changes the concept ID or silently rewrites the source meaning.

## Script profile-lar v0.2 · Script profiles v0.2

**Inter-Turkic (Latn).** [`LEXICON.tsv`](LEXICON.tsv) ve [`MORPHEMES.tsv`](MORPHEMES.tsv) explicit Latin, Kiril ve Arab-script form-lar-nı ber-ir. Bunlar bir qontrol-lı register-niñ synchronized view-larıdır; additional linguistic witness ya ayrı translation emes. Latin reference profile-dir. Kiril ve Arab form-lar independently table-bound-dır; Türkçe spelling source alın-ıp transliterate edil-mes. Her formula, Arab RTL prose içinde de, left-to-right isolate olaraq körsetil-ir. Hyphen ve cue-bundle middle dot barça profile-da saqlan-ar, şunda boundary-lär qayta tapıl-a bil-er.

**English.** [`LEXICON.tsv`](LEXICON.tsv) and [`MORPHEMES.tsv`](MORPHEMES.tsv) give explicit Latin, Cyrillic, and Arabic-script forms. These are synchronized views of one controlled register, not additional linguistic witnesses or separate translations. Latin is the reference profile. Cyrillic and Arabic forms are independently table-bound rather than transliterated from Turkish spelling. Every formula remains a left-to-right isolate, including inside Arabic right-to-left prose. Hyphens and the cue-bundle middle dot remain visible so the boundaries can be recovered.

## Oquw yolu · Reading paths

**Inter-Turkic (Latn).** Bu specification public reader-de körin-gen language architecture-nı izah et-er. Exact global rationale [Global seçim-lär](../docs/GLOBAL_DECISIONS.md)-da; predecessor ve wording method-i [Edition haqqında](../docs/ABOUT_THE_EDITION.md)-da; per-unit evidence-ni izlemek yolu [Provenance guide](../docs/PROVENANCE_GUIDE.md)-da.

**English.** This specification explains the language architecture visible in the public reader. The global rationale is in [Global decisions](../docs/GLOBAL_DECISIONS.md), the precedent and wording method in [About the edition](../docs/ABOUT_THE_EDITION.md), and the route through per-unit evidence in the [Provenance guide](../docs/PROVENANCE_GUIDE.md).
