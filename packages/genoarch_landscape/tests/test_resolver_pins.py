"""S21 task B3, the ambiguity rules R-M3 and R-M5 of `resolver.resolve`: three rules that the first suite left unpinned.

They were found by flipping one operator at a time in a scratch copy of `resolver.py` and running the whole suite: a changed MONDO threshold, a route list
taken from the wrong rows and a lost de-duplication all left every test green. The rules are the ones the resolver docstring and spec 4.1 state ("several
plausible ids are ambiguous"; `via` lists the routes that contributed). Identifiers are SYNTHETIC.
"""

from genoarch_landscape.resolver import Alignment, resolve

KNOWN = frozenset({"SYNTH:ORPHA_1"})


def al(from_id, to_id, relation="exact", via="orphadata_alignment"):
    return Alignment(from_id, to_id, relation, via)


def test_two_exact_mondo_targets_are_ambiguous_just_as_two_orpha_targets_are():
    two_mondo = resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:MONDO_A"), al("SYNTH:DIS_A", "SYNTH:MONDO_B", via="open_targets_dbxref")], KNOWN)
    assert two_mondo.status == "ambiguous"
    assert (two_mondo.orpha, two_mondo.mondo) == ((), ("SYNTH:MONDO_A", "SYNTH:MONDO_B"))
    one_each = resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_2"), al("SYNTH:DIS_A", "SYNTH:MONDO_A")], KNOWN)
    assert one_each.status == "exact"  # the two systems are counted apart: one target in each is still one-to-one
    three = resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", f"SYNTH:MONDO_{c}") for c in "ABC"], KNOWN)
    assert three.status == "ambiguous" and len(three.mondo) == 3


def test_one_target_found_by_both_routes_is_one_identifier_and_names_both_routes():
    both = resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_1"), al("SYNTH:DIS_A", "SYNTH:ORPHA_1", via="open_targets_dbxref")], KNOWN)
    assert both.status == "exact"
    assert both.orpha == ("SYNTH:ORPHA_1",) and both.ids == ("SYNTH:ORPHA_1",)
    assert both.via == ("orphadata_alignment", "open_targets_dbxref")


def test_a_known_identifier_aligned_to_itself_is_still_one_identifier():
    got = resolve("SYNTH:ORPHA_1", [al("SYNTH:ORPHA_1", "SYNTH:ORPHA_1")], KNOWN)
    assert got.status == "exact" and got.orpha == ("SYNTH:ORPHA_1",)


def test_the_routes_listed_are_those_of_the_rows_that_decided_the_status():
    rows = [al("SYNTH:DIS_A", "SYNTH:ORPHA_1"), al("SYNTH:DIS_A", "SYNTH:ORPHA_5", "broader", "open_targets_dbxref")]
    got = resolve("SYNTH:DIS_A", rows, KNOWN)
    assert got.status == "exact" and got.orpha == ("SYNTH:ORPHA_1",)
    assert got.via == ("orphadata_alignment",)  # the broader row from the other route did not decide, so its route is not listed
