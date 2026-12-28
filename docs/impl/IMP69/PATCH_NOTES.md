# IMP69 proposed changes to shared files and neighbour packages

Status: PROPOSAL. Nothing in this file has been applied. The branch `impl-imp69-2026-12-25` adds `packages/genoarch_compounds_ext/` and `docs/impl/IMP69/` and changes no existing
file. The brief keeps the root `pyproject.toml`, `Makefile`, `README.md`, `.github/`, `docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/` and the root `tests/` out of reach,
and it keeps the sibling packages untouched, so every edit that an integration step would need is listed here. Research use only; every example is SYNTHETIC.

## 1. CI needs no change

`.github/workflows/ci.yml` lints `packages` and runs one pytest session for each folder under `packages/`, so the new package is linted and tested there. The goldens of the worked
example are checked by a package test (`test_examples_goldens_are_byte_stable`), so no extra step is needed. The package suite needs no network, no browser, no GPU and no environment variable.

## 2. Where this package depends on an open defect of a package it builds on (VER16, report and findings table of the second-agent review; not applied here)

| Finding | Defect in the base package (IMP44, `genoarch_compounds`) | What this package does meanwhile | Change when the fix lands |
|---|---|---|---|
| VER16-03 | a lane error beside other rows loses the `NOT_ASSESSED_ERROR` negative in `assemble.py` | `licence.typed_negatives` adds one `NOT_ASSESSED_ERROR` negative per errored lane (tested) | none; the two builders then agree |
| VER16-07 | `NOT_ASSESSED_LICENCE` carries the A10 word `licence_forbids`, which is not a `genoarch_schema.AbstentionReason` | `licence.licence_denial` builds a `genoarch_schema.runs.Denial(code="licence_forbids")`; the spec word stays as data in `vocab.A10_REASON_12` | none if the proposal to extend the enum is withdrawn; otherwise drop the Denial path |
| VER16-08 | the `S09Output` shim rejects a real IMP39 output (extra fields) | `admission.RunState` ignores unknown fields | import the real model once both sides agree on one shape (TH06, TH15) |
| VER16-10 | no `hide_input_in_errors` on the IMP44 models | every model of this package sets it | none |
| VER16-17 | `DrugsFdaRecord.licence_class` defaults to `A`; the register says `B` | no default exists here: `licence.licence_ledger` reads the class from the register, and a missing or unresolved row reads `U` and fails closed | none |
| VER16-21 | the IMP44 compound reference and the IMP45 `CompoundRef` differ | `spine.to_s14_compound` is a local adapter (integration shim) | replace by the shared shape once the owner or the interface step picks one |

## 3. A10 stage registry (S11 B1, SB10-01, SB10-D8, OD-044; owner sign-off)

`registry.a10_stage_entries()` returns four data rows with status `PROPOSED`: the S11 stage without its `ctgov` resource, and the three SB10 stages (`treatment_reports`, `compound_profile`,
`compound_exposure`) with tier, resources, cost sentence and the decision id. The shared A10 registry file is not edited. Two open points for the owner: the S11 stage is named
`repurposing_hypotheses` in A10 and `compound_retrieval` in the IMP44 events (the rows use A10's name; DEFAULT_ASSUMED under SB10-D8), and the price sentences are the spec's own wording, UNVERIFIED as prices.

## 4. Shared output-class lint (SB10-04, SL10)

`guard` is a stand-in with a small pattern list and 37 known-bad fixtures (spec section 8, G01 and G02); it is not the shared lint module. When that module exists, call it from
`guard.validate_output` and keep the fixtures as its regression set. Release candidate rows of the gate table stay `NOT_RUN` until the owner records SG-1 to SG-5 as passed (SB10 section 8).

## 5. Neighbour edits named by SB10-20 (not applied; they touch specs or packages outside this brief)

| Neighbour | Edit proposed by SB10 (section "Conflicts with neighbouring specifications") | State here |
|---|---|---|
| S15 and SB12 | S15's runner may add the opaque trial ids of 11e to its snapshot ids; a `sub_blocks` slot for the 12b and 14a outputs | S15 has no package; the sidecar table (`sidecar.sidecar_table`) is the hand-off, shape UNVERIFIED |
| S14 | an optional `exposure` block and the coverage sources; 14a reads S14's join | `exposure.build_14a` emits the block; S14 is not edited |
| S21 B5 | note that the disease-level statement `NO_THERAPY_FOUND_IN_SCOPE` and the report-level 11e statement differ | text only, no code |
| DG16 and SL11 | tutorial pages for steps 9, 11, 12b and 14a take their sentences from the fixed strings | `registry.TEMPLATES` and `registry.registry_digest` are the source; the pages are not built |
| Register rows 11e, 12a, 12b, 14a | the "Register changes proposed" table of SB10 | not applied; the tracker is written by tracker agents only |
| `genoarch_compounds` | `run_s11` could read `licence.licence_ledger` instead of its local class letters (S11 B13) | not edited (no change to another package) |

## 6. Decisions the owner still holds

Every row of the DEFAULT_ASSUMED table in the package README (S11-D1, OD-017, OD-023, OD-016, OD-056, SB10-D1 to D11) is built under the spec default and nothing is decided for the owner.
The conflict between the MAD threshold of the spec text (two documents) and of the reference outputs (three) is kept as a parameter (README, "Spec conflicts").
