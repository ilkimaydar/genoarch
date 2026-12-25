"""Release-delta attribution (S08 section 4.4; backlog task 9): minimal sufficient sets on AND/OR toys with exact analytic answers (section 8 (b))."""

from __future__ import annotations

import itertools

import pytest
from genoarch_routing import RoutingError, attribute_release_delta, greedy_minimal_set, minimal_sufficient_sets
from genoarch_routing.contract import ReleaseDeltaReport

from ._helpers import S08, load


def changes(ids, resources=None):
    """Changed-pin rows released one day apart, in the order of `ids`."""
    return [
        {
            "resource": (resources or {}).get(pin, "res" + str(pin)),
            "from_pin": pin - 100,
            "to_pin": pin,
            "published_at": "2026-01-" + format(10 + number, "02d"),
        }
        for number, pin in enumerate(ids)
    ]


def report(ids, replay, **kwargs):
    args = dict(old_verdict="old", new_verdict="new", run_from="R0", run_to="R1", transition="answer_changed", code_replay=lambda: "old")
    args.update(kwargs)
    return attribute_release_delta(changes(ids, args.pop("resources", None)), replay, **args)


def toy(applied):  # S08 section 4.4: the verdict flips if R3, or R1 and R2 together, are applied
    return "new" if (3 in applied or {1, 2} <= applied) else "old"


def test_the_spec_toy_gives_the_exact_analytic_sets_and_the_order_dependent_credit():
    out = report([1, 2, 3], toy)
    assert out["minimal_sets"] == [[3], [1, 2]]  # {R3} and {R1, R2}
    assert out["necessary_pins"] == []  # no single pin is necessary: either route alone flips the verdict
    assert out["chronological_flip_pin"] == 2  # date order credits R2 ...
    assert report([3, 2, 1], toy)["chronological_flip_pin"] == 3  # ... and the reverse order credits R3
    assert out["method"] == "exhaustive" and out["replays_run"] == 7  # all seven non-empty subsets were looked at, at most 255 are allowed
    assert out["code_only_replay"] == "same" and out["integrity"] == "not_run" and out["unattributable"] == [] and out["input_changes"] == []


def test_the_r1_example_report_is_reproduced():
    want = load(S08, "example_r1.output.json")["delta"]
    changed = [dict(c, resource=c["resource"]) for c in want["changed"]]
    out = attribute_release_delta(
        changed,
        lambda applied: "new" if 57 in applied else "old",
        old_verdict="old",
        new_verdict="new",
        run_from=want["run_from"],
        run_to=want["run_to"],
        transition=want["transition"],
        code_replay=lambda: "old",
        replayed_hash="sha256:" + "ab" * 32,
        stored_hash="sha256:" + "ab" * 32,
    )
    assert {k: v for k, v in out.items() if k not in ("input_changes", "replays_run")} == want
    assert out["replays_run"] == 3
    assert ReleaseDeltaReport.model_validate(out).minimal_sets == [[57]]


def test_a_single_changed_pin_is_necessary_and_sufficient():
    out = report([5], lambda applied: "new" if 5 in applied else "old")
    assert out["minimal_sets"] == [[5]] and out["necessary_pins"] == [5] and out["chronological_flip_pin"] == 5


def test_an_and_of_two_pins_needs_both():
    out = report([1, 2, 3], lambda applied: "new" if {1, 3} <= applied else "old")
    assert out["minimal_sets"] == [[1, 3]] and out["necessary_pins"] == [1, 3] and out["chronological_flip_pin"] == 3


def test_a_verdict_that_the_pins_do_not_reproduce_gives_no_sets_and_says_so_by_emptiness():
    out = report([1, 2], lambda applied: "old")
    assert out["minimal_sets"] == [] and out["necessary_pins"] == [] and out["chronological_flip_pin"] is None


def test_the_other_resources_are_attributed_when_one_is_unattributable():
    out = report(
        [1, 2], lambda applied: "new" if 2 in applied else "old", resources={1: "session_only", 2: "clinvar"}, unattributable=["session_only", "not_changed"]
    )
    assert out["unattributable"] == ["session_only"] and out["minimal_sets"] == [[2]]
    only_hidden = report([1, 2], lambda applied: "new" if 1 in applied else "old", resources={1: "session_only", 2: "clinvar"}, unattributable=["session_only"])
    assert only_hidden["minimal_sets"] == [] and only_hidden["unattributable"] == ["session_only"]  # the hidden pin is never replayed
    assert report([1], lambda applied: "new", unattributable=["res1"])["minimal_sets"] == []  # nothing is left to replay


def test_a_code_change_is_not_blamed_on_data():
    out = report([1, 2], lambda applied: "new" if 2 in applied else "old", code_replay=lambda: "new")
    assert out["code_only_replay"] == "flipped"


@pytest.mark.parametrize(
    "replayed, stored, expected", [("h", "h", "reproduced"), ("h", "g", "mismatch"), (None, "h", "not_run"), ("h", None, "not_run"), (None, None, "not_run")]
)
def test_the_integrity_check(replayed, stored, expected):
    assert report([1], lambda applied: "new", replayed_hash=replayed, stored_hash=stored)["integrity"] == expected


def test_the_non_release_changes_are_sorted_and_deduplicated():
    out = report([1], lambda applied: "new", input_changes=["pedigree_change", "assay_result_added", "pedigree_change"])
    assert out["input_changes"] == ["assay_result_added", "pedigree_change"]


def test_more_than_eight_pins_use_the_greedy_reduction_and_say_so():
    ids = list(range(1, 11))
    out = report(ids, lambda applied: "new" if 3 in applied or {1, 2} <= applied else "old")
    assert out["method"] == "greedy" and out["minimal_sets"] == [[3]] and len(out["minimal_sets"]) == 1  # one minimal set, not all of them
    assert out["replays_run"] < 2**10 - 1


def test_exactly_eight_pins_are_still_exhaustive_with_at_most_255_replays():
    ids = list(range(1, 9))
    out = report(ids, lambda applied: "new" if 8 in applied else "old")
    assert out["method"] == "exhaustive" and out["minimal_sets"] == [[8]] and out["replays_run"] <= 255


def test_the_helpers_against_a_brute_force_search():
    replay = lambda applied: "new" if ({1, 2} <= applied or {2, 3} <= applied or 4 in applied) else "old"  # noqa: E731
    sets = minimal_sufficient_sets([1, 2, 3, 4], replay, "new")
    brute = [frozenset(c) for n in range(1, 5) for c in itertools.combinations([1, 2, 3, 4], n) if replay(frozenset(c)) == "new"]
    minimal = sorted(sorted(s) for s in brute if not any(other < s for other in brute))
    assert sets == sorted(minimal, key=lambda s: (len(s), s)) == [[4], [1, 2], [2, 3]]
    assert greedy_minimal_set([1, 2, 3, 4], replay, "new") == [4]
    assert greedy_minimal_set([1, 2, 3], replay, "new") == [2, 3]  # pins are dropped in release order, so the earliest one goes first and {2, 3} stays


def test_errors():
    with pytest.raises(RoutingError):
        report([1], lambda applied: "new", transition="improved")
    with pytest.raises(RoutingError):
        report([1], lambda applied: "old", new_verdict="old")
    with pytest.raises(RoutingError):
        attribute_release_delta(
            [], lambda applied: "new", old_verdict="old", new_verdict="new", run_from="a", run_to="b", transition="refuted", code_replay=lambda: "old"
        )


def test_the_report_is_deterministic():
    assert report([1, 2, 3], toy) == report([1, 2, 3], toy)
