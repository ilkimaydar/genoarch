"""Property tests (collected only when hypothesis is installed; see conftest.py)."""

import math

from genoarch_variants import ReferenceSlices, binom_cdf, binom_sf, conformal_p, holm_reject, make_abstention, parse_vcf
from genoarch_variants.models import QcThresholds
from genoarch_variants.normalise import normalise_records
from hypothesis import given
from hypothesis import strategies as st
from var_helpers import EXAMPLES

REFERENCE = ReferenceSlices.from_text((EXAMPLES / "synthetic_reference.tsv").read_text(encoding="utf-8"))
SEQ = REFERENCE.fetch("1", 1, 2400)


@given(st.integers(1, 40), st.floats(0.001, 0.6), st.integers(0, 41))
def test_binomial_tails_add_to_one(n, p, k):
    assert math.isclose(binom_sf(n, k, p) + binom_cdf(n, k - 1, p), 1.0, rel_tol=1e-9, abs_tol=1e-12)


@given(st.lists(st.floats(-1e3, 1e3, allow_nan=False), min_size=5, max_size=60), st.floats(-1e3, 1e3, allow_nan=False))
def test_conformal_p_is_in_range_and_never_below_one_over_n_plus_one(reference, value):
    p = conformal_p(value, reference)
    if p is not None:
        assert 1 / (len(reference) + 1) <= p <= 1.0


@given(st.dictionaries(st.sampled_from(list("abcdefgh")), st.floats(0.0, 1.0), max_size=8))
def test_holm_rejections_are_monotone_in_the_p_values(pvalues):
    rejected = holm_reject(pvalues, 0.05, 8)
    assert all(pvalues[name] <= 0.05 for name in rejected)
    smaller = {name: p / 2 for name, p in pvalues.items()}
    assert rejected <= holm_reject(smaller, 0.05, 8)


@given(st.integers(20, 2300), st.integers(1, 4), st.booleans(), st.text("ACGT", min_size=1, max_size=4))
def test_normalisation_preserves_the_haplotype(pos, length, deletion, inserted):
    if deletion:
        ref, alt = SEQ[pos - 1 : pos + length], SEQ[pos - 1]
    else:
        ref, alt = SEQ[pos - 1], SEQ[pos - 1] + inserted
    text = (
        "##SYNTHETIC, not a real person\n##fileformat=VCFv4.2\n##contig=<ID=chr1,length=248956422>\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tX\n"
        f"chr1\t{pos}\t.\t{ref}\t{alt}\t60\tPASS\t.\tGT\t0/1\n"
    )
    result = normalise_records(parse_vcf(text), build="GRCh38", reference=REFERENCE, th=QcThresholds())
    for variant in result.variants:
        before = SEQ[: pos - 1] + alt + SEQ[pos - 1 + len(ref) :]
        after = SEQ[: variant.pos - 1] + variant.alt + SEQ[variant.pos - 1 + len(variant.ref) :]
        assert before == after


@given(st.text(max_size=200))
def test_a_reason_text_with_any_characters_still_ends_with_the_closing_sentence(reason):
    assert make_abstention("FILE_UNREADABLE", reason=reason).message.endswith("Nothing was sent off your device.")
