# IMP87 patch notes: packages/genoarch_routing and packages/genoarch_routing_ext

Created 2026-12-25. Draft for the integration agent. Research use only; nothing here submits, deposits or sends anything. Everything below is proposed and
NOT applied: each shared file named here (`.github/`, the specification files, the register) is outside the paths of this wave, and the first item changes a
test that this wave may not weaken.

## 1. VER22-034: pyproject of `genoarch_routing_ext` (not applied, conflict of two wordings)

The reviewer's finding asks for a `[build-system]` table, `requires-python` and the test extras, as the sibling packages have. Two older statements say the
opposite:

* the program brief for builders ("pyproject.toml with name, version 0.1.0 and dependencies only"), which IMP66 followed;
* `packages/genoarch_routing_ext/tests/test_hygiene.py::test_pyproject_holds_only_name_version_and_dependencies`, which pins the exact key set and fails as soon
  as any of the three entries is added.

The steward rule is never to weaken a test, so the file was left as it is and the closure row is NOT_DONE. If the integration agent chooses the finding's
wording, both edits go together:

```toml
# packages/genoarch_routing_ext/pyproject.toml (proposed)
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "genoarch-routing-ext"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [unchanged]

[project.optional-dependencies]
# tests and tooling only
test = ["pytest>=8", "hypothesis>=6"]

[tool.setuptools.packages.find]
include = ["genoarch_routing_ext*"]
```

```python
# packages/genoarch_routing_ext/tests/test_hygiene.py, the last two assertions of the pin (proposed)
assert set(project) == {"name", "version", "requires-python", "dependencies", "optional-dependencies"} and project["requires-python"] == ">=3.10"
assert project["name"] == "genoarch-routing-ext" and project["version"] == "0.1.0"
assert set(data) == {"build-system", "project", "tool"}
```

The test extras name only what the tests import (`pytest`, and `hypothesis` for the property file, which `conftest.py` skips when it is missing). The package
imports `numpy` only through `genoarch_routing`, which already declares it. Python 3.10 syntax is already pinned by
`test_every_python_file_parses_with_python_310_syntax` in the same file. Whether a wheel builds from this table was not tried (no build tool in the shared
interpreters, UNVERIFIED).

## 2. SB7-21: CI for `SB7_examples`, SL10 criteria rows, ENG01 definition-of-ready entries (not applied)

**CI.** No change to `.github/workflows/ci.yml` is needed for the package suites: the step "Tests (one pytest session for each package under packages/)" runs
`python -m pytest -q "$pkg"` for every folder of `packages/`, and the Makefile target `test` does the same, so `packages/genoarch_routing` and
`packages/genoarch_routing_ext` already run there. The SB7 example files exist in the repository only as the fixture copies under
`packages/genoarch_routing/tests/fixtures/sb7` and `packages/genoarch_routing_ext/tests/fixtures/spec_sb7`; the specification folder itself is not in the
repository, so a CI step that runs the specification's own self-check script would need the folder path (`GENOARCH_SPEC_DIR`, see the open register row
OWN05-259) and is not proposed here. `.github/workflows/**` is an owner-only path (review tier 0).

**SL10 section 8.1 criteria rows (proposed).** SB7 section 8 names 36 checks under the ids D1 to D7 (8d), E1 to E7 (8e), F1 to F7 (8f), G1 to G7 (8g) and H1 to
H8 (8h). The SB7 conflicts table says 8d and 8f have no test; every one of the 36 ids now has a test of its own, all in `packages/genoarch_routing/tests/`. The
cross-output checks X1 to X8 have no test named after them (envelope and lint tests exist under other names; the mapping was not made, UNVERIFIED). Rows are
targets met on SYNTHETIC fixtures, not measured performance:

