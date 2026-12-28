# IMP45 patch notes: what the integration agent should know about shared files

IMP45 added `packages/genoarch_safety/` (Step 14, the safety and liability screen) and this file. It edited no shared file (root `pyproject.toml`,
`Makefile`, `README.md`, `.github/`, `docs/ARCHITECTURE.md`, `web/`, `core/`, `api/`, `scripts/`, root `tests/`).

## 1. CI and `make` need no change

`ci.yml` and the Makefile already run `ruff check ... packages` and one `pytest` session for each directory under `packages/`, so the new package is
picked up. It is clean at ruff 0.4.0 and 0.17.8 with the repository settings (line length 160, rules E, F, W, I, py310). The package's own tests use
`hypothesis` (already in the `dev` extra) and `jsonschema` (also there).

## 2. A copied reference script is stored with a text suffix

`packages/genoarch_safety/tests/reference/validate_examples.py.txt` is the specification folder's validator, copied byte for byte (a test pins its
SHA-256). It is stored as `.py.txt` because `ruff check packages` reads every `.py` file and the original uses a one-line style that would otherwise
fail E401, E701, E702 and E731. The test runs it as a script, which works under any file name. If the owner prefers a `.py` copy, add a per-file ignore
to the root `[tool.ruff.lint.per-file-ignores]` instead of rewriting the copy.

## 3. Proposed: DAG registry entry (backlog task B1, left open)

`genoarch_dag` declares only hard `requires` edges and has no optional inputs, so Step 14's two upstream inputs (S09 direction, S11 compounds) are
plain input fields and no registry entry was written. Once optional inputs exist, the entry would be
`stage("safety_screen", "0.1.0", requires=(), produces=("safety_flags",), determinism_class=DeterminismClass.EXACT)` around a function that builds an
`S14Input` from the run's `inputs`, calls `genoarch_safety.screen(...)` with a reader, and returns `genoarch_safety.to_stage_result(inp, result)`. The
envelope, the `stage` name `safety_screen` and the version are already fixed in `genoarch_safety.assemble`.

## 4. Proposed: one paragraph for `docs/ARCHITECTURE.md`

"Step 14 (`packages/genoarch_safety`) turns published-source records into liability flags for a target and for compounds, each with its source, evidence
level, direction of modulation and as-of date, and a typed list of what could not be checked. It returns flags, not a verdict; absence of a record is
never reported as safety. Sources are read through the `genoarch_connectors` transport (replay in tests); Step 15 renders the result with coverage
before flags."

## 5. For whoever builds the live readers

* Fixtures are generated (`genoarch_safety.fixtures.write_fixtures`), never edited by hand. Their envelope and block field names are UNVERIFIED: no
  live response was read. When a real response is read, change the adapter's parser and regenerate the fixtures; the request keys will change, and a
  test fails until the golden files are regenerated (the command is in the package README).
* The GWAS Catalog and FinnGen URLs in `sources.py` are reserved example addresses on purpose (their hosts are UNVERIFIED in the specification).
* `licence_crosscheck` reports four disagreements between S14 section 3 and the seed licence register (ClinGen, ClinicalTrials.gov, Drugs@FDA,
  FinnGen). The package follows S14; the owner decides which side moves.
