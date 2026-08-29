# Exact-source semantic conformance audit — 2026-08-16

This is a recovery checkpoint, not a completion receipt. The current generic authority is `06_tests/validate_typed_semantics.ps1`. Earlier tranche-specific validators remain useful historical evidence but do not prove the newer byte-exact source contract.

## Current production state

- Production overlay: 54/722 complete, validator PASS 3,419/0.
- Existing semantic records: OLP-0001 through OLP-0426.
- OLP-0049..0054 and OLP-0055..0062 pass the current exact-source validator.
- OLP-0063..0068 and OLP-0069..0083 are undergoing exact-source reconstruction.
- OLP-0419..0426 is frozen PASS 1,642/0; cumulative OLP-0274..0426 is PASS 26,430/0.

## Whole-range finding

`validate_typed_semantics.ps1 -FromOlp 1 -ToOlp 54` found that OLP-0001..0048 fail the current exact-source contract (1,106 errors across the range), although their older canonical/admission receipts remain internally valid. They must be migrated, their canonical bindings regenerated, and their admissions rebound before final uniform-corpus certification.

`validate_typed_semantics.ps1 -FromOlp 69 -ToOlp 418` initially found 81 failing records. After generic punctuation handling and the isolated OLP-0258 active-comment math repair, the remaining known failure queue is:

- OLP-0069..0083
- OLP-0085..0097
- OLP-0099..0125
- OLP-0130..0133
- OLP-0138..0148
- OLP-0156
- OLP-0162..0165
- OLP-0169..0170
- OLP-0172..0173

OLP-0201 was a validator false positive caused by terminal punctuation followed by a closing curly quote; the generic validator now accepts ASCII/curly closing quotes. OLP-0258 now passes 366/0 and OLP-0252..0263 passes 1,991/0 after removing one inactive commented TikZ edge from the active math token while retaining it in the exact reader/source replay.

## Required recovery order

1. Finish OLP-0055..0083 exact-source repairs and rebuild their canonicals.
2. Migrate OLP-0001..0048 in bounded chapter tranches; preserve old receipts as historical evidence until deterministic re-admission succeeds.
3. Clear the later failure queue above in bounded source ranges.
4. Re-run the exact-source validator cumulatively from OLP-0001 through the highest present record; zero errors is required before final corpus certification.
5. Never grant completion from a tranche-specific green validator when the generic exact-source replay is red.

No Git, network, DOI, publication, or broad filesystem scan is authorized by this checkpoint.

## Progress update — same production turn

- OLP-0001..0010 migrated: PASS 1,556/0; all legacy tokens retained as NORM interpretations.
- OLP-0049..0084 is continuous PASS 6,843/0 after exact-source reconstruction of 0055..0083.
- OLP-0084..0111 is continuous PASS 6,128/0 after rebuilding 0085..0097 and deterministic replay normalization of 0099..0111.
- OLP-0126..0137 PASS 2,906/0; OLP-0149..0173 PASS 5,485/0; OLP-0252..0263 PASS 1,991/0; OLP-0274..0426 PASS 26,430/0.
- Active migrations: OLP-0011..0019 and OLP-0112..0125.
- Known remaining legacy ranges after those active migrations: OLP-0020..0048 and OLP-0138..0148.

Canonical OLP-0055..0062 is actively rebinding to the new semantic hashes. No semantic migration alone receives new production completion credit.
