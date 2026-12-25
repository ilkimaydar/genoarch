"""SB3-10: reader views of the 4c output and the cross-check with the shipped 9d gate. SYNTHETIC data only."""

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_mito_validity import GenCCRow, PinInfo

from ._helpers import example_case

MONDO = {f"DIS_{n}": f"MONDO:900000{n}" for n in range(1, 10)}  # invented seven-digit ids outside the range of real terms


def _output(extra=()):
    rows = [GenCCRow(**dict(r, disease=MONDO[r["disease"]])) for r in example_case()["s4c"]["rows"] if "PANELAPP" not in r["submitter"]]
    rows += list(extra)
    pin = PinInfo(**example_case()["s4c"]["pin"])
    return ext.resolve_validity(["GENE_A", "GENE_B", "GENE_C", "GENE_D", "GENE_X1"], rows, pin).base


def test_flag_display_drops_the_headline_for_conflict_and_unknown():
    genes = {g.hgnc: g for g in _output().genes}
    assert ext.flag_display(genes["GENE_A"]).headline_shown is None  # VER12-014: the base output still carries 'Limited'
    assert ext.flag_display(genes["GENE_C"]).headline_shown is None
    assert ext.flag_display(genes["GENE_B"]).headline_shown == "Moderate"
    assert ext.flag_display(genes["GENE_B"]).points_changed is False


def test_hint_matches_the_resolver_under_the_default():
    for gene in _output().genes:
        assert ext.gate_hint(gene).hint == gene.gate_hint and ext.gate_hint(gene).decided_by == "9d"


def test_s05_links_and_novelty_rows():
    out = _output()
    links = ext.s05_links(out)
    assert {(link.gene, link.gencc_tier) for link in links} >= {("GENE_B", "Moderate")}
    assert all(":" in link.disease_id for link in links)
    novelty = {r.gene: r for r in ext.s08_novelty_rows(out)}
    assert novelty["GENE_C"].novel_candidate and not novelty["GENE_C"].curated and novelty["GENE_B"].curated


def test_to_9d_input_maps_current_to_exact_and_changes_nothing_else():
    out = _output()
    data = ext.to_9d_input(out)
    assert all(p["asof"] == "exact" for g in data["genes"] for p in g["pairs"])
    assert all(p.asof == "current" for g in out.genes for p in g.pairs)


@pytest.mark.parametrize(
    "gene,disease",
    [("GENE_A", MONDO["DIS_1"]), ("GENE_B", MONDO["DIS_2"]), ("GENE_D", MONDO["DIS_4"]), ("GENE_X1", MONDO["DIS_6"]), ("GENE_C", MONDO["DIS_1"])],
)
def test_crosscheck_against_the_real_9d_gate(gene, disease):
    pytest.importorskip("genoarch_target", reason="the 9d package is a sibling that may be absent from a bare checkout")
    result = ext.crosscheck_9d(_output(), gene=gene, disease_mondo=disease, as_of="2025-01-15")
    assert result.agree, result
    assert result.hint in ("PASS", "PASS_WITH_NOTICE", "HOLD")


def test_crosscheck_with_the_stricter_mapping_disagrees_for_unknown():
    pytest.importorskip("genoarch_target", reason="the 9d package is a sibling that may be absent from a bare checkout")
    result = ext.crosscheck_9d(
        _output(), gene="GENE_C", disease_mondo=MONDO["DIS_1"], as_of="2025-01-15", settings=ext.Settings(gate_mapping="hold_on_unknown")
    )
    assert result.agree is False


def test_curation_and_reconcile_shapes_accept_the_views():
    curation = pytest.importorskip("genoarch_curation.shims", reason="the curation package is a sibling that may be absent from a bare checkout")
    reconcile = pytest.importorskip("genoarch_reconcile", reason="the reconcile package is a sibling that may be absent from a bare checkout")
    count = curation.D4Count.from_dict({"group": "G1", "count": 5, "status": "unconfirmed"})
    assert count.status == "unconfirmed"
    link = ext.s05_links(_output())[0]
    reconcile.GeneDiseaseLink(gene=link.gene, disease_id=link.disease_id, gencc_tier=link.gencc_tier)
