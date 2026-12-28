"""SB2 sub-step 3c: virtual gene panels as stamped snapshots, tiers P1 to P3, the two modes, the licence and as-of gates. SYNTHETIC panels only."""

import copy
import json
from pathlib import Path

import pytest
from genoarch_annotate import PanelInputError, case_from_s03, panel_from_four_c, panels3c, run_3c, snapshot_digest, snapshot_gate
from genoarch_annotate.codes import SB2_MESSAGES

DATA = Path(__file__).resolve().parent / "data"
RUN_UTC = "2026-12-23T00:00:00Z"
IGNORED = ("synthetic", "label", "notice", "parameters")


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


GENES = load("synthetic_reference.json")["genes"]
PANELS = load("synthetic_panels.json")
CASE = load("case_3c_input.json")


def snapshots(record_terms=True):
    """A copy of the panels in which a person has recorded the terms decision for the class U panel (as the frozen examples were made)."""
    copies = copy.deepcopy(PANELS["snapshots"])
    for snapshot in copies:
        if snapshot["panel_id"] == "SYN-PA-100":
            snapshot["terms_recorded"] = record_terms
    return copies


def run(use, **kwargs):
    kwargs.setdefault("run_utc", RUN_UTC)
    return run_3c(kwargs.pop("snaps", snapshots()), GENES, kwargs.pop("case", CASE), use=use, **kwargs)


def tiers(result):
    return {row["id"]: row["panel_tier"] for row in result["variants"]}


def without_notes(result):
    return {key: value for key, value in result.items() if key not in IGNORED}


# --- the frozen examples ------------------------------------------------------------------------------------------------------------
def test_tier_mode_with_two_panels_equals_the_frozen_example():
    assert without_notes(run(["SYN-PA-100", "SYN-GC-0001"])) == without_notes(load("case_3c_output_tier.example.json"))


def test_restrict_mode_with_one_panel_equals_the_frozen_example():
    assert without_notes(run(["SYN-PA-100"], mode="restrict")) == without_notes(load("case_3c_output_restrict.example.json"))


def test_stored_content_digests_are_the_digest_of_the_entries():
    for snapshot in PANELS["snapshots"]:
        assert snapshot["content_sha256"] == snapshot_digest(snapshot["entries"])


# --- tier rule -----------------------------------------------------------------------------------------------------------------------
def test_one_panel_tiers_and_counts_conserve():
    result = run(["SYN-PA-100"])
    tier = tiers(result)
    assert tier["91-100-G-A"] == "P1" and tier["92-160-T-C"] == "P1"  # HIGH impact, and a de novo missense, in a high-class gene
    assert tier["91-110-C-T"] == "P2" and tier["92-120-A-G"] == "P2"  # other variants in a high-class gene
    assert all(tier[i] == "P3" for i in ("91-150-C-T", "91-170-G-T", "92-100-C-G", "92-60-A-C", "91-120-T-C", "91-125-A-G"))
    counts = result["counts"]
    assert (counts["in"], counts["P1"], counts["P2"], counts["P3"], counts["excluded"]) == (10, 2, 2, 6, 0)
    assert counts["in"] == counts["P1"] + counts["P2"] + counts["P3"] + counts["excluded"]
    assert sorted(tier) == sorted(item["id"] for item in CASE["shortlist"])  # each shortlisted id appears once
    assert [row["panel_tier"] for row in result["variants"]] == sorted(row["panel_tier"] for row in result["variants"])


def test_two_panels_best_class_wins_and_both_entries_are_listed():
    result = run(["SYN-PA-100", "SYN-GC-0001"])
    by_id = {row["id"]: row for row in result["variants"]}
    assert by_id["91-150-C-T"]["panel_tier"] == "P1" and len(by_id["91-150-C-T"]["panels"]) == 2  # moderate in one, high in the other
    assert (result["counts"]["P1"], result["counts"]["P2"], result["counts"]["P3"]) == (3, 2, 5)
    conflict = by_id["91-170-G-T"]  # a CONFLICT gene in the 4c-style source is not_evaluated and never promotes its variant
    assert conflict["panel_tier"] == "P3" and conflict["panels"][0]["entry_class"] == "not_evaluated"


