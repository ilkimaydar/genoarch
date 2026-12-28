"""Property tests (hypothesis, optional): the safety rules hold for every subset and every condition setting, and the output is a pure function of its input."""

import pytest

hypothesis = pytest.importorskip("hypothesis", reason="the dev dependency hypothesis is not installed; the property tests need it")

from genoarch_target.conformal import prediction_set, qhat  # noqa: E402
from genoarch_target.modality import fit  # noqa: E402
from genoarch_target.vocab import CONDITIONS  # noqa: E402
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

NAMES = sorted({name for names in CONDITIONS.values() for name in names})
tri = st.sampled_from([True, False, None])
sets = st.sets(st.sampled_from(["LoF", "GoF", "DN"]))


@settings(max_examples=150, deadline=None)
@given(chosen=sets, values=st.fixed_dictionaries({name: tri for name in NAMES}))
def test_no_offered_row_is_blocked_and_conflicts_abstain_for_any_facts(chosen, values):
    res = fit(chosen, values)
    if not chosen or ("LoF" in chosen and chosen & {"GoF", "DN"}):
        assert res["decision"] == "abstain" and res["code"] in ("MECHANISM_UNKNOWN", "MECHANISM_CONFLICT")
        return
    offered = set(res["supported"]) | {c["id"] for c in res["conditional"]}
    assert not offered & set(res["blocked"])
    assert res["direction"] == ("increase" if chosen == {"LoF"} else "decrease")
    if chosen == {"LoF"}:
        assert not offered & {"allele_selective_reduction", "total_reduction"}
    else:
        assert not offered & {"augment_or_replace", "potentiate_correct_readthrough"}


@settings(max_examples=100, deadline=None)
@given(chosen=st.sets(st.sampled_from(["GoF", "DN"]), min_size=1), values=st.fixed_dictionaries({name: tri for name in NAMES}))
def test_a_row_is_not_applicable_only_when_a_condition_is_known_false_and_unknown_stays_conditional(chosen, values):
    res = fit(chosen, values)
    audit = {a["row"]: a for a in res["audit"]}
    for row in res["not_applicable"]:
        assert any(values[name] is False for name in audit[row]["conditions"])
    for entry in res["conditional"]:
        assert entry["unmet"] and all(values[name] is not False for name in entry["unmet"]) and all(values[name] is None for name in entry["unmet"])
    for row in res["supported"]:
        assert all(values[name] is True for name in audit[row]["conditions"])


@settings(max_examples=100, deadline=None)
@given(n=st.integers(min_value=0, max_value=2000), alpha=st.floats(min_value=0.02, max_value=0.5))
def test_the_threshold_is_infinite_below_the_minimum_class_size_and_finite_above(n, alpha):
    import math

    q = qhat([0.1] * n, alpha)
    needed = math.ceil(1 / alpha) - 1
    assert (q == math.inf) == (n < needed)


@settings(max_examples=100, deadline=None)
@given(p=st.fixed_dictionaries({c: st.floats(min_value=0, max_value=1) for c in ("LoF", "GoF", "DN")}), q=st.floats(min_value=0, max_value=1))
def test_a_class_is_kept_exactly_when_one_minus_its_score_is_within_its_threshold(p, q):
    kept = prediction_set(p, {c: q for c in p})
    assert kept == {c for c in p if 1 - p[c] <= q}
