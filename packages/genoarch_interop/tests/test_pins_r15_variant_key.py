"""R15 pins for two size caps of the variant key library (rows PIN15-interop-007 and PIN15-interop-009).

Each cap is tested at the boundary: N is accepted and N plus one is refused with the refusal code the library already uses. The raw allele cap is also named
in the text of E_ALLELE_TOO_LONG; no source states the left-shift cap. The tests pin the current values: a change is a spec or owner decision, not a bug.
All input is synthetic and built in the test; nothing reads a file or the network.
"""

from genoarch_interop import KEY_CODES, normalise_variant, variant_key


def test_an_allele_of_1000_bases_is_read_and_one_of_1001_is_too_long_before_trimming():
    """`MAX_RAW_ALLELE` (variant_key.py) is 1000 bases per allele as written, checked before trimming; the text of E_ALLELE_TOO_LONG names the same number.

    A one-base change inside a long shared context trims down to a single-base change, so only the raw cap separates the two inputs.
    """
    assert "1000 raw" in KEY_CODES["E_ALLELE_TOO_LONG"][0]
    assert variant_key.MAX_RAW_ALLELE == 1000
    inside = normalise_variant("7", 100000100, "C" + "G" * 999, "T" + "G" * 999)
    assert inside.ok and inside.key == "7-100000100-C-T"
    outside = normalise_variant("7", 100000100, "C" + "G" * 1000, "T" + "G" * 1000)
    assert not outside.ok and outside.code == "E_ALLELE_TOO_LONG"


def _flat_then_one_c(contig, start, end):
    """A synthetic reference: base 1 is C and every other base is A, so a deletion in the run of As can slide left until base 1."""
    return "C" if start == 1 else "A" * (end - start + 1)


def test_a_deletion_that_needs_10000_left_shifts_is_aligned_and_one_that_needs_10001_is_refused():
    """`MAX_LEFT_SHIFT` (variant_key.py) is 10,000 one-base steps to the left in the normalisation loop; the next step is `E_LEFT_ALIGNMENT_LIMIT`.

    A two-base REF and a one-base ALT at position p in a run of As slide p minus 1 times before they meet the C at base 1. No source states the value.
    """
    assert variant_key.MAX_LEFT_SHIFT == 10_000
    inside = normalise_variant("7", 10_001, "AA", "A", reference=_flat_then_one_c)
    assert inside.ok and inside.key == "7-1-CA-C" and "LEFT_ALIGNED" in inside.notes
    outside = normalise_variant("7", 10_002, "AA", "A", reference=_flat_then_one_c)
    assert not outside.ok and outside.code == "E_LEFT_ALIGNMENT_LIMIT"