def test_the_mode_of_inheritance_check_is_a_hint_and_moves_no_tier(monkeypatch):
    with_hint = run(["SYN-PA-100"])
    hints = {row["id"]: row["panels"][0]["moi_check"] for row in with_hint["variants"] if row["panels"]}
    assert hints["92-160-T-C"] == "inconsistent" and hints["91-100-G-A"] == "consistent"  # a de novo variant in a biallelic gene is flagged
    monkeypatch.setattr(panels3c, "MOI_MODELS", {})
    without_hint = run(["SYN-PA-100"])
    assert tiers(without_hint) == tiers(with_hint)


def test_the_floor_is_a_parameter_with_a_visible_default():
    assert run(["SYN-PA-100"])["parameters"]["min_entry_class"] == "high"
    lower = run(["SYN-PA-100", "SYN-GC-0001"], min_entry_class="moderate")
    assert tiers(lower)["92-100-C-G"] == "P2"  # moderate in the second panel now reaches the floor


def test_panel_genes_without_variants_are_listed_with_a_coverage_state_never_excluded():
    rows = {(row["hgnc_id"], row["coverage"]) for row in run(["SYN-PA-100"])["panel_genes_without_variants"]}
    assert rows == {("SYN-HGNC:0007", "assessed_with_gaps"), ("SYN-HGNC:0008", "coverage_unknown")}


# --- restrict mode ---------------------------------------------------------------------------------------------------------------------
def test_restrict_lists_every_removed_variant_with_a_reason_and_the_panel_version():
    result = run(["SYN-PA-100"], mode="restrict")
    reasons = {row["id"]: row["reason"] for row in result["excluded"]}
    assert set(reasons) == {"91-150-C-T", "91-170-G-T", "92-100-C-G", "92-60-A-C", "91-120-T-C", "91-125-A-G"}
    assert reasons["91-170-G-T"] == "outside_panel" and reasons["92-60-A-C"] == "outside_panel" and reasons["91-150-C-T"] == "below_min_class"
    assert all(row["evidence"] == "SYN-PA-100@2.3" for row in result["excluded"])
    counts = result["counts"]
    assert (counts["in"], counts["P1"], counts["P2"], counts["P3"], counts["excluded"]) == (10, 2, 2, 0, 6)
    kept = tiers(result)
    assert all(kept[row["id"]] == tiers(run(["SYN-PA-100"]))[row["id"]] for row in result["variants"])  # the kept tiers equal those of tier mode


def test_restrict_with_no_panel_chosen_abstains_and_excludes_nothing():
    result = run([], mode="restrict")
    assert result["verdict"] == "abstained" and result["abstentions"][0]["code"] == "PANEL_NOT_CHOSEN"
    assert result["abstentions"][0]["message"] == SB2_MESSAGES["PANEL_NOT_CHOSEN"]
    assert len(result["variants"]) == 10 and all(row["panel_tier"] is None for row in result["variants"]) and not result["excluded"]
    assert result["suggestions"]["needs_confirmation"] is True  # a suggestion is shown, never used


def test_restrict_on_an_unconfirmed_suggestion_also_abstains():
    result = run(["SYN-PA-100"], mode="restrict", confirmed=False)
    assert result["verdict"] == "abstained" and result["abstentions"][0]["code"] == "PANEL_NOT_CHOSEN"
    assert not result["excluded"] and not result["panel_stamp"] and not result["resources"]  # an unconfirmed panel is not used, so it is not listed as used


# --- licence and as-of gates ----------------------------------------------------------------------------------------------------------
def test_a_class_u_panel_without_a_recorded_decision_is_refused_even_in_a_default_run():
    result = run(["SYN-PA-100"], snaps=snapshots(record_terms=False))
    assert result["verdict"] == "abstained" and result["abstentions"][0]["code"] == "PANEL_TERMS_REFUSED"
    assert result["abstentions"][0]["panel"] == "SYN-PA-100" and not result["panel_stamp"]
    assert all(row["panel_tier"] is None for row in result["variants"])


def test_open_only_drops_the_class_u_panel_even_after_a_decision_and_keeps_the_open_one():
    result = run(["SYN-PA-100", "SYN-GC-0001"], open_only=True)
    assert result["verdict"] == "partial" and [row["panel_id"] for row in result["panel_stamp"]] == ["SYN-GC-0001"]
    assert result["abstentions"][0]["code"] == "PANEL_TERMS_REFUSED"


