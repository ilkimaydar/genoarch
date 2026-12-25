# IMP68 patch notes (proposed diffs; nothing here is applied)

Research use only; not a treatment recommendation. Created 2026-12-25. Package: `packages/genoarch_target_sub_ext`. Branch cut from `integration-r12-2026-12-25`.

## 1. Shared files

No shared file is edited and none needs a line. The `test` target of the Makefile and the CI test step run one pytest session for every folder under `packages/`, and
`ruff check ... packages` covers the new folder, so the package is picked up without a change.

## 2. Changes proposed in other packages (for the integration agent; not applied by this branch)

| Id | Where | Proposed change | Why |
| --- | --- | --- | --- |
| P1 | the S09 input and output schemas (copies sit in `packages/genoarch_target/tests/fixtures/s09/`) | Adopt the schema edits that `contract.extend_input_schema` and `contract.extend_output_schema` derive: input keys `params.oligo_mode`, `targets[].cds_length_nt`, `targets[].variants[].exon_context`; output: the four optional blocks, the validity codes, a closed `resolves_with.action` list (pattern of theme TH12), and no `reach_map` or `oligo_criteria` when S09 abstains | decision S09-contract, DEFAULT_ASSUMED `adopt`; SB9 conflicts table, first row. The three key names are UNVERIFIED (SB9 section 2) |
| P2 | `genoarch_target` model `S4cOutput` and resource label in `assess.py` | Rename the 4c field `dosage` and the label "ClinGen dosage snapshot (via 4c)" to `sensitivity` | SB9 conflicts table, fourth row, and section 12 last risk. This package reads the field as it is today and emits the old label only through IMP39; its own example uses the new label |
| P3 | the SL08 session (package not on the branch) | An adapter that fills `variant_mode.AssessorSession` from the session record: role, reference, date, tool, tool version, criteria version, answers | `AssessorSession` is an integration shim |
| P4 | F2b (not built) | Implement the two methods of `f2b_hook.OutputGuard` (`text_hits`, `tree_hits`) and pass the object as `guard=`; no change is needed here | the guard in this package is a stand-in |
| P5 | `genoarch_target` models (nine classes) | `hide_input_in_errors=True`, as in `VER16_IMP39_fixes.patch` | see section 3, row VER16-01 |
| P6 | the pinned MANE annotation (SF5) | Replace the file format in `annotation.COLUMNS` by the real column names once a person has read them | the real names are UNVERIFIED (SB9 section 3) |

## 3. Dependence on defects and fixes found by the second-agent review of IMP39 (VER16, rows of IMP39)

| Row | Defect or fix | Does this package depend on it |
| --- | --- | --- |
| VER16-01 | the nine model classes echo the failing value in a validation error | Yes. This package builds `ReachRuleTable`, `CriteriaTable`, `Variant`, `MaveDataset` and `S4cOutput` from input files and fixtures, so a bad record would show its value in the error text until P5 is applied. The package catches nothing and prints nothing of its own from those errors. Its own parsers name a line number and never the line |
| VER16-05 | free text of a gene symbol or disease label is copied into the fixed abstention message | No. This package writes no abstention message from free text |
| VER16-14 | the conformal rank uses float arithmetic | No. No conformal step is used |
| VER16-15 | a test of IMP39 reads a workspace path and skips quietly | No. All spec files this package tests are copied into `tests/fixtures/` with their SYNTHETIC headers |
| VER16-16 | an error from Open Targets reads as absence in one message | No. No Open Targets answer is read here |
| VER16-20 | no adapter from the S10 output to `StructureIn` | No. Step 10 is not read |
| VER16-23 | the Open Targets path differs between three specs | No. `EgressGuard` compares the host of `vocab.EGRESS_HOSTS` and never a path |
| VER16-28 | `importorskip` without a reason | No. The package has no `importorskip`; the one skip of the suite is the docs test, with its reason |

Rows VER16-08, VER16-09 and VER16-22 concern consumers of the S09 output shape in other packages; this package does not emit an S09 output.

## 4. Interface themes followed (IFC04)

TH08 and TH09 (licence class: the stricter of the spec letter and the register class, letter U read as D, as IMP39 does), TH12 (closed action tokens match
`^[a-z][a-z0-9_]{1,47}$`). Themes TH02, TH04, TH06, TH07, TH10, TH11, TH14, TH15, TH16, TH20, TH27 and TH29 touch S09, but no code of this package reads or writes those forms.
