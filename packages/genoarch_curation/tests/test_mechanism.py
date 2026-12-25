"""Sub-step 4e: the inheritance-pattern and mechanism combiner, the firewall, the mapping tables and the as-of views (B1 to B4)."""

from __future__ import annotations

import pytest
from genoarch_curation import (
    SYNTHETIC_TABLES,
    ContractError,
    MappingTables,
    SourceRecord,
    check_source_header,
    combine_gene,
    combine_genes,
    diff_tables,
    has_sequence_field,
    snapshot_for,
)
from genoarch_curation.vocab import FORBIDDEN_PRODUCERS, render

from .helpers import load, records_of

FIXTURE = load("sb4_4e_cases.json")
GENES = FIXTURE["genes"]


@pytest.mark.parametrize("gene", GENES, ids=[g["id"] for g in GENES])
def test_reference_gene(gene):
    out = combine_gene(gene["symbol"], records_of(gene), SYNTHETIC_TABLES)
    want = gene["expect"]
    for key in ("moi", "primary_moi", "moi_state", "mechanism", "mechanism_set", "pvs1_allowed", "pp3_cap"):
        assert out[key] == want[key], key
    assert [a["code"] for a in out["abstentions"]] == want["abstentions"]
    assert [f"{r['code']}:{r['source']}" for r in out["rejected"]] == want["rejected"]
    assert out["unmapped"] == want.get("unmapped", [])


def test_the_synthetic_tables_equal_the_reference_tables():
    assert dict(SYNTHETIC_TABLES.moi) == FIXTURE["moi_map"] and dict(SYNTHETIC_TABLES.consequence) == FIXTURE["consequence_map"]
    assert dict(SYNTHETIC_TABLES.hi_score) == FIXTURE["hi_map"] and list(FORBIDDEN_PRODUCERS) == FIXTURE["forbidden_producers"]


def test_b1_no_record_made_by_s04_s06_or_s09_ever_reaches_the_output():
    base = SourceRecord(source="g2p_syn", release="R1", producer="external", disease_id="SYN:D1", moi_term="mono", consequence_term="lof")
    for producer in FORBIDDEN_PRODUCERS:
        poison = SourceRecord(source="s_syn", release="R1", producer=producer, disease_id="SYN:D1", moi_term="bi", consequence_term="gof", hi_score=3)
        out = combine_gene("GENE_A", [base, poison], SYNTHETIC_TABLES)
        assert out["moi"] == ["AD"] and out["mechanism_set"] == ["LoF"] and out["pp3_cap"] is None
        assert [r["code"] for r in out["rejected"]] == ["CIRCULAR_INPUT"] and out["rejected"][0]["producer"] == producer
        assert all(rec["producer"] not in FORBIDDEN_PRODUCERS for rec in out["records"])
    only_poison = combine_gene("GENE_A", [SourceRecord(source="s", release="R", producer="S09", moi_term="mono", consequence_term="lof")], SYNTHETIC_TABLES)
    assert only_poison["moi_state"] == "UNKNOWN" and only_poison["pvs1_allowed"] is False and only_poison["abstentions"][0]["code"] == "MECHANISM_UNKNOWN"


def test_b2_every_output_record_names_its_source_and_release():
    for gene in GENES:
        out = combine_gene(gene["symbol"], records_of(gene, release="SYN-R7"), SYNTHETIC_TABLES)
        assert all(rec["source"] and rec["release"] == "SYN-R7" and rec["kind"] in ("moi", "consequence", "hi_score") for rec in out["records"])
        assert all(rec["term"] for rec in out["records"])  # the raw source term stays visible next to the mapped value


def test_b3_a_conflict_is_listed_and_never_resolved():
    gene = next(g for g in GENES if g["symbol"] == "GENE_C")
    out = combine_gene(gene["symbol"], records_of(gene), SYNTHETIC_TABLES)
    assert out["moi"] == ["AD", "AR"] and out["primary_moi"] == "unknown" and out["moi_state"] == "CONFLICT"
    assert out["abstentions"][0]["code"] == "MOI_CONFLICT" and "disagree" in out["abstentions"][0]["message"]
    reordered = combine_gene(gene["symbol"], list(reversed(records_of(gene))), SYNTHETIC_TABLES)
    assert reordered["moi"] == out["moi"] and reordered["primary_moi"] == "unknown"  # the order of the sources decides nothing


def test_the_mechanism_is_a_union_and_the_caps_follow_it():
    gene = next(g for g in GENES if g["symbol"] == "GENE_B")
    out = combine_gene(gene["symbol"], records_of(gene), SYNTHETIC_TABLES)
    assert out["mechanism_set"] == ["GoF", "LoF"] and out["mechanism"] == "unknown" and out["pvs1_allowed"] is True and out["pp3_cap"] == "supporting"
    assert [(d["disease_id"], d["moi"], d["moi_state"]) for d in out["by_disease"]] == [("SYN:D2", ["AD"], "CONCORDANT"), ("SYN:D3", ["AD"], "CONCORDANT")]


