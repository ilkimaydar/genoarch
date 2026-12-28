"""SB1 sub-step 2c for the current run: the interval engine (SB1-08) and the gVCF lens (SB1-12 to SB1-14) against the SYNTHETIC expected report."""

import json
import random

import pytest
from genoarch_variants import ExonTable, coverage_for_run, parse_vcf
from genoarch_variants.coverage import Exon, assessed_region, mask_from_vcf
from genoarch_variants.intervals import intersect, length, normalise, subtract, union
from genoarch_variants.models import QcThresholds
from var_helpers import EXAMPLES

SB1 = EXAMPLES / "spec_copies" / "SB1"
EXPECTED = json.loads((SB1 / "expected" / "example_2c_report.json").read_text(encoding="utf-8"))
DEVICE = json.loads((SB1 / "expected" / "example_2c_device_only.json").read_text(encoding="utf-8"))
TABLE = ExonTable.from_text((SB1 / "data" / "synthetic_exons.tsv").read_text(encoding="utf-8"))
GENES = ["SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D", "SYN_GENE_NOT_IN_TABLE"]


def points(items):
    return {i for start, end in items for i in range(start, end)}


def random_list(rng, n=5, span=40):
    return [(a := rng.randint(0, span), a + rng.randint(-2, 8)) for _ in range(n)]


def test_interval_operations_equal_brute_force_sets():
    rng = random.Random(3)
    for _ in range(300):
        a, b = random_list(rng), random_list(rng)
        assert points(normalise(a)) == points(a)
        assert points(union(a, b)) == points(a) | points(b)
        assert points(intersect(a, b)) == points(a) & points(b)
        assert points(subtract(a, b)) == points(a) - points(b)
        assert length(a) == len(points(a))
        for result in (normalise(a), intersect(a, b), subtract(a, b), union(a, b)):
            assert result == normalise(result) and all(s < e for s, e in result)
            assert all(result[i][1] < result[i + 1][0] for i in range(len(result) - 1))


def test_touching_intervals_merge_and_empty_ones_vanish():
    assert normalise([(5, 8), (1, 3), (3, 5), (9, 9), (12, 11)]) == [(1, 8)]
    assert subtract([(0, 10)], [(2, 4), (6, 8)]) == [(0, 2), (4, 6), (8, 10)]
    assert intersect([], [(0, 5)]) == [] and subtract([(0, 5)], []) == [(0, 5)]


def test_assessed_bases_follow_the_cds_plus_flank_rule_of_the_spec_example():
    sizes = {}
    for gene in ("SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D"):
        exons = TABLE.exons_of(gene)
        sizes[gene] = {e.rank: length(assessed_region(e, exons, 2)) for e in exons}
    assert sizes["SYN_GENE_A"] == {1: 0, 2: 102, 3: 154, 4: 102}  # exon 1 is UTR-only; 80 of the 102 bases of exon 2 are callable in the spec example
    assert sizes["SYN_GENE_B"] == {1: 62, 2: 104, 3: 62} and sizes["SYN_GENE_C"] == {1: 102, 2: 62} and sizes["SYN_GENE_D"] == {1: 300}


def test_a_flank_is_clamped_at_the_neighbouring_exon():
    left = Exon("T", "G", "+", 1, "c", 0, 100, 0, 1000)
    right = Exon("T", "G", "+", 2, "c", 101, 200, 0, 1000)  # one base of intron between the two exons
    assert assessed_region(left, [left, right], 2) == [(0, 101)]  # the right flank (100, 102) is cut at the next exon, leaving the one intron base
    assert assessed_region(right, [left, right], 2) == [(100, 202)]  # the left flank (99, 101) is cut at the previous exon, leaving (100, 101)


def run():
    parsed = parse_vcf((SB1 / "data" / "synthetic_sample.g.vcf").read_text(encoding="utf-8"), require_synthetic_marker=False)
    return coverage_for_run(parsed, TABLE, GENES)


def run_lenses_expected():
    return [lens for lens in EXPECTED["lenses"] if lens["test_id"] == "RUN"]


