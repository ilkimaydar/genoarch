# IMP68 task notes

Research use only; not a treatment recommendation. All examples are SYNTHETIC. Statuses are read from the code and the tests of this branch.

## Tasks of the pool (SB9-01 to SB9-18, 14 tasks; the other SB9 rows are not in this pool)

| Task | First line of the report | Status here | Evidence | What stays with a person or a later wave |
| --- | --- | --- | --- | --- |
| SB9-01 | PARTIAL_IN_R12 | PARTIAL | `contract.py`, `tests/test_contract.py` | editing the real S09 schema files (P1); the three input names are UNVERIFIED |
| SB9-02 | PARTIAL_IN_R12 (stand-in lint only) | BUILT | `f2b_hook.py`, `tests/test_f2b_hook.py`, `tests/test_scope_guard.py` | F2b itself; attorney review of the wording (OD-013) |
| SB9-03 | PARTIAL_IN_R12 | BUILT | `licence_gate.py`, `tests/test_licence_gate.py` | reading the terms pages (L02A-01, L02A-11); OD-018 and OD-031 answers |
| SB9-07 | BUILT_IN_R12 | dropped | IMP39 report, backlog list | none |
| SB9-08 | BUILT_IN_R12 | dropped | IMP39 report, backlog list | the owner's answer to SB9-D1 |
| SB9-09 | PARTIAL_IN_R12 | BUILT | `mave.py`, `tests/test_mave.py` | the live service: endpoint, limits and response shape are UNVERIFIED; per-dataset licence reading |
| SB9-10 | PARTIAL_IN_R12 | PARTIAL | `golden_hook.py`, `tests/test_golden_hook.py` | the reviewed 20-gene set (OD-055); H1 on a real snapshot |
| SB9-11 | PARTIAL_IN_R12 | BUILT | `reach_seeds.py`, `tests/test_reach_seeds.py` | the reviewer's verdicts and signature (SB9-D2, OD-056) |
| SB9-12 | PARTIAL_IN_R12 | BUILT | `annotation.py`, `tests/test_annotation.py` | the real annotation columns and licence class (UNVERIFIED) |
| SB9-13 | PARTIAL_IN_R12 | PARTIAL | `signoff.py`, `tests/test_signoff.py` | the real sign-off and the second person's diff by people |
| SB9-14 | PARTIAL_IN_R12 | BUILT | `transcription.py`, `tests/test_transcription.py` | writing the criteria table in own words; asking the guideline's owners (SB9-D5) |
| SB9-16 | PARTIAL_IN_R12 | PARTIAL | `variant_mode.py`, `tests/test_variant_mode.py` | the SL08 session adapter (P3); the counsel record that opens variant mode (OD-014 b) |
| SB9-17 | PARTIAL_IN_R12 | PARTIAL | `wording_pack.py`, `tests/test_wording_pack.py` | the geneticist's read (OD-055) |
| SB9-18 | BUILT_IN_R12 | dropped | IMP39 report, backlog list | the owner's answers to SB3-D4 and SB9-D3 |

## Spec conflicts (file, section, both wordings)

| Where | Wording A | Wording B | Followed |
| --- | --- | --- | --- |
| task map (PLAN13) against the IMP39 report | rows SB9-07, SB9-08, SB9-18 are in this pool because "the task is excluded by the Task selection rule" | the IMP39 report lists the three as BUILT | the report and the code of IMP39: dropped as BUILT_IN_R12 |
| SB9, section 3, annotation row | "Ensembl, no restrictions (L02A-53), class A" | the platform register row L02A-53, read by hand into the fixture, gives class B | the stricter reading (theme TH09); the reading stays UNVERIFIED |
| SB9, conflicts table, fourth row | 9a uses the name `sensitivity` | the 4c shim of IMP39 still carries the field `dosage` | this package reads the field as it is and writes `sensitivity` words only (P2) |
| SB9, section 10, SB9-D2 | "the OD-056 reviewer signs 9b, the OD-055 geneticist signs 9c" | no schema names the roles | role words `expert_reviewer`, `geneticist`, `second_person` in `signoff.py`; UNVERIFIED as names |

## Integration shims

`f2b_hook.StandInGuard`, the annotation file format, `variant_mode.AssessorSession`, the replay transport of `mave`, the licence readings in fixtures, `settings.DecisionSettings`.

## Decisions for the owner

The 13 of `settings.DECISIONS` (S09-contract, OD-002, OD-013, OD-014, OD-018, OD-031, OD-055, OD-056, SB9-D1 to SB9-D5). Each is built at the spec's default option and labelled
DEFAULT_ASSUMED; one test shows that another value changes the output. Answering OD-056 and SB9-D2 first unblocks the most: until a person signs the 9b table, no cell is `reachable`.

## UNVERIFIED

Listed in the README, section UNVERIFIED. In addition: that the stand-in guard equals F2b; the hand-copied licence readings; the exact numbers of the invented example.

## Misuse table (skill udp-scope-guard-audit, step 4)

| Stage of this package | Misuse or over-trust | What the design has | What is missing | Test |
| --- | --- | --- | --- | --- |
| signoff (SB9-13) | a drill signature read as a person's sign-off | `SYNTH-` references count as draft; `partner_share` refused while the table or the criteria wait for a person | the package cannot check who typed a reference | `test_signoff.py` |
| variant_mode (SB9-16) | variant mode switched on by a setting alone | needs the choice b and a complete release record with real references; otherwise class mode, a flag and one audit event | counsel and confirming role are fields, not verified people | `test_variant_mode.py` |
| wording_pack (SB9-17) | `unreviewed` text read as approved | the read record is empty; the package has no field in which it could record an approval | the geneticist's read | `test_wording_pack.py` |
| transcription (SB9-14) | a copied passage of the published criteria | digests of 15-word runs; external views show ids only | a paraphrase check (a second person's reading) | `test_transcription.py` |
| licence_gate (SB9-03) | a value from a source with unread terms stored or sent | stricter reading wins; class C and D values are request-scoped; the egress guard sends gene and disease ids only | the terms pages themselves | `test_licence_gate.py` |
| reach (SB9-11, SB9-12) | a table of assumed rows read as a verdict | a draft caps every cell at `conditional`; no default capacity; the delivery fact is true or null | the reviewer's signature | `test_annotation.py`, `test_reach_seeds.py` |
| all | forbidden wording, design keys, nucleotide runs or numbers with units in any output | scope scan over every emitted string, every report under each decision value, the README and these notes | the production guard F2b | `test_scope_guard.py` |
