# IMP104 patch notes: proposed text for files outside IMP104 (not applied)

IMP104 is a test-only wave. It adds new test files named `test_pins_r15_*.py` under `packages/genoarch_intake/tests/` and
`packages/genoarch_phenotyping/tests/`, and this folder. No source file, no README and no shared file was edited.

Three rows of the R15-04 pool (row class EDIT_ELSEWHERE) are digest units whose edit lies in a shared file or in a specification text. The applier INT12A
had finished (its done file exists) when IMP104 read its two tables; none of the three ids (U249, U250, U317) appears in `INT12A_applied.tsv` or in
`INT12A_skipped.tsv`, so no earlier agent has taken them. The two diffs below were checked with `git apply --check` against the IMP104 tip and were not applied.
They are proposals for the agent that owns the shared files (INT12B for the package README table; the integration agent for the architecture table).

## 1. U249: `README.md`, package table, after the `genoarch_phenotyping` row

The package `packages/genoarch_phenotyping_ext` exists on this branch, and a text search of `README.md` and `docs/ARCHITECTURE.md` finds no mention of it. The
row text is the one IMP53 proposed in its own patch notes; IMP104 did not re-read the package to check the sentence.

```diff
--- a/README.md
+++ b/README.md
@@ -271,6 +271,7 @@
 | --- | --- |
 | `packages/genoarch_schema` | typed case, completeness-triage, stage-result and abstention records as pydantic models, JSON Schema files, canonical JSON and hashing, a Phenopacket converter for the Step 1 subset |
 | `packages/genoarch_phenotyping` | Step 1, deterministic parts: a lexical text-to-HPO proposer, id normalisation, and a specificity gate that proceeds or abstains |
+| `packages/genoarch_phenotyping_ext` | Step 1 leftovers around that package: the provenance stamp, typed-term input and its confidence tables, seeded marginalisation over uncertain terms, the selection export for the risk ledger and next-evidence lists, an as-of evaluation harness and an abstention-by-depth report (research use only) |
 | `packages/genoarch_dag` | stage registry, planner and in-process runner with the stage state machine, and replay of a run record |
 | `packages/genoarch_prov` | append-only hash-chained provenance log and a run-crate exporter with its validator |
 | `packages/genoarch_resources` | resource register read from the licence registers, licence classes (unknown fails closed), version pins and a verifying cache; generates `docs/LICENCE_REGISTER.md` |
```

## 2. U250: `docs/ARCHITECTURE.md`, package table, after the `genoarch_phenotyping/` row

Same package, same source of the wording (IMP53). The module names in the row come from IMP53's text and were not re-checked by IMP104.

```diff
--- a/docs/ARCHITECTURE.md
+++ b/docs/ARCHITECTURE.md
@@ -25,6 +25,7 @@
 | `scripts/` | Index build, calibration and evaluation, parity check, static build, data download, literature validation and builders, README status tables |
 | `packages/genoarch_schema/` | Shared typed contracts: CaseSpec v2, CaseIntake and S19 triage, governance record, stage and run records, canonical JSON, Phenopacket subset, JSON Schemas; pydantic only (IMP01) |
 | `packages/genoarch_phenotyping/` | Step 1 deterministic parts: 1a lexical text-to-HPO proposer, 1b normalisation, 1d specificity gate, with typed outputs and JSON Schemas; reads `core/` and `genoarch_schema` (IMP05) |
+| `packages/genoarch_phenotyping_ext/` | Step 1 leftovers (S01-03, 05, 12, 14, 15, 17): provenance stamp, typed-term input, seeded marginalisation (`s1c`), L1 ledger row and L4 next-evidence export, as-of evaluation harness, abstention by depth; composes `genoarch_phenotyping`, `genoarch_prov`, `genoarch_dag`, `genoarch_resources` and `genoarch_reconcile` by import |
 | `packages/genoarch_dag/`, `packages/genoarch_prov/` | Stage registry, planner, in-process runner, credit ledger, gate contract and replay; hash-chained provenance log and run crate; standard library only (IMP02) |
 | `packages/genoarch_resources/` | Resource register (L02A, L02B and dataset-register TSV files), licence classes and conflict rules, version pins, content-addressed cache client with an injected fetcher, generator and guard for `docs/LICENCE_REGISTER.md`; no network unless `GENOARCH_ALLOW_NETWORK=1` (IMP03) |
 | `packages/genoarch_connectors/` | Source adapters (Europe PMC, NCBI, Ensembl, UniProt, Open Targets, ChEMBL, Monarch, AlphaFold Server preparer) behind an injected transport; replay of recorded or synthetic fixtures in tests; the live transport refuses without `GENOARCH_ALLOW_NETWORK=1` (IMP04) |
```

## 3. U317: S19 specification text (words only, UNVERIFIED)

IMP60 proposed this wording for the S19 text in its own patch notes (section on `genoarch_intake` and S19, conflicts SB1-C3 and SB1-C6): unknown coverage
becomes the SB1 state COVERAGE_UNKNOWN, with the test named, and not an S02 abstention; and an S19 request code of the form `ASK_COVERAGE:Txx` suppresses the
request that SB1 would otherwise make itself. There is no file for this in the repository: the specification folder lies outside it and IMP104 did not read the
S19 text, so whether the sentence agrees with S19 is UNVERIFIED. No code change goes with it; IMP60 states that `feeds_s02_from_ledger` already reproduces the
lists that the schema package builds, and IMP104 did not re-check that statement.

## 4. Other shared files

None. The new test files sit in the existing test directories of the two packages and are collected by the package test sessions. They need no change to the root
`pyproject.toml`, the `Makefile` or the workflow files.
