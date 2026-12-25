"""Splitting, trimming, left alignment and the reason code of every record (S02 sections 4.4 and 4.7)."""

import random

import pytest
from genoarch_variants import RECORD_REASONS, QcThresholds, ReferenceSlices, normalise_records, parse_vcf
from var_helpers import EXAMPLES, make_vcf, snv_row

REFERENCE = ReferenceSlices.from_text((EXAMPLES / "synthetic_reference.tsv").read_text(encoding="utf-8"))
WINDOW_START, WINDOW_END = 1, 2400
SEQ = REFERENCE.fetch("1", WINDOW_START, WINDOW_END)
TH = QcThresholds()


def base(pos):
    return SEQ[pos - 1]


def normalise(rows, **kwargs):
    kwargs.setdefault("build", "GRCh38")
    kwargs.setdefault("reference", REFERENCE)
    return normalise_records(parse_vcf(make_vcf(rows)), th=TH, **kwargs)


def apply(pos, ref, alt):
    """The haplotype after applying one variant to the window."""
    i = pos - 1
    assert SEQ[i : i + len(ref)] == ref
    return SEQ[:i] + alt + SEQ[i + len(ref) :]


def test_a_deletion_in_a_homopolymer_is_left_aligned_and_keeps_the_original():
    start = SEQ.index("TTTTTT") + 1  # first T of the invented T run
    anchor = start + 3
    result = normalise([snv_row(anchor, "T", "T")[:3] + ["TT", "T"] + snv_row(anchor, "T", "T")[5:]])
    [variant] = result.variants
    assert variant.pos == start - 1 and variant.ref == base(start - 1) + "T" and variant.alt == base(start - 1)
    assert variant.orig == ("chr1", anchor, "TT", "T") and variant.id == f"1-{variant.pos}-{variant.ref}-{variant.alt}"
    assert variant.variant_class == "deletion"


def test_an_insertion_in_a_dinucleotide_repeat_is_left_aligned():
    run = SEQ.index("CACACACA") + 1
    left_anchor = run - 1
    inside = run + 3  # an A inside CACACACA: inserting CA after it extends the repeat
    assert base(inside) == "A"
    row = snv_row(inside, "A", "ACA")
    [variant] = normalise([row]).variants
    assert variant.pos == left_anchor and variant.alt == base(left_anchor) + "CA" and variant.ref == base(left_anchor)


def test_redundant_bases_are_trimmed_without_changing_the_haplotype():
    pos = 300
    ref = SEQ[pos - 1 : pos + 3]
    alt = ref[:2] + ("A" if ref[2] != "A" else "C") + ref[3]
    row = snv_row(pos, ref, alt)
    [variant] = normalise([row]).variants
    assert (variant.pos, variant.ref, variant.alt, variant.variant_class) == (pos + 2, ref[2], alt[2], "snv")
    assert apply(variant.pos, variant.ref, variant.alt) == apply(pos, ref, alt)


def test_normalisation_keeps_the_haplotype_and_is_idempotent_on_random_indels():
    rng = random.Random(7)
    for _ in range(150):
        pos = rng.randint(50, 2300)
        length = rng.randint(1, 4)
        if rng.random() < 0.5:  # deletion
            ref = SEQ[pos - 1 : pos + length]
            alt = ref[0]
        else:  # insertion
            ref = SEQ[pos - 1]
            alt = ref + "".join(rng.choice("ACGT") for _ in range(length))
        result = normalise([snv_row(pos, ref, alt)])
        if not result.variants:
            continue
        [variant] = result.variants
        assert apply(variant.pos, variant.ref, variant.alt) == apply(pos, ref, alt)
        again = normalise([snv_row(variant.pos, variant.ref, variant.alt)]).variants[0]
        assert (again.pos, again.ref, again.alt) == (variant.pos, variant.ref, variant.alt)
        # left aligned: shifting one base further left would change the haplotype
        if variant.pos > 1 and len(variant.ref) != len(variant.alt):
            shifted_ref, shifted_alt = base(variant.pos - 1) + variant.ref, base(variant.pos - 1) + variant.alt
            if shifted_ref[-1] == shifted_alt[-1]:
                pytest.fail("a trailing base is shared, so the variant could still be trimmed from the right and shifted left")


def test_multiallelic_records_split_and_genotypes_are_recoded():
    pos = 315
    ref = base(pos)
    alts = [b for b in "ACGT" if b != ref][:2]
    row = snv_row(pos, ref, ",".join(alts), gt="1/2", ad="3,20,15")
    result = normalise([row])
    assert result.counts.split_multiallelic == 1 and len(result.variants) == 2
    first, second = result.variants
    assert first.calls["S1"].gt == (1, None) and second.calls["S1"].gt == (None, 1)
    assert first.calls["S1"].ad == (3, 20) and second.calls["S1"].ad == (3, 15)


