"""S3-03 remainder: key to gnomAD id, key to SPDI and SPDI to key (substitutions only). Every input is SYNTHETIC or a position that S03 itself quotes."""

import pytest
from genoarch_annotate.idmap import IdentifierError, gnomad_id, key_to_spdi, spdi_to_key
from genoarch_interop.contigs import BUILDS, CANONICAL_CONTIGS, contig_accession

MARKER = "MARKER take 5 mg daily"


def test_the_worked_example_of_s03_maps_both_ways():
    assert key_to_spdi("11-5227002-T-A", "GRCh38") == "NC_000011.10:5227001:T:A"  # S03 section 4.3: VCF 5227002 T>A, 0-based 5227001
    assert spdi_to_key("NC_000011.10:5227001:T:A", "GRCh38") == "11-5227002-T-A"


@pytest.mark.parametrize("build", BUILDS)
def test_every_contig_of_both_builds_round_trips_a_substitution(build):
    for contig in CANONICAL_CONTIGS:
        key = "%s-1234-C-G" % contig
        spdi = key_to_spdi(key, build)
        assert spdi == "%s:1233:C:G" % contig_accession(build, contig)
        assert spdi_to_key(spdi, build) == key


def test_the_position_is_zero_based_in_spdi_and_one_based_in_keys_at_the_edges():
    assert key_to_spdi("1-1-A-T", "GRCh38") == "NC_000001.11:0:A:T" and spdi_to_key("NC_000001.11:0:A:T", "GRCh38") == "1-1-A-T"


def test_an_insertion_a_deletion_and_a_delins_are_written_with_the_shared_ends_cut_off():
    assert key_to_spdi("1-100-G-GA", "GRCh38") == "NC_000001.11:100::A"  # insertion after the anchor base: nothing deleted
    assert key_to_spdi("1-100-GAT-G", "GRCh37") == "NC_000001.10:100:AT:"  # deletion: nothing inserted
    assert key_to_spdi("1-100-GATC-GTTC", "GRCh38") == "NC_000001.11:100:A:T"  # prefix G and suffix TC are shared
    assert key_to_spdi("1-100-AGT-A", "GRCh38") == "NC_000001.11:100:GT:"


def test_the_gnomad_id_of_a_canonical_key_is_the_key_for_every_contig_but_the_mitochondrion():
    for contig in CANONICAL_CONTIGS[:-1]:
        key = "%s-55516888-G-GA" % contig
        assert gnomad_id(key) == key
    with pytest.raises(IdentifierError):
        gnomad_id("MT-100-A-T")


def test_the_way_back_refuses_what_needs_a_reference_base_and_what_is_not_minimal():
    for spdi in ("NC_000001.11:100::A", "NC_000001.11:100:AT:", "NC_000001.11:100:AT:AG", "NC_000001.11:100:AT:GT", "NC_000001.11:100:::"):
        with pytest.raises(IdentifierError):
            spdi_to_key(spdi, "GRCh38")


def test_an_accession_of_the_other_build_and_an_unknown_accession_are_refused():
    with pytest.raises(IdentifierError):
        spdi_to_key("NC_000011.10:5227001:T:A", "GRCh37")  # NC_000011.10 is the GRCh38 accession of chromosome 11
    with pytest.raises(IdentifierError):
        spdi_to_key("NC_999999.1:5:T:A", "GRCh38")


def test_a_build_other_than_grch37_and_grch38_is_refused():
    for build in ("GRCh36", "hg38", "T2T-CHM13v2.0", "", None, 38):
        with pytest.raises(IdentifierError):
            key_to_spdi("1-100-A-T", build)
        with pytest.raises(IdentifierError):
            spdi_to_key("NC_000001.11:99:A:T", build)


def test_text_that_is_not_a_key_or_not_spdi_is_refused_and_never_repeated():
    for bad in (MARKER, "chr1-100-A-T", "1-100-a-t", "1-0-A-T", "1-100-A-N", "1:100:A:T", "", "1-100-A-T\n", None, 5, "1-100-A-T-X"):
        for call in (lambda: gnomad_id(bad), lambda: key_to_spdi(bad, "GRCh38")):
            with pytest.raises(IdentifierError) as raised:
                call()
            assert MARKER not in str(raised.value) and str(raised.value) == "not a canonical key (chrom-pos-ref-alt with bases A, C, G, T)"
    for bad in (MARKER, "NC_000001.11:99:A", "nc_000001.11:99:A:T", "NC_000001.11:-1:A:T", "NC_000001.11:99:A:T\n", None, 7, "NC_000001.11:99:AN:T"):
        with pytest.raises(IdentifierError) as raised:
            spdi_to_key(bad, "GRCh38")
        assert MARKER not in str(raised.value)
        assert str(raised.value).startswith("not an SPDI string")


def test_a_changed_position_or_base_changes_the_output():
    base = key_to_spdi("1-100-A-T", "GRCh38")
    assert key_to_spdi("1-101-A-T", "GRCh38") != base and key_to_spdi("1-100-A-G", "GRCh38") != base and key_to_spdi("1-100-A-T", "GRCh37") != base
