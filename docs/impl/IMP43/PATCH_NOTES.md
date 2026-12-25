# IMP43 patch notes: changes to shared files (proposed, not applied)

IMP43 adds only `packages/genoarch_structure/` and this note. No shared file was edited (root `pyproject.toml`, `Makefile`, `README.md`, `.github/`,
`docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/`, root `tests/`). The viewer page `web/` (structview) was not touched.

## 1. CI and the Makefile need no change for the package to run

`make test` and the CI step both loop over `packages/*/` and run one pytest session for each, so `packages/genoarch_structure` is picked up as it is. The
package needs pydantic (already in `requirements.txt`) and, for the optional test files, hypothesis and jsonschema (see the note in
`docs/impl/IMP01/PATCH_NOTES.md`, section 1; without hypothesis `conftest.py` skips the property file by itself, without jsonschema the schema tests skip).
A lint step would add the package to the ruff command: `ruff check core api scripts tests packages/genoarch_schema packages/genoarch_structure`
(shown here only as the line to change; line length 160, rules E, F, W, I).

## 2. Move the S10 contract into `genoarch_schema` (backlog task 1, 4 hours in the spec)

The spec asks for `s10_contract.py` to live in the shared schema package with CI checks. `genoarch_structure/contract.py` holds the classes field for
field (a test compares the class and field names with the spec's own file and validates the spec's fixtures against the spec's two JSON Schemas).
Proposed change: add `packages/genoarch_schema/genoarch_schema/s10.py` with the contents of `contract.py` (it imports only pydantic and has no import of
this package), export the names from `genoarch_schema/__init__.py`, and make `genoarch_structure/contract.py` a re-export. Not done here because it edits
another agent's package.

## 3. Register the two stages in `genoarch_dag` (not done)

A10 splits Step 10 into `structure_resolve`, `structure_predict` and `site_detect`. `genoarch_structure.to_stage_results(result, inp, pins)` returns the
first and the last as `StageResult` or `Denial`. A `StageSpec` registration (versions, determinism class, inputs, cost) was not written: the
`resolves_with` actions used here are the six next-evidence kinds (the closed action list of V04 SG-7 was not read, UNVERIFIED), and `structure_predict`
is not built (backlog task 11). The integration agent should map the two names and the tokens before registering.

## 4. Downstream consumers (S11, S12)

`genoarch_structure.consumer_denial(provenance.use_restrictions, step)` returns the `licence_forbids` denial for a tainted structure. The step names it
knows (`docking`, `screening`, `s11_retrieval`, `s12_screening`, `healthcare_decision`) are this package's own (integration shim); the real consumers
should call it with their own step ids and the table in `config.TAINT_FORBIDS` should be aligned with them. Class D must also be refused by any cache:
`may_persist("D")` is false.

## 5. Governance and privacy hooks (not done)

Step 10 makes no call here, so no egress check was needed. A live retrieval client (backlog task 2) would send only reference accessions, and must go
through the governance gate before any request; user sequences stay out until the owner decides D9.
