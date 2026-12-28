# IMP104 screening record (PLAN15 R15-04, tranche A: intake and phenotyping)

IMP104 is a test-only wave. It screened 54 constants of `genoarch_intake` (28) and `genoarch_phenotyping` (26), each named by a script lead because no test
file mentions the name. No source file, README or shared file was edited.

Method per row: one small change to the constant (a "flip") in a working copy; the whole test suite of the package; the change undone with git (the working
tree was checked clean after every flip). Where the old suite stayed green, a new test was written in a file `test_pins_r15_<topic>.py` and shown to fail under the
same flip. Flips were screened in groups of up to eight with one suite run per group. A red group was attributed by re-running the failing tests under each flip
alone; the flips that stayed green were then run together once more (the confirm run), and the printed line of that run is the "old suite green" line below.
(The brief asks for halving a red group; attribution by single flips gives the same answer and was used instead.) Group labels P1 to P4 are phenotyping groups, I1 to
I4c intake groups.

A pin states the current value. Unless a test docstring says that a source names the value, a later change of the value is an owner or spec decision, not a bug.
A pin does not show that the value is right.

## Counts

| Result | Rows |
| --- | --- |
| PINNED (a new test fails under the flip, old suite green) | 25 (phenotyping 12, intake 13) |
| NOT_DONE, exercised without being named (an old test already fails under the flip) | 27 (phenotyping 14, intake 13) |
| NOT_DONE, no observable effect (constant read nowhere) | 2 (intake 016 and 022) |
| Total | 54 |

Rows 011 and 021 are PINNED through a second member of the same table: the first member was caught by an old test, the second was not.

## Possibly dead

* `ERA_FORMAT` (`ledger.py`) and the onset `TABLE_FORMAT` (`onset.py`) are read nowhere in the package; each format literal is repeated in a model type and in a data file.
* `COMPARISONS` (`expr.py`): the members `in` and `not in` are never matched, because the operator token pattern holds symbols only and the parser reads the keywords on a separate path. Dropping `not in` left the suite green.

## Tables with several members

A first round flipped one or two members of each table. A last round (groups I5 and P7, section below) added sixteen more members. Now every member was
flipped for STATUS_LETTER (4 of 4), PROVENANCE_KEYS (3 of 3), PER_VARIANT_KEYS (2 of 2), ASPECT_NAMES (3 of 3), ASPECT_ROOTS (3 of 3), REASON_OF_CLASS (6 of 6) and
PHENOTYPING_RULES (3 of 3). Not every member was flipped for PER_TEST_KEYS (3 of 5), KEY_RULE (5 of 24; the new test pins the whole table), N_TERMS_BINS (the first bin was
not), IC_TERTILES (`high` was not), COMPARISONS (3 of 8; two are unreachable) and UNIT_NAMES (1 of 4). A member that was not flipped is not shown to be pinned. The
new tests for 011, 019, 021, 026, 027, 028, 035, 038 and 051 to 054 cover every member of their table.

## Rows

