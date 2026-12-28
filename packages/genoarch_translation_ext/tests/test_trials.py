"""15j (trial table) and 15k (prior attempts), and the shared fetch cache: SB13 tests J01 to J11 and K01 to K06 in spirit, on SYNTHETIC records."""

import datetime as dt

import genoarch_translation_ext as T
import pytest
from genoarch_translation_ext import shims as H
from genoarch_translation_ext.trials import HIDDEN_TITLE, Lexicons, StopRule, classify_reason, match_record, n_of_1_flag
from pydantic import ValidationError

from .helpers import build, dumps, example, load


def snapshot(*records, pin=90, at="2026-12-23T11:58:00Z"):
    return T.TrialSnapshot.model_validate({"pin_id": pin, "retrieved_at": at, "records": list(records)})


def rec(nct="SYNTH-NCT00000101", title="A study of GENE_A", **kw):
    base = {"nct_id": nct, "title": title, "brief_title": title, "status": "RECRUITING", "status_verified_date": "2026-11", "study_type": "INTERVENTIONAL",
            "phase": ["PHASE2"], "conditions": ["Genetic Disease"], "enrollment": 20, "has_results": False}  # fmt: skip
    base.update(kw)
    return base


def j_and_k(snap, case=None, **kw):
    ex = example()
    blocks = build(case=case or ex.case, snapshot=snap, claims=None, env=None, extract_text=None, extract_schema=None, **kw)
    return blocks["s15j"], blocks["s15k"]


# ------------------------------------------------------------------ 15j
def test_the_example_table_has_eight_rows_ordered_by_trial_id_with_the_stated_counts():
    j = example().blocks["s15j"]
    ids = [r["nct_id"] for r in j["rows"]]
    assert len(ids) == 8 and ids == sorted(ids)
    assert [j[k]["value"] for k in ("n_returned", "n_generic_condition", "n_n_of_1", "excluded_by_asof")] == [8, 1, 1, 0]
    assert j["coverage"] == {"registry": "ClinicalTrials.gov", "scope": "us_registry_only", "other_registries": "not_searched", "searched_on": "2026-12-23"}
    assert j["fixed"] == ["trial_coverage_note"] and j["outbound_queries"] == []  # 15j sends nothing


def test_match_classes_follow_the_rules_in_section_4_4():
    rows = {r["nct_id"][-2:]: r["match"] for r in example().blocks["s15j"]["rows"]}
    assert (
        rows["11"]["confidence"] == "high"
        and rows["13"]["confidence"] == "medium"
        and rows["16"]["confidence"] == "medium"
        and rows["17"]["confidence"] == "low"
    )
    assert rows["13"]["basis"] == ["gene_in_summary", "condition_term"] and rows["17"]["basis"] == ["condition_term"]
    assert {r["rule_id"] for r in rows.values()} == {"M-HIGH-1", "M-MED-1", "M-LOW-1"}


def test_planted_investigator_contact_site_arm_eligibility_outcome_and_dose_text_never_reaches_a_block():
    raw = load("ctgov_records.synthetic.json")
    assert "PLANTED" in dumps(raw)
    blocks = example().blocks
    assert "PLANTED" not in dumps(blocks["s15j"]) and "PLANTED" not in dumps(blocks["s15k"])
    row = blocks["s15j"]["rows"][0]
    assert set(row["interventions"][0]) == {"type", "name"}


def test_the_snapshot_model_drops_every_field_it_does_not_declare():
    record = H.SnapshotRecord.model_validate(
        rec(leads=[{"name": "x"}], central_contacts=[{"phone": "1"}], locations=[{"city": "c"}], arms=[{"label": "a"}], eligibility_criteria="e")
    )
    assert not any(hasattr(record, name) for name in ("leads", "central_contacts", "locations", "arms", "eligibility_criteria"))


