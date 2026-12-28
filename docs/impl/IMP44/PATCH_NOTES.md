# IMP44 proposed changes to shared files

Status: PROPOSAL. Nothing in this file has been applied; the branch `impl-imp44-2026-12-25` adds `packages/genoarch_compounds/` and this note, and changes no
existing file. The brief keeps the root `pyproject.toml`, `Makefile`, `README.md`, `.github/`, `docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/` and the
root `tests/` out of reach, so the edits an integration step would need are listed here. Research use only.

## 1. CI needs no change

The workflow already loops over `packages/*/` and runs one pytest session for each, so the new package is tested there. For lint, `ruff check` of the package passes
at 0.4.0 and at 0.17.8 with the root settings (line length 160, rules E, F, W, I); if the lint step is widened to `packages`, nothing in this package blocks it.

## 2. `genoarch_schema.AbstentionReason` lacks `licence_forbids`

S11 section 5 and SB10 section 5 give `NOT_ASSESSED_LICENCE` the A10 reason `licence_forbids`; the enum in `genoarch_schema` has seven values and not this one. This package keeps
the spec value in its own models (`vocab.A10_REASONS`) and a test (`test_the_licence_forbids_reason_is_not_in_the_schema_package_enum_and_is_reported_as_a_spec_conflict`)
records the gap; that test is meant to be inverted once the enum has the value. Proposed: add `licence_forbids` to the enum, or decide that the stage maps it to another reason.

## 3. A10 stage registry (owner sign-off, S11 backlog B1 and SB10-01)

Register the two stage names used in provenance events here (`compound_retrieval`, `treatment_reports`; both UNVERIFIED as names) and drop the `ctgov` resource from the
S11 entry, as S11 B1 asks. The static test `test_the_library_source_builds_no_clinicaltrials_gov_request` already shows that this package builds no such call.

## 4. Integration shims to replace

`S09Output` (Step 9 has no package), the row models for the ChEMBL, BindingDB, PubChem and Drugs@FDA clients, and `LiteratureRecord` (the shared literature client of SB3)
are local models; see the README table "Integration shims". When those packages exist, import their models instead and keep the field names tested here.