| id | row | check, in short | test |
|---|---|---|---|
| D1 | 8d | table file hash and row count match | `test_deposit.py::test_d1_table_bytes_hash_and_row_count_match_the_fixture` |
| D2 | 8d | class equals the sign-off string; unsigned items held back | `test_deposit.py::test_d2_classification_comes_from_the_signoff_and_unsigned_items_are_held_back` |
| D3 | 8d | seeded canary strings absent from every package file | `test_deposit.py::test_d3_canary_strings_appear_in_no_package_file` |
| D4 | 8d | denied without a live repository_deposit attestation | `test_deposit.py::test_d4_revoked_expired_or_wrong_scope_attestations_are_denied_with_no_package` |
| D5 | 8d | submitted stays false; checklist steps belong to a person | `test_deposit.py::test_d5_the_package_is_never_submitted_and_every_checklist_step_belongs_to_a_person` |
| D6 | 8d | genotype files refused for controlled-access targets | `test_deposit.py::test_d6_genotype_files_are_refused_for_controlled_access_targets_only`, `test_deposit.py::test_d6_r2_targets_are_skipped_not_built_and_unknown_targets_are_errors` |
| D7 | 8d | loss manifest lists what was dropped | `test_deposit.py::test_d7_the_loss_manifest_names_what_the_table_drops` |
| E1 | 8e | counts and p-values recompute; only the planted gene is significant | `test_cohort.py::test_e1_counts_and_p_values_recompute_and_only_the_planted_gene_is_significant` |
| E2 | 8e | families without linkage consent excluded and counted | `test_cohort.py::test_e2_families_without_linkage_consent_are_left_out_and_counted` |
| E3 | 8e | Bonferroni uses the declared gene count | `test_cohort.py::test_e3_bonferroni_uses_the_declared_gene_count` |
| E4 | 8e | twelve families abstain; recurrence list has no p-values | `test_cohort.py::test_e4_twelve_families_abstain_with_a_descriptive_recurrence_list` |
| E5 | 8e | neutral ratio of 1.4 abstains | `test_cohort.py::test_e5_a_neutral_ratio_of_1_4_abstains` |
| E6 | 8e | summary export has no case id and prints <5 | `test_cohort.py::test_e6_the_summary_has_no_case_id_and_small_cells_print_less_than_five` |
| E7 | 8e | only significant genes reach 8a, as symbols | `test_cohort.py::test_e7_only_significant_genes_reach_the_hand_off_as_symbols` |
| F1 | 8f | twenty cases equal the hand-worked counts | `test_yield.py::test_f1_counts_equal_the_hand_worked_fixture` |
| F2 | 8f | one entry moves exactly one case out of not reported | `test_yield.py::test_f2_entering_one_outcome_moves_exactly_one_case_out_of_not_reported` |
| F3 | 8f | CSV recomputes from the ledger; no case id or date; small cells print <5 | `test_yield.py::test_f3_the_csv_has_the_fixture_cells_and_no_case_reference_or_date` |
| F4 | 8f | stored analysis hash unchanged | `test_yield.py::test_f4_adding_an_entry_changes_the_ledger_and_nothing_else` |
| F5 | 8f | as-of replay | `test_yield.py::test_f5_as_of_a_month_replays_the_earlier_dashboard` |
| F6 | 8f | purge keeps counts | `test_yield.py::test_f6_after_a_purge_a_solved_case_still_counts_and_a_not_reported_case_disappears` |
| F7 | 8f | label present; bounds shown while not reported exceeds zero | `test_yield.py::test_f7_bounds_label_and_stalled_stage_agree_with_the_fixture` |
| G1 | 8g | order follows the tier rule | `test_matches.py::test_g1_the_order_and_tiers_equal_the_fixture` |
| G2 | 8g | no probability wording | `test_matches.py::test_g2_node_scores_are_labelled_and_the_word_probability_appears_only_in_the_label` |
| G3 | 8g | a planted extra term or gene in a draft is caught | `test_matches.py::test_g3_the_fixture_drafts_equal_the_fixture_texts_and_mention_nothing_beyond_the_export`, `test_matches.py::test_g3_a_planted_extra_term_or_gene_is_caught` |
| G4 | 8g | no outbound call; export state is one of two values | `test_matches.py::test_g4_no_outbound_call_and_only_two_export_states` |
| G5 | 8g | duplicate flagged once | `test_matches.py::test_g5_the_same_payload_from_two_nodes_is_flagged_once_on_the_later_match` |
| G6 | 8g | exact row message | `test_matches.py::test_g6_a_match_with_nothing_to_rank_by_gets_the_exact_row_message` |
| G7 | 8g | outcome log recomputes | `test_matches.py::test_g7_the_outcome_log_by_gene_recomputes_from_rows_and_drafts` |
| H1 | 8h | event ids are idempotent | `test_triggers.py::test_h1_event_ids_are_the_hash_of_kind_key_and_case_and_the_reingested_event_repeats` |
| H2 | 8h | nothing logged after withdrawal | `test_triggers.py::test_h2_the_log_counts_equal_the_fixture` |
| H3 | 8h | ranking and restart stages recompute | `test_triggers.py::test_h3_proposals_equal_the_fixture_and_every_one_is_open` |
| H4 | 8h | S19 restart mapping matches | `test_triggers.py::test_h4_the_restart_stages_equal_the_s19_snapshot` |
| H5 | 8h | one digest per ISO week | `test_triggers.py::test_h5_notices_batch_into_one_digest_per_case_and_iso_week` |
| H6 | 8h | withdrawal expires proposals | `test_triggers.py::test_h6_after_a_withdrawal_the_case_is_disarmed_and_its_open_proposal_expires` |
| H7 | 8h | no variant string or case id in any request | `test_triggers.py::test_h7_the_request_log_holds_no_variant_string_and_no_case_id` |
| H8 | 8h | retraction events keep DOI and flag only | `test_triggers.py::test_h8_a_retraction_event_keeps_the_doi_and_the_flag_only` |

