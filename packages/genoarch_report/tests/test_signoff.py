"""17a investigator review: the platform records a person's decision and never makes one (S17 section 4.4)."""

from __future__ import annotations

import copy

import pytest
from genoarch_report import build_report, verify_report
from genoarch_report.constants import FIXED
from genoarch_report.hashing import sha_text
from genoarch_report.signoff import SIGNOFF_WORDING_SHA

from ._helpers import assemble, built, codes, dump, envelope, load_input

V0, V1, V2 = "1-1000100-G-A", "2-2000200-C-T", "1-1000900-T-C"


def reviews(report):
    return [v.investigator_review for v in report.variants]


def second_record(raw, **changes):
    record = copy.deepcopy(raw["signoffs"][0])
    record.update({"signoff_id": "so-0003"})
    for key, value in changes.items():
        if key == "reviewer":
            record["reviewer"] = {**record["reviewer"], **value}
        else:
            record[key] = value
    raw["signoffs"].append(record)
    return record


def test_states_live_for_a_current_review_stale_for_changed_evidence_and_not_reviewed_for_none():
    report = built()
    assert [r.state for r in reviews(report)] == ["live", "stale", "not_reviewed"]
    assert report.investigator_review_summary.model_dump() == {"n_total": 3, "n_reviewed": 1, "n_stale": 1, "n_not_reviewed": 1}


def test_stale_and_unreviewed_variants_show_no_decision_and_no_class():
    d = dump(built())
    for variant in d["variants"][1:]:
        review = variant["investigator_review"]
        assert {k for k, v in review.items() if v is not None} == {"state", "statement"}
        assert review["decision"] is None and review["acmg_class"] is None and review["reviewer_display"] is None
    assert d["variants"][0]["investigator_review"]["decision"] == "candidate"


def test_the_platform_tier_is_labelled_a_points_tier_not_a_classification():
    for variant in dump(built())["variants"]:
        assessment = variant["platform_assessment"]
        assert "points tier" in assessment["label"].lower() and "not a classification" in assessment["label"].lower()


def test_the_phenopacket_fragment_takes_status_from_a_live_review_only():
    exports = dump(built())["exports"]
    items = exports["phenopacket_interpretations"]
    assert [x["interpretationStatus"] for x in items] == ["CANDIDATE", "UNKNOWN_STATUS", "UNKNOWN_STATUS"]
    assert {x["variantInterpretation"]["therapeuticActionability"] for x in items} == {"UNKNOWN_ACTIONABILITY"}
    assert [x["variantInterpretation"]["acmgPathogenicityClassification"] for x in items][1:] == ["NOT_PROVIDED", "NOT_PROVIDED"]
    assert exports["progressStatus"] != "SOLVED"


@pytest.mark.parametrize(
    "name, mutate",
    [
        ("sign-off from a service session", lambda r: r["signoffs"][0].update(actor_type="service_token")),
        ("reviewer that is not a person", lambda r: r["signoffs"][0]["reviewer"].update(kind="pipeline")),
        ("reviewer saw other wording", lambda r: r["signoffs"][0].update(wording_sha256="sha256:" + "1" * 64)),
        ("decision outside the default vocabulary (causative)", lambda r: r["signoffs"][0].update(decision="causative")),
        ("free-text reason instead of a code", lambda r: r["signoffs"][0].update(reason_code="a sentence about the person")),
        ("decision dated after assembly", lambda r: r["signoffs"][0].update(decided_at="2027-01-01T00:00:00Z")),
        ("sign-off for a variant not in the run", lambda r: r["signoffs"][0]["subject"].update(id="9-999-A-C")),
        ("sign-off recorded for another case", lambda r: r["signoffs"][0].update(case_id="OTHER-CASE")),
        ("reviewer without an account id", lambda r: r["signoffs"][0]["reviewer"].update(account_id="")),
    ],
)
def test_an_invalid_sign_off_refuses_the_report_and_is_never_dropped_silently(name, mutate):
    report, refusals = assemble(mutate)
    assert report is None and codes(refusals) == ["SIGNOFF"], name
    assert all(r.pointer.startswith(("signoffs/", "/signoffs/")) for r in refusals)


