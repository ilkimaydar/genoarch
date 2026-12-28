"""The note copies S09's six states and attaches evidence without owning a verdict (S18 sections 1, 2 and 4; checks A, B and D of the reference script)."""

from __future__ import annotations

import copy
import json

from genoarch_feasibility import ReplayPrecedentSource, SourceError, check_note, parse_request
from genoarch_feasibility.vocab import MODALITY_ROWS, RESOLVES_WITH, TEXTS

from . import builders as B
from .helpers import example_target, run_target


def rows_of(note):
    return {row["modality"]: (row["s09_state"], row["unmet"]) for row in note["rows"]}


def expected_states(mechanism, facts):
    """An independent re-derivation from S09's table (the reference table and its conditions), written out here and not taken from S09's fit function."""
    out = {}
    for row, by_class in B.S09.TABLE.items():
        symbols = {by_class[name] for name in mechanism}
        if "x" in symbols:
            out[row] = ("blocked", [])
        elif symbols == {"+"}:
            values = [facts.get(key) for key in B.S09.CONDITIONS[row]]
            if any(value is False for value in values):
                out[row] = ("not_applicable", [])
            elif all(value is True for value in values):
                out[row] = ("supported", [])
            else:
                out[row] = ("conditional", [key for key, value in zip(B.S09.CONDITIONS[row], values) if value is not True])
        else:
            out[row] = ("not_offered", [])
    return out


def test_six_rows_in_s09s_order_on_every_note_that_has_rows(notes):
    for target_id in ("T1", "T2", "T4", "T6"):
        assert [row["modality"] for row in notes[target_id]["rows"]] == list(MODALITY_ROWS), target_id
    for target_id in ("T3", "T5", "T7"):
        assert "rows" not in notes[target_id]


def test_each_state_and_unmet_list_equals_the_independent_rederivation(notes):
    t1 = {"residual_protein_or_premature_stop": True, "variant_alters_splicing_with_evidence": True, "pathway_context_available": True}
    assert rows_of(notes["T1"]) == expected_states({"LoF"}, t1)
    assert rows_of(notes["T2"]) == expected_states({"GoF"}, {"heterozygous": True})
    assert rows_of(notes["T4"]) == expected_states({"DN"}, {"heterozygous": False, "partial_loss_tolerated": False})
    assert rows_of(notes["T6"]) == expected_states({"LoF"}, {})


def test_the_worked_example_of_the_spec_section_2_is_reproduced(notes):
    """S18 section 2, worked example: S09 states, then the redirect_splicing row with 9b reach, 9c categories and the precedent counts."""
    states = rows_of(notes["T1"])
    assert states["augment_or_replace"] == ("conditional", ["delivery_feasible", "coding_sequence_fits_vector"])
    assert states["potentiate_correct_readthrough"][0] == "supported" and states["redirect_splicing"] == ("conditional", ["frame_preserved_if_skipping"])
    assert states["allele_selective_reduction"][0] == states["total_reduction"][0] == "blocked" and states["substrate_or_pathway_offset"][0] == "supported"
    row = {r["modality"]: r for r in notes["T1"]["rows"]}["redirect_splicing"]["evidence"]
    assert row["reach"][0]["reach_state"] == "conditional"
    assert row["criteria"] == [{"approach": "splice_correction", "category": "partly_met"}, {"approach": "exon_skipping", "category": "not_met"}]
    assert (row["precedent"]["literature"], row["precedent"]["individual_patient"], row["precedent"]["registered"]) == (
        2,
        1,
        {"interventional": 1, "observational": 0},
    )
    assert notes["T1"]["screen_state"] == "NOTE_ISSUED" and notes["T1"]["linked_pairs"] == 1
    blocked = [r for r in notes["T1"]["rows"] if r["s09_state"] == "blocked"]
    assert len(blocked) == 2 and all("evidence" not in r for r in blocked)


def test_the_step_does_not_run_when_s09_abstains(example_run, notes):
    result, source = example_run
    note = notes["T3"]
    assert (note["status"], note["screen_state"], note["skipped_reason"]) == ("SKIPPED", "SKIPPED", "upstream_abstained")
    assert note["upstream"] == {"stage": "S09", "code": "MECHANISM_UNKNOWN"} and note["resolves_with"] == ["run_upstream_step"]
    assert "rows" not in note and note["outbound_queries"] == [] and note["text"] == TEXTS["skipped_upstream"]
    asked = {call[0] for call in source.calls}
    assert asked == {"T1", "T2", "T6"}, "the source must be asked only for notes that run: not for the skip, the table finding, the abstention or the refusal"