def test_the_gene_is_a_whole_case_sensitive_token_and_short_symbols_match_titles_only():
    ex = example()
    lex = T.DEFAULT_LEXICONS

    def m(title="", summary="", symbol="GENE_A"):
        case = ex.case.model_copy(
            update={"genes": [H.GeneView(hgnc=symbol)], "gene_synonyms": [], "disease": H.DiseaseView(id="x", label="Unmatched label", mapping="exact")}
        )
        record = H.SnapshotRecord.model_validate(rec(title=title, brief_summary=summary, conditions=[]))
        return match_record(record, case, lex, set())

    assert m("Study of GENE_AX") is None and m("Study of gene_a") is None and m("Study of GENE_A") is not None
    assert m("Study", "about GENE_A here")["basis"] == ["gene_in_summary"]
    assert m("Study of ZN", symbol="ZN") is not None and m("Study", "about ZN here", symbol="ZN") is None  # a two-character symbol matches the title only


def test_a_non_interventional_title_match_is_medium_and_an_expanded_access_title_match_is_medium_too():
    for study_type, expected in (("INTERVENTIONAL", "high"), ("OBSERVATIONAL", "medium"), ("EXPANDED_ACCESS", "medium")):
        j, _ = j_and_k(snapshot(rec(study_type=study_type)))
        assert j["rows"][0]["match"]["confidence"] == expected, study_type


def test_a_record_that_matches_nothing_is_not_listed_and_none_found_is_a_succeeded_block_with_the_coverage_note():
    j, k = j_and_k(snapshot(rec(title="A study of something else", conditions=["Asthma"])))
    assert j["status"] == "SUCCEEDED" and j["rows"] == [] and j["n_returned"]["value"] == 0 and j["fixed"] == ["trial_coverage_note"]
    assert k["status"] == "SUCCEEDED" and k["rows"] == []
    assert T.FIXED["trial_coverage_note"].endswith("None found here does not mean none exist.")


def test_n_of_1_flag_uses_enrollment_one_or_a_title_term_or_both():
    lex = T.DEFAULT_LEXICONS
    assert n_of_1_flag(H.SnapshotRecord.model_validate(rec(enrollment=1)), lex) == "enrollment_one"
    assert n_of_1_flag(H.SnapshotRecord.model_validate(rec(title="An N-of-1 study of GENE_A")), lex) == "title_term"
    assert n_of_1_flag(H.SnapshotRecord.model_validate(rec(title="Personalized therapy for GENE_A", enrollment=1)), lex) == "both"
    assert n_of_1_flag(H.SnapshotRecord.model_validate(rec()), lex) == "none"


def test_generic_condition_needs_every_condition_to_be_a_generic_term():
    j, _ = j_and_k(
        snapshot(
            rec(conditions=["Genetic Disease", "Rare diseases"]),
            rec(nct="SYNTH-NCT00000102", conditions=["Genetic Disease", "Epilepsy"]),
            rec(nct="SYNTH-NCT00000103", conditions=[]),
        )
    )
    assert [r["generic_condition"] for r in j["rows"]] == [True, False, False]
    assert j["n_generic_condition"]["value"] == 1


def test_the_stale_flag_marks_an_active_status_whose_completion_month_precedes_the_as_of_month():
    j, _ = j_and_k(snapshot(rec(completion_date="2026-02"), rec(nct="SYNTH-NCT00000102", completion_date="2026-12"),
        rec(nct="SYNTH-NCT00000103", completion_date="2026-02", status="COMPLETED"),
                            rec(nct="SYNTH-NCT00000104", primary_completion_date="2026-01")))  # fmt: skip
    assert [r["flags"] for r in j["rows"]] == [["status_may_be_stale"], [], [], ["status_may_be_stale"]]


def test_a_record_first_posted_after_the_as_of_date_is_dropped_and_counted():
    j, _ = j_and_k(snapshot(rec(first_posted="2026-12-24"), rec(nct="SYNTH-NCT00000102", first_posted="2026-12-23"), rec(nct="SYNTH-NCT00000103")))
    assert [r["nct_id"][-1] for r in j["rows"]] == ["2", "3"] and j["excluded_by_asof"]["value"] == 1 and j["n_returned"]["value"] == 2


def test_a_back_dated_run_is_existence_only_because_records_are_edited_in_place():
    ex = example()
    j = build(case=ex.case.model_copy(update={"knowledge_asof": dt.date(2026, 6, 30)}))["s15j"]
    assert j["as_of_exactness"] == "existence_only" and example().blocks["s15j"]["as_of_exactness"] == "current"


