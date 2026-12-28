# IMP72 patch notes (proposed changes to shared files; none applied)

Created 2026-12-25. Research use only. Status: edited, unverified (author-run tests only; no second-agent check).

This branch touches only `packages/genoarch_dossier_blocks_ext/**`, `docs/impl/IMP72/**` and one vault note. The changes below are for the integration agent.

## 1. Proposed edits to shared files

| File | Proposed change | Why |
|---|---|---|
| `docs/ARCHITECTURE.md` (if present) | add one row for `genoarch_dossier_blocks_ext`: depends on `genoarch_translation`, `genoarch_connectors`, `genoarch_schema`, `genoarch_prov`; no other package depends on it | the package is new |
| root test configuration | add `packages/genoarch_dossier_blocks_ext` to the list of package test folders, if the list is explicit | its conftest puts the sibling packages on the path |
| `genoarch_translation.lint` | when SG-1 (V04) exists, pass it to `LintGate(shared=...)`; until then keep the stand-in plus the extension rules of `lint_gate.EXT_RULES` | the stand-in alone missed 8 of 31 blind positives (see the report) |

## 2. Dependencies on the VER14 fixes (patches NOT applied here)

The review VER14 (`VER14_report.md`, 30 findings) is final. Fixes sit on `rev-ver14-imp42` and in patch files in the review folder. This base clone has none of them. Apply them first, then re-run this package's suite.

| Finding | What it concerns | Effect on this package |
|---|---|---|
| F17 | the IMP41 core refuses all six IMP42 blocks | `genoarch_dossier_blocks_ext` builds the blocks through the sibling builders, so it is not affected; an integrated dossier run is |
| F14 | two lint shims disagree | `LintGate` composes the IMP41 stand-in; when the shims are merged, re-run `tests/test_ext_lint_gate.py` (the blind-recall counts may move) |
| F18 | pin shapes differ between S17 and S15 | the example inputs use the S15 pin shape (`pins` mapping to integers); a shape change needs the example data and golden files rebuilt |
| F01, F02 | raise and lint gaps in IMP42 (fixed on `rev-ver14-imp42`) | none here; IMP42 blocks are not rebuilt |
| F06 | staleness boundary untested in IMP41 | covered here by `test_ext_grants_resources.py` (forecast boundary, 365 and 366 days) and by checks D08 and F07 (89, 90, 91 days) |
| F20 | `MAX_PAGE_SIZE` 1000 and `STALE_FORECAST_DAYS` 365 untested | covered here at the guard (1000 accepted, 1001 refused) and at the forecast boundary |
| F12 | lint misses imperatives | the extension rules in `lint_gate.py` add treat, refer, administer, give-to and order-a-test families; they are this package's picks (UNVERIFIED wording) |
| F19 | README command needs PYTHONPATH | this README states the path list and a test runs the command |
| F21, F23, F27, F28 | key collisions, free-string case id, missing markers, unknown key echoed | not changed here; the case id of the example is a synthetic string |

## 3. Identifier decisions to confirm (IFC04 themes, option (a) assumed)

TH08 and TH09 (register wins, an unknown licence class fails closed), TH10 (pin shape), TH12 (abstention shape and resolves_with tokens), TH30 (one change set widens the fixed-id and resolves_with lists). This package follows the sibling package's current shapes.

## 4. Notes added by the replacement agent (no change proposed to another package)

- `genoarch_connectors.transports` imports `urllib.request`, `urllib.error` and `http.client` at import. Importing `genoarch_dossier_blocks_ext` therefore
  loads them through the sibling; the package itself imports no network library (an AST scan holds this) and its clients have no default transport. The
  import test in `tests/test_ext_hygiene.py` uses the sibling packages as its baseline (a fresh-interpreter comparison before and after the import).
- `genoarch_translation` (IMP41) holds the code and tests for SB12-14 (`build_s15d`, `compare_threshold`, `summarise_criteria`), SB12-20 (`AssayTable`,
  `TableBasis`, closed vocabularies), SB12-21 (`build_s15g` with the Alliance models) and SB12-22 (`issue_plan`, `handoff_block`, `route_person_question`);
  they are BUILT_IN_R12 and are not rebuilt here (read from `genoarch_translation/builders.py` and `tests/test_builders.py` in this session).
- The README example command needs `python -m` without `-I`: isolated mode ignores `PYTHONPATH`, which the command uses for the sibling packages.
