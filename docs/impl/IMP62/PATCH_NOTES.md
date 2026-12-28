# IMP62 patch notes: proposed changes to files this build may not touch

Package: `packages/genoarch_evidence_ext` (new). Branch `impl-imp62-2026-12-25`, base `integration-r12-2026-12-25`. Nothing here is applied; each item is a proposal for the integration step.
Research use only. Every choice that the owner has not made is built under the recommended default and labelled DEFAULT_ASSUMED with its decision id.

## A. Changes to sibling packages (not made here)

1. `genoarch_curation/workspace.py`, class `Workspace`, SB4:D7 option (b) `raise_within_ruleset_max`. This build refuses that option (`SETTING_NOT_BUILT`). To build it:
   add a constructor parameter `strength_rule: str = "lower_only"`; in `check()` replace the `RAISE_NOT_ALLOWED` test by
   `if self.strength_rule == "lower_only" and (new is None or new == 0 or new * old <= 0 or abs(new) >= abs(old))`, and under `raise_within_ruleset_max` accept
   a larger magnitude up to the ruleset maximum (8) with a reason from the closed list. A test per rule is needed, and `ExtSettings` then maps the option to the parameter.
2. `genoarch_curation/workspace.py`, `output()`, rows of `to_s04` (review finding VER12-013). The rows lack `as_of` and `asserted_by_ref`, and `citation` carries a token
   that the entered-item screen of `genoarch_evidence` refuses (it accepts a DOI, a PubMed identifier or a PubMed Central identifier). `genoarch_evidence_ext.review.s04_items`
   is the adapter used until then; if the rows gain the two fields and a public citation form, the adapter reduces to a copy.
3. `genoarch_curation/vocab.py`, `AUDIT_ACTIONS` (`evidence.decide`, `evidence.withdraw`). The review layer's audit action list has no `evidence.*` entry.
   Either add the two actions to `genoarch_review/vocab.py` (`ACTIONS_AUDIT`) or replace them by the crosswalk in `genoarch_evidence_ext.review.SL08_ACTION_OF`
   (`decision.record`, `review.endorse`, `review.withdraw`). The crosswalk is this build's pick (UNVERIFIED).
4. `genoarch_connectors`: a live host-list entry for the specification registry (S4-11) and for the VEP splice flag (SB4-03) only after a person has read the terms and the egress gate
   is in place. This build ships `CSPEC_POLICY` and `SPLICE_POLICY` with class D, level E1 and the UNVERIFIED items listed in each policy; the access path in `cspec.py` is a placeholder.
5. `genoarch_resources/seed`: register rows for the specification registry, the G2P panel files, VA-Spec, VRS, seqr and Scout if they are not present (ids and terms UNVERIFIED);
   `genoarch_evidence_ext.licence_gate.PREDICTOR_ROWS` and `DATA_ROWS` name the rows that do exist.

## B. Dependencies on review findings that are not in this base

The VER12 review of IMP23, IMP25, IMP38 and IMP40 is final; its fixes are not on this branch and were not applied. This package is built against the intended behaviour and its tests do not need them.

| Finding | What it changes | Effect on this package |
|---|---|---|
| VER12-001 | `genoarch_evidence.assess()` raises on a joined VEP consequence on the in-frame route | no test here passes a joined consequence |
| VER12-002, VER12-003 | the command line and `assess()` echo a refused value in a validation error; an empty variant list gives no abstention | this package never calls `assess()` on a refused input and echoes no refused value itself (tested); `test_banner_flows_into_the_engine_as_a_banner_only` removes the example's own notice field first |
| VER12-008 | the S02 gate handles `segregation: "n/a"` differently in IMP23 and IMP40 | `draft_case_evidence` keeps the sibling rule (anything but true blocks) |
| VER12-009 | S16 fractional points against whole strength points (interface theme TH18, owner decision D-S16-4) | `s04_items` passes the strength only and lists an item whose points match no level (`POINTS_NOT_A_STRENGTH`); no S16 adapter is built here |
| VER12-012 | 4a items carry points null and a ruleset the entered-item screen refuses | not in this pool; no routing guard is added |
| VER12-013 | see A.2 | `s04_items` is the adapter |

## C. Notes for the integration step

* `genoarch_evidence_ext` imports `genoarch_schema`, `genoarch_interop`, `genoarch_resources`, `genoarch_connectors`, `genoarch_evidence`, `genoarch_curation` and `genoarch_review`; its `conftest.py` adds the sibling package folders to the path for the tests.
* Interface themes touched: TH01 (variant key), TH06 (vocabularies), TH07 (as-of names), TH12 (abstention shape), TH13 (reason column), TH18 (fractional points).
* The wording of the forms (S04:WORDING_REVIEW, an id this build proposes) stays a draft until the owner reviews it.
* The worked example needs no network; `examples/make_example.py` rebuilds the input byte for byte.
