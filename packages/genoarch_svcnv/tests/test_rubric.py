"""The rubric engine: arithmetic against the spec's reference script, the worked-example numbers, code assignment, user evidence and interval scoring."""

import pytest
from genoarch_svcnv import rubric
from genoarch_svcnv.constants import GAIN_S2, LOSS_S2, RUBRIC_SENTENCE, USER_RANGE
from genoarch_svcnv.dosage import load_dosage_snapshot
from genoarch_svcnv.genes import GeneTable
from genoarch_svcnv.merge import merge_calls
from genoarch_svcnv.parse_vcf import parse_sv_vcf

from ._helpers import EXAMPLES, bundle, oracle_module, row, vcf

REF = oracle_module()


def test_tables_equal_the_reference_script():
    assert LOSS_S2 == REF.LOSS_S2 and GAIN_S2 == REF.GAIN_S2 and USER_RANGE == REF.RANGE


def test_tier_boundaries_match_the_reference_everywhere():
    assert all(rubric.tier(h) == REF.tier(h) for h in range(-400, 401))
    assert [rubric.tier(x) for x in (99, 98, 90, 89, -89, -90, -98, -99)] == ["P", "LP", "LP", "VUS", "VUS", "LB", "LB", "B"]


def test_gene_count_points_match_the_reference():
    for kind in ("loss", "gain"):
        assert all(rubric.gene_count_points(kind, n) == REF.gene_count_points(kind, n) for n in range(0, 80))


@pytest.mark.parametrize("kind, table", [("loss", LOSS_S2), ("gain", GAIN_S2)])
def test_every_table_row_scores_like_the_reference(kind, table):
    for code in table:
        for genes in (0, 10, 30, 40, 60):
            assert rubric.score(kind, [code], genes) == REF.score(kind, [code], genes)
            assert rubric.score(kind, [code, "2F"], genes, contains_coding=False, common_4o=True) == REF.score(
                kind, [code, "2F"], genes, contains_coding=False, common_4o=True
            )


def test_reference_assertions_hold_here_too():
    assert rubric.score("loss", [], 0, contains_coding=False)["total"] == -60
    assert rubric.score("loss", ["2F"], 4, common_4o=True)["total"] == -200
    assert rubric.score("loss", ["2C-1"], 40)["total"] == 180
    result = rubric.score("gain", ["2K"], 10, user=[("5G", 40)])
    assert result["total"] == 60 and result["clipped"] == ["5G"]
    assert rubric.score("loss", ["2D-3"], 2, user=[("5B", -30)])["total"] == 0
    assert rubric.points_to(45) == REF.points_to(45) and rubric.points_to(45, section4=False) == REF.points_to(45, section4=False)
    assert rubric.points_to(45)["need"] == {"LP": 45, "P": 54} and rubric.points_to(45, section4=False)["reach"]["P"] == []


def test_user_evidence_is_clipped_to_each_range():
    total, clipped = rubric.clip_user_evidence([("5A", 100), ("4D", -100), ("5F", 50), ("4E", 10)])
    assert (total, clipped) == (45 - 30 + 0 + 10, ["5A", "4D", "5F"])


def test_tier_range_orders_by_rubric():
    assert rubric.tier_range([90, 30, 100]) == (30, 100, ["VUS", "LP", "P"], False)
    assert rubric.tier_range([100, 120]) == (100, 120, ["P"], True)


def make(rows, name="x.vcf", table=None):
    b = bundle()
    events, _ = merge_calls(parse_sv_vcf(vcf(*rows), caller="t").calls)
    return b, events


def test_worked_example_events_match_the_spec_numbers():
    b = bundle()
    snap = b.dosage[0]
    e1, e2 = merge_calls(parse_sv_vcf(b.files["synthetic_sv.vcf"], caller="s").calls)[0][:2]
    one = rubric.score_event(e1, b.genes, snap)
    assert one["points"] == {"auto": 100, "user": 0, "total": 100, "range": [100, 100]} and one["tier_rubric"] == "P" and one["tier_stable"] is True
    assert one["codes"] == ["1A", "2A", "3A"] and one["flags"] == ["2H_unassessable", "section4_skipped_established_HI"]
    assert one["call"] == {"status": "rubric_only", "p_calibrated": None, "statement": RUBRIC_SENTENCE} and one["points_to"]["need"] == {"LP": 0, "P": 0}
    two = rubric.score_event(e2, b.genes, snap)
    assert (
        two["points"]["auto"] == 30
        and two["points"]["range"] == [30, 90]
        and two["tier_rubric"] is None
        and two["tier_range"] == ["VUS", "LP"]
        and two["tier_stable"] is False
    )
    assert {k: v[0] for k, v in two["codes_by_corner"].items() if k.startswith(("nominal", "start-5000,end-500", "start+5000,end-500"))} == {
        "nominal": "2D-3",
        "start-5000,end-500": "2D-4",
        "start+5000,end-500": "2D-3",
    }
    assert two["call"]["status"] == "withheld"


