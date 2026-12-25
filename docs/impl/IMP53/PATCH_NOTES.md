# IMP53 patch notes: changes to shared files (proposed, not applied)

IMP53 adds only `packages/genoarch_phenotyping_ext/` and this folder. No shared file was edited. Only the two documentation rows below are proposed; an
integration agent applies them if the owner wants the package listed. Nothing here needs a change to `.github/workflows/ci.yml`, `Makefile` or
`pyproject.toml`.

## 1. CI and Makefile: no change

`ci.yml` and the `Makefile` already run `ruff check core api scripts tests packages` and one pytest session for every directory under `packages/`
(`for pkg in packages/*/`), so the new package is linted and tested without an edit. The package tests need no network and no environment variable.
`hypothesis` is already in `requirements-dev.txt`; without it the property test file is skipped by the package `conftest.py`. One test compares the
package's copy of the S01 worked example with the specification and runs only when `GENOARCH_SPEC_DIR` names the specification folder (it is skipped
unless the variable is set).

The package `pyproject.toml` holds the name, the version, the Python floor and the two runtime dependencies, with no tool configuration (the ruff and
pytest settings stay in the root file). The repository's `[tool.setuptools.packages.find]` looks in `core` and `api`, so the package is imported
through its own `conftest.py` path setup, as the sibling packages are.

## 2. `README.md` (package table, after the `genoarch_phenotyping` row)

```diff
 | `packages/genoarch_phenotyping` | Step 1, deterministic parts: a lexical text-to-HPO proposer, id normalisation, and a specificity gate that proceeds or abstains |
+| `packages/genoarch_phenotyping_ext` | Step 1 leftovers around that package: the provenance stamp, typed-term input and its confidence tables, seeded marginalisation over uncertain terms, the selection export for the risk ledger and next-evidence lists, an as-of evaluation harness and an abstention-by-depth report (research use only) |
```

## 3. `docs/ARCHITECTURE.md` (package table, after the `genoarch_phenotyping/` row)

```diff
 | `packages/genoarch_phenotyping/` | Step 1 deterministic parts: 1a lexical text-to-HPO proposer, 1b normalisation, 1d specificity gate, ... |
+| `packages/genoarch_phenotyping_ext/` | Step 1 leftovers (S01-03, 05, 12, 14, 15, 17): provenance stamp, typed-term input, seeded marginalisation (`s1c`), L1 ledger row and L4 next-evidence export, as-of evaluation harness, abstention by depth; composes `genoarch_phenotyping`, `genoarch_prov`, `genoarch_dag`, `genoarch_resources` and `genoarch_reconcile` by import |
```

## 4. For the integration agent

* The L1 ledger row is a dict with the shape of S02 section 2, not a call into an allocator, because none exists (audit finding V01 F25). When the
  allocator lands, `export.risk_ledger_row` is the one function to point at it.
* The package imports `genoarch_reconcile` (S05) for the next-evidence type and the S01 adapter. If the reconcile package changes the `NextEvidence`
  fields, `export.next_evidence_items` and its test change with it.
* The as-of harness takes its per-release runners and overlap probe as arguments. Real numbers wait for S01-02 (per-release indexes) and S01-13.