def test_a_date_before_every_pin_refuses_all_three_panels():
    result = run(["SYN-PA-100", "SYN-GC-0001", "SYN-USER-1"], as_of="2025-01-01")
    assert result["verdict"] == "abstained" and [row["code"] for row in result["abstentions"]] == ["PANEL_ASOF_REFUSED"] * 3
    assert all(row["panel_tier"] is None for row in result["variants"])
    assert "as of 2025-01-01" in result["abstentions"][0]["message"]


def test_a_later_date_refuses_the_source_without_history_labels_the_snapshot_approximate_and_the_user_panel_exact():
    result = run(["SYN-PA-100", "SYN-GC-0001", "SYN-USER-1"], as_of="2026-12-30")
    assert [row["panel"] for row in result["abstentions"]] == ["SYN-PA-100"]
    assert {row["panel_id"]: row["asof"] for row in result["panel_stamp"]} == {"SYN-GC-0001": "approximate", "SYN-USER-1": "exact"}
    assert result["verdict"] == "partial"


def test_snapshot_gate_values_directly():
    pa, gc, user = snapshots()
    assert snapshot_gate(pa, None, False) is None and snapshot_gate(pa, "2026-12-30", False) == "PANEL_ASOF_REFUSED"
    assert snapshot_gate(gc, "2026-12-23", False) is None and snapshot_gate(gc, "2026-12-22", False) == "PANEL_ASOF_REFUSED"
    assert snapshot_gate(user, "2026-06-01", False) is None and snapshot_gate(user, "2026-05-31", False) == "PANEL_ASOF_REFUSED"
    assert snapshot_gate(user, None, True) is None  # the lab's own panel passes open_only
    odd = dict(gc, pinned_at="2026-12-23T08:00:00Z")
    assert snapshot_gate(odd, "2026-12-23", False) is None  # only the day is compared


# --- user panels and sources ---------------------------------------------------------------------------------------------------------
def test_a_symbols_only_user_panel_is_mapped_and_an_unknown_symbol_is_reported_not_ignored():
    snaps = snapshots()
    snaps[2]["entries"].append({"hgnc_symbol": "SYNGENE99"})
    snaps[2].pop("content_sha256")  # the entries changed, so the old digest no longer applies
    result = run(["SYN-USER-1"], snaps=snaps)
    assert result["panel_stamp"][0]["unresolved_symbols"] == ["SYNGENE99"] and result["panel_stamp"][0]["n_genes"] == 2


def test_user_panel_only_promotes_the_one_gene_on_it():
    result = run(["SYN-USER-1"])
    assert tiers(result)["91-170-G-T"] == "P1" and result["counts"]["P3"] == 9


def test_an_unmapped_term_is_reported_and_the_gene_is_not_evaluated_not_low():
    result = run(["SYN-PA-100"])
    stamp = result["panel_stamp"][0]
    assert stamp["unmapped_terms"] == ["SYN_NEW"] and stamp["curated_input"] is True and "entries" not in stamp
    assert {row["id"]: row for row in result["variants"]}["92-100-C-G"]["panels"][0]["entry_class"] == "not_evaluated"


def test_four_c_output_becomes_a_panel_with_the_documented_class_mapping():
    ids = {gene["symbol"]: gene["hgnc_id"] for gene in GENES}
    entries = panel_from_four_c(PANELS["four_c_like"], "SYN:MONDO:0001", ids)
    assert entries == snapshots()[1]["entries"]  # the same entries the frozen GenCC-like snapshot holds
    by_symbol = {e["symbol"]: e["entry_class"] for e in entries}
    assert by_symbol == {
        "SYNGENE1": "high",
        "SYNGENE2": "low",
        "SYNGENE3": "high",
        "SYNGENE5": "not_evaluated",
        "SYNGENE6": "moderate",
    }  # SYNGENE4 is UNKNOWN: not listed
    assert panel_from_four_c(PANELS["four_c_like"], "SYN:MONDO:9999", ids) == []


def test_results_do_not_depend_on_the_order_of_the_snapshots():
    forward = run(["SYN-PA-100", "SYN-GC-0001"])
    backward = run(["SYN-GC-0001", "SYN-PA-100"], snaps=list(reversed(snapshots())))
    assert [(r["id"], r["panel_tier"]) for r in forward["variants"]] == [(r["id"], r["panel_tier"]) for r in backward["variants"]]
    assert forward["suggestions"] == backward["suggestions"]
    assert [row["panel_id"] for row in forward["suggestions"]["rows"]] == ["SYN-GC-0001", "SYN-PA-100", "SYN-USER-1"]  # overlap 4, 3, 1 with the top four genes