def test_every_reason_code_is_reachable_and_counted_once_per_record():
    ok = snv_row(100, base(100), "A" if base(100) != "A" else "C")
    wrong = "A" if base(110) != "A" else "C"
    rows = [
        ok,  # KEPT_ALL_GATES
        snv_row(120, base(120), "G" if base(120) != "G" else "T", filt="LowQual"),  # FLAG_FILTER_NOT_PASS
        snv_row(130, base(130), "G" if base(130) != "G" else "T", dp=6, ad="3,3"),  # FLAG_LOW_DEPTH
        snv_row(140, base(140), "G" if base(140) != "G" else "T", gq=12),  # FLAG_LOW_GQ
        snv_row(150, base(150), "G" if base(150) != "G" else "T", ad="3,37"),  # FLAG_HET_BALANCE
        ["chr1", 5000, ".", "TT", "T", 60, "PASS", ".", "GT:DP:GQ:AD", "0/1:40:99:20,20"],  # FLAG_UNNORMALISABLE (outside the slices)
        snv_row(160, base(160), "."),  # DROP_NO_ALT
        snv_row(170, base(170), "<DEL>"),  # DROP_SYMBOLIC_ALLELE
        snv_row(180, base(180), "*"),  # DROP_SPANNING_ALLELE
        snv_row(190, "A", "C", chrom="chrSYN9"),  # DROP_UNKNOWN_CONTIG
        snv_row(200, base(200), "N"),  # DROP_INVALID_ALLELE
        snv_row(210, base(210), base(210) + "ACGT" * 15),  # DROP_ALLELE_TOO_LONG
        snv_row(220, base(220), base(220)),  # DROP_NOT_A_VARIANT
        snv_row(110, wrong, "G" if wrong != "G" else "T"),  # DROP_REF_MISMATCH
        snv_row(300000000, "A", "C"),  # DROP_POSITION_INVALID
        ok,  # DROP_DUPLICATE_KEY
        ["chr1", "oops", ".", "A", "C", 60, "PASS", ".", "GT:DP:GQ:AD", "0/1:40:99:20,20"],  # DROP_MALFORMED_FIELD
    ]
    result = normalise(rows)
    counts = dict(result.reasons)
    expected = {
        "KEPT_ALL_GATES": 1,
        "FLAG_FILTER_NOT_PASS": 1,
        "FLAG_LOW_DEPTH": 1,
        "FLAG_LOW_GQ": 1,
        "FLAG_HET_BALANCE": 1,
        "FLAG_UNNORMALISABLE": 1,
        "DROP_NO_ALT": 1,
        "DROP_SYMBOLIC_ALLELE": 1,
        "DROP_SPANNING_ALLELE": 1,
        "DROP_UNKNOWN_CONTIG": 1,
        "DROP_INVALID_ALLELE": 1,
        "DROP_ALLELE_TOO_LONG": 1,
        "DROP_NOT_A_VARIANT": 1,
        "DROP_REF_MISMATCH": 1,
        "DROP_POSITION_INVALID": 1,
        "DROP_DUPLICATE_KEY": 1,
        "DROP_MALFORMED_FIELD": 1,
    }
    assert counts == expected
    assert set(expected) == set(RECORD_REASONS)  # no reason code is without a test, and no tested code is undefined
    kept, flagged, dropped = result.disposition_counts()["kept"], result.disposition_counts()["flagged"], result.disposition_counts()["dropped"]
    assert (kept, flagged, dropped) == (1, 5, 11)
    assert len(result.variants) == kept + flagged  # a dropped record is not passed on


def test_every_reason_code_names_its_disposition_and_a_source():
    for code, (disposition, text, source) in RECORD_REASONS.items():
        assert disposition == {"KEPT": "kept", "FLAG": "flagged", "DROP": "dropped"}[code.split("_")[0]], code
        assert text and source, code


def test_without_reference_slices_an_indel_that_could_slide_is_flagged_not_dropped():
    row = snv_row(804, "TT", "T")
    result = normalise([row], reference=None)
    assert len(result.variants) == 1 and "FLAG_UNNORMALISABLE" in result.variants[0].reasons
    assert result.counts.unnormalisable == 1


def test_an_snv_needs_no_reference():
    result = normalise([snv_row(100, "G", "A")], reference=None, build=None)
    assert result.variants[0].reasons == ("KEPT_ALL_GATES",)


def test_reference_blocks_are_not_variants():
    rows = [["chr1", 100, ".", "A", "<*>", 0, ".", "END=150", "GT:DP:GQ:MIN_DP", "0/0:30:60:28"], snv_row(160, base(160), "G" if base(160) != "G" else "T")]
    result = normalise(rows)
    assert len(result.variants) == 1 and sum(result.reasons.values()) == 1


def test_thresholds_change_the_outcome_by_name():
    row = snv_row(140, base(140), "G" if base(140) != "G" else "T", gq=25)
    assert normalise([row]).variants[0].reasons == ("KEPT_ALL_GATES",)
    strict = normalise_records(parse_vcf(make_vcf([row])), build="GRCh38", reference=REFERENCE, th=QcThresholds(min_gq=30))
    assert strict.variants[0].reasons == ("FLAG_LOW_GQ",)
