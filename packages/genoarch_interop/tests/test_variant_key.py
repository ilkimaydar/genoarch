"""The variant key library, tested by hand-written cases (the shared vectors are replayed in test_vectors.py)."""

import pytest
from genoarch_interop import variant_key as vk
from genoarch_schema import Abstention, AbstentionReason

SEQ = "GATTACAGCT" + "TTTTT" + "GACCA" + "CACACA" + "GGTAC"  # positions 1000..1000+len-1 of contig 7 in the tests below


def fetch(contig, start, end):
    if contig != "7" or start < 1000 or end > 1000 + len(SEQ) - 1:
        raise IndexError
    return SEQ[start - 1000 : end - 1000 + 1]


def test_snv_with_chr_prefix_and_build():
    r = vk.normalise_variant("chr7", 100000100, "C", "T", build="hg38")
    assert r.ok and r.key == "7-100000100-C-T" and r.build == "GRCh38" and r.variant_class == "snv" and r.alignment == "not_needed"
    assert r.notes == ("BUILD_TAG_NORMALISED", "CHR_PREFIX_STRIPPED")


def test_key_parts_are_consistent_with_the_key():
    r = vk.normalise_variant("X", 2000000, "g", "a")
    assert (r.contig, r.pos, r.ref, r.alt) == ("X", 2000000, "G", "A")
    assert r.key == vk.format_key(r.contig, r.pos, r.ref, r.alt)
    assert vk.KEY_PATTERN.match(r.key)


def test_mitochondrial_aliases_and_note():
    r = vk.normalise_variant("chrM", 5000, "A", "G")
    assert r.key == "MT-5000-A-G" and "MITO_ALIAS_TO_MT" in r.notes
    assert vk.normalise_variant("MT", 5000, "A", "G").notes == ()


def test_hg19_tag_on_the_mitochondrion_is_noted_not_refused():
    r = vk.normalise_variant("chrM", 5000, "A", "G", build="hg19")
    assert r.ok and "MT_UCSC_HG19_TAG" in r.notes and r.build == "GRCh37"


def test_trimming_moves_the_position_when_the_prefix_is_shared():
    assert vk.normalise_variant("7", 100, "AC", "AT").key == "7-101-C-T"
    assert vk.normalise_variant("7", 100, "CA", "TA").key == "7-100-C-T"


def test_a_long_shared_prefix_is_trimmed_to_one_base():
    prefix = "ACGT" * 15
    r = vk.normalise_variant("7", 1000, prefix + "C", prefix + "T")
    assert r.key == "7-1060-C-T" and "TRIMMED_COMMON_BASES" in r.notes


def test_anchored_deletion_and_insertion_are_provably_left_aligned():
    deletion = vk.normalise_variant("7", 500, "CA", "C")
    insertion = vk.normalise_variant("7", 500, "C", "CAT")
    assert (deletion.key, deletion.alignment, deletion.variant_class) == ("7-500-CA-C", "not_needed", "deletion")
    assert (insertion.key, insertion.alignment, insertion.variant_class) == ("7-500-C-CAT", "not_needed", "insertion")


def test_a_repeat_shiftable_indel_is_refused_without_help():
    r = vk.normalise_variant("7", 500, "A", "AA")
    assert not r.ok and r.code == "E_ALIGNMENT_UNVERIFIED" and r.resolves_with == ("supply_reference_sequence",)


def test_assert_flag_keeps_the_record_as_given_and_says_so():
    r = vk.normalise_variant("7", 500, "A", "AA", assume_left_aligned=True)
    assert r.ok and r.key == "7-500-A-AA" and r.alignment == "asserted"


def test_reference_left_aligns_a_deletion_in_a_homopolymer():
    r = vk.normalise_variant("7", 1013, "TT", "T", reference=fetch)
    assert r.key == "7-1008-CT-C" and r.alignment == "reference" and "LEFT_ALIGNED" in r.notes


def test_reference_is_stronger_than_the_assertion():
    r = vk.normalise_variant("7", 1013, "TT", "T", reference=fetch, assume_left_aligned=True)
    assert r.key == "7-1008-CT-C" and r.alignment == "reference"


def test_reference_mismatch_and_unavailable_are_coded():
    assert vk.normalise_variant("7", 1009, "G", "A", reference=fetch).code == "E_REF_MISMATCH"
    assert vk.normalise_variant("7", 5000, "A", "AA", reference=fetch).code == "E_REFERENCE_UNAVAILABLE"
    assert vk.normalise_variant("7", 1009, "C", "A", reference=lambda *_: 5).code == "E_REFERENCE_UNAVAILABLE"
    assert vk.normalise_variant("7", 1009, "C", "A", reference=lambda *_: "NN").code == "E_REFERENCE_UNAVAILABLE"


def test_left_alignment_limit_at_the_start_of_the_contig():
    r = vk.normalise_variant("1", 3, "A", "AA", reference=lambda c, s, e: "AAAAC"[s - 1 : e])
    assert r.code == "E_LEFT_ALIGNMENT_LIMIT"


def test_position_must_fit_inside_the_contig_when_the_build_is_known():
    assert vk.normalise_variant("7", 159345973, "C", "T", build="GRCh38").ok
    assert vk.normalise_variant("7", 159345974, "C", "T", build="GRCh38").code == "E_POS_OUT_OF_RANGE"
    assert vk.normalise_variant("7", 159345974, "C", "T").ok  # no build, no check
    assert vk.normalise_variant("MT", 16570, "A", "G", build="GRCh37").code == "E_POS_OUT_OF_RANGE"


