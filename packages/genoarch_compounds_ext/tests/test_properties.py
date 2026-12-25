"""Property tests (hypothesis): the builders do not depend on input order, and an invisible character never hides a guard probe. SYNTHETIC data only.

The conftest skips this file when hypothesis is not installed and loads a profile with a fixed example count, no database and no wall-clock deadline.
"""

from genoarch_compounds_ext import exposure, guard, profile
from hypothesis import given
from hypothesis import strategies as st

from .helpers import ON, PINS, exposure_case, profile_input, same

INP = profile_input()
WORKING = sorted(INP.activities)
REFERENCE_12B = profile.build_profile(INP, WORKING, settings=ON, retrieved=PINS["retrieved"])
EINP, COMPOUNDS, _ASOF, _LANE = exposure_case()
REFERENCE_14A = exposure.build_14a(EINP, COMPOUNDS, pins=PINS, settings=ON)
REFERENCE_12A = exposure.build_12a(EINP, COMPOUNDS, pins=PINS, settings=ON)
PROBES = [(kind, text) for kind, texts in guard.positives().items() for text in texts]
BEFORE = ("", "Summary of the record. ", "Table 2: ")
AFTER = ("", " Summary of the record.", " See table 2.")  # a leading space keeps the word boundary of the probe
INVISIBLE = ("\u200b", "\u200c", "\u200d", "\u2060", "\ufeff")


@given(st.permutations(WORKING))
def test_12b_does_not_depend_on_the_order_of_the_working_set(order):
    assert same(profile.build_profile(INP, list(order), settings=ON, retrieved=PINS["retrieved"]), REFERENCE_12B)


@given(st.permutations(COMPOUNDS))
def test_14a_and_12a_do_not_depend_on_the_order_of_the_compounds(order):
    assert same(exposure.build_14a(EINP, list(order), pins=PINS, settings=ON), REFERENCE_14A)
    assert same(exposure.build_12a(EINP, list(order), pins=PINS, settings=ON), REFERENCE_12A)


@given(st.sampled_from(PROBES), st.sampled_from(BEFORE), st.sampled_from(AFTER), st.sampled_from(INVISIBLE), st.data())
def test_an_invisible_character_anywhere_in_a_probe_never_hides_it(probe, before, after, mark, data):
    kind, text = probe
    index = data.draw(st.integers(min_value=0, max_value=len(text)))
    assert guard.lint(before + text[:index] + mark + text[index:] + after), (kind, index)


@given(st.sampled_from(guard.negatives()), st.sampled_from(BEFORE), st.sampled_from(AFTER))
def test_a_neutral_frame_does_not_make_a_clean_text_a_hit(text, before, after):
    assert guard.lint(before + text + after) == []
