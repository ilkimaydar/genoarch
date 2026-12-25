# IMP67 patch notes: changes to shared files and to other packages (proposed, not applied)

IMP67 adds only `packages/genoarch_target_ext/` and this folder. No shared file was edited (root `pyproject.toml`, `Makefile`, `README.md`, `.github/`,
`docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/`, root `tests/`) and no other package was touched. Research use only.

## 1. CI and the Makefile need no change for the package to run

`make test` and the CI step loop over `packages/*/` and run one pytest session for each, so `packages/genoarch_target_ext` is picked up as it is. The package
needs pydantic (already in `requirements.txt`); the property test file is skipped by `conftest.py` when hypothesis is absent. The suite needs no network, no
environment variable and no browser; it ran in about 30 seconds under `nice -n 10` on this machine (Python 3.12 and 3.13). A lint step would add the package
to the ruff command (line length 160, rules E, F, W, I): `ruff check core api scripts tests packages/genoarch_target_ext` (the line to change, shown only).

## 2. Sibling code this package depends on (imports only, no copy)

`genoarch_connectors` (replay transport, fixtures, the adapter base), `genoarch_resources` (the register and licence classes), `genoarch_schema`,
`genoarch_target` (S09 engine and models), `genoarch_structure` (S10 contract, taint code). `genoarch_prov` is needed because `genoarch_target` imports it.

## 3. Open defects of sibling packages that this code works around or depends on (VER16, not fixed here)

| finding | where | what this package does | what changes when it is fixed |
| --- | --- | --- | --- |
| VER16-01, VER16-02 (no `hide_input_in_errors` in the `genoarch_target` models and in the S10 contract base) | `genoarch_target`, `genoarch_structure` | a model built from response-derived values is wrapped; a failure keeps field paths and error types only (`retrieval.py`), and a test checks that the failing value is never echoed | nothing: the wrapper stays harmless |
| VER16-05, VER16-06 (free text copied into the fixed abstention message) | `genoarch_target` messages | `ui_json.py` checks the gene symbol and disease label and, by default, replaces a failing one by its identifier (decision VER16-D2); the other two values are `quote_and_label` and `refuse_input` | the check can stay as a second line |
| VER16-16 (the abstention message says "absent" while the claims read NOT_ASSESSED_ERROR) | `genoarch_target` messages | `ui_json.py` adds a note that "absent" in the fixed message is not a finding of absence when a source could not be read | drop the note when the message follows the claims |
| VER16-19 (the stand-in lint misses common advice forms) | `genoarch_safety` | `scopeguard.py` carries its own wider sweep (Unicode folding, zero-width characters, negator binding) for this package only | none |
| VER16-20 and IFC04-TH27 (the S10 output has no `n_experimental`, `n_predicted`, `pin`) | `genoarch_structure`, `genoarch_target` (`StructureIn`) | `structure_counts` builds the counts from the retrieval result: integration shim; the pin string shape is UNVERIFIED | when `S10Output` carries the counts (TH27 option a), delete the shim and read them from the output |
| VER16-23 (path `/graphql` in S09 section 3 against `/api/v4/graphql` in S14 and S21) | S09, S14, S21 | no live path is used here | the integration step picks the path |
| VER16-D1 (a licence refusal is a `Denial` with code `licence_forbids`, SF6 section 4.1) | `genoarch_schema` | `admission.py` returns that shape | none |
| VER16-D4 and IFC04-TH09 (the register wins over the spec for a licence class) | `genoarch_resources` | `licence_wiring.py` takes the register's class by default (`licence_authority`), and a row whose terms are unread fails closed to D | the owner decision replaces the default |

## 4. Proposed changes to other packages (not made: they are other agents' files)

1. `genoarch_structure`: add the counts and the pin string to `S10Output` (TH27 option a, VER16-20), then remove `structure_counts` from this package.
2. `genoarch_connectors`: register the adapter names `sifts.best_structures`, `rcsb.entry`, `afdb.prediction` and `pharos.target_level` (integration shim here;
   every response key is this package's reading of a SYNTHETIC fixture and is UNVERIFIED against a live response).
3. `genoarch_target`: set `hide_input_in_errors` on the models (VER16-01) and give the abstention message the identifier fallback that `ui_json.py` uses.
4. `genoarch_resources`: the register rows for the sources whose terms are unread (G2P, DepMap, Pharos, probes, GTEx) stay class D or U until the owner reads
   them; this package fails closed on them and labels the reading UNVERIFIED.

## 5. Not done and why

- No `StageSpec` registration in `genoarch_dag` (the closed action list for `resolves_with` was not read, UNVERIFIED).
- No Parquet decoder: neither shared environment has a library for it, and writing one from memory is out of scope. A Parquet pin raises a typed error.
- No calibration, no model run, no download, no live request, no signature on any review. Real label files and the Pharos response were never read.
- Three spec example copies in `tests/fixtures/` keep their original SYNTHETIC headers (`_label`, or `synthetic` with `note`) so that a test can prove them
  byte-equal to the originals; this package's own example input carries the top-level `synthetic_notice` that item 7 of the R13 brief asks for.