def test_a_sign_off_record_has_no_signature_field():
    report, refusals = assemble(lambda r: r["signoffs"][0].__setitem__("signature", "x"))
    assert report is None and codes(refusals) == ["SIGNOFF"]


def test_the_wording_hash_is_the_hash_of_the_fixed_signoff_note():
    assert SIGNOFF_WORDING_SHA == {sha_text(FIXED["signoff_note"])}
    assert load_input()["signoffs"][0]["wording_sha256"] in SIGNOFF_WORDING_SHA


def test_causative_is_allowed_only_when_the_config_allows_it_and_progress_is_never_solved():
    def causative(raw):
        raw["config"]["allow_causative"] = True
        raw["signoffs"][0]["decision"] = "causative"

    report = built(causative)
    assert reviews(report)[0].state == "live" and reviews(report)[0].decision == "causative"
    exports = dump(report)["exports"]
    assert exports["phenopacket_interpretations"][0]["interpretationStatus"] == "CAUSATIVE"
    assert exports["progressStatus"] == "IN_PROGRESS"


def test_changed_evidence_after_the_review_makes_it_stale_and_hides_the_class():
    def change(raw):
        envelope(raw, "S04")["payload"]["variants"][0]["call"]["tier"] = "LP"

    report = built(change)
    first = reviews(report)[0]
    assert first.state == "stale" and getattr(first, "acmg_class", None) is None
    assert report.investigator_review_summary.n_stale == 2
    assert any(e.code == "stale_signoff" and e.subject == V0 for e in report.abstention_ledger)


def test_a_later_decision_supersedes_the_earlier_one_and_history_is_kept():
    def supersede(raw):
        second_record(raw, decision="rejected", decided_at="2026-12-23T10:00:00Z", supersedes="so-0001")

    report = built(supersede)
    states = {row.signoff_id: row.state for row in report.signoff_log}
    assert states == {"so-0001": "superseded", "so-0002": "stale", "so-0003": "live"}
    assert reviews(report)[0].decision == "rejected"


def test_a_withdrawn_review_leaves_the_variant_not_reviewed_and_the_history_stays():
    report = built(lambda raw: raw["signoffs"][0].update(status="withdrawn"))
    assert reviews(report)[0].state == "not_reviewed"
    assert {row.signoff_id: row.state for row in report.signoff_log}["so-0001"] == "withdrawn"


def test_when_two_reviewers_are_required_one_is_not_enough_and_two_make_it_live():
    def need_two(raw):
        raw["config"]["require_second_reviewer"] = True

    one = built(need_two)
    first = reviews(one)[0]
    assert first.state == "needs_second_review" and getattr(first, "decision", None) is None and getattr(first, "acmg_class", None) is None

    def two_reviewers(raw):
        need_two(raw)
        second_record(raw, reviewer={"account_id": "acct-synth-03", "display_name": "Synthetic Reviewer C"})

    assert reviews(built(two_reviewers))[0].state == "live"


def test_a_class_or_decision_shown_without_a_live_review_is_refused_on_verification():
    raw = load_input()
    stored = dump(build_report(raw))
    shown = copy.deepcopy(stored)
    shown["variants"][2]["investigator_review"]["acmg_class"] = "pathogenic"
    assert "S17-REFUSE-SIGNOFF" in {r.code for r in verify_report(shown, raw)}
    stale = copy.deepcopy(stored)
    stale["variants"][1]["investigator_review"]["decision"] = "candidate"
    assert "S17-REFUSE-STALE" in {r.code for r in verify_report(stale, raw)}


def test_nothing_is_preselected_a_variant_without_a_record_has_no_default_decision():
    report = built(lambda raw: raw.__setitem__("signoffs", []))
    assert [r.state for r in reviews(report)] == ["not_reviewed"] * 3 and report.signoff_log == []
    assert all(getattr(r, "decision", None) is None for r in reviews(report))