def test_the_spec_reference_worked_example_agrees():
    ref = REF.worked_example()
    b = bundle()
    e1, e2 = merge_calls(parse_sv_vcf(b.files["synthetic_sv.vcf"], caller="s").calls)[0][:2]
    one, two = rubric.score_event(e1, b.genes, b.dosage[0]), rubric.score_event(e2, b.genes, b.dosage[0])
    assert one["points"]["auto"] == ref["E1"]["score"]["auto"] and one["tier_rubric"] == ref["E1"]["score"]["tier"]
    assert two["points"]["range"] == ref["E2"]["range"] and two["tier_range"] == ref["E2"]["tiers"] and two["tier_stable"] is ref["E2"]["stable"]
    assert set(ref["E2"]["codes"].values()) == {c[0] for k, c in two["codes_by_corner"].items() if k in ("nominal", "start-5000,end-500", "start+5000,end-500")}


GENES = (
    "G_PLUS\t1\t1\t10001\t20000\t+\t10501\t19500\tprotein_coding\tfalse\t10001-10800;14001-15000;19001-20000\n"
    "G_MINUS\t2\t1\t50001\t60000\t-\t50501\t59500\tprotein_coding\ttrue\t50001-50800;54001-55000;59001-60000\n"
    "G_NC\t3\t1\t90001\t95000\t+\t.\t.\tlncRNA\tfalse\t90001-95000\n"
)
DOSAGE = "#Gene Symbol\tHaploinsufficiency Score\tTriplosensitivity Score\nG_PLUS\t3\t3\nG_MINUS\t3\t0\nG_NC\t0\t0\n"
REGIONS = (
    "#Region Name\tGenomic Location\tHaploinsufficiency Score\tTriplosensitivity Score\nR_HI\tchr1:200001-210000\t3\t3\nR_BEN\tchr1:300001-400000\t40\t40\n"
)


def one_event(start, end, svtype="DEL", table=GENES, dosage=DOSAGE, regions=REGIONS, **kw):
    events, _ = merge_calls(parse_sv_vcf(vcf(row(chrom="1", pos=start, alt=f"<{svtype}>", info=f"SVTYPE={svtype};END={end}", **kw)), caller="t").calls)
    snap = load_dosage_snapshot(dosage, version="v", released="2026-12-01", region_text=regions, synthetic=True)
    return events[0], GeneTable.from_text(table, resource_id="synthetic_genes"), snap


@pytest.mark.parametrize(
    "start, end, expected",
    [
        (9000, 21000, ["2A"]),
        (9000, 14500, ["2C-1"]),  # plus strand, left end deleted into the coding exon
        (9000, 10400, ["2C-2"]),  # only the 5' UTR
        (14500, 21000, ["2D-4"]),  # exons 2 and 3
        (19500, 21000, ["2D-3"]),  # last exon only, no pathogenic variant listed in it
        (19600, 19800, []),  # intragenic: 2E needs PVS1, no code
    ],
)
def test_loss_codes_on_the_plus_strand(start, end, expected):
    event, genes, snap = one_event(start, end)
    result = rubric.evaluate_config("loss", event, "n", start, end, genes, snap, False, ())
    assert [c for c in result.section2 if c != "2H"] == expected


def test_minus_strand_and_pathogenic_last_exon():
    event, genes, snap = one_event(49000, 54500)  # the left end of a minus-strand gene is its 3' end: exons 1 and 2 hit
    assert [c for c in rubric.evaluate_config("loss", event, "n", 49000, 54500, genes, snap, False, ()).section2 if c != "2H"] == ["2D-4"]
    only_last = rubric.evaluate_config(
        "loss", event, "n", 49000, 50600, genes, snap, False, ()
    )  # first listed exon only: 3' end, one exon, pathogenic variants listed
    assert [c for c in only_last.section2 if c != "2H"] == ["2D-2"]
    utr_only = rubric.evaluate_config("loss", event, "n", 49000, 50400, genes, snap, False, ())  # the 3' UTR of a minus-strand gene lies below its coding start
    assert [c for c in utr_only.section2 if c != "2H"] == ["2D-1"]