**ENG01 section 13, Ready entries per SB7 row (proposed).** Items 1 to 6 of "Ready". Facts come from files read in this wave; anything else is UNVERIFIED.

| Ready item | 8d | 8e | 8f | 8g | 8h |
|---|---|---|---|---|---|
| 1 acceptance tests named | D1 to D7 | E1 to E7 | F1 to F7 | G1 to G7 | H1 to H8 (table above); the Steps-tab status of each row was not read, UNVERIFIED |
| 2 gating decisions resolved or default recorded | OWN05-175, OWN05-176, OWN05-177 (SB7-D1 to D3), open, defaults taken | OWN05-178 (SB7-D4), open, default taken | OWN05-179 (SB7-D5), open, default taken | OWN05-179 (SB7-D6), open, default taken | OWN05-179 (SB7-D7) and OWN05-180 (D-S08-2), open, defaults taken |
| 3 licence rows read from a primary source | no: archive terms unread (IMP66 SB7-06) | no: tool licences unread (IMP66 SB7-09) | not applicable (no outside resource) | no: ClinGen SOP and MME terms unread | no: ClinVar archive terms unread |
| 4 data class, egress ceiling, compute placement, cost class | cost class Free (SB7 section 9); the rest not found in a file read, UNVERIFIED | cost class Credits, price UNVERIFIED (SB7 section 9) | cost class Free (SB7 section 9) | cost class Free proposed by SB7 section 9 | proposals free; re-runs charge the dirty-set credits (SB7 section 9) |
| 5 fixtures with expected outputs, abstention specified | SYNTHETIC fixtures in both packages; closed reasons in SB7 section 5 | same | same | same | same |
| 6 estimate basis, dependencies, review tier, rollback | not assessed, UNVERIFIED | not assessed | not assessed | not assessed | not assessed |

A row that fails item 3 is not ready to start under ENG01; the rows above are built as drafts under recorded defaults, so the integration agent should read the
"Ready" column as a status of the decisions, not as a clearance to send or submit anything.

**Archive id (VER22-006, open register row OWN05-176).** The built attestation row has no archive id yet, so the store cannot tell one attestation per package from one per
archive. The README of `genoarch_routing_ext` and the docstring of `ScopePolicy` now say so. Which of the options of that row the platform follows is the owner's choice; this wave
changes no behaviour for it.

## 3. Nothing else is proposed

No golden file changed in this wave. No test of another package was added or edited. The README of `genoarch_routing_ext` carries the exact run command for its
walkthrough (ten sibling folders on `PYTHONPATH`), and a test runs it as written.