# --- input checks ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, code",
    [
        ({"use": ["SYN-NOPE"]}, "panel_not_in_snapshots"),
        ({"use": ["SYN-PA-100"], "mode": "both"}, "mode_unknown"),
        ({"use": ["SYN-PA-100"], "min_entry_class": "great"}, "min_entry_class_unknown"),
        ({"use": ["SYN-PA-100"], "run_utc": ""}, "run_utc_missing"),
    ],
)
def test_bad_arguments_are_refused_with_a_code(kwargs, code):
    kwargs.setdefault("run_utc", RUN_UTC)
    with pytest.raises(PanelInputError) as caught:
        run_3c(snapshots(), GENES, CASE, **kwargs)
    assert caught.value.code == code


def test_a_snapshot_whose_entries_no_longer_match_its_digest_is_refused():
    snaps = snapshots()
    snaps[0]["entries"][0]["symbol"] = "SYNGENE9"
    with pytest.raises(PanelInputError) as caught:
        run(["SYN-PA-100"], snaps=snaps)
    assert caught.value.code == "content_digest_mismatch"


def test_duplicate_shortlist_ids_and_unknown_vocabulary_are_refused():
    case = copy.deepcopy(CASE)
    case["shortlist"].append(copy.deepcopy(case["shortlist"][0]))
    with pytest.raises(PanelInputError) as caught:
        run(["SYN-PA-100"], case=case)
    assert caught.value.code == "shortlist_duplicate_id"
    snaps = snapshots()
    snaps[0]["licence_class"] = "Z"
    with pytest.raises(PanelInputError) as caught:
        run(["SYN-PA-100"], snaps=snaps)
    assert caught.value.code == "licence_class_unknown"


# --- bridge from step 3 and the scope guard ------------------------------------------------------------------------------------------
def test_an_s03_result_becomes_a_3c_case_with_only_the_shortlisted_variants():
    golden = json.loads((Path(__file__).resolve().parent.parent / "examples" / "s03_trio_output.golden.json").read_text(encoding="utf-8"))
    case = case_from_s03(golden)
    assert [item["id"] for item in case["shortlist"]] == sorted(item["id"] for item in case["shortlist"])
    in_model = {vid for entries in golden["models"].values() for entry in entries for vid in entry["variants"]}
    assert {item["id"] for item in case["shortlist"]} == in_model and case["models"] == golden["models"]
    genes = [{"symbol": "GENE_C", "hgnc_id": "SYN-HGNC:0103"}]
    snap = {
        "source": "user",
        "panel_id": "SYN-USER-9",
        "n": 1,
        "source_version": "1",
        "retrieved_utc": RUN_UTC,
        "licence_class": "lab",
        "terms_recorded": True,
        "history": "user_versioned",
        "created": "2026-06-01",
        "export": "private",
        "term_map": {"user_listed": "high"},
        "entries": [{"hgnc_symbol": "GENE_C"}],
    }
    result = run_3c([snap], genes, case, use=["SYN-USER-9"], run_utc=RUN_UTC)
    assert result["counts"]["in"] == len(case["shortlist"]) and result["counts"]["P1"] + result["counts"]["P2"] >= 1


def test_the_tiers_are_not_clinical_classes():
    text = json.dumps(run(["SYN-PA-100", "SYN-GC-0001"])).lower()
    for word in ("pathogenic", "acmg", "likely benign", "diagnos", "treatment", "dose"):
        assert word not in text.replace("not a diagnosis", ""), word
    assert set(tiers(run(["SYN-PA-100"])).values()) <= {"P1", "P2", "P3"}


def test_a_panel_named_twice_is_used_once():
    once, twice = run(["SYN-PA-100"]), run(["SYN-PA-100", "SYN-PA-100"])
    assert [row["panel_id"] for row in twice["panel_stamp"]] == ["SYN-PA-100"]
    assert tiers(once) == tiers(twice) and once["counts"] == twice["counts"]


def test_a_malformed_model_list_is_refused_not_guessed():
    case = copy.deepcopy(CASE)
    case["models"]["de_novo"] = [{"gene": "SYNGENE2"}]  # no variants key
    with pytest.raises(PanelInputError) as caught:
        run(["SYN-PA-100"], case=case)
    assert caught.value.code == "models_entry_malformed"
