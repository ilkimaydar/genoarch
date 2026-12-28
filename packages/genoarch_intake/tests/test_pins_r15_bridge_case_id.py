"""R15 pin (IMP104, tranche A) for the salt of the derived case id of the browser-file bridge.

PIN15-intake-010 (CASE_ID_SALT).

The module text of `bridge.py` says `case_id` is a deterministic pseudonym of this bridge derived from `f1_case_ref` (not an SF1 case id); the salt that
makes it is a bare string, so the test pins two derived ids at the current salt: changing the salt changes every case id the bridge derives, which is an
owner decision about identifiers that earlier outputs carry, not a bug fix. Found by a flip: changing the salt left the old suite green (no test
compares a derived id with a fixed text). The references are synthetic.
"""
import re

from genoarch_intake.bridge import derive_case_id


def test_the_derived_ids_of_two_synthetic_references_are_the_pinned_ones():
    """CASE_ID_SALT (PIN15-intake-010): the salt fixes every derived id; no source states the salt or an id, so two ids at the current salt are pinned."""
    assert derive_case_id("SYNTH-REF-0001") == "case_phoifrwljpmkbvak"
    assert derive_case_id("SYNTH-REF-0002") == "case_pvpiajikdrrlcdkr"


def test_a_derived_id_is_case_and_sixteen_lower_case_letters_and_is_repeatable():
    """The shape `case_` plus sixteen letters and the repeatability are stated by the docstring of `derive_case_id` (source text, no spec); pinned here."""
    first = derive_case_id("SYNTH-REF-0003")
    assert re.fullmatch(r"case_[a-z]{16}", first) and derive_case_id("SYNTH-REF-0003") == first
