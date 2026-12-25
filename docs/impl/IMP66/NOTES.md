# IMP66 notes: routing leftovers (S08 and SB7), package `genoarch_routing_ext`

Created 2026-12-25. Status: DRAFT. Research use only. Author-run tests only; no second-agent check. Specifications are named by file name only:
"S08 - Unsolved-case routing.md" and "SB7 - Unsolved-case routing sub-steps.md".

## 1. Pool, status and what was built

| Task | First step (R12 check) | Status here | Built as | Not built |
| --- | --- | --- | --- | --- |
| S08 task 2 | PARTIAL_IN_R12 | BUILT (DEFAULT_ASSUMED D-S08-1, OD-048) | `attestation_store` | counsel and IRB review of the wording |
| S08 task 10 | PARTIAL_IN_R12 | PARTIAL (DEFAULT_ASSUMED, no id named) | `alerts`: notices, look budget, digest, email draft | delivery: email provider and DPA unnamed |
| S08 task 11 | PARTIAL_IN_R12 | PARTIAL: worksheet built blank; SOP and terms not read (LICENCE, UNVERIFIED) | `curator` | scoring, tiering, any SOP content |
| S08 task 14 | NOT_BUILT_IN_R12 | BUILT as drafts; legal review pending (OD-144 A, OD-013) | `withdrawal` | counsel-approved wording |
| SB7-03 | PARTIAL_IN_R12 | BUILT on a fixture template (UNVERIFIED terms) | `clinvar_table` | the real archive template |
| SB7-04 | PARTIAL_IN_R12 | BUILT (SB7-D1, D2) | `deposit_gates` | any submission |
| SB7-06 | NOT_BUILT_IN_R12 | PARTIAL: checklists only (SB7-D1) | `archive_checklists` | field lists, archive terms |
| SB7-07 | PARTIAL_IN_R12 | BUILT (SB7-D4) | `cohort_intake` | hosted pooling; the S03 and S16 inputs are shims |
| SB7-09 | PARTIAL_IN_R12 | PARTIAL: importers on placeholder columns; real layouts not read (SB7-D4, LICENCE) | `tool_importers` | running a tool; real layouts |
| SB7-10 | BUILT_IN_R12 | dropped | `genoarch_routing` `Ledger` (closed lists, `add_entry`, save and load, `purge_case`, check F4) | nothing |
| SB7-13 | PARTIAL_IN_R12 | BUILT (SB7-D6) | `match_worksheet` | the SL08 record (shim) |
| SB7-17 | PARTIAL_IN_R12 | BUILT (SB7-D7) | `reclass_monitor` | a release feed |

## 2. Settings objects (R13 item 9)

One frozen object per decision, in `settings.py`. Each output carries `default_assumed` (label `DEFAULT_ASSUMED`, task, decision ids, choice, source, `owner_decision: "not made"`).
The test that shows another value changes the output: `test_attestation_store` (clinician_only), `test_alerts` (email), `test_curator` (SOP recorded), `test_withdrawal`
(draft note), `test_deposit_gates` (targets, scope), `test_clinvar_table` (class column), `test_archive_checklists` (all_archives), `test_cohort_intake` (classes, hosted),
`test_tool_importers` (licence reading), `test_match_worksheet` (two_models), `test_reclass_monitor` (R1_local_only).

## 3. Spec conflicts (file, section, both wordings)

1. SB7 file, section 4 row 8d: SF3 `assess` is called with payload "export". SF3 spec section 4.6: an export payload carries no variant strings. The gate uses the
   verdict only (the privacy package drops the genomic string in its cleaned copy); it never ships the cleaned copy.
2. SB7 file, section 5: SF3 codes "pass through". No name is given for a plain `generalise` verdict. Here it is `sf3_generalise` (IMP66 pick, UNVERIFIED).
3. SB7 file, section 10 SB7-D2 names three scope options; `genoarch_routing.build_deposit_package` hard-codes `repository_deposit`. Handled by a policy check first (see PATCH_NOTES).
4. S17 `SignOff.acmg_class` uses `likely_pathogenic`; the first routing build wrote `LP` in its sign-off shim. The class string is copied unchanged either way.
5. IFC04 TH01: variant ids as `HgvsG` or as `VariantKey`. The monitor accepts both.
6. IFC04 TH12 and the privacy messages: SF3 abstain messages reach 600 characters, the shared `Abstention.detail` stops at 300.
7. Hash scheme (TH11): `genoarch_prov` events hold bare hex, the envelope holds `sha256:` plus hex. Tests join them with the prefix.
8. VER13-010 stays open: after a withdrawal the dossier, watch and matchmaking routes stay "proposed" in the first build; `apply_withdrawal` stops exports only.

## 4. New finding on `genoarch_routing`

`ConsentAttestation` refuses an id with nine digits in a row (it reads that as a personal identifier). An id made from a hex slice hits that about once in a hundred.
Hypothesis found one in the first 50 examples. Here every generated id goes through `opaque_id` (digits written as letters). The first build's `ev_` and `pkg_` ids use hex
slices as well; whether any of them reach a model with the same guard was not checked (UNVERIFIED).

## 5. Decisions for the owner (none made here)

- D-S08-1 / OD-048: who attests. - OD-144 / OD-013: withdrawal wording, counsel. - SB7-D1: targets at R1. - SB7-D2: attestation scope. - SB7-D3: class source.
- SB7-D4: local or hosted cohorts; read tool LICENSE files first. - SB7-D6: one record or two. - SB7-D7: slice for the monitor.
- Email provider and DPA (A9): no id in the specification. - ClinGen SOP terms (S08 task 11): no id.

## 6. Risks

Scope risk MEDIUM. The default relatedness classes, the qualifying rule for a hit, the review-flag limit and the symmetric similarity are IMP66 readings (UNVERIFIED).
The SF3 check uses the fixture corpus that ships with the privacy package, not a real reference corpus. A refusal is never a statement of safety.