def test_a_mechanism_conflict_is_carried_unchanged_and_asks_nothing(bundle):
    raw = example_target(bundle, "T3")
    raw["s09"] = B.make_s09(B.RUN_ID, {"LoF", "GoF"}, {})
    spy = ReplayPrecedentSource({})
    note, _, _ = run_target(bundle, raw, source=spy)
    assert note["screen_state"] == "SKIPPED" and note["upstream"]["code"] == "MECHANISM_CONFLICT" and spy.calls == []


def test_no_tissue_abstains_with_the_exact_text_keeps_gene_facts_and_asks_nothing(example_run, notes):
    note = notes["T5"]
    abstention = note["abstentions"][0]
    assert note["status"] == "ABSTAINED" and note["screen_state"] == "ABSTAINED" and abstention["code"] == "NO_TISSUE"
    assert abstention["message"] == TEXTS["abstain_no_tissue"] + " " + TEXTS["ending"]
    assert set(abstention["resolves_with"]) <= set(RESOLVES_WITH) and abstention["resolves_with"] == ["provide_affected_tissue", "run_upstream_step"]
    assert note["gene_facts"]["cds_length_nt"] == 1800 and "rows" not in note and note["outbound_queries"] == [] and note["deferred_slots"] == []
    assert "T5" not in {call[0] for call in example_run[1].calls}


def test_a_table_with_no_row_is_a_finding_with_six_states_and_no_evidence(notes):
    note = notes["T4"]
    assert (note["screen_state"], note["status"]) == ("NOT_OFFERED", "SUCCEEDED")
    assert note["text"] == TEXTS["not_offered"] and note["fixed"] == ["not_offered", "genome_editing_not_assessed", "ending"]
    assert all("evidence" not in row for row in note["rows"]) and note["outbound_queries"] == [] and note["documents"] == [] and "handoff" not in note


def test_evidence_appears_on_supported_and_conditional_rows_only(notes):
    for note in notes.values():
        for row in note.get("rows", []):
            assert (row.get("evidence") is not None) == (
                row["s09_state"] in ("supported", "conditional") and note["screen_state"] in ("NOTE_ISSUED", "NOTE_WITH_GAPS")
            )


def test_a_record_that_matches_a_blocked_row_is_a_flag_for_a_person_and_changes_no_state(notes):
    flagged = {row["modality"]: row for row in notes["T2"]["rows"]}["augment_or_replace"]
    assert flagged["s09_state"] == "blocked" and flagged["relation_to_s09"] == "inconsistent" and "evidence" not in flagged
    assert flagged["flag"] == {"text_id": "conflict_flag", "text": TEXTS["conflict_flag"], "record_ids": ["SYN-PM-0007"]}
    assert not [row for row in notes["T1"]["rows"] if "relation_to_s09" in row]


def test_the_three_deferred_items_and_the_genome_editing_line_are_fixed_text(notes):
    assert {slot["id"]: slot["state"] for slot in notes["T1"]["deferred_slots"]} == {
        "null_genotype_immunogenicity": "not_assessed_v1", "allele_linkage_phasing": "not_assessed_v1", "cell_type_resolved_expression": "not_assessed_v1",
    }  # fmt: skip
    assert "genome_editing_not_assessed" in notes["T1"]["fixed"] and all(slot["text_id"] == "deferred_slot" for slot in notes["T1"]["deferred_slots"])


def test_the_handoff_statement_and_ending_are_on_every_note_with_candidate_rows_and_nowhere_else(notes):
    for target_id, note in notes.items():
        has_rows = note["screen_state"] in ("NOTE_ISSUED", "NOTE_WITH_GAPS")
        assert ("handoff" in note["fixed"]) == has_rows == ("handoff" in note), target_id
        assert "ending" in note["fixed"]
        if has_rows:
            assert note["handoff"] == TEXTS["handoff"]


def test_gene_facts_are_descriptive_only_and_vector_capacity_is_not_here(notes):
    facts = notes["T1"]["gene_facts"]
    assert (
        set(facts) == {"mane_select", "cds_length_nt", "n_coding_exons", "genomic_span_nt", "isoform_scope", "source"}
        and facts["isoform_scope"] == "mane_select_only"
    )
    assert "capacity" not in json.dumps(facts) and "fits" not in json.dumps(facts)