| Row | Constant | First flip | Result |
| --- | --- | --- | --- |
| intake-001 | `MAX_PATHS` (intake, `_models.py:21`) | 20 -> 21 | NOT_DONE, exercised without being named. Old suite already fails: `test_bridge.py::test_paths_are_sorted_unique_and_capped` (screen I1: 47 failed, 1581 passed, 6 skipped in 34.14s). |
| intake-002 | `MAX_REFUSAL_PATHS` (intake, `engine.py:33`) | 20 -> 21 | NOT_DONE, exercised without being named. Old suite already fails: `test_engine.py::test_dangling_paths_sort_as_text_and_stop_at_twenty` (screen I1: 47 failed, 1581 passed, 6 skipped in 34.14s). |
| intake-003 | `MAX_SOURCE_CHARS` (intake, `expr.py:33`) | 2_000 -> 2_001 | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_expr_limits.py::test_an_expression_of_2000_characters_parses_and_one_of_2001_is_refused` fails under it (1 failed in 0.17s). Commit 94bf600885. |
| intake-004 | `MAX_NODES` (intake, `expr.py:34`) | 400 -> 401 | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_expr_limits.py::test_a_list_literal_of_399_items_is_400_nodes_and_parses_and_one_of_400_items_is_refused` fails under it (1 failed, 1 passed in 0.18s). Commit 94bf600885. |
| intake-005 | `MAX_STEPS` (intake, `expr.py:36`) | 200_000 -> 200_001 | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_expr_limits.py::test_evaluation_allows_200000_steps_and_stops_at_the_next_one` fails under it (1 failed, 2 passed in 0.35s). Commit 94bf600885. |
| intake-006 | `MAX_GESTATIONAL_WEEKS` (intake, `onset.py:42`) | 45 -> 46 | NOT_DONE, exercised without being named. Old suite already fails: `test_onset.py::test_gestational_days_invalid[46-0]` (screen I3b confirm: 2 failed, 1626 passed, 6 skipped in 33.20s). |
| intake-007 | `MAX_DURATION_CHARS` (intake, `onset.py:43`) | 40 -> 41 | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_onset_limits.py::test_a_duration_text_of_41_characters_is_refused_as_not_parseable` fails under it (1 failed, 2 passed in 0.24s). Commit d2886948c1. |
| intake-008 | `FILE_TYPE` (intake, `bridge.py:34`) | one letter of the file type text changed | NOT_DONE, exercised without being named. Old suite already fails: `test_bridge.py::test_both_parts_missing_with_a_file_type` (screen I1: 47 failed, 1581 passed, 6 skipped in 34.14s). |
| intake-009 | `PROVENANCE_KEYS` (intake, `bridge.py:39`) | last key removed from the tuple (second flip: first key removed) | NOT_DONE, exercised without being named. Old suite already fails: `test_bridge.py::test_convert_text_round_trip` (screen I2: 10 failed, 1618 passed, 6 skipped in 30.27s). |
| intake-010 | `CASE_ID_SALT` (intake, `bridge.py:49`) | salt text: version digit 1 -> 2 | PINNED. Old suite green under the flip (I2: 1628 passed, 6 skipped in 31.28s). New test `test_pins_r15_bridge_case_id.py::test_the_derived_ids_of_two_synthetic_references_are_the_pinned_ones` fails under it (1 failed in 0.24s). Commit 8682548077. |
| intake-011 | `RULE_SOURCE_PATHS` (intake, `bridge.py:79`) | first member (CS-08) removed, then second member (IN-02) removed | PINNED. Old suite green under the flip (I4c: 1674 passed, 6 skipped in 32.74s). New test `test_pins_r15_bridge_rule_paths.py::test_an_intake_rule_error_without_a_location_is_placed_on_the_status_and_the_list_it_concerns` fails under it (1 failed in 0.16s). Commit c1831f94cc. |
| intake-012 | `STATUS_LETTER` (intake, `corpus.py:30`) | status letter of ATTESTED_UNVERIFIED changed (second flip: NOT_APPLICABLE) | NOT_DONE, exercised without being named. Old suite already fails: `test_corpus.py::test_compact_form_reproduces_the_s19_expected_block_for_every_converted_case` (screen I1: 47 failed, 1581 passed, 6 skipped in 34.14s). |
| intake-013 | `CONTEXT_CHARS` (intake, `equivalence.py:23`) | 60 -> 61 | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_equivalence_window.py::test_a_difference_carries_sixty_characters_before_the_first_disagreement` fails under it (1 failed in 0.56s). Commit c5753970d3. |
| intake-014 | `COMPARISONS` (intake, `expr.py:41`) | member ">=" removed (earlier flip: "not in" removed, suite stayed green; second flip: "<" removed) | NOT_DONE, exercised without being named. Old suite already fails: `test_corpus.py (collection error, TableError: the default rule table uses the dropped members)` (screen I3b and I4: 5 errors in 1.10s; 5 errors in 1.21s). Members 'in' and 'not in' are never matched as operator tokens (expr.py reads keywords on a separate path): a dropped 'not in' left the suite green. Possibly dead members. |
| intake-015 | `HANDOFF_VERSION` (intake, `handoff.py:30`) | "1" -> "2" | NOT_DONE, exercised without being named. Old suite already fails: `test_handoff.py::test_run_on_a_case_without_a_snapshot_passes_the_coordinate_and_abstains_on_the_c_change` (screen I1: 47 failed, 1581 passed, 6 skipped in 34.14s). |
| intake-016 | `ERA_FORMAT` (intake, `ledger.py:38`) | "/1" -> "/2" in the format name | NOT_DONE, no observable effect: the constant is read nowhere: the scan finds only its definition; the literal is repeated in the EraDoc model type and in the era table file. A flip of both never-read constants together: old suite and new pins green (1683 passed, 6 skipped in 29.96s). |
| intake-017 | `PER_TEST_KEYS` (intake, `ledger.py:188`) | last key removed from the set (second flip: first key removed) | NOT_DONE, exercised without being named. Old suite already fails: `test_engine_properties.py::test_the_ledger_has_one_entry_per_item_and_a_decline_never_changes_the_triage_result` (screen I1: 47 failed, 1581 passed, 6 skipped in 34.14s). |
| intake-018 | `PER_VARIANT_KEYS` (intake, `ledger.py:189`) | one of the two keys removed (second flip: the other) | NOT_DONE, exercised without being named. Old suite already fails: `test_engine_properties.py::test_the_ledger_has_one_entry_per_item_and_a_decline_never_changes_the_triage_result` (screen I2: 10 failed, 1618 passed, 6 skipped in 30.27s). |
| intake-019 | `KEY_RULE` (intake, `ledger.py:192`) | rule of the assembly key R19 -> R18 | PINNED. Old suite green under the flip (I2: 1628 passed, 6 skipped in 31.28s). New test `test_pins_r15_ledger_rules.py::test_a_declined_assembly_suppresses_the_request_of_rule_r19_and_no_other` fails under it (1 failed, 2 passed in 0.41s). Commit 85ae1e1ab7. |
| intake-020 | `RULE_KEYS` (intake, `ledger.py:198`) | rule keys overwrite instead of accumulate | PINNED. Old suite green under the flip (I2: 1628 passed, 6 skipped in 31.28s). New test `test_pins_r15_ledger_rules.py::test_the_sample_request_stays_open_while_one_of_its_five_items_is_still_unknown` fails under it (1 failed in 0.33s). Commit 85ae1e1ab7. |
| intake-021 | `STATUS_ANSWER` (intake, `ledger.py:277`) | first member (NONE_REPORTED) changed, then second member (LISTED) changed | PINNED. Old suite green under the flip (I4c: 1674 passed, 6 skipped in 32.74s). New test `test_pins_r15_ledger_rules.py::test_the_prior_tests_answer_follows_the_status_word[LISTED-ANSWERED]` fails under it (1 failed, 7 passed in 0.27s). Commit 36585edab4. |
| intake-022 | `TABLE_FORMAT (onset)` (intake, `onset.py:40`) | "/1" -> "/2" in the format name | NOT_DONE, no observable effect: the constant is read nowhere: the scan finds only its definition; the literal is repeated in the onset table model type and in the onset table file. A flip of both never-read constants together: old suite and new pins green (1683 passed, 6 skipped in 29.96s). |
| intake-023 | `UNIT_NAMES` (intake, `onset.py:53`) | unit "year" removed | NOT_DONE, exercised without being named. Old suite already fails: `test_onset.py (collection error, TableError at import of the default onset table)` (screen single flip, -x: 1 error in 0.57s). |
| intake-024 | `TABLE_FORMAT (rule table)` (intake, `table.py:49`) | format name "/1" -> "/2" | NOT_DONE, exercised without being named. Old suite already fails: `test_corpus.py (collection error, TableError at import of the default rule table)` (screen single flip, -x: 1 error in 0.32s). |
| intake-025 | `CASE_SCOPE` (intake, `table.py:52`) | scope name "case" -> "cases" | NOT_DONE, exercised without being named. Old suite already fails: `test_corpus.py (collection error, TableError: unknown scope)` (screen single flip, -x: 1 error in 0.40s). |
| intake-026 | `EXTRA_PROPERTIES` (intake, `table.py:53`) | one extra property removed | PINNED. Old suite green under the flip (I1: 1628 passed, 6 skipped in 30.31s). New test `test_pins_r15_table_checks.py::test_a_rule_may_read_each_of_the_two_extra_case_properties_as_a_list[absent_phenotypes]` fails under it (1 failed, 17 passed in 0.44s). Commit 205c623442. |
| intake-027 | `MODEL_LITERALS` (intake, `table.py:594`) | one entry removed (basis) | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_table_checks.py::test_the_code_lists_that_are_compared_with_the_models_are_the_ten_current_ones` fails under it (1 failed in 0.25s). Commit 205c623442. |
| intake-028 | `SCHEMA_SETS` (intake, `table.py:606`) | one set removed (RAW_DATA_KINDS) | PINNED. Old suite green under the flip (I3c: 1628 passed, 6 skipped in 34.35s). New test `test_pins_r15_table_checks.py::test_the_named_sets_that_are_compared_with_the_schema_package_are_the_four_current_ones` fails under it (1 failed, 11 passed in 0.30s). Commit 205c623442. |
| phenotyping-029 | `NEXT_EVIDENCE_MAX` (phenotyping, `constants.py:56`) | 3 -> 2 | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_variant_b_abstains_with_the_exact_message_of_the_spec` (screen P1: 45 failed, 259 passed, 2 skipped, 21 errors in 9.86s). |
| phenotyping-030 | `MAX_ABBREVIATION_LETTERS` (phenotyping, `lexicon.py:23`) | limit 6 -> 7 | PINNED. Old suite green under the flip (P1: 325 passed, 2 skipped in 9.70s). New test `test_pins_r15_lexicon.py::test_a_six_letter_capital_word_is_an_abbreviation_and_a_seven_letter_one_is_not` fails under it (1 failed in 0.02s). Commit 652c59135e. |
| phenotyping-031 | `LEXICAL_RULES_VERSION` (phenotyping, `_version.py:5`) | version 1 -> 2 | PINNED. Old suite green under the flip (P1: 325 passed, 2 skipped in 9.70s). New test `test_pins_r15_revision_label.py::test_the_lexical_rules_version_is_one_and_leads_the_rules_part_of_the_revision_label` fails under it (1 failed in 0.06s). Commit c1ac6ab148. |
| phenotyping-032 | `ASPECT_NAMES` (phenotyping, `aspects.py:19`) | last name removed (second flip: first name removed) | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_golden.py::test_the_worked_example_negation_needs_the_reviewer_to_enter_the_profile` (screen P1: 45 failed, 259 passed, 2 skipped, 21 errors in 9.86s). |
| phenotyping-033 | `REASON_OF_CLASS` (phenotyping, `assertion.py:24`) | one cue class mapped to another reason (second flip and three more: other cue classes) | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_assertion.py::test_other_cues_are_present_but_held[If myopia develops, refer.-hypothetical]` (screen P1: 45 failed, 259 passed, 2 skipped, 21 errors in 9.86s). |
| phenotyping-034 | `REASON_ORDER` (phenotyping, `assertion.py:28`) | uncertain and hypothetical swapped in the order tuple | PINNED. Old suite green under the flip (P2: 325 passed, 2 skipped in 9.68s). New test `test_pins_r15_assertion_order.py::test_an_uncertain_and_a_hypothetical_cue_report_uncertain_first` fails under it (1 failed in 0.06s). Commit adb1d9ea6b. |
| phenotyping-035 | `ACTIONS_OF_CODE` (phenotyping, `bridge.py:28`) | one action dropped from the actions of the first abstention code | PINNED. Old suite green under the flip (P1: 325 passed, 2 skipped in 9.70s). New test `test_pins_r15_schema_bridge.py::test_each_abstention_code_lists_its_pinned_resolving_actions_in_order[SET_TOO_LARGE-actions4]` fails under it (1 failed, 4 passed in 0.03s). Commit 7d4eca29b5. |
| phenotyping-036 | `CALIBRATION_FORMAT` (phenotyping, `conformal.py:20`) | one letter of the format name changed | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_golden.py::test_the_calibration_file_is_what_the_fixture_writes_and_is_labelled_synthetic` (screen P1: 45 failed, 259 passed, 2 skipped, 21 errors in 9.86s). |
| phenotyping-037 | `WILDCARD` (phenotyping, `conformal.py:21`) | wildcard "*" -> "~" | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_a_stratum_below_the_minimum_merges_into_a_coarser_one` (screen P2: 14 failed, 258 passed, 2 skipped, 53 errors in 10.49s). |
| phenotyping-038 | `ANTONYM_PREFIX_PAIRS` (phenotyping, `constants.py:46`) | one antonym pair removed | PINNED. Old suite green under the flip (P2: 325 passed, 2 skipped in 9.68s). New test `test_pins_r15_antonyms.py::test_the_pair_list_is_the_current_one` fails under it (1 failed in 0.04s). Commit 919a4959a5. |
| phenotyping-039 | `N_TERMS_BINS` (phenotyping, `constants.py:54`) | lower bound of the last bin 13 -> 14 | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_n_terms_bins[13-n13+]` (screen P3: 8 failed, 264 passed, 2 skipped, 53 errors in 9.90s). |
| phenotyping-040 | `IC_TERTILES` (phenotyping, `constants.py:55`) | label "mid" -> "med" | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_ic_mass_tertiles[6000000-mid]` (screen P3: 8 failed, 264 passed, 2 skipped, 53 errors in 9.90s). |
| phenotyping-041 | `REASON_PROCEED_A` (phenotyping, `constants.py:74`) | one letter of the code changed | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_a_complete_ranking_inside_the_set_is_fine` (screen P4: 17 failed, 308 passed, 2 skipped in 12.36s). |
| phenotyping-042 | `REASON_PROCEED_B` (phenotyping, `constants.py:77`) | one letter of the code changed | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_rule_b_proceeds_at_or_above_tau` (screen P4: 17 failed, 308 passed, 2 skipped in 12.36s). |
| phenotyping-043 | `MSG_SET_EMPTY` (phenotyping, `constants.py:98`) | one letter added to a word of the message text | PINNED. Old suite green under the flip (P4: 325 passed, 2 skipped in 10.16s). New test `test_pins_r15_gate_words.py::test_an_empty_conformal_set_abstains_with_the_pinned_sentence_and_nothing_after_it` fails under it (1 failed in 0.05s). Commit 2b3b5cc683. |
| phenotyping-044 | `ASPECT_ROOTS` (phenotyping, `hpo_tables.py:16`) | onset root id: last digit changed | PINNED. Old suite green under the flip (P1: 325 passed, 2 skipped in 9.70s). New test `test_pins_r15_hpo_tables.py::test_the_default_roots_pick_the_three_branches_of_a_graph_that_holds_them` fails under it (1 failed in 0.05s). Commit 1064b36380. |
| phenotyping-045 | `ASPECTS_FORMAT` (phenotyping, `hpo_tables.py:17`) | one letter of the format name changed | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_hygiene.py::test_the_readme_example_runs_and_prints_what_the_readme_shows` (screen P2: 14 failed, 258 passed, 2 skipped, 53 errors in 10.49s). |
| phenotyping-046 | `REPLACED_BY_FORMAT` (phenotyping, `hpo_tables.py:18`) | one letter of the format name changed | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_hygiene.py::test_the_readme_example_runs_and_prints_what_the_readme_shows` (screen P3: 8 failed, 264 passed, 2 skipped, 53 errors in 9.90s). |
| phenotyping-047 | `TABLE_VERSION (hpo tables)` (phenotyping, `hpo_tables.py:19`) | table version 1 -> 2 | PINNED. Old suite green under the flip (P3: 325 passed, 2 skipped in 7.99s). New test `test_pins_r15_hpo_tables.py::test_both_tables_carry_version_one_and_their_format_name` fails under it (1 failed, 1 passed in 0.05s). Commit 1064b36380. |
| phenotyping-048 | `PROCEED_CODES` (phenotyping, `models.py:39`) | second proceed code removed | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_gate.py::test_rule_b_proceeds_at_or_above_tau` (screen P2: 14 failed, 258 passed, 2 skipped, 53 errors in 10.49s). |
| phenotyping-049 | `PHENOTYPING_RULES` (phenotyping, `models.py:41`) | one letter of one rule text removed (second flip: a word of another rule text) | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_schema_bridge.py::test_models_enforce_the_cross_field_rules` (screen P3: 8 failed, 264 passed, 2 skipped, 53 errors in 9.90s). |
| phenotyping-050 | `EXTRACTOR_NAME` (phenotyping, `proposer.py:28`) | "lexical" -> "lexicon" | NOT_DONE, exercised without being named. Old suite already fails: `test_phen_proposer.py::test_extractor_is_named_lexical_and_confidence_is_below_one` (screen P2: 14 failed, 258 passed, 2 skipped, 53 errors in 10.49s). |
| phenotyping-051 | `STOPWORDS` (phenotyping, `text.py:21`) | one stop word removed | PINNED. Old suite green under the flip (P2: 325 passed, 2 skipped in 9.68s). New test `test_pins_r15_text.py::test_the_stop_word_list_is_the_current_one` fails under it (1 failed in 0.03s). Commit 88886c3d97. |
| phenotyping-052 | `SPELLING_RULES` (phenotyping, `text.py:27`) | one spelling rule removed | PINNED. Old suite green under the flip (P3: 325 passed, 2 skipped in 7.99s). New test `test_pins_r15_text.py::test_the_spelling_table_has_fifteen_rules` fails under it (1 failed, 23 passed in 0.04s). Commit 88886c3d97. |
| phenotyping-053 | `IRREGULAR` (phenotyping, `text.py:32`) | one irregular plural removed | PINNED. Old suite green under the flip (P3: 325 passed, 2 skipped in 7.99s). New test `test_pins_r15_text.py::test_the_three_irregular_plurals_stem_to_their_singular[teeth-tooth]` fails under it (1 failed, 40 passed in 0.13s). Commit 88886c3d97. |
| phenotyping-054 | `ABBREVIATION_DOTS` (phenotyping, `text.py:33`) | one abbreviation removed from the list | PINNED. Old suite green under the flip (P4: 325 passed, 2 skipped in 10.16s). New test `test_pins_r15_text.py::test_the_abbreviation_list_is_the_current_one` fails under it (1 failed, 43 passed in 0.07s). Commit 88886c3d97. |

## Last round: sixteen more members, all caught

Run after the 25 pins were committed. Group I5 (intake) printed `136 failed, 1547 passed, 6 skipped in 24.57s`; group P7 (phenotyping) printed
`85 failed, 333 passed, 2 skipped in 8.34s`; each flip was then re-run alone and failed the test named. Eleven are caught by old tests, five by the new pins.

| Group | Flip | Table | Change | Caught by |
| --- | --- | --- | --- | --- |
| I5 | 012c | STATUS_LETTER | letter of PRESENT changed | old: test_corpus.py::test_compact_form_reproduces_the_s19_expected_block_for_every_converted_case |
| I5 | 012d | STATUS_LETTER | letter of MISSING changed | old: the same test |
| I5 | 017c | PER_TEST_KEYS | test_coverage removed | old: test_engine_properties.py::test_the_ledger_has_one_entry_per_item_and_a_decline_never_changes_the_triage_result |
| I5 | 009c | PROVENANCE_KEYS | hpo_ontology_version removed | old: test_bridge.py::test_convert_text_round_trip |
| I5 | 019b | KEY_RULE | onset R05 -> R04 | new: test_pins_r15_ledger_rules.py::test_the_rule_of_every_item_is_the_current_one |
| I5 | 019c | KEY_RULE | prior_variants R12 -> R11 | new: the same test |
| I5 | 019d | KEY_RULE | parents R14 -> R13 | new: test_pins_r15_ledger_rules.py::test_a_rule_that_covers_several_items_keeps_all_of_them_in_item_order[R13-keys0] |
| I5 | 019e | KEY_RULE | ancestry R18 -> R17 | old: test_ledger.py::test_a_declined_item_moves_its_request_to_the_suppressed_list_and_the_others_stay |
| P7 | 032c | ASPECT_NAMES | onset removed | old: test_phen_golden.py::test_a_golden_file_alone_reproduces_its_output[g01_worked_example] |
| P7 | 033f | REASON_OF_CLASS | neg_pre mapped to uncertain | old: test_phen_assertion.py::test_a_negation_covers_a_list |
| P7 | 039b | N_TERMS_BINS | second bin (4, 6) -> (4, 7) | old: test_phen_gate.py::test_n_terms_bins[7-n7-12] |
| P7 | 039c | N_TERMS_BINS | third bin (7, 12) -> (8, 12) | old: the same test |
| P7 | 040b | IC_TERTILES | low -> lo | old: test_phen_gate.py::test_ic_mass_tertiles[0-low] |
| P7 | 044b | ASPECT_ROOTS | inheritance id: last digit changed | new: test_pins_r15_hpo_tables.py::test_both_tables_carry_version_one_and_their_format_name |
| P7 | 044c | ASPECT_ROOTS | modifier id: last digit changed | new: the same test |
| P7 | 038b | ANTONYM_PREFIX_PAIRS | the first pair removed | old: test_phen_golden.py::test_a_golden_file_alone_reproduces_its_output[g06_typed_ids] |
