"""SB3-04: pinned tables read from fixtures. SYNTHETIC data only; no real table is read."""

import hashlib

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_mito_validity import GeneSpan

from ._helpers import example_files

FILES = example_files()
HEADER = ext.SYNTHETIC_HEADER


def _freq(text):
    return ext.read_frequency_tsv(text, n=56434, release="synthetic-1", released_at="2025-01-01")


def test_frequency_table_reads_and_pins():
    table, pin = _freq(FILES["frequency_synthetic.tsv"])
    assert table.counts["MT-3500-A-G"] == 1 and table.n == 56434 and table.complete is False
    assert pin.digest == hashlib.sha256(FILES["frequency_synthetic.tsv"].encode()).hexdigest() == table.table_digest
    assert pin.synthetic and pin.licence_class == "D" and pin.rows == 3


def test_digest_changes_with_one_byte():
    other = FILES["frequency_synthetic.tsv"].replace("\t700", "\t701")
    assert _freq(other)[1].digest != _freq(FILES["frequency_synthetic.tsv"])[1].digest


@pytest.mark.parametrize(
    "text,reason",
    [
        ("", "no header"),
        (f"{HEADER}\nvariant_id\n", "column"),
        (f"{HEADER}\nvariant_id\tac\nMT-3500-A-G\n", "fields"),
        (f"{HEADER}\nvariant_id\tac\nMT-3500-A-G\t1\nMT-3500-A-G\t2\n", "repeats"),
        (f"{HEADER}\nvariant_id\tac\nMT-3500-A-G\tx\n", "whole number"),
        (f"{HEADER}\nvariant_id\tac\nMT-3500-A\t1\n", "MT-<pos>"),
        (f"{HEADER}\nvariant_id\tac\nMT-99999-A-G\t1\n", "rCRS"),
        (f"{HEADER}\nvariant_id\tac\nMT-3500-A-G\t999999\n", "above n"),
    ],
)
def test_frequency_table_refusals(text, reason):
    with pytest.raises(ext.TableError):
        _freq(text)


def test_column_map_reads_other_names():
    text = f"{HEADER}\nid\tcount\nMT-3500-A-G\t1\n"
    table, _ = ext.read_frequency_tsv(text, n=100, release="r", column_map={"variant_id": "id", "ac": "count"})
    assert table.counts == {"MT-3500-A-G": 1}


def test_a_table_without_the_synthetic_line_is_not_marked_synthetic():
    text = "variant_id\tac\nMT-3500-A-G\t1\n"
    assert _freq(text)[1].synthetic is False


def test_haplogroup_markers_and_mitomap_status():
    markers, pin = ext.read_haplogroup_markers_tsv(f"{HEADER}\nhaplogroup\tvariant_id\nSYN_H1\tMT-9999-A-G\nSYN_H1\tMT-9000-C-T\n", release="r")
    assert markers == {"SYN_H1": ("MT-9000-C-T", "MT-9999-A-G")} and pin.name == "mitomap"
    statuses, _ = ext.read_mitomap_status_tsv(FILES["mitomap_status_synthetic.tsv"], release="r")
    assert statuses == {"SYN_G1": "confirmed", "SYN_G2": "reported"}
    with pytest.raises(ext.TableError):
        ext.read_mitomap_status_tsv(f"{HEADER}\ngene\tstatus\nSYN_G1\tstrong\n", release="r")
    with pytest.raises(ext.TableError):
        ext.read_haplogroup_markers_tsv(f"{HEADER}\nhaplogroup\tvariant_id\nH\tMT-9999-A-G\nH\tMT-9999-A-G\n", release="r")


def test_gene_annotation_and_rcrs_check():
    spans, pin = ext.read_gene_annotation_tsv(FILES["gene_annotation_synthetic.tsv"], release="r")
    assert [s.name for s in spans] == ["SYN_G1", "SYN_G2", "SYN_G3"] and pin.name == "rcrs_annotation"
    problems = ext.check_rcrs_annotation(spans)
    assert any("protein: 3" in p or "protein: 2" in p for p in problems) and any("origin" in p for p in problems)
    with pytest.raises(ext.TableError):
        ext.read_gene_annotation_tsv(f"{HEADER}\nname\tstart\tend\tkind\nG\t0\t10\tprotein\n", release="r")
    with pytest.raises(ext.TableError):
        ext.read_gene_annotation_tsv(f"{HEADER}\nname\tstart\tend\tkind\nG\t1\t10\tprotein\nG\t20\t30\tprotein\n", release="r")


def test_rcrs_check_passes_a_full_annotation():
    genes = [GeneSpan(name=f"P{i}", start=100 + i * 10, end=105 + i * 10, kind="protein") for i in range(13)]
    genes += [GeneSpan(name=f"T{i}", start=1000 + i * 10, end=1005 + i * 10, kind="tRNA") for i in range(22)]
    genes += [GeneSpan(name=f"R{i}", start=2000 + i * 10, end=2005 + i * 10, kind="rRNA") for i in range(2)]
    genes += [GeneSpan(name="CR", start=16000, end=200, kind="control")]
    assert ext.check_rcrs_annotation(genes) == []


def test_pin_asof_states():
    _, pin = _freq(FILES["frequency_synthetic.tsv"])
    assert ext.pin_asof(pin, None) == "current"
    assert ext.pin_asof(pin, "2025-01-01") == "exact"
    assert ext.pin_asof(pin, "2024-12-31") == "refused"
    _, undated = ext.read_frequency_tsv(FILES["frequency_synthetic.tsv"], n=56434, release="r")
    assert ext.pin_asof(undated, "2025-01-01") == "refused"
    _, mito = ext.read_mitomap_status_tsv(FILES["mitomap_status_synthetic.tsv"], release="r", released_at="2025-01-01")
    assert ext.pin_asof(mito, "2025-02-01") == "observed"


def test_resource_pin_conversion():
    _, pin = _freq(FILES["frequency_synthetic.tsv"])
    resource = ext.to_resource_pin(pin)
    assert resource.sha256 == pin.digest


def test_licence_classes_follow_the_register_wording():
    assert ext.LICENCE["gnomad_v3.1_mtdna"][0] == "D" and ext.LICENCE["mitomap"][0] == "B" and ext.LICENCE["rcrs_annotation"][0] == "D"


def test_mitomap_beside_claims_no_equivalence():
    rows = ext.mitomap_beside(["SYN_G1", "SYN_G9"], {"SYN_G1": "confirmed"}, {"SYN_G1": "OK"})
    assert [r.mitomap_status for r in rows] == ["confirmed", "not_in_table"] and rows[1].gencc_state is None
    assert all("no equivalence" in r.note for r in rows)