def test_the_variant_is_never_sent_and_a_record_that_holds_it_shows_stated_internally_and_withheld_for_partner_share():
    ex = example()
    row = next(r for r in example().blocks["s15j"]["rows"] if r["nct_id"].endswith("19"))
    assert row["variant_mention"] == "stated"
    share = ex.case.model_copy(update={"profile": "partner_share", "share_attestation": False})
    j = build(case=share)["s15j"]
    assert {r["variant_mention"] for r in j["rows"]} == {"withheld"}
    assert "c.1234C>T" not in dumps(j)
    attested = build(case=ex.case.model_copy(update={"profile": "partner_share", "share_attestation": True}))["s15j"]
    assert next(r for r in attested["rows"] if r["nct_id"].endswith("19"))["variant_mention"] == "stated"


def test_a_title_that_holds_a_variant_string_is_replaced_for_an_unattested_partner_share():
    ex = example()
    snap = snapshot(rec(title="GENE_A c.1234C>T single patient study"))
    j, _ = j_and_k(snap, case=ex.case.model_copy(update={"profile": "partner_share"}))
    assert j["rows"][0]["title"]["text"] == HIDDEN_TITLE
    internal, _ = j_and_k(snap)
    assert internal["rows"][0]["title"]["text"].endswith("single patient study")


def test_lookup_off_gives_the_exact_abstention_and_no_snapshot_gives_a_failed_block():
    off = build(lookup_mode="off")
    assert off["s15j"]["status"] == "ABSTAINED" and off["s15j"]["abstentions"] == [T.abstention("SB13-LOOKUP_OFF", block="the trial table")]
    assert off["s15k"]["abstentions"] == [T.abstention("SB13-LOOKUP_OFF", block="the prior-attempt table")]
    assert off["s15j"]["rows"] == [] and off["s15j"]["outbound_queries"] == []
    failed = build(snapshot=None)
    assert failed["s15j"]["status"] == "FAILED" and failed["s15k"]["status"] == "FAILED" and failed["s15j"]["pins"] == []


def test_the_s21_listing_is_joined_on_the_trial_id_and_never_overwritten():
    ex = example()
    row = next(r for r in example().blocks["s15j"]["rows"] if r["nct_id"].endswith("12"))
    assert "listed_by_s21" in row["match"]["basis"]
    j = build(up=ex.up.model_copy(update={"s21": None}))["s15j"]
    assert "listed_by_s21" not in next(r for r in j["rows"] if r["nct_id"].endswith("12"))["match"]["basis"]


def test_the_item_key_is_stable_across_runs_and_does_not_depend_on_pins_or_values():
    a = example().blocks["s15j"]["rows"][0]["item_key"]
    ex = example()
    snap = ex.snapshot.model_copy(update={"pin_id": 999})
    b = build(snapshot=snap)["s15j"]["rows"][0]["item_key"]
    assert a == b == T.item_key("S15j", "SYNTH-NCT00000011", "trial_record", "gene_in_title,listed_by_s21", "ctgov")


# ------------------------------------------------------------------ 15k
def test_the_example_lists_five_stopped_trials_with_the_expected_classes():
    k = example().blocks["s15k"]
    assert {r["nct_id"][-2:]: r["stop_classes"] for r in k["rows"]} == {
        "12": ["business"], "13": ["enrollment"], "14": ["efficacy", "safety"], "15": ["unknown"], "19": ["business", "enrollment"],
    }  # fmt: skip
    assert k["n_stopped"]["value"] == 5 and k["n_unknown_reason"]["value"] == 1 and k["fixed"] == ["trial_coverage_note", "stop_reason_note"]
    assert k["as_of_exactness"] == example().blocks["s15j"]["as_of_exactness"]


def test_rows_come_only_from_stopped_records_with_a_high_or_medium_match_and_only_has_results_is_copied():
    k = example().blocks["s15k"]
    assert all(r["status"] in ("terminated", "withdrawn", "suspended") and r["match_confidence"] in ("high", "medium") for r in k["rows"])
    assert all(set(r) >= {"has_results", "stop_reason"} and "results" not in r for r in k["rows"])
    j, k2 = j_and_k(
        snapshot(rec(status="TERMINATED", why_stopped="Funding ended", title="A study", conditions=["Genetic Disease"], brief_summary="no gene here"))
    )
    assert j["rows"] == [] and k2["rows"] == []  # not matched at all


