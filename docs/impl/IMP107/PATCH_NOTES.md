# IMP107 PATCH_NOTES: proposed lines for files this wave may not edit

R15-07, tranche A of PLAN15: pin tests for genoarch_dossier and genoarch_qa. No source file of any package changed. One conftest changed (item 8).

## 1. genoarch_qa README (INT12B owns it; proposed text only)

Under "Tests", after the line that sets `GENOARCH_SPEC_DIR`, add:

> The tests that read the spec-owned examples skip, with one sentence that names the folder they expect, when the variable is unset, is not a folder,
> or names a folder that lacks `SL10_examples`, one of the six T1 example folders or one of the spec files the registry names. They never fail
> in the test body for a wrong folder. The expected folder is the stages folder of the plan.

## 2. Files INT12A may also touch (merge notes for the integration agent)

* `packages/genoarch_qa/conftest.py`: the `spec_dir()` helper was replaced by `spec_skip_reason(value)` and a new `spec_root` fixture body (VER26-002).
  Nothing else imports `spec_dir`. If INT12A changed the same lines, keep this version: the skip sentences and the new test file
  `packages/genoarch_qa/tests/test_pins_r15_spec_gate.py` depend on it.
* No value of a source file was changed, so no INT12A edit of a constant conflicts with a pin: but a pin fails on purpose when the pinned value
  changes (see section 3), so an INT12A change to one of the values below needs the matching test edit in the same commit.

## 3. Values that now have a pin test (a change is an owner or spec decision)

| Package | Value | Pin test file |
| --- | --- | --- |
| genoarch_dossier | `MAX_TEXT` 2000, `MAX_ID` 128 (model.py) | tests/test_pins_r15_model.py |
| genoarch_dossier | `CALIBRATING_GUARANTEES`, `VERSION_KINDS`, `WITHHELD_LICENCE_CLASSES`, `COVERAGE_STATES`, `REVIEW_STATES` (constants.py) | tests/test_pins_r15_vocab.py |
| genoarch_dossier | `PII_KEYS` (29 names, pii.py) | tests/test_pins_r15_pii.py |
| genoarch_dossier | `EXCERPT_CONTEXT` 24 (wording.py) | tests/test_pins_r15_wording.py |
| genoarch_qa | `MAX_PATH_LENGTH` 120 (paths.py) | tests/test_pins_r15_paths.py |
| genoarch_qa | `ROUNDED_CONTEXT_WINDOW` 150 (wording.py) | tests/test_pins_r15_wording.py |
| genoarch_qa | `SIX_SETTINGS`, `PROPERTY_T`, `S14_STATED_CHECKS` (t1.py) | tests/test_pins_r15_t1.py |
| genoarch_qa | `GOLDEN_DIFF_KEYS`, `USES`, `FIELD_RULES`, `LABEL_TYPES`, `INTERVENTION_KINDS` (constants.py), tied to the model that enforces the same words | tests/test_pins_r15_vocab.py |

## 4. Possibly dead constants (no code reads them; proposed for the owner list, not removed here)

`GOLDEN_DIFF_KEYS`, `USES`, `FIELD_RULES` (one hit each: the definition in constants.py), `LABEL_TYPES` and `INTERVENTION_KINDS` (definition, an import
and an `__all__` entry in models.py). The words are enforced by the `Literal` types of models.py. A later wave may import the constants there so that one
list is the source, or delete them; either is a source change and is not made here.

## 5. U211 (digest unit, dossier section for S21)

Not taken. INT12A finished and skipped it as LARGER_THAN_A_FIX ("a dossier section for S21 with exact texts ... words and a recipe, no diff"). A new section
changes the section registry and the golden files (tier 0), which a pin-only wave must not do.
