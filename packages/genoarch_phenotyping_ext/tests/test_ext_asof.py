"""S01-15: the as-of evaluation harness, on stub runners (SYNTHETIC cases and releases)."""
from datetime import date

import pytest
from genoarch_phenotyping.constants import EVIDENCE_PAIR
from genoarch_phenotyping_ext import CaseOutcome, EvalCase, PublishPolicy, ReleaseInfo, evaluate_as_of, snapshot_for
from genoarch_phenotyping_ext import constants as C

R1, R2, R3 = ReleaseInfo("v2025-01-01", date(2025, 1, 1)), ReleaseInfo("v2025-06-01", date(2025, 6, 1)), ReleaseInfo("v2026-01-01", date(2026, 1, 1))
RELEASES = (R1, R2, R3)


def case(n, as_of, gold="D1", genes=("G1",), group="g"):
    return EvalCase(case_id=f"c{n:02d}", as_of=as_of, gold_disease=gold, present=("HP:0000001",), gold_genes=genes, group=group)


def runner(top1, verdict="proceed", genes=("G1",), covers=True):
    def run(c):
        return CaseOutcome(top1=top1 if top1 != "gold" else c.gold_disease, top10_genes=genes, verdict=verdict,
                           set_diseases=(c.gold_disease,) if covers and verdict == "proceed" else (("X",) if verdict == "proceed" else None))

    return run


def test_the_snapshot_is_the_newest_release_on_or_before_the_date():
    assert snapshot_for(RELEASES, date(2025, 6, 1)) == R2  # the day itself counts
    assert snapshot_for(RELEASES, date(2025, 5, 31)) == R1
    assert snapshot_for(RELEASES, date(2030, 1, 1)) == R3
    assert snapshot_for(RELEASES, date(2024, 12, 31)) is None


def test_two_releases_on_the_newest_day_are_refused():
    with pytest.raises(ValueError):
        snapshot_for((R1, ReleaseInfo("v2025-01-01b", date(2025, 1, 1))), date(2025, 3, 1))


def run_report(policy=None, overlap=lambda snap, c: c.case_id in ("c01", "c02")):
    cases = [case(1, date(2025, 3, 1)), case(2, date(2025, 7, 1)), case(3, date(2025, 8, 1)), case(4, date(2024, 1, 1))]
    runners = {"v2025-01-01": runner("gold"), "v2025-06-01": runner("other", verdict="abstain"), "v2026-01-01": runner("gold", covers=False)}
    return evaluate_as_of(cases, RELEASES, runners, overlap, policy=policy)


def test_counts_are_exact_for_each_condition_and_subset():
    report = run_report()
    assert (report.n_cases, report.n_no_snapshot, report.latest_tag) == (4, 1, "v2026-01-01")
    as_all, as_abs = report.row("as_of", "all"), report.row("as_of", "overlap_absent")
    assert (as_all.n, as_all.top1_hits, as_all.n_proceeded) == (3, 1, 1)  # c01 on release 1 hits and proceeds; c02 and c03 on release 2 miss and abstain
    assert (as_abs.n, as_abs.top1_hits) == (1, 0)  # only c03 has its link absent in its snapshot (the probe says c01 and c02 overlap)
    latest_all = report.row("latest", "all")
    assert (latest_all.n, latest_all.top1_hits, latest_all.n_proceeded, latest_all.n_covered_of_proceeded) == (3, 3, 3, 0)
    assert latest_all.coverage_of_proceeded == 0.0 and latest_all.top1_rate == 1.0 and as_all.top1_rate == round(1 / 3, 6)


def test_both_conditions_use_the_same_cases():
    report = run_report()
    for subset in C.SUBSETS:
        assert report.row("as_of", subset).n == report.row("latest", subset).n


def test_the_per_release_counts_follow_the_snapshots():
    report = run_report()
    assert report.by_release == {"v2025-01-01": {"n": 1, "n_overlap_absent": 0, "top1_hits": 1, "n_proceeded": 1},
                                 "v2025-06-01": {"n": 2, "n_overlap_absent": 1, "top1_hits": 0, "n_proceeded": 0}}


def test_the_default_policy_publishes_only_as_of_numbers_on_the_overlap_absent_subset():
    report = run_report()
    published = [(r.condition, r.subset) for r in report.rows if r.publishable]
    assert published == [("as_of", "overlap_absent")] and report.policy.mode == "as_of_only"


def test_the_internal_only_choice_changes_the_output():
    other = run_report(PublishPolicy("internal_only"))
    assert not any(r.publishable for r in other.rows) and other.to_dict()["publish_policy"] == "internal_only"
    assert other.to_dict() != run_report().to_dict()


def test_an_unknown_policy_is_refused():
    with pytest.raises(ValueError):
        PublishPolicy("publish_everything")


def test_the_report_carries_the_label_the_decision_and_the_strict_pair():
    doc = run_report().to_dict()
    assert (doc["label"], doc["decision"]) == ("DEFAULT_ASSUMED", "D38") and doc["evidence_pair"] == EVIDENCE_PAIR
    assert "0.232" in doc["evidence_pair"] and "0.613" in doc["evidence_pair"] and "circular" in doc["note"]


def test_a_missing_runner_is_an_error_not_a_silent_skip():
    with pytest.raises(KeyError):
        evaluate_as_of([case(1, date(2025, 3, 1))], RELEASES, {"v2026-01-01": runner("gold")}, lambda s, c: False)


def test_the_case_order_does_not_matter():
    cases = [case(n, date(2025, 3 + n % 5, 1)) for n in range(1, 9)]
    runners = {r.tag: runner("gold") for r in RELEASES}
    a = evaluate_as_of(cases, RELEASES, runners, lambda s, c: c.case_id < "c05")
    b = evaluate_as_of(list(reversed(cases)), RELEASES, runners, lambda s, c: c.case_id < "c05")
    assert a.to_dict() == b.to_dict()


def test_gene_hits_count_only_cases_with_gold_genes():
    cases = [case(1, date(2025, 3, 1), genes=("G1",)), case(2, date(2025, 3, 2), genes=())]
    report = evaluate_as_of(cases, RELEASES, {r.tag: runner("gold", genes=("G1",)) for r in RELEASES}, lambda s, c: False)
    row = report.row("as_of", "all")
    assert (row.n_gene_cases, row.gene10_hits, row.gene10_rate) == (1, 1, 1.0)


def test_empty_subsets_have_no_rates():
    report = evaluate_as_of([case(1, date(2025, 3, 1))], RELEASES, {r.tag: runner("gold") for r in RELEASES}, lambda s, c: True)
    row = report.row("as_of", "overlap_absent")
    assert row.n == 0 and row.top1_rate is None and row.proceed_rate is None and row.coverage_of_proceeded is None


def test_at_least_one_release_is_needed():
    with pytest.raises(ValueError):
        evaluate_as_of([], [], {}, lambda s, c: False)
