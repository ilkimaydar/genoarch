# IMP106 patch notes: proposals that touch files this wave may not edit (created 2026-12-25)

Nothing below is applied. This wave changed only `test_pins_r15_*.py` files, three existing test files of genoarch_models and genoarch_resources, and this folder.

## 1. NEW15-IMP106-01 (P3, found while pinning, not fixed here): `re.match` with a pattern that ends in `$` accepts one trailing newline

Python's `re.match(r"^...$", "ab\n")` matches, so a value with a trailing newline passes at the sites below, while the same constant used as a pydantic `pattern`
refuses it (the pydantic check is anchored at the very end). The messages at these sites say "plain label", "plain lower-case label" and "named by an upper-case
gene symbol and nothing else", so the newline contradicts the code's own wording. Probe on the unchanged source (a trailing newline): the AlphaMissense
`class_label`, the AlphaGenome track `output_type`, a CellGemma drug name, a knockdown name and a ranked gene token are accepted; a CellGemma control gene
symbol with the same newline is refused; `_safe_id` in the gate returns an id with a trailing newline. Proposed change, one word per line, for the owner of the
source files (the pin tests do not assert the newline either way):

```
packages/genoarch_models/genoarch_models/adapters/alphagenome.py   line 112  re.match(OUTPUT_TYPE, kind)        -> re.fullmatch(OUTPUT_TYPE, kind)
packages/genoarch_models/genoarch_models/adapters/alphamissense.py line 133  re.match(CLASS_LABEL, label)      -> re.fullmatch(CLASS_LABEL, label)
packages/genoarch_models/genoarch_models/adapters/cellgemma.py     line 60   re.match(CHEMBL_ID, self.name)    -> re.fullmatch(CHEMBL_ID, self.name)
packages/genoarch_models/genoarch_models/adapters/cellgemma.py     line 62   re.match(GENE_SYMBOL, self.name)  -> re.fullmatch(GENE_SYMBOL, self.name)
packages/genoarch_models/genoarch_models/adapters/cellgemma.py     line 187  re.match(GENE_SYMBOL, text)       -> re.fullmatch(GENE_SYMBOL, text)
packages/genoarch_models/genoarch_models/gate.py                   lines 180 and 284  _TOKEN.match(x)          -> _TOKEN.fullmatch(x)
```

Each would need one refusal test with a trailing newline in the same change.

## 2. VER26-011 and the totals file

The clean-runner counts differ from the machine counts because three groups of tests read files outside the repository. They now take the plan folder from the
environment variable `GENOARCH_PLAN_DIR` and skip with one sentence when it is unset. For genoarch_resources the variable names the plan folder itself (the
one that holds `licences/` and `datasets/`). For genoarch_models it names a folder called `plan`, and the evidence file names (`plan/...`, `vault/...`) are
read relative to its parent. The comparison with the resources package's `enums.py` (genoarch_models `tests/test_vocab.py`) no longer needs a variable: that
file ships in this repository, so the test reads the sibling package by a path relative to the test file and runs on every checkout (it is byte-identical to the
file the test read before). Proposed lines for the next totals file: the counts of `PINS.md` ("Skip behaviour after VER26-011"). Proposed line for CONTRIBUTING.md
(a shared file, not edited here): "GENOARCH_PLAN_DIR names the plan folder for the register checks of genoarch_resources and the evidence-file check of
genoarch_models; unset, those tests skip with a sentence."

## 3. U212 (EDIT_ELSEWHERE, not taken)

The unit asks to register the S21 sources in the resource register and import them back into the landscape package. INT12A has finished and skipped it as larger
than a fix. A register entry carries licence letters, which are DEFAULT_ASSUMED and never changed in this wave, and the import is a change in a second package,
so no test of these two packages can pin or replace it. Closed NOT_DONE.

## 4. READMEs

Not touched (INT12B owns them). The counts in `PINS.md` are the ones to use if a README quotes test counts.
