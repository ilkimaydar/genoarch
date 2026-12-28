# IMP60 notes: ingestion leftovers (R13-11)

Package `packages/genoarch_variants_ext/` (version 0.1.0). Research use only; synthetic inputs only. Branch `impl-imp60-2026-12-25`, made on `integration-r12-2026-12-25`.

## Tasks

| Task | Hours | Flag | R12 state | Status here | What is tested | What is not done |
|---|---|---|---|---|---|---|
| SB1-01 | 4 | OWNER | PARTIAL_IN_R12 | PARTIAL | de novo mapping, QC row and tier cap, `upstream` rename on a stand-in and on a real IMP22 run, memory-only handle | the fields inside `genoarch_variants` (diff in PATCH_NOTES) |
| SB1-06 | 8 | LICENCE, OWNER | NOT_BUILT_IN_R12 | BUILT on fixtures | matches equal the SB1 expected 2a; unread rows never match; size limit; links only | no licence read: real rows stay UNVERIFIED |
| SB1-07 | 4 | OWNER | BUILT_IN_R12 | BUILT_IN_R12 (dropped) | none here | not repeated |
| SB1-09 | 14 | OWNER | NOT_BUILT_IN_R12 | BUILT (R1 slice) | five source summaries equal the SB1 expected 2b; schema validation; each parser refuses unmarked input | positional combination (SB1-13) |
| SB1-10 | 10 | OWNER | NOT_BUILT_IN_R12 | BUILT (gene level) | T03 lenses, limitations and the abstention equal the SB1 expected 2c; empty gene list | the combined T01 lens |
| SB1-11 | 10 | LICENCE, OWNER | PARTIAL_IN_R12 | BUILT (synthetic table) | pin digest equals the spec; T02 lenses equal the spec; changed byte, unverified row, build gate, basis column | the real MANE table |
| SB1-15 | 6 | OWNER | NOT_BUILT_IN_R12 | PARTIAL | next evidence equals the spec; suppression by S19 request; S17 rows; feeds | edits in S05, S17, S19, SB5 (proposed only) |
| T-04 | 14 | LICENCE | PARTIAL_IN_R12 | PARTIAL | round trip through the IMP22 panel reader; 6-byte size model; exact bound; self-check with 0 wrong builds; source denylist | real panel, real eps0 and hit counts per assay |
| T-07 | 16 | LICENCE (UCSC), OWNER D26 | NOT_BUILT_IN_R12 | PARTIAL | strand, swap recovery, gap, chrM, two rates, LIFT_FAILURE at the 2% limit, as-of choice, policy | real chain files; the chain layout is from memory |
| T-13 | 8 | OWNER | NOT_BUILT_IN_R12 | PARTIAL | round trip, tag before decrypt, chrY dropped, pseudonyms only, refusals | a cipher (injected; a test double is in the tests) |
| T-15 | 16 | OWNER | NOT_BUILT_IN_R12 | PARTIAL | routing, isolation list, argument list with `--network none`, screened job, refusals | image, container run |

Pool hours 110 (S02 54, SB1 56); LICENCE 48 h (SB1-06, SB1-11, T-04, T-07), OWNER 80 h (a task flagged both counts in both). Scope risk LOW. Hours and flags are those of the two backlogs.

## Decisions (every one `DEFAULT_ASSUMED`; settings object `Assumptions`)

D26, D29, D31, D166, D167, D169, D170, D172, D173, D174, D175, and D25 with D30 for T-04. Each has a test that another value changes the output
(`tests/test_ext_decisions.py`). The S02 spec names no decision id for T-04; D25 (gnomAD terms) and D30 (1000 Genomes and GIAB reuse) are the nearest rows.

## Spec conflicts and gaps (own spec followed)

1. S02 section 4.1, two sentences: D1 data "variants, genotypes, ROH segments, sketches, chrY records ... optional user-initiated AES-GCM export with a user-held key"
   against "chrY records never leave the vault". Followed the second: chrY records are dropped from the sealed export and counted.
2. IFC01 row X_SB1 against S02 section 2: `denovo_permit` has three words (ok, limited, not_assessed), `permits.denovo` has true, false and "n/a"; neither spec gives the table.
   Written in `amend.DENOVO_MAPPING` (UNVERIFIED).
3. IFC01 row S02COV: the `Coverage` words (PER_GENE_TABLE, REGION_FILE, REPORT_STATEMENT, NONE, UNKNOWN) against the seven source kinds; no table. Written in
   `ledger.KIND_FOR_COVERAGE` (UNVERIFIED).
4. SB1 section 2b (R1: "positional kinds are parsed and stored, and become states when the exon table lands") against the SB1 expected example, whose T01 lenses
   combine a design BED with a gene table. Followed the section: gene-level T01 lenses differ from the example (combination is SB1-13).
5. S02 section 4.5 gives the rate as (failed + unrecovered REF mismatches) / n without saying whether held-out chrM records count in n. Not counted (UNVERIFIED).
6. R13 brief item 7 (every text example starts with `SYNTHETIC, not a real person`) against the IMP22 readers: the panel text must start with a `#` comment line, and
   the register format needs its header first. Those two files differ from the rule and say so; the verbatim SB1 copies in `tests/fixtures/spec_copies` keep their own markers.
7. SB1 section 5 says a gap fill is for a current-run gene "with gaps or no coverage"; the SB1 expected example gives none for the run gene whose coverage is unknown.
   Followed the example (unknown is not "no coverage").
8. S02 section 10 lists T-04 as LICENCE with no decision id (see above).

## Integration shims

None needed: `genoarch_variants`, `genoarch_schema`, `genoarch_report`, `genoarch_resources` exist and are imported. `NextEvidence` of `genoarch_reconcile` lacks the coverage
kinds, so plain dictionaries are returned (PATCH_NOTES 2.2).

## UNVERIFIED (author's reading, not checked against a source)

Chain layout; Docker flag spellings; the two mapping tables above; the eps0 rule (97.5% upper bound rounded up to the S02 grid); wordings of notices and refusals;
`ENTRY_MATCH`; QC row name `denovo_read_support`; limitation texts for exon-level lenses (taken from the SYNTHETIC expected report only).

## Process notes

The task file was read before the first `date` call (the clock command ran straight after: 08:10:39). The session restarted at 08:44; files and branch were intact.
