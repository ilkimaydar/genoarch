# IMP69 task table: S11 and SB10 leftovers (research use only; every example is SYNTHETIC)

Status words: BUILT, PARTIAL, NOT BUILT (reason), BUILT_IN_R12 (dropped). The R12 column is read from the IMP44 report ("Backlog status": BUILT lists S11 B2, B5, B8 and SB10-05, 06, 07;
PARTIAL lists S11 B1, B3, B4, B7, B9 to B15 and SB10-01, 02, 03, 04, 08); a task in neither list reads NOT_BUILT_IN_R12. The "state here" column is read from the code and the tests of
this branch, not from memory. Flags are those of the task map: OWNER, LICENCE. Built under the spec default and labelled DEFAULT_ASSUMED with the decision id where a flag applies.

| Task | Spec title (short) | R12 | State here | Code | Evidence (tests) | Left for an owner or a later wave |
|---|---|---|---|---|---|---|
| S11 B1 | models, schemas, A10 registration, drop `ctgov` | PARTIAL_IN_R12 | PARTIAL | `registry.a10_stage_entries` | `test_a10_entries_drop_ctgov_and_stay_proposals`, `test_a10_proposals_are_data_rows_only` | edit of the shared A10 registry (PATCH_NOTES 3) |
| S11 B6 | parent and salt normaliser, identifier spine | NOT_BUILT_IN_R12 | PARTIAL | `spine` | `test_spine_*` (4 tests) | live ChEMBL and UniChem reads (terms UNVERIFIED) |
| S11 B8 | direction table, tests | BUILT_IN_R12 | dropped | none | none | reviewer sign-off sits with IMP44 |
| S11 B13 | licence lanes, taint, watermark, typed negatives | PARTIAL_IN_R12 | PARTIAL | `licence` | `test_ledger_*`, `test_lanes_and_watermark`, `test_typed_negatives_never_read_an_error_as_absence`, `test_licence_forbids_is_a_denial_not_an_abstention_reason` | `run_s11` still uses its own class letters (PATCH_NOTES 5); D1 and licence readings are the owner's |
| SB10-01 | contract package, closed enums, fixed-string registry | PARTIAL_IN_R12 | PARTIAL | `contract`, `registry`, `vocab` | `test_registry_*`, `test_abstention_messages_match_their_templates`, `test_public_api` | JSON Schema export; shared A10 rows (OD-044) |
| SB10-02 | admission and run-state binding | PARTIAL_IN_R12 | BUILT | `admission` | `test_admission_cases_of_the_spec_fixture`, `test_hazard_rule_off_keeps_the_held_back_id`, `test_drugcentral_key_is_refused_by_default_and_accepted_when_the_decision_changes` | refusal accounting and quotas are SB10-03, not in this pool |
| SB10-04 | output-class guard fixtures G02-061 | PARTIAL_IN_R12 | PARTIAL | `guard`, `gates` | `test_known_bad_fixtures_are_all_rejected_with_their_code` (37 cases), `test_positive_probes_are_caught_and_negatives_pass`, `test_gate_rows_on_the_fixtures`, `test_an_invisible_character_anywhere_in_a_probe_never_hides_it` | shared lint module (PATCH_NOTES 4); release candidate rows stay NOT_RUN |
| SB10-08 | 11e gold set and audit | PARTIAL_IN_R12 | PARTIAL | `audits.audit_extraction`, `seed_recall` | `test_extraction_audit_withholds_fields_below_the_bound`, `test_leak_injection_and_seed_recall_harnesses` | a real 200-record gold set and a named second labeller (SB10-D2) |
| SB10-10 | 12b ChEMBL per-compound reader | NOT_BUILT_IN_R12 | PARTIAL | `profile.validate_input` and the reader | `test_profile_input_errors_do_not_repeat_values`, `test_profile_refuses_a_row_that_names_an_unknown_target` | live dump or REST reads (LICENCE, OD-017); the input model is an integration shim |
| SB10-11 | 12b assembly, paired gaps, watermark, NO_MEASURED_PROFILE | NOT_BUILT_IN_R12 | BUILT | `profile.build_profile` | `test_12b_reference_outputs`, `test_12b_mad_threshold_is_the_one_documented_conflict`, `test_variant_only_rows_never_enter_values_and_censored_rows_stay_censored` | none |
| SB10-13 | 12b R2 lanes: safety-panel rows, link-outs | NOT_BUILT_IN_R12 | PARTIAL | `panel` | `test_panel_rows_and_link_outs`, `test_safety_panel_and_signoff_change_12b` | a reviewed panel list (SB10-D6, OD-056); link-outs carry no URL |
| SB10-14 | 14a label rung | NOT_BUILT_IN_R12 | PARTIAL | `exposure` (label rung) | `test_label_rung_rules`, `test_as_of_refuses_a_label_newer_than_the_date` | live label reads; platform access (OD-016) |
| SB10-15 | 14a label lexicon evaluation | NOT_BUILT_IN_R12 | PARTIAL | `audits.audit_label_lexicon` | `test_label_lexicon_audit_on_the_synthetic_set_is_a_mechanics_check` | 100 real labels and a second labeller (SB10-D2, OD-056); the audit is labelled unreviewed |
| SB10-16 | measured and calculated rungs | NOT_BUILT_IN_R12 | PARTIAL | `exposure` (measured, calculated) | `test_exposure_reference_outputs`, `test_canary_toxicity_values_never_reach_an_output` | live assay reads (LICENCE, OD-017) |
| SB10-19 | 14a and 12a assembly | NOT_BUILT_IN_R12 | PARTIAL | `exposure.build_14a`, `build_12a`, `lay_view_14a` | `test_exposure_reference_outputs`, `test_lay_view_digest_matches_the_reference`, `test_prediction_lane_changes_exposure` | S15 hand-off; the prediction lane stays off (SB10-D5) |
| SB10-20 | consumers, neighbour edits, sidecar, CI for the examples | NOT_BUILT_IN_R12 | PARTIAL | `sidecar`, `gates`, `cli`, `events` | `test_sidecar_export_of_the_reference_reading_list`, `test_cli_commands`, `test_events_hold_counts_and_codes_only`, `test_examples_goldens_are_byte_stable` | neighbour edits are proposals only (PATCH_NOTES 5) |

## Cross-cutting tests

Scope scan of every string constant of the source (`test_every_string_constant_in_the_source_is_free_of_forbidden_wording_or_negates_it_or_is_a_lint_lexicon_word`), of the registry, the
vocabularies, the decision texts, the goldens and every README line; offline guarantee (no network import, refused sockets, fresh-interpreter import check); no email, credential, URL, proxy or
workspace path in the tree; SYNTHETIC notice on every example file; one test per decision that another value changes the output or is refused (`test_defaults.py`); property tests of order
independence and of invisible characters (`test_properties.py`).
