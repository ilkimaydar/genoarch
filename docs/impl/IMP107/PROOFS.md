# IMP107 proof notes (R15-07)

All runs: Python 3.12, from the root of the clone, `-p no:cacheprovider`, with `GENOARCH_SPEC_DIR` unset unless a line says otherwise.
A flip is one exact text replacement listed in `flips.json`; `flips.py apply <ids>` makes it and `flips.py restore` runs `git checkout` on the files.
After every run `git status --short` showed no modified source file.

## Baseline (before the first flip)

* genoarch_dossier: 677 passed in 12.33s.
* genoarch_qa: 720 passed, 13 skipped in 13.75s.

## Screening (`-x -q`, whole package suite)

| Run | Flips | Last line printed |
| --- | --- | --- |
| dossier group of 8 | F002m F009 F010 F011 F012 F013 F019 F023m | 677 passed in 7.30s |
| dossier single | F001m | 677 passed in 9.16s |
| dossier single | F003 F004 F005 F006 F007 F008 F014 F015 F016 F017 F018 F020 F021 F022 (one run each) | each stopped at its first failure, named in the closure table |
| qa group of 8 | F024m F025m F031 F032 F033 F034 F035 F038 | red (golden file abstention_messages.txt); split below |
| qa single | F025m | 726 passed, 13 skipped in 17.91s |
| qa pair | F024m F038 | 726 passed, 13 skipped in 16.60s |
| qa group of 7 | F026 F027 F028 F029 F030 F036 F037 | 726 passed, 13 skipped in 18.09s |
| qa single | F031, F032, F033, F034, F035 | each stopped at its first failure, named in the closure table |

The qa counts are 726 passed because the screening ran after the VER26-002 commit added 6 tests.

## Proof that the new tests fail under the flips (`-q`, the new test file only, bytecode cache emptied, no bytecode written)

| New test file | Flips | Last line printed |
| --- | --- | --- |
| test_pins_r15_model.py | F001m F002m | 12 failed in 0.30s |
| test_pins_r15_model.py | F001p F002p | 12 failed in 0.21s |
| test_pins_r15_vocab.py (dossier) | F009 F010 F011 F012 F013 | 6 failed, 33 passed in 0.40s |
| test_pins_r15_pii.py | F019 | 2 failed, 38 passed in 0.13s |
| test_pins_r15_wording.py (dossier) | F023m | 1 failed, 1 passed in 0.09s |
| test_pins_r15_wording.py (dossier) | F023p | 1 failed, 1 passed in 0.07s |
| test_pins_r15_paths.py | F024m | 2 failed in 0.26s |
| test_pins_r15_paths.py | F024p | 2 failed in 0.28s |
| test_pins_r15_wording.py (qa) | F025m | 2 failed in 0.23s |
| test_pins_r15_wording.py (qa) | F025p | 2 failed in 0.25s |
| test_pins_r15_t1.py | F036 F037 F038 | 3 failed in 0.86s |
| test_pins_r15_vocab.py (qa) | F026 F027 F028 F029 F030 | 5 failed in 0.22s |

Each flip of a group made its own test fail (one failing test name per flip, listed in the commit messages).

## VER26-002 (genoarch_qa), runs with the variable on the command line only

| State of `GENOARCH_SPEC_DIR` | Before the change | After the change |
| --- | --- | --- |
| names an empty folder (13 gated tests, selected with -k) | 12 failed, 2 passed in 0.59s (selected set of 14) | 1 passed, 13 skipped in 0.53s; each skip says the folder lacks SL10_examples and names the stages folder |
| unset | 13 skipped, one short sentence with no folder | 726 passed, 13 skipped in 18.43s; each skip names the stages folder |
| names the real stages folder | 733 passed (VER26 V7-03, not rerun here) | 739 passed in 21.98s, 0 skipped |

The three runs above were made at the VER26-002 commit; after the last commit the real-folder run prints `751 passed in 22.30s` (the later pin files add 12 cases)
and the unset run prints `738 passed, 13 skipped`.

genoarch_dossier has no spec-gated test: a scan of its source, tests and conftest finds no `GENOARCH_SPEC_DIR`, no skip on a path and no environment gate other
than `GENOARCH_ALLOW_NETWORK`; its suite prints no skip.

## A stale-bytecode catch (for whoever repeats the runs)

The first run of the final suites showed one failure in genoarch_dossier on Python 3.12 only (the excerpt-width test). Cause: the flip EXCERPT_CONTEXT 24 to 25 keeps
the file size, and a restore within the same second as the flip left the flipped bytecode in the cache, which Python then trusted. `flips.py` now deletes the cached
bytecode of each touched file on `apply` and on `restore`, and the proof runs above were repeated after emptying the caches of both packages with
`PYTHONDONTWRITEBYTECODE=1` set. A reader who repeats a flip by hand should empty `__pycache__` first.

## The screening repeated after the last code commit (clean bytecode, old test files only)

The 24 screening runs that decided a closure row (5 green, 19 red) were repeated once on Python 3.12 with `PYTHONDONTWRITEBYTECODE=1`, `GENOARCH_SPEC_DIR` unset, `-x -q`, and
`--ignore-glob` on the new `test_pins_r15_*.py` files of the package, so that only the old test files judge the flip (the dossier count is 685, not 677,
because the existing hygiene test of that package also makes one case per new file; the qa count is 720 passed, 13 skipped, the baseline). `flips.py check`
printed `checked 43 flips, 0 problems` before the first run, and `git status --short` was empty after every restore.

| Package | Flips | Last line printed |
| --- | --- | --- |
| dossier group of 8 | F002m F009 F010 F011 F012 F013 F019 F023m | 685 passed in 13.54s |
| dossier single | F001m | 685 passed in 8.58s |
| qa single | F025m | 720 passed, 13 skipped in 12.99s |
| qa pair | F024m F038 | 720 passed, 13 skipped in 13.50s |
| qa group of 7 | F026 F027 F028 F029 F030 F036 F037 | 720 passed, 13 skipped in 18.40s |

The 19 single-flip runs that stopped at a first failing old test named the same first failing test as the closure table: dossier test_golden.py (F003 F004 F006
F014 F016, F020 F022), test_assemble.py (F005 F007 F008 F015 F021), test_cli.py (F017), test_model_validation.py (F018); qa test_golden_files.py (F031 F035),
test_schemas.py (F032 F033), test_rule_edges.py (F034).
