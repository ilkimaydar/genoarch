"""Property tests (run when hypothesis is installed; see conftest.py)."""

import genoarch_annotate_ext.ancestry as an
import genoarch_annotate_ext.asset as asset
import genoarch_annotate_ext.egress as eg
import genoarch_annotate_ext.gnomad as gn
from genoarch_annotate.codes import RARE_RESOLVED, UNRESOLVED_ANCESTRY
from hypothesis import given
from hypothesis import strategies as st

from ._helpers import FakeTime

GROUPS = st.sampled_from(["afr", "amr", "eas", "mid", "nfe", "sas"])


@given(st.lists(st.floats(min_value=0, max_value=30, allow_nan=False), min_size=1, max_size=40), st.integers(min_value=1, max_value=60))
def test_requests_never_start_closer_together_than_the_spacing(gaps, per_minute):
    time = FakeTime()
    queue = gn.RateQueue(per_minute, clock=time.monotonic, sleeper=time.sleep)
    starts = []
    for gap in gaps:
        time.advance(gap)
        queue.wait()
        starts.append(time.t)
    assert all(b - a >= queue.interval - 1e-9 for a, b in zip(starts, starts[1:]))


@given(st.dictionaries(GROUPS, st.floats(min_value=0, max_value=1, allow_nan=False), min_size=1))
def test_declared_weights_come_back_sorted_and_inside_zero_to_one(weights):
    out = an.declare_weights(weights).to_s03()
    assert list(out["weights"]) == sorted(out["weights"]) and all(0.0 <= v <= 1.0 for v in out["weights"].values()) and out["source"] == "self"


@given(
    st.sampled_from(["COMMON", "RARE_PROVISIONAL", "UNRESOLVED_NO_DATA", UNRESOLVED_ANCESTRY, RARE_RESOLVED]),
    st.dictionaries(GROUPS, st.floats(min_value=0, max_value=1, allow_nan=False), min_size=1),
    st.dictionaries(GROUPS, st.sampled_from(list(an.COVERAGE_CLASSES))),
)
def test_the_representation_gate_only_ever_lowers_rarity(state, weights, coverage):
    new, _ = an.representation_gate(state, an.AncestryResult("self", weights, coverage))
    assert new == state or (state == RARE_RESOLVED and new == UNRESOLVED_ANCESTRY)


@given(st.text(alphabet="ACGT", min_size=8, max_size=40), st.data())
def test_a_shift_on_the_whole_sequence_always_equals_itself(sequence, data):
    a = data.draw(st.integers(min_value=0, max_value=len(sequence) - 1))
    b = data.draw(st.integers(min_value=a + 1, max_value=min(len(sequence), a + 3)))
    assert asset.shift_changes_with_window(sequence, a, b, "", 1, len(sequence))["same"] is True


@given(st.text(min_size=0, max_size=30))
def test_a_string_with_a_phenotype_id_is_never_let_through(text):
    try:
        eg.strings_only({"variants": ["HP:0001250" + text]})
    except eg.EgressRefused:
        return
    raise AssertionError("a phenotype id passed the door")