def test_intragenic_is_flagged_and_gets_no_points():
    event, genes, snap = one_event(19600, 19800)
    cnv = rubric.score_event(event, genes, snap)
    assert "2E_needs_pvs1" in cnv["flags"] and cnv["sections"]["2"] == 0


def test_gain_scores_triplosensitive_whole_gene_only():
    event, genes, snap = one_event(9000, 21000, "DUP")
    cnv = rubric.score_event(event, genes, snap)
    assert (
        cnv["codes"] == ["1A", "2A", "3A"]
        and cnv["tier_rubric"] == "P"
        and "gain_codes_partly_assessed" in cnv["flags"]
        and "section4_skipped_established_TS" in cnv["flags"]
    )
    event, genes, snap = one_event(9000, 14500, "DUP")
    partial = rubric.score_event(event, genes, snap)
    assert partial["sections"]["2"] == 0 and "gain_partial_overlap_unassessed" in partial["flags"]


def test_hi_zero_gene_gives_no_section2_points_and_missing_row_is_not_benign():
    event, genes, snap = one_event(89000, 96000)
    cnv = rubric.score_event(event, genes, snap)
    assert cnv["codes"] == ["1B", "3A"] and cnv["sections"] == {"1": -60, "2": 0, "3": 0, "4O": 0} and "section1_elements_unassessed" in cnv["flags"]
    assert cnv["tier_rubric"] == "VUS"  # -0.60 is still VUS: a missing row is never turned into benign evidence


def test_regions_give_2a_2b_2f_2g():
    for start, end, code in ((199000, 211000, "2A"), (205000, 215000, "2B"), (310000, 320000, "2F"), (390000, 410000, "2G")):
        event, genes, snap = one_event(start, end)
        assert [c for c in rubric.evaluate_config("loss", event, "n", start, end, genes, snap, False, ()).section2 if c != "2H"] == [code], code
    event, genes, snap = one_event(310000, 320000)
    assert rubric.score_event(event, genes, snap)["sections"]["2"] == -100


def test_common_frequency_applies_4o_and_user_evidence_is_added_and_reported():
    event, genes, snap = one_event(9000, 21000)
    common = rubric.score_event(event, genes, snap, common=True)
    assert common["sections"]["4O"] == -100 and common["points"]["total"] == 0 and common["codes"][-1] == "4O"
    with_user = rubric.score_event(event, genes, snap, user=[("5A", 100), ("5G", 5)])
    assert with_user["points"]["user"] == 50 and with_user["clipped_user_codes"] == ["5A"] and with_user["points"]["total"] == 150


def test_user_evidence_that_straddles_a_boundary_makes_the_class_unstable_only_when_it_should():
    event, genes, snap = one_event(19500, 21000)  # 2D-3 = 30 points: VUS
    assert rubric.score_event(event, genes, snap, user=[("5A", 45)])["tier_rubric"] == "VUS"  # 75 points
    assert rubric.score_event(event, genes, snap, user=[("4A-4C", 60)])["tier_rubric"] == "LP"  # 90 points


def test_non_copy_number_types_have_no_block_and_whole_genes_are_corner_stable():
    event, genes, snap = one_event(9000, 21000, "INV")
    assert rubric.score_event(event, genes, snap) is None
    event, genes, snap = one_event(9000, 21000)
    assert rubric.corner_whole_genes(event, genes) == ["G_PLUS"]
    wide = vcf(row(chrom="1", pos=9000, info="IMPRECISE;SVTYPE=DEL;END=21000;CIPOS=-500,500"))
    wide_event = merge_calls(parse_sv_vcf(wide, caller="t").calls)[0][0]
    assert rubric.corner_whole_genes(wide_event, genes) == ["G_PLUS"]
    narrow = vcf(row(chrom="1", pos=10001, info="IMPRECISE;SVTYPE=DEL;END=21000;CIPOS=-0,1000"))
    assert rubric.corner_whole_genes(merge_calls(parse_sv_vcf(narrow, caller="t").calls)[0][0], genes) == []


def test_the_shipped_toy_table_is_the_one_the_spec_example_needs():
    genes = GeneTable.from_text((EXAMPLES / "toy_genes.tsv").read_text(encoding="utf-8"), resource_id="synthetic_genes")
    d = genes.by_symbol["GENE_D"]
    assert d.exons == ((1950001, 1951000), (1997001, 1998000), (2004001, 2010000)) and d.pathogenic_in_last_exon is False