def test_the_s21_frame_and_therapy_triage_are_verbatim_echoes(bundle, notes):
    s21 = example_target(bundle, "T1")["s21"]
    assert notes["T1"]["population"] == {"epidemiology": s21["epidemiology"], "population": s21["population"]}
    assert notes["T1"]["therapy_on_record"] == s21["therapy_triage"]
    assert not any("gnomad" in key.lower() or "allele_freq" in key.lower() for key in json.loads(json.dumps(notes["T1"])).keys())
    assert notes["T3"].get("population") is None and notes["T4"]["population"] is None


def test_the_mechanism_is_s09s_own_and_9bs_expression_condition_is_shown_as_given(bundle, notes):
    assert notes["T1"]["mechanism"] == {"set": ["LoF"], "tier": 2, "moi": "AR"}
    cell = {row["modality"]: row for row in notes["T1"]["rows"]}["redirect_splicing"]["evidence"]["reach"][0]
    assert {"id": "target_expressed_in_tissue", "state": "met", "strength": None} in cell["conditions"]


def test_regulatory_pointers_carry_id_version_and_flags_only_and_are_hidden_before_they_were_recorded(bundle, notes):
    pointers = notes["T1"]["documents"]
    assert [p["reg_id"] for p in pointers] == ["US-PLAUSIBLE-MECHANISM-DRAFT", "US-INDIVIDUALIZED-ASO-DRAFT", "US-ORPHAN-DESIGNATION"]
    assert all(set(p) == {"reg_id", "table_version", "verified", "signed_off"} and p["table_version"] == "SYN-reg-0.1" for p in pointers)
    early, _, _ = run_target(bundle, example_target(bundle, "T1"), bundle["precedent_fixtures"]["T1"], asof="2024-12-31")
    assert early["documents"] == [] and "UNVERIFIED:documents:id_not_in_table_at_asof" in early["unverified"]


def test_the_standing_lines_are_on_every_note_that_read_a_table_or_a_vocabulary(notes):
    for target_id in ("T1", "T2", "T4", "T5", "T6"):
        assert {"UNVERIFIED:technology_vocabulary:reviewer_sign_off_pending", "UNVERIFIED:precedent_recall:retrieval_recall_unmeasured",
                "UNVERIFIED:s09_table:expert_sign_off_pending"} <= set(notes[target_id]["unverified"]), target_id  # fmt: skip
    assert notes["T3"]["unverified"] == [] and notes["T7"]["unverified"] == []


def test_a_failed_literature_lookup_is_a_typed_gap_never_zero(notes):
    note = notes["T6"]
    candidates = [r for r in note["rows"] if r["s09_state"] in ("supported", "conditional") and r["modality"] != "substrate_or_pathway_offset"]
    assert note["screen_state"] == "NOTE_WITH_GAPS" and candidates
    for row in candidates:
        precedent = row["evidence"]["precedent"]
        assert (
            precedent["literature"] is None and precedent["individual_patient"] is None and precedent["registered"] == {"interventional": 0, "observational": 0}
        )
        assert precedent["status"] == "partial" and precedent["text_id"] == "error_not_assessed" and precedent["gaps"] == ["pubmed_error"]
    assert all(set(g["resolves_with"]) <= set(RESOLVES_WITH) for g in note["gaps"]) and len(note["gaps"]) == 3


def test_both_sources_failing_or_absent_gives_not_assessed_error_with_null_counts(bundle):
    for source in (ReplayPrecedentSource({}), None):  # a source that fails as a whole, and no source at all
        note, _, _ = run_target(bundle, example_target(bundle, "T1"), source=source)
        precedent = {r["modality"]: r for r in note["rows"]}["redirect_splicing"]["evidence"]["precedent"]
        assert (
            precedent["status"] == "NOT_ASSESSED_ERROR"
            and precedent["literature"] is None
            and precedent["registered"] is None
            and note["screen_state"] == "NOTE_WITH_GAPS"
        )
    assert issubclass(SourceError, Exception)


