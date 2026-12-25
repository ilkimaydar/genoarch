"""VER19-005: the information-content cap of ladder level g2 is pinned by value and by boundary.

`IC_CAP_BITS = 4.0` is an UNVERIFIED pick (SF3 section 5 names g2 and gives no number). It decides what g2 releases, so the pick is pinned here: a change of the
constant, or of the inclusive comparison against it, must turn a test red. The pick itself is not changed and keeps its UNVERIFIED label (README).
"""

import math

from genoarch_privacy.fields import FieldView
from genoarch_privacy_ext.ladder import IC_CAP_BITS, information_content, ladder_views, propose_generalisation

from ._helpers import toy_corpus

L1, L2, L5 = "HP:1000001", "HP:1000002", "HP:1000005"
ROOT = "HP:0000001"
TAU = 0.05  # need = 20 records


def corpus_ic():
    """64 records: L1 in 6 (3.415 bits), L2 in 4 (exactly 4.0 bits), L5 in 54 (0.248 bits); every record holds the root (0 bits)."""
    return toy_corpus([({L1}, set(), None)] * 6 + [({L2}, set(), None)] * 4 + [({L5}, set(), None)] * 54)


def g2_terms(terms, **kwargs):
    views = ladder_views(corpus_ic(), FieldView(terms=terms), TAU, **kwargs)
    assert views[2].level == "g2"
    return views[2].terms


def test_the_constant_is_four_bits_and_the_test_corpus_has_the_information_contents_it_needs():
    assert IC_CAP_BITS == 4.0
    ic = information_content(corpus_ic())
    assert 3.0 < ic[L1] < 4.0 and math.isclose(ic[L1], math.log2(64 / 6), abs_tol=1e-5)
    assert ic[L2] == 4.0 and ic[ROOT] == 0.0 and ic[L5] < 1.0


def test_a_term_between_three_and_four_bits_is_replaced_at_cap_three_and_kept_at_four_and_five():
    assert g2_terms((L1,), ic_cap_bits=3.0) == (ROOT,)
    assert g2_terms((L1,), ic_cap_bits=4.0) == (L1,)
    assert g2_terms((L1,), ic_cap_bits=5.0) == (L1,)


def test_the_default_cap_is_the_four_bit_cap_and_not_a_tighter_or_looser_one():
    assert g2_terms((L1,)) == g2_terms((L1,), ic_cap_bits=4.0) == (L1,)
    assert g2_terms((L1, L2)) == (L1, L2)  # both within four bits
    assert g2_terms((L1, L2), ic_cap_bits=3.5) == (ROOT, L1)  # only the term above 3.5 bits is replaced
    assert g2_terms((L1, L2), ic_cap_bits=3.0) == (ROOT,)


def test_a_term_exactly_at_the_cap_is_kept_and_one_just_above_it_is_replaced():
    assert information_content(corpus_ic())[L2] == 4.0
    assert g2_terms((L2,)) == (L2,)
    assert g2_terms((L2,), ic_cap_bits=3.999) == (ROOT,)
    assert g2_terms((L2,), ic_cap_bits=4.0) == (L2,)


def test_the_proposal_reaches_g3_at_the_default_cap_and_g2_at_three_bits():
    default = propose_generalisation(corpus_ic(), FieldView(terms=(L1,)), TAU)
    assert (default.status, default.level, default.k_before, default.k_after) == ("proposed", "g3", 6, 64)
    assert dict(default.levels)["g2"] == 6  # at the default cap g2 still holds the term, so it does not clear the limit of 20
    tight = propose_generalisation(corpus_ic(), FieldView(terms=(L1,)), TAU, ic_cap_bits=3.0)
    assert (tight.status, tight.level, tight.k_after) == ("proposed", "g2", 64)
    assert [(o.kind, o.source, o.targets) for o in tight.ops] == [("replace_term", L1, (ROOT,))]
    loose = propose_generalisation(corpus_ic(), FieldView(terms=(L1,)), TAU, ic_cap_bits=5.0)
    assert (loose.level, dict(loose.levels)["g2"]) == ("g3", 6)