def test_zero_based_input():
    assert vk.normalise_variant("7", 0, "C", "T", zero_based=True).key == "7-1-C-T"
    assert vk.normalise_variant("7", -1, "C", "T", zero_based=True).code == "E_POS_INVALID"


@pytest.mark.parametrize(
    ("alt", "code"),
    [
        (".", "E_NO_ALT"),
        ("*", "E_SPANNING_DELETION"),
        ("<DEL>", "E_SYMBOLIC_ALLELE"),
        ("<*>", "E_SYMBOLIC_ALLELE"),
        ("G]7:1]", "E_BREAKEND"),
        (".A", "E_BREAKEND"),
        ("N", "E_ALLELE_AMBIGUOUS_BASE"),
        ("U", "E_ALLELE_INVALID"),
        ("", "E_ALLELE_EMPTY"),
        ("C", "E_NOT_A_VARIANT"),
    ],
)
def test_alt_specials_are_coded(alt, code):
    assert vk.normalise_variant("7", 100, "C", alt).code == code


@pytest.mark.parametrize("code", sorted(vk.KEY_CODES))
def test_every_code_has_a_fixed_message_without_placeholders(code):
    message, actions = vk.KEY_CODES[code]
    assert message and message == message.strip() and not any(ch in message for ch in "{}%")
    assert all(a.islower() and " " not in a for a in actions)


def test_refusals_never_echo_the_input():
    secret = "SYN-SECRET-ALLELE"
    r = vk.normalise_variant("7", 100, "C", secret)
    assert not r.ok
    assert secret not in repr(r) and secret not in str(r.to_dict()) and secret not in r.to_abstention().detail


def test_refusal_converts_to_an_imp01_abstention():
    a = vk.normalise_variant("7", 500, "A", "AA").to_abstention()
    assert isinstance(a, Abstention) and a.reason is AbstentionReason.AMBIGUOUS_MAPPING and a.code == "E_ALIGNMENT_UNVERIFIED"
    assert [x.action for x in a.resolves_with] == ["supply_reference_sequence"]
    b = vk.normalise_variant("23", 500, "A", "C").to_abstention()
    assert b.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN
    with pytest.raises(ValueError):
        vk.normalise_variant("7", 500, "C", "T").to_abstention()


def test_split_multiallelic_keeps_order_and_isolates_refusals():
    results = vk.split_multiallelic("chr7", 100, "C", "T,*,G")
    assert [r.key or r.code for r in results] == ["7-100-C-T", "E_SPANNING_DELETION", "7-100-C-G"]
    assert vk.unique_keys(results) == ["7-100-C-G", "7-100-C-T"]


def test_split_multiallelic_with_gvcf_placeholder_and_empty():
    assert [r.code for r in vk.split_multiallelic("7", 100, "C", "<NON_REF>")] == ["E_SYMBOLIC_ALLELE"]
    assert [r.code for r in vk.split_multiallelic("7", 100, "C", [])] == ["E_NO_ALT"]


def test_parse_and_format_round_trip():
    key = "MT-8993-T-G"
    parsed = vk.parse_key(key)
    assert parsed.ok and vk.format_key(parsed.contig, parsed.pos, parsed.ref, parsed.alt) == key
    with pytest.raises(ValueError):
        vk.format_key("chr7", 100, "C", "T")
    assert vk.parse_key("chr7-100-C-T").code == "E_KEY_SYNTAX"


def test_key_text_separators():
    assert vk.normalise_key_text("chr7:100000100:C:T").key == "7-100000100-C-T"
    assert vk.normalise_key_text("7_100000100_C_T").key == "7-100000100-C-T"
    assert vk.normalise_key_text("7-100000100:C:T").code == "E_KEY_SYNTAX"
    assert vk.normalise_key_text("7-abc-C-T").code == "E_POS_INVALID"


def test_zero_and_one_based_helpers_round_trip():
    for pos in (1, 2, 99, 100000100):
        assert vk.to_one_based(vk.to_zero_based(pos)) == pos
    with pytest.raises(ValueError):
        vk.to_zero_based(0)
    with pytest.raises(ValueError):
        vk.to_one_based(-1)


def test_mme_coordinates_use_the_zero_based_start():
    c = vk.mme_coordinates("7-100000100-CA-C", "hg19")
    assert (c.assembly, c.reference_name, c.start, c.end) == ("GRCh37", "7", 100000099, 100000101)
    assert c.to_dict()["referenceName"] == "7" and c.to_dict()["start"] == 100000099
    assert vk.mme_coordinates("MT-5000-A-G", "GRCh38").code == "E_CONTIG_UNKNOWN"
    assert vk.mme_coordinates("7-100000100-C-T", "hg18").code == "E_BUILD_UNSUPPORTED"


def test_key_pattern_equals_the_casespec_pattern():
    from genoarch_schema import CaseSpec
    from genoarch_schema.case import VariantEntry

    assert vk.KEY_PATTERN.pattern == vk.KEY_PATTERN_TEXT
    CaseSpec(case_id="case_synth00001", created_year=2026, requested_stages=["phenotype_rank"], variants=[VariantEntry(key="7-100000100-C-T")])
    with pytest.raises(Exception):
        VariantEntry(key="chr7-100000100-C-T")


def test_max_allele_equals_the_casespec_limit():
    assert vk.MAX_ALLELE == 50
    assert vk.normalise_variant("7", 100, "A", "T" + "G" * 49).ok
    assert vk.normalise_variant("7", 100, "A", "T" + "G" * 50).code == "E_ALLELE_TOO_LONG"
