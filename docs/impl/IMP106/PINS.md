# IMP106 pins: genoarch_models and genoarch_resources (R15 tranche A, created 2026-12-25)

Test-only wave: no source file, README, golden file or shared file changed. Branch `impl-imp106-2026-12-25`, cut from `integration-r14-2026-12-25`.
Method (PLAN15 tranche A): flip one constant, run the package suite once (`-x -q`, Python 3.12, `GENOARCH_PLAN_DIR` set to the real plan folder on the
command line only, so that every baseline test runs), and where the old suite stays green write a test in a new `test_pins_r15_*.py` file that fails under
the flip. Baseline before the first flip: genoarch_models 1490 passed, genoarch_resources 934 passed. Flips were applied by a scratch script outside the
repository and undone with `git checkout` of the source file; `git status` showed no modified tracked file after every run.

## Rows

| Row | Constant (file) | Decides | Flip | Old suite under the flip | Pin test file |
|---|---|---|---|---|---|
| PIN15-models-001 | `COPIES_MAX` = 100 (adapters/alphafold_server.py) | copies of one entity, five kinds | 100 to 101 caught; 100 to 99 green | 101: `test_the_number_of_copies_is_bounded[101]`; 99: screen run of 2 flips, 1490 passed | `test_pins_r15_alphafold_server.py` |
| PIN15-models-002 | `MAX_TEXT` = 8000 (adapters/medgemma.py) | longest input text | 8001 and 7999 | both caught: `test_medgemma_refuses_an_unknown_task_empty_text_and_over_long_text` | none needed |
| PIN15-models-003 | `MAX_OUTPUT_TEXT` = 8000 (adapters/medgemma.py) | longest generated text read | 8001 caught; 7999 green | 8001: `test_medgemma_refuses_a_text_body_it_cannot_read[body4]`; 7999: screen run of 2 flips, 1490 passed | `test_pins_r15_medgemma.py` |
| PIN15-models-004 | `PROTEIN_LETTERS` (adapters/alphafold_server.py) | letters of a protein | drop Y; drop W | both caught: `test_the_job_file_is_byte_stable_and_matches_the_stored_example` (the stored example holds all 20 letters) | none needed |
| PIN15-models-005 | `DNA_LETTERS` (adapters/alphafold_server.py) | letters of a DNA strand | add R | screen run of 2 flips, 1490 passed | `test_pins_r15_alphafold_server.py` |
| PIN15-models-006 | `RNA_LETTERS` (adapters/alphafold_server.py) | letters of an RNA strand | add R | screen run of 1 flip, 1490 passed | `test_pins_r15_alphafold_server.py` |
| PIN15-models-007 | `CHROMOSOME` (adapters/alphagenome.py, shared with alphamissense.py) | chromosome names | 22 to 23; 22 to 21; drop MT | all caught: `..._refuses_an_odd_chromosome_name[chr23]`, `..._accepts_a_documented_style_of_chromosome_name[chr22]` and `[MT]` | none needed |
| PIN15-models-008 | `ASSEMBLY` (adapters/alphagenome.py, shared) | assembly label, 2 to 24 characters | upper bound 24 to 25 | screen run of 2 flips, 1490 passed | `test_pins_r15_alphagenome.py` |
| PIN15-models-009 | `OUTPUT_TYPE` (adapters/alphagenome.py) | track label, 1 to 64 characters | upper bound 64 to 65 | screen run of 2 flips, 1490 passed | `test_pins_r15_alphagenome.py` |
| PIN15-models-010 | `CLASS_LABEL` (adapters/alphamissense.py) | class label, 2 to 48 characters | upper bound 48 to 49 | screen run of 3 flips, 1490 passed | `test_pins_r15_alphamissense.py` |
| PIN15-models-011 | `GENE_SYMBOL` (adapters/cellgemma.py) | gene symbol, 1 to 25 characters, three seams | upper bound 25 to 26 | screen run of 3 flips, 1490 passed | `test_pins_r15_cellgemma.py` |
| PIN15-models-012 | `CHEMBL_ID` (adapters/cellgemma.py) | ChEMBL identifier shape | digits 10 to 11 | screen run of 2 flips, 1490 passed | `test_pins_r15_cellgemma.py` |
| PIN15-models-013 | `TASKS` (adapters/medgemma.py) | route names of the adapter | drop the last task | caught: `test_medgemma_routes_are_its_three_tasks[hpo_candidate_terms]` | none needed |
| PIN15-models-014 | `RULE_PRIORITY` (gate.py) | which reason leads among equally restrictive outcomes | swap `HAND_OFF_ONLY` and `NC_ORG_ONLY` (a dropped `NO_CACHE_OUTPUT` was run against the new tests only) | swap: screen run of 3 flips, 1490 passed | `test_pins_r15_gate_priority.py` |
| PIN15-resources-015 | `NAME_LIMIT` = 44 (cli.py) | name width in the list and owner-action tables | 44 to 45 (and 43) | 45: screen run of 1 flip, 934 passed | `test_pins_r15_cli.py` |
| PIN15-resources-016 | `NOT_RECORDED` (docs.py) | text shown for a missing link or verification date | one letter changed | caught: `test_golden_document_for_the_10_row_synthetic_register` | none needed |

Each pin test passes on the unchanged source and fails under its flip: alphafold 7 tests (the copies test fails under 99 and 101; the letter test under
DNA plus R and RNA plus R), medgemma 1 (under 7999 and 8001), alphagenome 3 (under each bound), alphamissense 1, cellgemma 5 (GENE_SYMBOL fails four of
them), gate 8 (the swap fails three: the value pin, the combiner test and the hand-off scenario), resources 2. None of the sixteen constants is dead: each
one has a visible effect.

## Constants the old suite already caught

`MAX_TEXT` (002), `PROTEIN_LETTERS` (004), `CHROMOSOME` (007), `TASKS` (013), `NOT_RECORDED` (016); and the plus-one flips of `COPIES_MAX` and
`MAX_OUTPUT_TEXT` (their minus-one flips were green, so those two rows are pinned).

## Skip behaviour after VER26-011

With `GENOARCH_PLAN_DIR` unset (a clean runner), on Python 3.12: genoarch_models 1532 passed, 1 skipped; genoarch_resources 930 passed, 8 skipped. With the
variable set to the real plan folder: genoarch_models 1533 passed, genoarch_resources 938 passed (also 1533 and 938 on Python 3.13). The new files add 25 and
2 pin tests and each package's own hygiene tests add 18 and 2 tests for the new files (they walk every Python file of the package).