def test_a_missing_reason_is_unknown_with_no_classifier_and_an_unmatched_text_is_unknown_by_rule():
    assert classify_reason(None) == (["unknown"], [], "none") and classify_reason("") == (["unknown"], [], "none")
    assert classify_reason("The drug supply changed hands") == (["unknown"], [], "rule")
    row = next(r for r in example().blocks["s15k"]["rows"] if r["nct_id"].endswith("15"))
    assert row["stop_reason"] is None and row["classified_by"] == "none" and row["stop_classes"] == ["unknown"]


def test_negation_looks_back_three_words_inside_one_clause():
    assert classify_reason("Stopped for safety reasons")[0] == ["safety"]
    assert classify_reason("There were no safety concerns")[0] == ["unknown"]
    assert classify_reason("Not due to futility")[0] == ["unknown"]
    assert classify_reason("No funding, but safety events occurred")[0] == ["safety"]  # a clause break ends the negator's reach
    assert classify_reason("Funding ended; no safety concerns, slow accrual")[0] == ["business", "enrollment"]
    assert classify_reason("Lack of efficacy and a toxicity signal")[0] == ["efficacy", "safety"]


def test_a_persons_label_overrides_the_rule_and_the_reader_may_use_the_closed_list_only():
    k = build(person_labels={"SYNTH-NCT00000012": ["safety", "efficacy"]})["s15k"]
    row = next(r for r in k["rows"] if r["nct_id"].endswith("12"))
    assert row["classified_by"] == "person" and row["stop_classes"] == ["efficacy", "safety"] and row["rule_ids"] == []
    with pytest.raises(ValidationError):
        build(person_labels={"SYNTH-NCT00000012": ["verdict"]})


def test_the_lexicon_is_injected_so_a_reviewer_can_change_it_without_touching_code():
    lex = Lexicons(stop_rules=(StopRule("SR-X1", "safety", r"\bcolour of the sky\b"),))
    assert classify_reason("Stopped over the colour of the sky", lex) == (["safety"], ["SR-X1"], "rule")
    assert classify_reason("Stopped for safety reasons", lex)[0] == ["unknown"]


def test_a_stop_class_is_labelled_as_the_sponsors_reason_not_a_verdict_on_a_drug():
    assert "does not show that an approach does not work" in T.FIXED["stop_reason_note"]
    assert "verdict" not in dumps(example().blocks["s15k"]).lower()


# ------------------------------------------------------------------ the shared fetch cache
class Flaky:
    def __init__(self, failures=0):
        self.failures, self.payloads = failures, []

    def __call__(self, payload):
        self.payloads.append(dict(payload))
        if self.failures > 0:
            self.failures -= 1
            raise T.TransientFetchError("limited")
        return rec(nct=payload["nct_id"])


def test_one_fetch_per_trial_id_per_run_and_only_the_id_is_sent():
    fetch, sleeps = Flaky(), []
    cache = T.TrialFetchCache(fetch, pin_id=90, sleep=sleeps.append)
    first, second = cache.get("SYNTH-NCT00000101"), cache.get("SYNTH-NCT00000101")
    assert first is second and fetch.payloads == [{"nct_id": "SYNTH-NCT00000101"}] and cache.calls == 1 and sleeps == []


def test_back_off_doubles_from_two_seconds_and_gives_up_after_five_tries():
    fetch, sleeps = Flaky(failures=4), []
    cache = T.TrialFetchCache(fetch, pin_id=90, sleep=sleeps.append)
    assert cache.get("SYNTH-NCT00000101")["nct_id"] == "SYNTH-NCT00000101" and sleeps == [2.0, 4.0, 8.0, 16.0] and cache.calls == 5
    fetch2, sleeps2 = Flaky(failures=9), []
    with pytest.raises(T.FetchFailed):
        T.TrialFetchCache(fetch2, pin_id=90, sleep=sleeps2.append).get("SYNTH-NCT00000102")
    assert len(fetch2.payloads) == 5 and sleeps2 == [2.0, 4.0, 8.0, 16.0]


