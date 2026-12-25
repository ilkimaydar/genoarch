"""Gene models, exon hits, the last-exon NMD reading and gene counts (S20-06)."""

import pytest
from genoarch_svcnv import GeneTableError
from genoarch_svcnv_ext import DEFAULT_SETTINGS, LicenceDenied, nmd_effect, overlap_report, protein_coding_count, read_gene_models, scan_object, section3_points
from genoarch_svcnv_ext.fixtures import read_text
from genoarch_svcnv_ext.gene_models import COLUMNS, NMD_STATUSES


@pytest.fixture(scope="module")
def bundle():
    return read_gene_models(read_text("mane_like_genes.synthetic.tsv"), resource_id="synthetic_mane_like")


def test_bundle_keeps_one_select_transcript_per_gene(bundle):
    assert (bundle.n_rows, bundle.skipped_non_select) == (9, 1)
    assert len(bundle.table.genes) == 8 and bundle.transcripts["GENE_A"] == "SYN-TX-0001"
    assert bundle.licence["class"] == "D" and bundle.licence["persist"] is False
    assert bundle.default_assumed[0]["decision"] == "OD-031" and bundle.default_assumed[0]["label"] == "DEFAULT_ASSUMED"
    assert len(bundle.digest) == 64


def test_the_real_resource_stays_closed_and_the_fixture_opens():
    with pytest.raises(LicenceDenied) as err:
        read_gene_models("x", resource_id="mane_genes")
    assert err.value.abstention["code"] == "LICENCE_DENIED"
    with pytest.raises(LicenceDenied):  # a recorded label does not open a row that names no decision
        read_gene_models("x", resource_id="mane_genes", decisions={"mane_genes": "D-S20-1"})


def test_unread_terms_setting_changes_the_denial_text():
    blocked = DEFAULT_SETTINGS.with_value("OD-031", "block_until_read")
    with pytest.raises(LicenceDenied) as err:
        read_gene_models("x", resource_id="mane_genes", settings=blocked)
    assert "waits for that read" in err.value.abstention["message"]
    with pytest.raises(LicenceDenied) as base:
        read_gene_models("x", resource_id="mane_genes")
    assert "waits for that read" not in base.value.abstention["message"]


def test_empty_and_malformed_tables_are_refused():
    with pytest.raises(GeneTableError):
        read_gene_models("SYNTHETIC, not a real person\n#only comments\n", resource_id="synthetic_x")
    with pytest.raises(GeneTableError) as err:
        read_gene_models("a\tb\n", resource_id="synthetic_x")
    assert "line 1" in str(err.value) and "a\tb" not in str(err.value)
    row = "\t".join(["G", "1", "", "mane_select", "3", "1", "100", "+", "1", "100", "protein_coding", "false", "1-100"])
    with pytest.raises(GeneTableError):
        read_gene_models(row, resource_id="synthetic_x")  # a kept row needs a transcript id
    assert len(COLUMNS) == 13


def test_non_select_rows_alone_make_an_empty_table():
    row = "\t".join(["G", "1", "T1", "other", "3", "1", "100", "+", "1", "100", "protein_coding", "false", "1-100"])
    with pytest.raises(GeneTableError):
        read_gene_models(row, resource_id="synthetic_x")


def test_protein_coding_count_and_section3_points(bundle):
    assert protein_coding_count(bundle.table, "3", 1000000, 1200000) == 4
    assert protein_coding_count(bundle.table, "9", 290000, 320000) == 0  # the lncRNA is not protein coding
    assert [section3_points("loss", n) for n in (0, 24, 25, 34, 35)] == [0, 0, 45, 45, 90]
    assert [section3_points("gain", n) for n in (34, 35, 49, 50)] == [0, 45, 45, 90]
    with pytest.raises(ValueError):
        section3_points("inversion", 3)


def test_nmd_reading_is_the_last_exon_rule_only(bundle):
    genes = {g.symbol: g for g in bundle.table.genes}
    assert nmd_effect(genes["GENE_A"], 1058500, 1059500, "DEL")["status"] == "other_exons_hit"
    assert nmd_effect(genes["GENE_A"], 1069500, 1069900, "DEL")["status"] == "last_exon_only"
    assert nmd_effect(genes["GENE_A"], 1060000, 1061000, "DEL")["status"] == "no_exon_hit"
    assert nmd_effect(genes["GENE_A"], 1040000, 1080000, "DEL")["status"] == "gene_removed"
    assert nmd_effect(genes["GENE_A"], 1058500, 1059500, "DUP")["status"] == "not_applicable"
    assert nmd_effect(genes["GENE_N"], 300100, 300500, "DEL")["status"] == "not_applicable"  # not protein coding
    assert nmd_effect(genes["GENE_L"], 1160100, 1160500, "DEL")["status"] == "last_exon_only"  # minus strand: the last exon is the first listed
    result = nmd_effect(genes["GENE_A"], 1069500, 1069900, "DEL")
    assert result["reading_frame"] == "not_assessed" and "not applied" in result["basis"]
    assert {nmd_effect(genes["GENE_A"], 1, 2, "DEL")["status"]} <= set(NMD_STATUSES)


def test_overlap_report_counts_and_points(bundle):
    report = overlap_report(bundle.table, "3", 1000000, 1180000, "DEL")
    assert report["protein_coding_count"] == 4 and report["section3_points"] == 0
    assert {g["symbol"] for g in report["genes"]} >= {"GENE_A", "GENE_C"}
    assert overlap_report(bundle.table, "3", 1000000, 1180000, "INV")["section3_points"] is None
    assert scan_object(report) == []
