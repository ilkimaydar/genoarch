"""Hypothesis strategies shared by the property tests."""
from hypothesis import settings
from hypothesis import strategies as st

FAST = settings(max_examples=60, deadline=None)
HPO = st.integers(min_value=1, max_value=9_999_999).map(lambda n: f"HP:{n:07d}")
TERM_SETS = st.tuples(st.sets(HPO, max_size=60), st.sets(HPO, max_size=120)).map(lambda pair: (pair[0], pair[1] - pair[0]))
TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=12)
JSON_VALUES = st.recursive(
    st.none() | st.booleans() | st.integers(min_value=-(2**70), max_value=2**70) | st.floats(allow_nan=False, allow_infinity=False) | TEXT,
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(TEXT, inner, max_size=3),
    max_leaves=10,
)
