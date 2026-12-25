"""Property tests (skipped when hypothesis is missing)."""

from ext_helpers import StandInCipher
from genoarch_variants_ext import Assumptions, flip_gt, intersect_with_feed, open_sealed, parse_chains, seal
from genoarch_variants_ext.liftover import lift_one, revcomp
from genoarch_variants_ext.panel import eps0_upper_bound
from hypothesis import given
from hypothesis import strategies as st
from test_ext_tasks import CHAIN, call, target  # noqa: I001

KEY = bytes(range(32, 64))
OPEN = Assumptions(legal_review_record="REVIEW-SYN-1")
SEQ = st.text(alphabet="ACGT", min_size=1, max_size=12)
GT = st.tuples(st.sampled_from([0, 1, None]), st.sampled_from([0, 1, None]))


@given(SEQ)
def test_reverse_complement_is_an_involution(seq):
    assert revcomp(revcomp(seq)) == seq and len(revcomp(seq)) == len(seq)


@given(GT)
def test_flipping_a_genotype_twice_is_the_identity(gt):
    assert flip_gt(flip_gt(gt)) == gt


@given(st.integers(1, 400), st.integers(0, 40))
def test_the_error_rate_bound_grows_with_the_mismatches(n, x):
    x = min(x, n)
    low = eps0_upper_bound(n, x)
    assert 0.0 < low <= 1.0 and (x == n or eps0_upper_bound(n, x + 1) >= low)


@given(st.lists(st.tuples(st.integers(1, 40), SEQ, SEQ), max_size=12))
def test_every_variant_is_lifted_or_listed_with_its_original(rows):
    chains = parse_chains(CHAIN)
    for pos, ref, alt in rows:
        out = lift_one({"contig": "SYN1", "pos": pos, "ref": ref, "alt": alt}, chains, target)
        assert out["orig"] == {"alt": alt, "contig": "SYN1", "pos": pos, "ref": ref}
        assert (out["new"] is not None) == (out["status"] in ("lifted", "swapped")) and (out["new"] is None) == (
            out["reason"] is not None or out["status"] == "ref_mismatch_unrecovered"
        )


@given(st.lists(st.tuples(st.integers(1, 99999), st.sampled_from(["A", "C", "G", "T"])), max_size=8, unique_by=lambda t: t[0]))
def test_a_sealed_bundle_opens_to_the_same_records(items):
    from types import SimpleNamespace

    variants = [SimpleNamespace(id=f"1-{pos}-A-{alt}", contig="chr1", calls={"S1": call()}) for pos, alt in items]
    bundle = seal(variants, {"synthetic": True}, KEY, StandInCipher(), build="GRCh38", settings=OPEN)
    payload = open_sealed(bundle, KEY, StandInCipher(), settings=OPEN)
    assert sorted(r["id"] for r in payload["records"]) == sorted(v.id for v in variants)
    assert intersect_with_feed(payload, [v.id for v in variants])["n_match"] == len(variants)
