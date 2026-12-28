"""R15 pin for the length cap of the HGVS gate (row PIN15-interop-003).

`MAX_HGVS_LENGTH` is tested at the boundary: 200 characters pass the length rule and 201 are refused with the refusal code the gate already uses. No source
outside the code states the number, so the test pins the current value: a change is a spec or owner decision, not a bug. The input is synthetic and built
in the test; nothing reads a file or the network.
"""

from genoarch_interop import gate_hgvs, hgvs_gate


def test_an_hgvs_text_of_200_characters_passes_the_length_rule_and_201_does_not():
    """`MAX_HGVS_LENGTH` (hgvs_gate.py) is 200 characters: longer text is `E_HGVS_SYNTAX` before any parsing. No source states the value."""
    assert hgvs_gate.MAX_HGVS_LENGTH == 200
    prefix = "NC_000007.14:g.100000100_100000101ins"
    at_cap = prefix + "A" * (200 - len(prefix))
    over_cap = at_cap + "A"
    assert len(at_cap) == 200 and len(over_cap) == 201
    inside = gate_hgvs(at_cap)
    assert not (inside.status == "refused" and inside.code == "E_HGVS_SYNTAX")
    outside = gate_hgvs(over_cap)
    assert outside.status == "refused" and outside.code == "E_HGVS_SYNTAX"
