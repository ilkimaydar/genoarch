"""Overlap check with ancestor closure (SL11 B4; D-SL11-7) and the labelled review and share defaults (SL08 tasks 3, 7; D-SL08-4, D-SL08-2)."""

import pytest
from genoarch_collab_training_ext import (
    ExtSettings,
    ancestor_closure,
    closure_overlap,
    load_store_fixture,
    pin_label,
    pin_problems,
    review_policy_for,
    share_registry_for,
    threshold_study,
)
from genoarch_review import VersionReview

from ._helpers import dossier, fixture_json, new_audit

DOC = fixture_json("store_fixture.synthetic.json")
STORE = load_store_fixture(DOC)
CANDIDATES = DOC["candidates"]


def test_closure_adds_every_ancestor_once_and_survives_a_cycle():
    assert ancestor_closure(["HP:9990021"], STORE.parents) == {"HP:9990021", "HP:9990011", "HP:9990001"}
    assert ancestor_closure(["a"], {"a": ["b"], "b": ["a"]}) == {"a", "b"}
    assert ancestor_closure([], STORE.parents) == frozenset()


def test_a_near_copy_that_swaps_a_child_for_its_parent_is_caught_by_the_closure_and_missed_by_the_plain_metric():
    from genoarch_training import check_overlap

    plain = check_overlap(CANDIDATES["CAND-1"], STORE.cases, 0.8)
    closed = closure_overlap(CANDIDATES["CAND-1"], STORE, 0.8)
    assert plain["passed"] is True and plain["max_jaccard"] < 0.8
    assert closed["passed"] is False and closed["nearest"] == "STORE-SYN-0001" and closed["max_jaccard"] >= 0.8
    assert closed["metric"] == "jaccard_on_ancestor_closure"


def test_an_unrelated_candidate_passes_and_the_own_id_is_skipped():
    assert closure_overlap(CANDIDATES["CAND-2"], STORE, 0.8)["passed"] is True
    assert closure_overlap(STORE.cases["STORE-SYN-0001"], STORE, 0.8, own_id="STORE-SYN-0001")["passed"] is True
    assert closure_overlap(STORE.cases["STORE-SYN-0001"], STORE, 0.8)["max_jaccard"] == 1.0


def test_the_threshold_study_counts_rejections_per_threshold_and_is_labelled_exploratory():
    rows = threshold_study(CANDIDATES, STORE, [0.9, 0.5, 0.8])
    assert [r["threshold"] for r in rows] == [0.5, 0.8, 0.9] and {r["label"] for r in rows} == {"exploratory"}
    at_08 = rows[1]
    assert at_08["rejected_closed"] == 1 and at_08["rejected_plain"] == 0 and at_08["candidates"] == 3
    assert rows == threshold_study(dict(reversed(list(CANDIDATES.items()))), STORE, [0.8, 0.5, 0.9])


def test_the_threshold_decides_the_verdict():
    assert closure_overlap(CANDIDATES["CAND-1"], STORE, 0.95)["passed"] is True
    assert closure_overlap(CANDIDATES["CAND-1"], STORE, 0.8)["passed"] is False


def test_the_fixture_needs_the_notice_and_the_pin_must_equal_the_setting():
    with pytest.raises(ValueError):
        load_store_fixture({k: v for k, v in DOC.items() if k != "synthetic_notice"})
    assert STORE.licence_status == "UNVERIFIED" and pin_problems(STORE) == []
    assert pin_problems(STORE, ExtSettings(store_pin="0.1.28")) != []
    assert pin_label()[0].value == "0.1.27" and pin_label(ExtSettings(store_pin="0.1.28"))[0].value == "0.1.28"


def test_single_reader_is_allowed_only_in_a_one_person_workspace_and_the_limit_is_a_setting():
    one, labels = review_policy_for(1)
    two, _ = review_policy_for(2)
    assert one.single_reader_ok is True and two.single_reader_ok is False and one.digest() != two.digest()
    assert labels[0].decision_id == "D-SL08-4" and labels[0].status == "DEFAULT_ASSUMED"
    assert review_policy_for(1, ExtSettings(single_reader_up_to_members=0))[0].single_reader_ok is False
    assert review_policy_for(3, ExtSettings(single_reader_up_to_members=3))[0].single_reader_ok is True
    for bad in (0, -1, True):
        with pytest.raises(ValueError):
            review_policy_for(bad)  # type: ignore[arg-type]


def test_the_policy_is_accepted_by_the_review_state_machine():
    from genoarch_review import Session, Subject, VersionStore

    from ._helpers import CASE, T

    policy, _ = review_policy_for(1)
    version = VersionStore().add(dossier())
    review = VersionReview.open(
        version,
        policy,
        [Subject(gene="SYNTHG1")],
        actor="acct_analyst",
        session=Session(session_id="s", kind="interactive_human"),
        at=T,
        request_id="req_open",
        audit=new_audit(),
    )
    assert review.policy.single_reader_ok is True and review.state == "DRAFT" and CASE


def test_link_sharing_is_off_by_default_and_the_setting_turns_it_on():
    registry, labels = share_registry_for()
    assert registry._link_sharing is False and labels[0].value == "off"
    registry_on, labels_on = share_registry_for(ExtSettings(link_sharing=True))
    assert registry_on._link_sharing is True and labels_on[0].value == "link_sharing_on"