def test_a_value_that_may_not_leave_stops_the_fetch_before_anything_is_sent():
    fetch = Flaky()
    cache = T.TrialFetchCache(fetch, pin_id=90, sleep=lambda s: None)
    for bad in ("c.1234C>T", "NM_000492.4:c.1521_1523del", "has space", "x" * 80):
        with pytest.raises(T.Refused):
            cache.get(bad)
    assert fetch.payloads == []


def test_the_cache_builds_the_pinned_snapshot_that_15j_and_15k_read():
    cache = T.TrialFetchCache(Flaky(), pin_id=91, sleep=lambda s: None)
    cache.get("SYNTH-NCT00000102")
    cache.get("SYNTH-NCT00000101")
    snap = T.snapshot_from_cache(cache, "2026-12-23T12:00:00Z")
    assert snap.pin_id == 91 and [r.nct_id for r in snap.records] == ["SYNTH-NCT00000101", "SYNTH-NCT00000102"]
    j, _ = j_and_k(snap)
    assert j["pins"] == [91] and j["n_returned"]["prov"] == ["pin:91"]


def test_the_outbound_guard_accepts_identifiers_and_refuses_everything_else():
    assert T.outbound_guard({"nct_id": "SYNTH-NCT00000101", "page_size": 20, "gene_symbol": "GENE_A"}) == []
    assert T.outbound_guard({"case_id": "x"}) == [("case_id", "key_not_allowed")]
    assert T.outbound_guard({"gene_symbol": "GENE_A c.1234C>T"}) == [("gene_symbol", "variant_string_in_value")]
    assert T.outbound_guard({"keyword": "ACGTACGTACGTACGT"}) == [("keyword", "sequence_in_value")]
    assert T.outbound_guard({"page_size": True}) == [("page_size", "value_shape")] and T.outbound_guard({"page_size": 5000}) == [("page_size", "value_shape")]
    assert T.outbound_guard({"disease_term": "ataxia, type 1 (adult)"}) == []
    out = T.build_outbound("clinicaltrials.gov", {"nct_id": "SYNTH-NCT00000101"})
    assert out["keys"] == ["nct_id"] and out["query_sha256"].startswith("sha256:") and out["dest"] == "clinicaltrials.gov"
    with pytest.raises(T.Refused) as caught:
        T.build_outbound("x", {"gene_symbol": "NM_000492.4:c.1234C>T"})
    assert str(caught.value) == T.refusal("SB12-REFUSE-OUTBOUND", key="gene_symbol") and caught.value.event["pointer"] == "/gene_symbol"


def test_item_keys_of_two_different_part_lists_never_meet_even_when_a_part_holds_the_separator():
    # VER14-F21: the same collision as in genoarch_translation, whose copy of the recipe this one must equal for every input.
    import hashlib

    assert T.item_key("S15n", "reg", "a|b", "c", "d") != T.item_key("S15n", "reg", "a", "b|c", "d")
    alphabet = ["", "a", "|", "\\", "a|", "|a", "\\|", "|\\"]
    keys = {T.item_key("S15n", "reg", second, third, "d") for second in alphabet for third in alphabet}
    assert len(keys) == len(alphabet) ** 2
    assert T.item_key("S15f", "SYNTH:D1", "funding:opportunity", "RFA-XX-25-001", "grants.gov") == (
        "sha256:" + hashlib.sha256(b"S15f|SYNTH:D1|funding:opportunity|RFA-XX-25-001|grants.gov").hexdigest()
    )
    assert T.item_key("S15n", "reg", "c\\d", "e\\", "f") == "sha256:" + hashlib.sha256(b"S15n|reg|c\\d|e\\|f").hexdigest()  # a backslash alone changes nothing
    assert T.item_key("S15n", "reg", "a|b", "c\\d", "e") == "sha256:" + hashlib.sha256(b"S15n|reg|a\\|b|c\\\\d|e").hexdigest()  # a pipe: every part escaped
    assert T.item_key("S15b", "N1", "outcome:primary", ("m", "t"), "ctgov") == "sha256:" + hashlib.sha256(b"S15b|N1|outcome:primary|m|t|ctgov").hexdigest()
    assert T.item_key("S15b", "N1", "outcome:primary", ("m", "t"), "ctgov") != T.item_key("S15b", "N1", "outcome:primary", "m|t", "ctgov")
