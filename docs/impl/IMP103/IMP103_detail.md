# IMP103 detail: pin tests for genoarch_gov and genoarch_privacy (R15-03)

Method. For each lead row the constant was flipped by one step in a scratch copy of the source line (number plus one, one member of a collection dropped, one character changed),
the old suite was run with the flip applied, and the source was restored with `git checkout --` before anything was committed. Screens ran in groups of at most eight flips
(`-x -q`, Python 3.12, new files ignored), then each pinned flip was applied alone and only the new test files of the package were run (`--tb=no`); bytecode was removed before every run.
No source file is changed on this branch.

Screens of the old suite with the flips applied (last line printed):

- privacy, 8 flips (013, 014, 015, 016, 017, 018, 019, 020): `1562 passed, 3 skipped in 14.18s`
- privacy, 8 flips (022, 032, 045, 047, 049, 050, 051, 055): `1562 passed, 3 skipped in 15.43s`
- privacy, 5 flips (061, 062, 067, 068, 071): `1562 passed, 3 skipped in 15.75s`
- gov, 1 flip (001): `1378 passed, 38 skipped in 31.26s`

Control (new test files, unchanged source): gov `16 passed in 0.29s`; privacy `105 passed in 0.49s`.

## Rows

status P = PINNED, N1 = NOT_DONE (exercised without being named), N2 = NOT_DONE (no observable effect), F = FIXED, N3 = NOT_DONE (no seam without a source change).