def test_the_run_lenses_equal_the_expected_report():
    got = run().lenses
    assert [json.loads(json.dumps(lens, sort_keys=True)) for lens in got] == [json.loads(json.dumps(lens, sort_keys=True)) for lens in run_lenses_expected()]


def test_the_spec_example_numbers():
    by_gene = {lens["gene"]: lens for lens in run().lenses}
    a = by_gene["SYN_GENE_A"]
    assert (a["state"], a["callable_fraction"]) == ("assessed_with_gaps", 0.6536) and [e["state"] for e in a["exons"]] == ["PARTIAL", "FULL", "NONE"]
    assert a["exons"][0]["callable_fraction"] == 0.7843  # 80 of 102
    assert by_gene["SYN_GENE_C"]["state"] == "assessed_adequately" and by_gene["SYN_GENE_C"]["flags"] == ["DEPTH_NOT_MIN"]
    d = by_gene["SYN_GENE_D"]
    assert d["state"] == "coverage_unknown" and d["callable_fraction"] is None and d["flags"] == ["CONTIG_NOT_OBSERVED"] and d["assurance"] == "none"


def test_limitations_abstentions_and_verdict_of_the_run():
    result = run()
    assert result.limitations == [item for item in EXPECTED["limitations"] if item["test_id"] == "RUN"]
    wanted = [a for a in EXPECTED["abstentions"] if a["code"] == "GENE_NOT_RESOLVED" or a["message"].endswith("in RUN. Nothing was sent off your device.")]
    assert result.abstentions == wanted
    assert result.verdict == "partial" == EXPECTED["verdict"] and result.params == EXPECTED["params"]


def test_device_only_regions_hold_the_coordinates_and_stay_out_of_the_lenses():
    result = run()
    assert result.device_only["regions"] == [r for r in DEVICE["regions"] if r["test_id"] == "RUN"]
    text = json.dumps({"lenses": result.lenses, "limitations": result.limitations, "abstentions": result.abstentions})
    for needle in ("1180", "1202", "chrSYN", "5498"):
        assert needle not in text


def test_a_plain_vcf_is_no_evidence():
    parsed = parse_vcf((SB1 / "data" / "synthetic_plain.vcf").read_text(encoding="utf-8"), require_synthetic_marker=False)
    result = coverage_for_run(parsed, TABLE, GENES)
    assert result.verdict == "abstained" and result.lenses == [] and result.abstentions[0]["code"] == "GVCF_NO_REFERENCE_BLOCKS"
    assert result.abstentions[0]["message"].endswith("Nothing was sent off your device.")


def test_the_callable_rule_is_depth_and_quality_both_and_the_thresholds_are_named():
    parsed = parse_vcf((SB1 / "data" / "synthetic_sample.g.vcf").read_text(encoding="utf-8"), require_synthetic_marker=False)
    default = mask_from_vcf(parsed, QcThresholds())
    strict = mask_from_vcf(parsed, QcThresholds(callable_dp=41))
    assert length(default.callable["chrSYN1"]) > length(strict.callable["chrSYN1"])
    # the block 5499..5602 has depth 29 but GQ 15: it is not callable at any depth cut-off, and a lower GQ cut-off makes it callable
    relaxed = mask_from_vcf(parsed, QcThresholds(callable_gq=10))
    assert points([(5498, 5602)]) <= points(relaxed.callable["chrSYN1"]) and not points([(5498, 5602)]) & points(default.callable["chrSYN1"])


def test_an_unlisted_gene_is_counted_not_guessed():
    result = run()
    assert [lens["gene"] for lens in result.lenses] == ["SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D"]
    assert result.abstentions[0]["code"] == "GENE_NOT_RESOLVED" and result.abstentions[0]["resolves_with"][0]["quantity"] == 1


def test_the_exon_table_refuses_a_file_that_does_not_say_synthetic():
    with pytest.raises(ValueError):
        ExonTable.from_text("transcript\tgene\n")
