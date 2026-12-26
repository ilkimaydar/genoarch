# IMP86 patch notes (R14-05 wave: reconciliation and mechanism packages)

Proposals only. Nothing below was applied when this was written (the first follow-up of section 3 was applied in round 17: FIX09A, commit 445a6691b251; the rest was not re-checked at this tip, UNVERIFIED); each item is outside this wave's paths, needs an owner choice, or is larger than a steward fix. Verification of
every edit on the branch is "edited, unverified": author-run tests only, no second-agent check.

## 1. Edits in another package or file

### VER13-018, the omics half (genoarch_omics, finding names IMP37)

The mechanism half is done on this branch. `genoarch_omics` imports four sibling packages in its source (interop, prov, resources, schema) and a fifth in its
tests (qa), and declares none of them. Proposed lines for its `pyproject.toml`:

    dependencies = [
        "genoarch-schema>=0.1.0",
        "genoarch-interop>=0.1.0",
        "genoarch-resources>=0.1.0",
        "genoarch-prov>=0.1.0",
        "pydantic>=2.5",
        "numpy>=1.24",
    ]
    test = ["pytest>=8", "hypothesis>=6", "jsonschema>=4", "genoarch-qa>=0.1.0"]

The test `packages/genoarch_mechanism/tests/test_mech_declared_dependencies.py` works for any package of the repository if copied into that package's tests
folder (it reads the package name from its own folder).

### VER13-024, the function `reconcile` shadows the module `genoarch_reconcile.reconcile` (not done)

Reason: either rename touches more than three source files and more than one package, and the function is also imported by a root integration test that
this wave may not edit. Proposed: rename the module, keep the function.

* Module file `reconcile.py` of genoarch_reconcile becomes `reconcile_core.py`.
* Import lines to change, seven source files in two packages: `__init__.py` (line 27), `__main__.py` (27), `stages.py` (22), `nextbest.py` (19), `assay.py` (17) and
  `reverse.py` (17, `from .reconcile import _slot`) of genoarch_reconcile, and `wording.py` (28) of genoarch_reconcile_ext (`from genoarch_reconcile.reconcile import MSG_BELOW, ...`).
  With `reverse.py` left out, `import genoarch_reconcile` stops with `ModuleNotFoundError` (VER28C-004).
* Tests that import the module path: `test_input_slots.py` (12) and `test_properties.py` (9) of genoarch_reconcile.
* The function import `from genoarch_reconcile import reconcile` (extension, its tests, the root test `tests/integration_r12/test_int09_s05_to_s07.py`) stays
  as it is.
* New test: `importlib.import_module("genoarch_reconcile.reconcile_core")` has the `MSG_*` constants, and `genoarch_reconcile.reconcile` is the function.
* Any other branch that imports `genoarch_reconcile.reconcile` as a module must change in the same merge.

### VER13-025, the IMP27 report is 1,776 words against a 900-word limit (not done)

The file is a report of the closed IMP27 output, outside this wave's paths. Shorten it to 900 words or fewer; no code is involved.

## 2. Needs an owner choice

### VER13-027, a phenotype list that names one term as both present and absent

Today: refused at validation with a ValueError whose text holds no input value (fail closed). The finding asks the owner whether that is acceptable or
whether S06 should return an unassessable verdict with an abstention record. The owner-register row OWN05-331 holds this question (proposed by this note as VER13-027). Proposed register row: question "May S06 refuse a
phenotype list that names one term both present and absent at validation, or must it return an unassessable verdict with an abstention record?"; option a
(default) keep the refusal; option b catch it in run_s06 and abstain with a rule code; packages IMP28; related VER13-027.

## 3. Follow-ups found while working (not pool rows; not applied when written, the first follow-up was applied in round 17)

* `genoarch_reconcile/_base.py`: the patterns for `HpoId` (`^HP:\d{7}$`) and `DiseaseId` (`^[A-Za-z]+:\d+$`) used `\d`, which accepts digits of other scripts
  (probe: "HP:" followed by seven Arabic-Indic digits validates). Same class as VER21-026. Written here as a proposal, `[0-9]` in both and in `_HPO` of genoarch_reconcile_ext
  `sidecar.py` (line 41); applied in round 17 (FIX09A, commit 445a6691b251) and confirmed by a second agent (VER31A). `VariantId` has the same `\d` but its pattern is tied to the owner row OWN05-269 (VER13-012), so change it with that decision.
* The `basis` text of an assay mapping is printed bare inside a fixed sentence by the spec's own 6a example (register row OWN05-102 asks how such text is marked).

## 4. Changed on this branch that the integration agent should know

* `genoarch_reconcile_ext.gateplan.plan_status(plan, ledger)` no longer takes a sign-off object (VER21-017). A sign-off is recorded with
  `PlanLedger.record_signoff(signoff, "YYYY-MM-DD")`. The only caller outside the tests, `walkthrough.py`, uses two arguments. Test updated:
  `test_pins_plan.py::test_plan_status_walks_unsealed_sealed_signed_and_mismatch` (same statuses, same refusal).
* `build_protein_lane` abstains when it has no rows (VER21-018). Test updated: `test_s07_lanes.py::test_the_missing_value_cut_off_is_a_labelled_pick`.
* `genoarch_mechanism_ext.lint.strings_of` is now the function of `genoarch_mechanism.lint` (same name, same behaviour).
* No golden file changed anywhere on this branch.