| row | constant | file:line | status | evidence |
|---|---|---|---|---|
| PIN15-gov-001 | RETENTION_LEVELS | amendment.py:25 | P | flip rank of R3 3 -> 2; new test fails alone (1 failed, 15 passed in 0.34s): test_pins_r15_amendment.py::test_a_higher_retention_class_is_a_widening_and_the_same_or_a_lower_one_is_not[R3-R2] |
| PIN15-gov-002 | MODEL_USE_LEVELS | contracts.py:54 | N1 | old suite fails under the single flip, first failure test_actions.py::test_a_model_kind_is_allowed_only_up_to_the_kind_the_case_enables[local_only-none] |
| PIN15-gov-003 | RETENTION_MODEL_B_MAX_DAYS | decisions.py:55 | N1 | old suite fails under the single flip, first failure test_actions.py::test_retention_model_b_caps_every_class_at_30_days |
| PIN15-gov-004 | VALID_NAMES | acceptance.py:48 | N1 | old suite fails under the single flip, first failure test_golden.py::test_the_port_runs_the_original_number_of_rows (error at setup) |
| PIN15-gov-005 | INVALID_FILE | acceptance.py:52 | N1 | old suite fails under the single flip, first failure test_golden.py::test_the_port_runs_the_original_number_of_rows (error at setup) |
| PIN15-gov-006 | MODEL_KINDS | contracts.py:53 | N1 | old suite fails under the single flip, first failure test_actions.py::test_a_model_kind_is_allowed_only_up_to_the_kind_the_case_enables[third_party_hosted-platform_hosted] |
| PIN15-gov-007 | ALL_CLASSES | decisions.py:16 | N1 | old suite fails under the single flip, first failure test_actions.py::test_class_change_matrix[C0-C3] |
| PIN15-gov-008 | SUBMISSION_USE_VALUES | decisions.py:67 | N1 | old suite fails under the single flip, first failure test_actions.py::test_method_development_on_a_non_public_case_follows_the_deployment_setting_for_operator_use[aggregate_counts_only-GOV_USE_NOT_PERMITTED] |
| PIN15-gov-009 | SIGNATURE_PREFIX | operator_profile.py:30 | N1 | old suite fails under the single flip, first failure test_decisions.py::test_d_sf1_1_operator_status_reaches_the_gate_through_the_verified_profile[False-False-False] |
| PIN15-privacy-010 | HASH_SCOPE_ACCOUNT | constants.py:27 | N1 | old suite fails under the single flip, first failure test_assess.py::test_a_view_that_many_records_share_passes_with_the_label_reduced |
| PIN15-privacy-011 | MODEL_MAX_TEXT_CHARS | constants.py:40 | N1 | old suite fails under the single flip, first failure test_models_request.py::test_each_constraint_rejects_its_violation[text_over_model_limit] |
| PIN15-privacy-012 | MAX_TEXTS | constants.py:41 | N1 | old suite fails under the single flip, first failure test_models_request.py::test_each_constraint_rejects_its_violation[texts_over_limit] |
| PIN15-privacy-013 | MAX_FIELDS_DEPTH | constants.py:42 | P | flip 32 -> 33; new test fails alone (1 failed, 104 passed in 0.43s): test_pins_r15_limits.py::test_fields_may_nest_32_levels_and_not_33 |
| PIN15-privacy-014 | MAX_FIELDS_NODES | constants.py:43 | P | flip 50_000 -> 50_001; new test fails alone (1 failed, 104 passed in 0.28s): test_pins_r15_limits.py::test_fields_may_hold_50000_nodes_and_not_50001 |
| PIN15-privacy-015 | MIN_TOKENS_FOR_RATIO | detect.py:35 | P | flip 30 -> 31; new test fails alone (1 failed, 104 passed in 0.53s): test_pins_r15_limits.py::test_the_function_word_check_starts_at_30_words |
| PIN15-privacy-016 | MAX_NOISE_RATIO | detect.py:37 | P | flip 0.10 -> 0.11; new test fails alone (1 failed, 104 passed in 0.27s): test_pins_r15_limits.py::test_the_noise_limit_is_ten_percent_of_the_characters |
| PIN15-privacy-017 | MAX_NON_LATIN_RATIO | detect.py:38 | P | flip 0.30 -> 0.31; new test fails alone (1 failed, 104 passed in 0.50s): test_pins_r15_limits.py::test_the_script_limit_is_thirty_percent_non_latin_letters |
| PIN15-privacy-018 | MAX_CODE_LIST | fields.py:30 | P | flip 24 -> 25; new test fails alone (1 failed, 104 passed in 0.39s): test_pins_r15_fields.py::test_a_list_of_codes_may_hold_24_entries_and_not_25 |
| PIN15-privacy-019 | ACCOUNT_KEY_CONTEXT | keys.py:20 | P | flip 'account' -> 'accounts' inside the context bytes; new test fails alone (1 failed, 104 passed in 0.29s): test_pins_r15_keys_synthetic.py::test_the_account_key_is_the_hmac_of_the_account_context_and_the_account_id |
| PIN15-privacy-020 | MIN_HEAD_LETTERS | labels.py:33 | P | flip 4 -> 5; new test fails alone (1 failed, 104 passed in 0.42s): test_pins_r15_names_labels.py::test_an_eponym_head_needs_four_letters |
| PIN15-privacy-021 | MAX_MESSAGE_CHARS | messages.py:20 | N1 | old suite fails under the single flip, first failure test_schema_export.py::test_the_committed_file_is_what_the_models_generate[PrivacyReport] |
| PIN15-privacy-022 | MAX_CONTEXT_TOKENS | names.py:26 | P | flip 3 -> 4; new test fails alone (3 failed, 102 passed in 0.23s): test_pins_r15_names_labels.py::test_a_name_after_a_title_runs_at_most_three_tokens; test_pins_r15_names_labels.py::test_a_name_after_a_label_runs_at_most_four_tokens; test_pins_r15_names_labels.py::test_a_name_after_a_role_word_runs_at_most_three_tokens |
| PIN15-privacy-023 | MIN_UNKNOWN_LETTERS | residual.py:21 | N1 | old suite fails under the single flip, first failure test_js_vectors.py::test_the_vector_file_matches_what_the_detectors_do_now |
| PIN15-privacy-024 | LEVELS | scoring.py:23 | N2 | defined only, at scoring.py:23; the same name LEVELS in genoarch_mito_validity and genoarch_safety_ext is a separate definition |
| PIN15-privacy-025 | NO_CORPUS_ID | assess.py:58 | N1 | old suite fails under the single flip, first failure test_assess.py::test_at_e0_without_a_corpus_the_view_is_not_scored_and_not_blocked |
| PIN15-privacy-026 | DATE_POLICY_YEAR_ONLY | constants.py:19 | N1 | old suite fails under the single flip, first failure test_assess.py::test_the_year_only_option_changes_the_text_and_is_stamped |
| PIN15-privacy-027 | DATE_POLICY_DAY_OFFSET | constants.py:20 | N1 | old suite fails under the single flip, first failure test_js_vectors.py (collection error, ValueError) |
| PIN15-privacy-028 | DATE_POLICY_CHOICES | constants.py:21 | N2 | defined only, at constants.py:21 |
| PIN15-privacy-029 | AGE_BAND_WIDTH | constants.py:23 | N1 | old suite fails under the single flip, first failure test_examples.py::test_spans_and_redacted_text_equal_the_specification[syn_ctx-a_pass_reduced] |
| PIN15-privacy-030 | AGE_TOP_FROM | constants.py:24 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-031 | HASH_SCOPE_DEPLOYMENT | constants.py:28 | N1 | old suite fails under the single flip, first failure test_keys.py::test_under_deployment_scope_equal_profiles_match_across_accounts |
| PIN15-privacy-032 | HASH_SCOPE_CHOICES | constants.py:29 | P | flip one member dropped (deployment); new test fails alone (1 failed, 104 passed in 0.27s): test_pins_r15_payload_notes.py::test_the_two_hash_scopes_are_account_and_deployment (direct copy of the value: no seam exists) |
| PIN15-privacy-033 | LADDER_EVALUATED | constants.py:34 | N1 | old suite fails under the single flip, first failure test_assess.py::test_a_view_that_clears_only_at_the_organ_system_level_is_generalised_not_refused |
| PIN15-privacy-034 | RULES_SNAPSHOT | constants.py:46 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-035 | SPAN_ACTIONS | constants.py:62 | N2 | defined only, at constants.py:62 |
| PIN15-privacy-036 | TEXT_PAYLOADS | constants.py:65 | N2 | defined only, at constants.py:65 |
| PIN15-privacy-037 | SCORED_PAYLOADS | constants.py:66 | N1 | old suite fails under the single flip, first failure test_assess.py::test_an_export_with_free_text_is_never_reduced |
| PIN15-privacy-038 | HP_ROOT | corpus.py:30 | N1 | old suite fails under the single flip, first failure test_corpus_scoring.py::test_the_index_ontology_gives_ancestors_and_organ_systems |
| PIN15-privacy-039 | L0_RULE | fields.py:20 | N1 | old suite fails under the single flip, first failure test_fields.py::test_a_value_of_the_wrong_kind_is_dropped_whole |
| PIN15-privacy-040 | ROW_RULE | fields.py:21 | N1 | old suite fails under the single flip, first failure test_examples.py::test_every_row_of_the_specification_is_present_in_its_order[syn_ctx-a_pass_reduced] |
| PIN15-privacy-041 | NOT_A_SEX_CODE | fields.py:22 | N1 | old suite fails under the single flip, first failure test_fields.py::test_a_sex_value_that_is_not_a_code_is_left_out_with_a_row[Jane Smith] |
| PIN15-privacy-042 | SEX_CODES | fields.py:33 | N1 | old suite fails under the single flip, first failure test_fields.py::test_a_sex_code_passes[OTHER_SEX] |
| PIN15-privacy-043 | RESOURCE_KEYS | fields.py:42 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-044 | CASESPEC_CODE_KEYS | fields.py:45 | N1 | old suite fails under the single flip, first failure test_fields.py::test_a_casespec_value_that_is_not_a_short_code_is_dropped_with_a_row |
| PIN15-privacy-045 | PAYLOAD_NOTE | fields.py:53 | P | flip section number in the text note 4.6 -> 4.7; new test fails alone (1 failed, 104 passed in 0.26s): test_pins_r15_payload_notes.py::test_a_field_the_payload_does_not_carry_is_dropped_with_the_note_of_that_payload[text] |
| PIN15-privacy-046 | VARIANT_KEYS | fields.py:60 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[b_abstain_profile_uncovered] |
| PIN15-privacy-047 | PHENOPACKET_DROPPED | fields.py:61 | P | flip one member dropped (medicalActions); new test fails alone (2 failed, 103 passed in 0.25s): test_pins_r15_fields.py::test_every_known_top_level_phenopacket_key_is_on_the_allow_list[medicalActions]; test_pins_r15_fields.py::test_every_dropped_phenopacket_key_has_its_own_drop_row[medicalActions] |
| PIN15-privacy-048 | PHENOPACKET_KEYS | fields.py:62 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-049 | SUBJECT_KEYS | fields.py:63 | P | flip one member dropped (vitalStatus); new test fails alone (1 failed, 104 passed in 0.33s): test_pins_r15_fields.py::test_every_known_subject_key_is_on_the_allow_list[vitalStatus] |
| PIN15-privacy-050 | METADATA_KEYS | fields.py:64 | P | flip one member dropped (externalReferences); new test fails alone (1 failed, 104 passed in 0.35s): test_pins_r15_fields.py::test_every_known_metadata_key_is_on_the_allow_list[externalReferences] |
| PIN15-privacy-051 | CASESPEC_KEYS | fields.py:65 | P | flip one member dropped (universe); new test fails alone (1 failed, 104 passed in 0.34s): test_pins_r15_fields.py::test_every_known_casespec_key_is_on_the_allow_list[universe] |
| PIN15-privacy-052 | IDENTIFIER_PATHS | fields.py:70 | N1 | old suite fails under the single flip, first failure test_fields.py::test_the_identifier_fields_are_counted |
| PIN15-privacy-053 | PURPOSE_CONTEXT | keys.py:21 | N2 | defined only, at keys.py:21 |
| PIN15-privacy-054 | INDEX_FORMAT | labels.py:26 | N1 | old suite fails under the single flip, first failure test_detect_residual.py::test_ordinary_words_acronyms_and_numerals_are_not_flagged_by_the_real_table[Stage II disease] (error at setup) |
| PIN15-privacy-055 | CONNECTORS | labels.py:27 | P | flip one member dropped (dos); new test fails alone (1 failed, 104 passed in 0.23s): test_pins_r15_names_labels.py::test_dos_joins_the_parts_of_one_eponym_head |
| PIN15-privacy-056 | RESOLVES_IDENTIFIERS_REMAIN | messages.py:53 | N1 | old suite fails under the single flip, first failure test_assess.py::test_identifiers_remain_names_the_count_and_the_kind |
| PIN15-privacy-057 | RESOLVES_CLASS_CONTRADICTION | messages.py:54 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_abstention_equals_the_specification_word_for_word[syn_ctx-c_abstain_class_contradiction] |
| PIN15-privacy-058 | RESOLVES_PUBLIC_MATCH | messages.py:55 | N1 | old suite fails under the single flip, first failure test_assess.py::test_a_public_match_names_the_published_record |
| PIN15-privacy-059 | RESOLVES_BLOCKED | messages.py:56 | N1 | old suite fails under the single flip, first failure test_assess.py::test_no_corpus_blocks_an_outward_scored_payload |
| PIN15-privacy-060 | STEP_ORDER | models.py:29 | N1 | old suite fails under the single flip, first failure test_assess.py::test_every_outward_step_decides_the_same_way[E2] |
| PIN15-privacy-061 | CONNECTORS | names.py:17 | P | flip one member dropped (ten); new test fails alone (1 failed, 104 passed in 0.25s): test_pins_r15_names_labels.py::test_each_connector_joins_two_capitalised_name_tokens[ten] |
| PIN15-privacy-062 | WEAK_CONTEXT_WORDS | names.py:18 | P | flip one member dropped (individual); new test fails alone (1 failed, 104 passed in 0.34s): test_pins_r15_names_labels.py::test_each_weak_context_word_makes_the_next_capitalised_word_a_name[individual] |
| PIN15-privacy-063 | NAME_GAPS | names.py:25 | N1 | old suite fails under the single flip, first failure test_names_guard.py::test_names_are_found_by_list_title_label_or_role_word[Testcase-Sample came-expected1] |
| PIN15-privacy-064 | PLACEHOLDER_CLASSES | redact.py:19 | N1 | old suite fails under the single flip, first failure test_js_vectors.py (collection error, KeyError) |
| PIN15-privacy-065 | US_STATES | rules.py:23 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-066 | RULE_MONTH | rules.py:130 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-067 | EPONYMS | synthetic.py:32 | P | flip one member dropped (Down syndrome); new test fails alone (1 failed, 104 passed in 0.24s): test_pins_r15_keys_synthetic.py::test_the_standard_notes_draw_ten_different_eponyms_and_down_syndrome_is_one |
| PIN15-privacy-068 | MEASUREMENTS | synthetic.py:45 | P | flip one member dropped (the IQ string); new test fails alone (1 failed, 104 passed in 0.23s): test_pins_r15_keys_synthetic.py::test_the_standard_notes_draw_ten_different_measurement_strings_and_the_iq_one_is_among_them |
| PIN15-privacy-069 | MONTHS | synthetic.py:49 | N1 | old suite fails under the single flip, first failure test_synthetic.py::test_pattern_kinds_are_all_removed_in_the_standard_notes[date] |
| PIN15-privacy-070 | MONTHS | temporal.py:19 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-071 | APOS | textutil.py:12 | P | flip curly apostrophe dropped; new test fails alone (1 failed, 104 passed in 0.29s): test_pins_r15_names_labels.py::test_a_curly_and_a_straight_apostrophe_both_stay_inside_a_token |
| PIN15-privacy-072 | LEFT | textutil.py:14 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| PIN15-privacy-073 | RIGHT | textutil.py:15 | N1 | old suite fails under the single flip, first failure test_examples.py::test_the_reports_made_with_the_synthetic_table_match_the_golden_files[a_pass_reduced] |
| VER26-002 | GENOARCH_SPEC_DIR gate | test_differential.py, test_golden.py (genoarch_gov) | F | wrong or unset folder skips with one sentence naming SF1_examples; real folder still runs and passes |
| U277 | split_chunks overlap | detect.py | N3 | proposal text in PATCH_NOTES.md section 3 |
| U278 | letters-only record number | rules.py | N3 | proposal text in PATCH_NOTES.md section 4 |
