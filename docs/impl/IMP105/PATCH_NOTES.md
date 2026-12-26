# IMP105 patch notes (R15 tranche A, genoarch_interop and genoarch_connectors)

Status: edited, unverified (author-run tests only; no second-agent check). Research use only. This wave adds tests; it changes no source file, no golden file and
no README, so there is no proposed diff to a shared file or to another package.

## What the wave added

Seven new test files in `packages/genoarch_interop/tests/` (51 tests) and three in `packages/genoarch_connectors/tests/` (15 tests), all named `test_pins_r15_*.py`.
Each pin was proved the same way: the new test passes on the unchanged source, a one-value change (a flip) of the constant makes it fail, and the source was
restored and checked clean with `git status --short`. `IMP105_closures.tsv` in this folder holds one row per pool row with the commit, the test name and the proof line.

## For the integration agent

1. Test totals rise by more than the number of new tests: the hygiene tests of both packages run once per test file, so ten new files add ten tests
   (interop 1059 to 1117 passed with 51 new tests plus 7 hygiene cases; connectors 938 to 956 with 15 new tests plus 3).
2. No value, threshold, refusal word or golden file changed. Rows with a pin that only copies the current value say so in the test docstring:
   the three fixed texts of the AlphaFold Server preparer (`test_pins_r15_alphafold_server.py`) and the 24 CHM13 lengths (`test_pins_r15_contigs.py`).
   A deliberate wording change of those texts, or a corrected CHM13 length, needs the matching test line changed by the owner; it is not a bug. The fourth
   step of the AlphaFold Server preparer and its class D banner follow the open owner row OWN05-114 (OD-022, accept user-supplied AlphaFold Server outputs
   at all; default taken: refuse): an answer to that row changes the source text and the matching lines of `test_pins_r15_alphafold_server.py` together.
3. The CHM13 accessions and lengths of `UNSUPPORTED_TABLE` are pinned as they stand. The module docstring states the accession range and the length of
   chromosome 1; the other lengths were not re-checked in this wave (no network): UNVERIFIED.
4. Nothing here touches `genoarch_interop_ext` or any file that INT12A applied (`INT12A_applied.tsv` lists no unit of these two packages).

## Possibly dead constants (no use anywhere in the repository)

`DEFAULT_ENGINE_MODE` and `DEFAULT_UNIVERSE` in `phenopacket_out.py` (rows PIN15-interop-005 and -006): `git grep` over the whole tree finds each name only at its
definition line, neither is in `__all__`, and the exporter reads `case.engine_mode` and `case.universe` instead. A flip has no effect on any output, so this wave wrote
no behaviour pin. Whether to use or remove them is an owner or steward decision.

Added in round 17 (VER29E-005): `test_pins_r15_phenopacket_out_defaults.py` ties each constant to the default of `CaseSpec` in genoarch_schema (`engine_mode` is
`blended`, `universe` is DECIPHER, OMIM, ORPHA), the way IMP107 tied five unused constants of the qa package to their models. A flip of either side fails the tie; the
constants themselves stay unused. The two constants are not used anywhere else in the repository, and deleting them (with their tie pin) is an owner or
integration choice that this change does not make.

## Observations that are not findings

- `PEDIGREE_CODES["E_PEDIGREE"]` lists four causes in its text; `build_pedigree` also raises that code for a person who is their own parent and for one person named
  as both father and mother. The text is not wrong, only not complete; `test_pins_r15_pedigree.py` pins the table against every refusal reason.
- The stand-ins `REPORT_CASE_ID` and `REPORT_YEAR` of report mode leave no trace in any output (the report holds `spec_hash: None`); only an invalid stand-in is noticed,
  by `test_canary.py::test_no_seed_survives_into_a_refusal_or_a_report_mode_result[phenopacket]`. Rows PIN15-interop-015 and -016 are closed NOT_DONE for that reason.

## Method note for later flip waves

A flip that keeps the file size (200 to 201, 1000 to 1001) and is undone in the same second as it was compiled can leave a stale bytecode file that Python accepts
(it checks the source time in whole seconds and the size). One full-suite run of this wave failed on `MAX_IDS` that way after the source was restored. All
final runs and the second proof pass used `python -B` with `PYTHONDONTWRITEBYTECODE=1` after the `__pycache__` folders were removed.

## Not done in this wave

Rows with a reason are in `IMP105_closures.tsv`. Owner row U297 (register row OWN05-081) was not touched. Digest unit U656 is already on the base tip.
