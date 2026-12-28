"""Contig and build tables: values read from NCBI (E-utilities esummary, 2026-12-23) and the tag rules."""

import pytest
from genoarch_interop import contigs as c

CANON = [str(n) for n in range(1, 23)] + ["X", "Y", "MT"]


def test_both_builds_have_every_canonical_contig():
    for build in c.BUILDS:
        assert set(c.CONTIG_TABLE[build]) == set(CANON)
    assert tuple(c.BUILDS) == ("GRCh37", "GRCh38")


@pytest.mark.parametrize(
    ("build", "contig", "accession", "length"),
    [
        ("GRCh38", "1", "NC_000001.11", 248956422),
        ("GRCh38", "7", "NC_000007.14", 159345973),
        ("GRCh38", "X", "NC_000023.11", 156040895),
        ("GRCh38", "Y", "NC_000024.10", 57227415),
        ("GRCh37", "1", "NC_000001.10", 249250621),
        ("GRCh37", "7", "NC_000007.13", 159138663),
        ("GRCh37", "X", "NC_000023.10", 155270560),
        ("GRCh38", "MT", "NC_012920.1", 16569),
        ("GRCh37", "MT", "NC_012920.1", 16569),
    ],
)
def test_table_values_read_from_ncbi(build, contig, accession, length):
    assert c.contig_accession(build, contig) == accession
    assert c.contig_length(build, contig) == length


def test_accessions_are_unique_per_build_except_nothing():
    for build in c.BUILDS:
        accessions = [c.contig_accession(build, name) for name in CANON]
        assert len(set(accessions)) == len(accessions)


def test_mitochondrion_names_both_builds():
    assert sorted(c.contigs_for_accession("NC_012920.1")) == [("GRCh37", "MT"), ("GRCh38", "MT")]
    assert c.contigs_for_accession("NC_000007.14") == [("GRCh38", "7")]
    assert c.contigs_for_accession("NC_000007.99") == []


def test_ucsc_hg19_mitochondrion_is_a_different_length():
    assert c.MT_UCSC_HG19_LENGTH == 16571
    assert c.MT_UCSC_HG19_LENGTH != c.contig_length("GRCh37", "MT")


def test_unsupported_table_is_t2t_chm13():
    assert c.is_unsupported_accession("NC_060925.1")
    assert c.is_unsupported_accession("NC_060948.1")
    assert not c.is_unsupported_accession("NC_000001.11")
    assert not c.is_unsupported_accession("NC_012920.1")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1", "1"),
        ("chr1", "1"),
        ("CHR22", "22"),
        ("X", "X"),
        ("chrx", "X"),
        ("y", "Y"),
        ("M", "MT"),
        ("chrM", "MT"),
        ("MT", "MT"),
        ("chrMT", "MT"),
        ("mt", "MT"),
        ("23", None),
        ("0", None),
        ("01", None),
        ("chr07", None),
        ("+1", None),
        (" 1", None),
        ("", None),
        ("chr", None),
        ("chrUn_gl000220", None),
        ("NC_000001.11", None),
        (7, None),
        (None, None),
    ],
)
def test_normalise_contig(raw, expected):
    assert c.normalise_contig(raw) == expected


@pytest.mark.parametrize(
    ("tag", "build"),
    [
        ("GRCh37", "GRCh37"),
        ("grch37", "GRCh37"),
        ("hg19", "GRCh37"),
        ("HG19", "GRCh37"),
        ("GRCh38", "GRCh38"),
        ("hg38", "GRCh38"),
        ("GRCh38.p14", "GRCh38"),
        ("GRCh37.p13", "GRCh37"),
    ],
)
def test_supported_tags(tag, build):
    assert c.build_status(tag) == (build, None)
    assert c.normalise_build(tag) == build


@pytest.mark.parametrize("tag", ["T2T-CHM13v2.0", "chm13", "hs1", "hg18", "NCBI36"])
def test_unsupported_tags(tag):
    assert c.build_status(tag) == (None, "unsupported")
    assert c.normalise_build(tag) is None


@pytest.mark.parametrize("tag", ["b37", "hg39", "", "GRCh3", "GRCh38.p100", "GRCh38.p", None, 38])
def test_unknown_tags(tag):
    assert c.build_status(tag) == (None, "unknown")


def test_build_from_lengths_reads_one_build():
    assert c.build_from_lengths({"chr1": 248956422, "chr7": 159345973}) == ("GRCh38", "lengths")
    assert c.build_from_lengths({"1": 249250621}) == ("GRCh37", "lengths")


def test_build_from_lengths_conflict_unsupported_and_none():
    assert c.build_from_lengths({"chr1": 248956422, "chr7": 159138663}) == (None, "conflict")
    assert c.build_from_lengths({"chr1": 248387328}) == (None, "unsupported")
    assert c.build_from_lengths({"chr1": 248387328, "chr7": 159345973}) == (None, "conflict")
    assert c.build_from_lengths({}) == (None, "none")


def test_build_from_lengths_ignores_the_mitochondrion_and_unmatched_lengths():
    assert c.build_from_lengths({"MT": 16569}) == (None, "none")
    assert c.build_from_lengths({"chr1": 248956421}) == (None, "none")  # a trimmed contig is no evidence
    assert c.build_from_lengths({"chr1": True, "chrUn_x": 5}) == (None, "none")
