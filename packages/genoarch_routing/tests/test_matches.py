"""Step 8g: the match triage worksheet (SB7 section 4 8g; checks G1 to G7; tasks SB7-13 to SB7-15, offline parts)."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_routing import RoutingError, beyond_export, percentile_rank, render_draft, strip_label, tier, triage_matches, verify_hash
from genoarch_routing.matches import NODE_SCORE_NOTE, join_terms, missing_fields, shared_genes

from ._helpers import SB7, load

PAYLOAD = {"hpo_terms": ["HP:0001250", "HP:0001263", "HP:0000252"], "genes": ["SYNTHG1", "SYNTHG2"]}


def inputs():
    return load(SB7, "8g_input.synthetic.json")


def triage(**changes):
    data = inputs()
    kwargs = dict(
        draft_requests=[{"match_id": d["match_id"], "template_id": d["template_id"]} for d in data["drafts_to_test"]],
        universe_genes=data["case_universe"]["genes"],
        pins=[{"pin_id": 44, "resource": "hpo", "version_label": "v2026-09-01", "published_at": "2026-09-03", "date_quality": "release"}],
    )
    kwargs.update(changes)
    return triage_matches(data["export"], data["matches"], **kwargs)


def match(**fields):
    base = {
        "match_id": "mx",
        "node": "N",
        "genes": ["SYNTHG1"],
        "hpo": ["HP:0001250"],
        "inheritance": "unknown",
        "variant_same": "unknown",
        "inheritance_consistent": "unknown",
        "percentile": 60,
        "node_score": 0.5,
        "payload_sha256": "sha256:" + "0" * 64,
    }
    base.update(fields)
    return base


# ---- G1: order and tiers
def test_g1_the_order_and_tiers_equal_the_fixture():
    out = triage()["output"]
    want = load(SB7, "8g_output.synthetic.json")
    assert [r["match_id"] for r in out["rows"]] == ["m1", "m2", "m5", "m3", "m4"] == [r["match_id"] for r in want["rows"]]
    assert [r["tier"] for r in out["rows"]] == [1, 2, 2, 3, 4]
    assert (
        out["rows"] == want["rows"]
        and out["row_abstentions"] == want["row_abstentions"]
        and out["drafts"] == want["drafts"]
        and out["outcome_log"] == want["outcome_log"]
    )
    assert out["pins"] == want["pins"] and out["status"] == "ANSWERED" and verify_hash(out)


@pytest.mark.parametrize(
    "fields, expected",
    [
        ({"percentile": 90, "variant_same": True}, 1),
        ({"percentile": 90, "inheritance_consistent": True}, 1),
        ({"percentile": 89.9, "variant_same": True}, 2),  # just under the tier 1 line
        ({"percentile": 95}, 2),  # high percentile without a variant or inheritance match is not tier 1
        ({"percentile": 95, "variant_same": "unknown", "inheritance_consistent": "unknown"}, 2),
        ({"percentile": 50}, 2),
        ({"percentile": 49.9}, 3),
        ({"percentile": None}, 3),
        ({"percentile": 99, "variant_same": True, "genes": ["OTHER"]}, 4),  # no shared gene: tier 4 whatever the rest says
    ],
)
def test_tier_boundaries(fields, expected):
    assert tier(match(**fields), PAYLOAD) == expected


def test_a_percentile_ties_break_by_match_id_and_no_percentile_sorts_last_within_a_tier():
    matches = [match(match_id="b", percentile=60), match(match_id="a", percentile=60), match(match_id="c", percentile=None), match(match_id="d", percentile=55)]
    export = {"state": "prepared_not_sent", "payload": PAYLOAD}
    order = [r["match_id"] for r in triage_matches(export, matches)["output"]["rows"]]
    assert order == ["a", "b", "d", "c"]  # tier 2 by percentile then id, then the tier 3 row with no percentile


# ---- G2: a node's score is shown as the node's own number
def test_g2_node_scores_are_labelled_and_the_word_probability_appears_only_in_the_label():
    out = triage()["output"]
    assert all(r["node_score"]["note"] == NODE_SCORE_NOTE == "node-specific, not a probability" for r in out["rows"])
    assert "probab" not in json.dumps(strip_label(out)).replace("not a probability", "")


# ---- G3: drafts mention nothing outside the export
def test_g3_the_fixture_drafts_equal_the_fixture_texts_and_mention_nothing_beyond_the_export():
    data = inputs()
    result = triage()
    for draft in data["drafts_to_test"]:
        assert result["draft_texts"][draft["match_id"]] == draft["text"]
        assert beyond_export(draft["text"], data["case_universe"]["genes"], data["export"]["payload"]) == []
    assert all(d["beyond_export"] == [] for d in result["output"]["drafts"])


def test_g3_a_planted_extra_term_or_gene_is_caught():
    universe = ["SYNTHG1", "SYNTHG2", "SYNTHG3"]
    assert beyond_export("We also have HP:0001252 and SYNTHG1.", universe, PAYLOAD) == ["HP:0001252"]
    assert beyond_export("A second candidate is SYNTHG3.", universe, PAYLOAD) == ["SYNTHG3"]
    assert beyond_export("Only SYNTHG30 here.", universe, PAYLOAD) == []  # whole words only: SYNTHG30 is not SYNTHG3
    assert beyond_export("Nothing here.", universe, PAYLOAD) == []


def test_a_template_that_would_name_something_outside_the_export_is_refused(monkeypatch):
    from genoarch_routing import matches as module

    monkeypatch.setitem(module.TEMPLATES, "t_leaky", "We also saw SYNTHG3 and HP:0001252 for {gene}.")
    data = inputs()
    with pytest.raises(RoutingError):
        triage_matches(
            data["export"], data["matches"], draft_requests=[{"match_id": "m1", "template_id": "t_leaky"}], universe_genes=data["case_universe"]["genes"]
        )


# ---- G4: nothing is sent
def test_g4_no_outbound_call_and_only_two_export_states():
    assert triage()["output"]["outbound_calls"] == 0
    data = inputs()
    for state in ("sent", "sending", "queued", None):
        with pytest.raises(RoutingError):
            triage_matches(dict(data["export"], state=state), data["matches"])
    with pytest.raises(RoutingError):
        triage_matches(data["export"], data["matches"], egress_log=[{"to": "somewhere"}])
    assert triage_matches(dict(data["export"], state="prepared_not_sent"), data["matches"])["output"]["outbound_calls"] == 0


# ---- G5: duplicates
def test_g5_the_same_payload_from_two_nodes_is_flagged_once_on_the_later_match():
    rows = {r["match_id"]: r for r in triage()["output"]["rows"]}
    assert {mid: r["duplicate_of"] for mid, r in rows.items() if r["duplicate_of"]} == {"m5": "m2"}
    assert rows["m2"]["duplicate_of"] is None


def test_a_match_without_a_payload_hash_is_never_a_duplicate():
    export = {"state": "prepared_not_sent", "payload": PAYLOAD}
    matches = [match(match_id="a", payload_sha256=None), match(match_id="b", payload_sha256=None)]
    assert [r["duplicate_of"] for r in triage_matches(export, matches)["output"]["rows"]] == [None, None]


# ---- G6: too little detail
def test_g6_a_match_with_nothing_to_rank_by_gets_the_exact_row_message():
    out = triage()["output"]
    row = next(r for r in out["rows"] if r["match_id"] == "m3")
    abstention = out["row_abstentions"]["m3"]
    assert row["missing"] == ["phenotype", "inheritance", "variant"]
    assert abstention["detail"] == "Not enough detail to rank this match. Missing: phenotype, inheritance, variant."
    assert abstention["next_action"] == "Ask the sender for them." and abstention["resolves_with"] == "sender_detail"
    assert abstention["statistic"] == {"missing_fields": 3.0} and set(out["row_abstentions"]) == {"m3"}


def test_missing_fields_needs_a_shared_gene_and_all_three_gaps():
    assert missing_fields(match(hpo=[]), PAYLOAD) == ["phenotype", "inheritance", "variant"]
    assert missing_fields(match(hpo=[], genes=["OTHER"]), PAYLOAD) == []  # no shared gene: tier 4 and nothing to ask
    assert missing_fields(match(hpo=["HP:0001250"]), PAYLOAD) == []  # some phenotype is given
    assert missing_fields(match(hpo=[], inheritance="de_novo"), PAYLOAD) == []
    assert missing_fields(match(hpo=[], variant_same=False), PAYLOAD) == []


# ---- G7: the outcome log
def test_g7_the_outcome_log_by_gene_recomputes_from_rows_and_drafts():
    out = triage()["output"]
    assert out["outcome_log"] == [
        {"gene_symbol": "SYNTHG1", "matches": 3, "followed_up": 1, "collaboration": 0},
        {"gene_symbol": "SYNTHG2", "matches": 1, "followed_up": 1, "collaboration": 0},
    ]


def test_the_collaboration_count_is_the_persons_own_number_and_defaults_to_zero():
    out = triage(collaboration={"SYNTHG1": 2})["output"]
    assert {o["gene_symbol"]: o["collaboration"] for o in out["outcome_log"]} == {"SYNTHG1": 2, "SYNTHG2": 0}


# ---- helpers and refusals
def test_percentile_rank_by_hand():
    null = [1.0, 2.0, 3.0, 4.0]
    assert percentile_rank(0.5, null) == 0.0
    assert percentile_rank(2.5, null) == 50.0
    assert percentile_rank(3.0, null) == 50.0  # ties are not counted as below
    assert percentile_rank(10.0, null) == 100.0
    with pytest.raises(RoutingError):
        percentile_rank(1.0, [])


def test_join_terms_and_the_templates():
    assert join_terms([]) == "" and join_terms(["a"]) == "a" and join_terms(["a", "b"]) == "a and b" and join_terms(["a", "b", "c"]) == "a, b and c"
    assert render_draft("t_ask_phenotype", match(), PAYLOAD).startswith("Thank you for the match on SYNTHG1.")
    with pytest.raises(RoutingError):
        render_draft("t_other", match(), PAYLOAD)
    with pytest.raises(RoutingError):
        render_draft("t_ask_phenotype", match(genes=["OTHER"]), PAYLOAD)  # a draft needs a gene the export already holds
    assert shared_genes(match(genes=["SYNTHG2", "SYNTHG1", "X"]), PAYLOAD) == ["SYNTHG1", "SYNTHG2"]


def test_a_draft_for_a_match_that_is_not_in_the_list_is_an_error():
    data = inputs()
    with pytest.raises(RoutingError):
        triage_matches(data["export"], data["matches"], draft_requests=[{"match_id": "zz", "template_id": "t_ask_phenotype"}])


def test_triage_is_deterministic_and_does_not_change_its_inputs():
    data = inputs()
    before = copy.deepcopy(data)
    first = triage_matches(data["export"], data["matches"])
    assert data == before and first == triage_matches(copy.deepcopy(data["export"]), copy.deepcopy(data["matches"]))
