# IMP54: the S19 pool tasks and what became of each

Spec: `S19 - Case intake and completeness triage.md`, section 10 (hours are the spec's own estimates). The pool is the 11 tasks of the R13-05 brief: 93 h
in all, 38 h ungated (tasks 5, 6, 10, 14), 55 h flagged OWNER and 5 h flagged LICENCE (task 8). The first column says whether the work was already on the
branch (R12) or is new in this package.

| Task | h | Flag | Status | Where | What is left |
|---|---|---|---|---|---|
| 1 Models and schemas | 8 | OWNER D-S19-1 | BUILT_IN_R12 (dropped) | `genoarch_schema` | the name `S19Output` against `TriageResult` is a spec conflict for the spec owner |
| 2 Code systems, gene allow-list | 10 | OWNER D-S19-4 | PARTIAL, new: `UDPINT` and the allow-list guard, DEFAULT_ASSUMED D-S19-4 | `udpint`, `allowlist`, `data/udpint.json` | the OLS search (live service, not run), the HGNC list (not read), OBI identifiers (spec names classes only) |
| 3 Rule engine | 12 | OWNER D-S19-6 | BUILT_IN_R12 (dropped) | `genoarch_intake` | thresholds still need the clinician review of D-S19-6 |
| 4 Ledger and restart | 8 | OWNER D-S19-6 | PARTIAL_IN_R12 | `genoarch_intake.ledger` | technology-era boundary years: NOT BUILT, UNVERIFIED; the era outcome stays NOT_COMPUTED |
| 5 Prior-variant flags, c.-to-g. contract | 8 | none | PARTIAL_IN_R12, completed by the mapper (new) | `mapper` | the contract with a real F5 transcript snapshot; agreement with S04 and F4 normalisation is UNVERIFIED |
| 6 Age-to-onset helper | 6 | none | BUILT_IN_R12 (dropped) | `genoarch_intake.onset` | the scan of the 2,759 age onsets needs a local Phenopacket Store |
| 8 Validator job in CI | 5 | LICENCE D-S19-5 | PARTIAL, new: job plan and runner contract, DEFAULT_ASSUMED D-S19-5 | `ci_job`, `PATCH_NOTES.md` item 3 | the workflow file, the tool's command line and exit codes (UNVERIFIED), the exporter of task 7 |
| 9 L4 adapter | 8 | OWNER: edits S05 | BUILT, new, under the default TH21; `S19NextEvidence` is a shim | `l4` | the S05 edit (`PATCH_NOTES.md` item 2) |
| 10 Consumer adapters | 16 | none | BUILT, new; `SB1ThinTest` and `S04PriorReport` are shims | `s01`, `s02`, `s03`, `s04`, `s08` | class-word mapping to S04 and coverage-to-SB1 kind table (neither spec writes them) |
| 11 Tracker and spec edits | 4 | OWNER D-S19-7 | PARTIAL: proposed text only | `SPEC_EDITS_PROPOSED.md`, tracker rows in the report folder | a person applies them; no tracker or spec file was written |
| 14 Generator and golden files | 8 | none | BUILT_IN_R12 (dropped) | `genoarch_intake.synth` | this package adds one golden assessment (`examples/`) |

Tasks 7, 12, 13, 15, 16 and 17 are outside this pool.