def test_an_empty_result_is_none_retrieved_with_the_fixed_caveat_and_is_not_a_gap(bundle):
    empty = {"pubmed": {"status": "ok", "records": []}, "registry": {"status": "ok", "records": []}}
    note, _, _ = run_target(bundle, example_target(bundle, "T1"), empty)
    precedent = {r["modality"]: r for r in note["rows"]}["redirect_splicing"]["evidence"]["precedent"]
    assert precedent["status"] == "none_retrieved" and precedent["literature"] == 0 and note["screen_state"] == "NOTE_ISSUED"
    assert "not evidence that none exist" in TEXTS[precedent["text_id"]]


def test_the_egress_ceiling_limits_the_keys_and_leaves_states_unchanged(bundle, notes):
    raw, fixture = example_target(bundle, "T1"), bundle["precedent_fixtures"]["T1"]
    e1, _, _ = run_target(bundle, raw, fixture, egress_ceiling="E1")
    e0, _, _ = run_target(bundle, raw, fixture, egress_ceiling="E0")
    literature = {r["modality"]: r for r in e1["rows"]}["redirect_splicing"]["evidence"]["precedent"]["literature"]
    assert len(e1["outbound_queries"]) == 1 and set(e1["outbound_queries"][0]["keys"]) == {"gene_symbol", "keyword"} and literature == 1
    assert (
        "SYN-PM-0002" not in {c["id"] for c in e1["classified"]}
        and e1["screen_state"] == "NOTE_WITH_GAPS"
        and any(g["item"] == "disease_key" for g in e1["gaps"])
    )
    assert e0["outbound_queries"] == [] and any(g["item"] == "pubmed" for g in e0["gaps"])
    assert rows_of(e1) == rows_of(notes["T1"]) == rows_of(e0)
    e0_precedent = {r["modality"]: r for r in e0["rows"]}["redirect_splicing"]["evidence"]["precedent"]
    assert e0_precedent["literature"] is None and e0_precedent["text_id"] == "off_by_ceiling"


def test_two_queries_with_closed_keys_and_no_identifier_are_recorded_for_a_note_that_runs(notes):
    queries = notes["T1"]["outbound_queries"]
    assert [tuple(sorted(q["keys"])) for q in queries] == [("gene_symbol", "keyword"), ("disease_id", "keyword")] and all(
        q["source"] == "pubmed" for q in queries
    )
    assert "@" not in json.dumps(queries)


def test_a_missing_gene_facts_block_is_a_typed_gap_not_a_zero(bundle):
    raw = example_target(bundle, "T1")
    del raw["gene_facts"]
    note, _, _ = run_target(bundle, raw, bundle["precedent_fixtures"]["T1"])
    assert (
        "gene_facts" not in note
        and any(g["item"] == "gene_facts" and g["state"] == "not_run" for g in note["gaps"])
        and note["screen_state"] == "NOTE_WITH_GAPS"
    )


def test_missing_9a_9b_9c_blocks_are_typed_gaps(bundle):
    raw = example_target(bundle, "T1")
    for key in ("mechanism_map", "reach_map", "oligo_criteria"):
        del raw["s09"][key]
    note, _, _ = run_target(bundle, raw, bundle["precedent_fixtures"]["T1"])
    row = {r["modality"]: r for r in note["rows"]}["redirect_splicing"]["evidence"]
    assert (row["sensitivity"], row["reach"], row["criteria"]) == ("not_run", "not_run", "not_run")
    assert {g["item"] for g in note["gaps"]} == {"mechanism_map", "reach_map", "oligo_criteria"} and note["screen_state"] == "NOTE_WITH_GAPS"
    assert rows_of(note) == expected_states(
        {"LoF"}, {"residual_protein_or_premature_stop": True, "variant_alters_splicing_with_evidence": True, "pathway_context_available": True}
    )


def test_input_ordering_changes_neither_row_order_nor_row_content(bundle, notes):
    raw = example_target(bundle, "T1")
    for key in ("supported", "conditional", "blocked"):
        raw["s09"]["modalities"][key].reverse()
    raw["s09"]["reach_map"]["cells"].reverse()
    fixture = copy.deepcopy(bundle["precedent_fixtures"]["T1"])
    fixture["pubmed"]["records"].reverse()
    fixture["registry"]["records"].reverse()
    note, _, _ = run_target(bundle, raw, fixture)
    assert note["rows"] == notes["T1"]["rows"]


def test_every_example_note_passes_every_no_verdict_check(bundle, notes):
    parsed = {t.target_id: t for t in parse_request(bundle["request"]).targets}
    for target_id, note in notes.items():
        assert check_note(note, parsed[target_id]) == [], target_id
