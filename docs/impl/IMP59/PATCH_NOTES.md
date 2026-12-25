# IMP59 patch notes: changes proposed to shared or other agents' files

IMP59 edits nothing outside `packages/genoarch_release_gate/` and `docs/impl/IMP59/`. These are proposals for the integration agent; none is applied.

## 1. `genoarch_qa`: default of `min_approvers`

- File: `packages/genoarch_qa/genoarch_qa/golden.py`, functions `update_refusals` and `apply_update`.
- Now: `min_approvers: int = 1`.
- SL10 section 10, D-SL10-3: "Default: owner plus second reviewer, never in the commit under test."
- Proposal: change the default to 2, or keep 1 and have every caller go through `genoarch_release_gate.approval`, which passes `GateSettings.min_approvers` (2). The second option needs no edit to another agent's files.

## 2. Root CI: no change needed

- File: `.github/workflows/ci.yml`, step "Tests (one pytest session for each package under packages/)".
- That step loops over `packages/*/`, so the new package is picked up by itself. Its `conftest.py` puts the sibling packages on the path. The CI environment needs `pydantic` and `pytest`; the property tests are skipped at collection when `hypothesis` is missing, and one test skips unless `GENOARCH_SPEC_DIR` is set.

## 3. `genoarch_interop`: abstention codes (theme TH13)

- Only if the owner picks option (b): add the picked pairings to the code-reason table of `genoarch_interop` and to the map data of `genoarch_qa`. Not drafted here, because the owner has not chosen the pairs for V01 F15.

## 4. Root `pyproject.toml`

- No change needed. The package carries its own `pyproject.toml` (name, version, dependencies, a `test` extra).