def test_a_gene_with_no_moi_in_one_disease_and_another_pattern_in_another_is_per_disease_concordant_but_gene_level_conflict():
    recs = [SourceRecord("g2p_syn", "R", "external", "SYN:D1", "mono", "lof"), SourceRecord("g2p_syn", "R", "external", "SYN:D2", "bi", "lof")]
    out = combine_gene("GENE_A", recs, SYNTHETIC_TABLES)
    assert out["moi_state"] == "CONFLICT" and [d["moi_state"] for d in out["by_disease"]] == ["CONCORDANT", "CONCORDANT"]


def test_the_gene_key_is_the_hgnc_id_so_an_alias_cannot_split_a_gene():
    recs = [SourceRecord("g2p_syn", "R", "external", "SYN:D1", "mono", "lof")]
    assert combine_genes({"HGNC:1": recs}, SYNTHETIC_TABLES)["genes"][0]["hgnc_id"] == "HGNC:1"
    for bad in ("", "has space", "x" * 80, "a;b"):
        with pytest.raises(ContractError):
            combine_gene(bad, recs, SYNTHETIC_TABLES)


def test_b4_an_as_of_date_before_the_first_archive_is_refused_and_reads_no_record():
    archives = FIXTURE["archives"]
    for case in FIXTURE["asof_expect"]:
        snap = snapshot_for(case["as_of"], archives)
        assert snap == {"quality": case["quality"], "snapshot": case["snapshot"]}
    gene = GENES[0]
    out = combine_genes({gene["symbol"]: records_of(gene)}, SYNTHETIC_TABLES, as_of="2025-12-01", archives=archives)
    assert out["snapshot"]["quality"] == "refused" and out["genes"][0]["moi"] == [] and out["genes"][0]["abstentions"][0]["code"] == "MECHANISM_UNKNOWN"
    ok = combine_genes({gene["symbol"]: records_of(gene)}, SYNTHETIC_TABLES, as_of="2026-03-01", archives=archives)
    assert ok["snapshot"] == {"quality": "exact", "snapshot": "2026-01-05"} and ok["genes"][0]["moi"] == ["AD"]
    assert combine_genes({gene["symbol"]: records_of(gene)}, SYNTHETIC_TABLES, archives=archives)["snapshot"]["quality"] == "current"
    assert combine_genes({gene["symbol"]: records_of(gene)}, SYNTHETIC_TABLES)["snapshot"]["quality"] == "unchecked"
    assert snapshot_for("2026-03-01", [])["quality"] == "refused"


def test_the_output_has_no_sequence_field_and_carries_the_notice():
    out = combine_genes({g["symbol"]: records_of(g) for g in GENES}, SYNTHETIC_TABLES)
    assert not has_sequence_field(out) and out["notice"].startswith("Research use only") and out["risk_ledger"]["guarantee"] == "none"
    assert [g["hgnc_id"] for g in out["genes"]] == sorted(g["symbol"] for g in GENES)


def test_a_term_the_table_does_not_know_is_kept_raw_and_counts_as_unknown():
    out = combine_gene("GENE_G", [SourceRecord("g2p_syn", "R", "external", "SYN:D7", "mono_x", "weird")], SYNTHETIC_TABLES)
    assert out["unmapped"] == ["mono_x", "weird"] and out["moi_state"] == "UNKNOWN" and out["mechanism_set"] == []


def test_the_diff_of_two_tables_lists_every_change_for_a_person():
    new = MappingTables(moi={**SYNTHETIC_TABLES.moi, "semi": "AD"}, consequence={"lof": "LoF", "gof": "DN"}, hi_score={"3": "LoF"})
    changes = diff_tables(SYNTHETIC_TABLES, new)
    assert {"table": "moi", "term": "semi", "old": None, "new": "AD"} in changes
    assert {"table": "consequence", "term": "gof", "old": "GoF", "new": "DN"} in changes
    assert {"table": "consequence", "term": "dn", "old": "DN", "new": None} in changes
    assert len(changes) == 3 and diff_tables(SYNTHETIC_TABLES, SYNTHETIC_TABLES) == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"moi": {"x": "AD"}, "consequence": {"y": "LoF"}, "hi_score": {"3": "unknown"}},
        {"moi": {"x": "XX"}, "consequence": {}, "hi_score": {}},
        {"moi": {"": "AD"}, "consequence": {}, "hi_score": {}},
        {"moi": {"x" * 200: "AD"}, "consequence": {}, "hi_score": {}},
    ],
)
def test_a_mapping_table_value_outside_the_shared_lists_is_refused(kwargs):
    with pytest.raises(ContractError):
        MappingTables(**kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"source": "", "release": "R", "producer": "x"},
        {"source": "s", "release": "has space", "producer": "x"},
        {"source": "s", "release": "R", "producer": None},
        {"source": "s", "release": "R", "producer": "x", "hi_score": True},
        {"source": "s", "release": "R", "producer": "x", "moi_term": "a\nb"},
        {"source": "s", "release": "R", "producer": "x", "disease_id": "a b"},
    ],
)
def test_a_record_without_a_named_source_release_and_producer_is_refused(kwargs):
    with pytest.raises(ContractError):
        SourceRecord(**kwargs)


def test_a_changed_source_header_is_not_promoted():
    assert check_source_header(["a", "b"], ["a", "b"]) is None
    refused = check_source_header(["a", "c"], ["a", "b"])
    assert refused["code"] == "SOURCE_SCHEMA_CHANGED" and refused["message"] == render("SOURCE_SCHEMA_CHANGED")
