"""One module per task: the main behaviour and, for every validation rule, a test that the rule refuses what it should."""

import copy
import hashlib
from types import SimpleNamespace

import pytest
from ext_helpers import StandInCipher, register_for, sb1_text
from genoarch_report.model import CoverageRow
from genoarch_variants_ext import (
    Assumptions,
    IngestError,
    amend_report,
    apply_denovo,
    check_isolation,
    denovo_mapping,
    docker_run_argv,
    feeds_s02_from_ledger,
    flip_gt,
    gene_level_lenses,
    ingest,
    intersect_with_feed,
    ledger_as_of,
    lens_from_named_counts,
    lift_one,
    lift_variants,
    link_source,
    load_registry,
    open_sealed,
    parse_chains,
    pin_exon_table,
    recommend,
    route,
    run_job,
    s17_coverage_rows,
    seal,
    select_chain,
    to_prior_test,
    validate_thin_ledger,
)
from genoarch_variants_ext.amend import CallableHandle
from genoarch_variants_ext.ingest import build_gate, parse_gvcf_blocks, refuse_prior_report_file
from genoarch_variants_ext.liftover import revcomp
from genoarch_variants_ext.panel import choose_eps0, eps0_upper_bound, panel_size_bytes, panel_text, simulate_valid_files
from genoarch_variants_ext.registry import release_as_of
from genoarch_variants_ext.sealed import export_records

ROW = {"analysis_scope": "GENE_PANEL", "coverage": "REGION_FILE", "genome_build": "GRCh38", "method": "TARGETED_PANEL", "report_year": 2021, "test_id": "T02"}


# --- ledger (SB1-09) ---------------------------------------------------------------------------------------------------------------------------
def test_ledger_errors_are_codes_and_never_repeat_a_value():
    errors = validate_thin_ledger([dict(ROW, method="LEAK-CHECK-VALUE-77")])
    assert errors == ["row0:METHOD"] and "LEAK" not in repr(errors)
    assert validate_thin_ledger([{"test_id": "T01"}]) == ["row0:FIELDS"]
    assert validate_thin_ledger([ROW, dict(ROW)]) == ["row1:DUPLICATE_TEST_ID"]
    assert validate_thin_ledger([ROW]) == []


def test_a_thin_row_is_a_valid_s19_prior_test_with_unknown_fillers():
    prior = to_prior_test(ROW)
    assert prior.test_id == "T02" and prior.result == "UNKNOWN" and prior.design == "UNKNOWN"


def test_ledger_as_of_drops_later_years_and_keeps_rows_without_a_year():
    rows = [ROW, dict(ROW, test_id="T05", report_year=2025)]
    kept, dropped = ledger_as_of(rows, 2022)
    assert [r["test_id"] for r in kept] == ["T02"] and dropped == ["T05"]
    assert ledger_as_of(rows, None)[0] == rows


def test_link_source_names_each_mismatch():
    summary = {"test_id": "T02", "kind": "REGION_THRESHOLDS", "build": "GRCh37"}
    assert link_source(summary, [ROW]) == ["BUILD_DISAGREES_WITH_LEDGER"]
    assert link_source(dict(summary, test_id="T99"), [ROW]) == ["TEST_NOT_IN_LEDGER"]
    assert link_source(dict(summary, kind="PER_GENE_TABLE", build="UNKNOWN"), [ROW]) == ["KIND_NOT_MATCHING_COVERAGE"]
    assert link_source(dict(summary, test_id="RUN"), [ROW]) == []


# --- ingest (SB1-09) ---------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["PER_GENE_TABLE", "REGION_THRESHOLDS", "TARGET_DESIGN_BED", "REGION_MEAN", "PER_BASE"])
def test_every_text_parser_refuses_input_that_does_not_say_synthetic(kind):
    with pytest.raises(IngestError) as caught:
        ingest(kind, "gene\tfraction\tthreshold\nA\t1.0\t20\n", test_id="T01", build="GRCh38")
    assert caught.value.code == "NOT_MARKED_SYNTHETIC"


def test_statements_without_the_notice_and_unknown_kinds_are_refused():
    with pytest.raises(IngestError, match="NOT_MARKED_SYNTHETIC"):
        ingest("REPORT_STATEMENT", {"rows": []}, test_id="T03")
    with pytest.raises(IngestError, match="UNKNOWN_KIND"):
        ingest("PDF_REPORT", "x", test_id="T03")


def test_a_bad_statement_row_is_dropped_by_reason():
    seen, _ = ingest(
        "REPORT_STATEMENT",
        {
            "synthetic_notice": "SYNTHETIC, not a real person",
            "rows": [{"gene": "G", "status": "great", "stated_min_depth": 5}, {"gene": "H", "status": "gaps", "stated_min_depth": None}],
        },
        test_id="T03",
    )
    assert seen.kept_lines == 1 and seen.dropped_lines == 1 and seen.drop_reasons == {"BAD_STATEMENT": 1}


def test_a_fraction_outside_zero_to_one_is_dropped():
    seen, _ = ingest("PER_GENE_TABLE", "SYNTHETIC, not a real person\ngene\tfraction\tthreshold\nG\t1.5\t20\nH\t0.5\t20\n", test_id="T01")
    assert seen.drop_reasons == {"FRACTION_OUT_OF_RANGE": 1} and seen.kept_lines == 1


def test_a_plain_vcf_is_no_coverage_evidence():
    seen, abstentions = parse_gvcf_blocks(sb1_text("data/synthetic_plain.vcf"), test_id="RUN", build="GRCh38")
    assert "NO_REFERENCE_BLOCKS" in seen.flags and [a["code"] for a in abstentions] == ["GVCF_NO_REFERENCE_BLOCKS"]


def test_a_positional_source_on_an_unpinned_build_is_gated_by_name():
    seen, _ = ingest("REGION_THRESHOLDS", sb1_text("data/synthetic_thresholds.bed"), test_id="T02", build="GRCh37")
    out = build_gate([seen])
    assert [a["code"] for a in out] == ["COVERAGE_BUILD_UNSUPPORTED"] and "T02" in out[0]["message"]
    assert build_gate([ingest("PER_GENE_TABLE", sb1_text("data/synthetic_per_gene_table.tsv"), test_id="T01")[0]]) == []


def test_a_pdf_or_an_image_is_refused_with_a_fixed_code():
    assert refuse_prior_report_file("PDF") == {"accepted": False, "code": "CODED_ENTRY_ONLY", "file_kind": "PDF"}
    with pytest.raises(ValueError):
        refuse_prior_report_file("DOCX")


def test_the_chromosome_prefix_does_not_matter_for_named_counts(tmp_path):
    folder = tmp_path
    pinned = pin_exon_table(register_for(folder, sb1_text("data/synthetic_exons.tsv")), "SYN-E01", folder, "exons.tsv").pinned
    text = sb1_text("data/synthetic_thresholds.bed").replace("chrSYN1", "SYN1").replace("chrSYN2", "SYN2")
    seen, _ = ingest("REGION_THRESHOLDS", text, test_id="T02", build="GRCh38")
    same = lens_from_named_counts(pinned, seen, ["SYN_GENE_A"])
    base, _ = ingest("REGION_THRESHOLDS", sb1_text("data/synthetic_thresholds.bed"), test_id="T02", build="GRCh38")
    assert same == lens_from_named_counts(pinned, base, ["SYN_GENE_A"])


def test_moved_coordinates_in_a_named_row_are_flagged_not_trusted(tmp_path):
    pinned = pin_exon_table(register_for(tmp_path, sb1_text("data/synthetic_exons.tsv")), "SYN-E01", tmp_path, "exons.tsv").pinned
    moved = sb1_text("data/synthetic_thresholds.bed").replace("chrSYN1\t1100\t1202", "chrSYN1\t1101\t1203")
    seen, _ = ingest("REGION_THRESHOLDS", moved, test_id="T02", build="GRCh38")
    lens = next(x for x in lens_from_named_counts(pinned, seen, ["SYN_GENE_A"]))
    assert "REGION_COORD_MISMATCH" in lens["flags"]


# --- lens (SB1-10) -----------------------------------------------------------------------------------------------------------------------------
def test_an_empty_candidate_list_is_an_input_error_not_an_abstention_without_a_reason():
    """VER11-031: an abstained verdict with no reason breaks the rule that every abstention has one."""
    with pytest.raises(IngestError, match="NO_CANDIDATE_GENES"):
        gene_level_lenses("T03", [], [], {})


def test_a_gene_not_in_the_table_is_counted_not_guessed():
    seen, _ = ingest("PER_GENE_TABLE", sb1_text("data/synthetic_per_gene_table.tsv"), test_id="T01")
    out = gene_level_lenses("T01", [seen], ["SYN_GENE_A", "NOT_A_GENE"], {"SYN_GENE_A": "SYN_TX_A.1"})
    assert out["unresolved_genes"] == 1 and [a["code"] for a in out["abstentions"]] == ["GENE_NOT_RESOLVED"] and len(out["lenses"]) == 1
    only_unknown = gene_level_lenses("T01", [seen], ["NOT_A_GENE"], {})
    assert only_unknown["verdict"] == "abstained" and only_unknown["abstentions"]  # the abstention always carries a reason


# --- exon pin (SB1-11) -------------------------------------------------------------------------------------------------------------------------
def test_a_changed_byte_in_the_pinned_table_abstains(tmp_path):
    register = register_for(tmp_path, sb1_text("data/synthetic_exons.tsv"))
    (tmp_path / "exons.tsv").write_bytes((tmp_path / "exons.tsv").read_bytes() + b"x")
    result = pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv")
    assert result.pinned is None and result.degraded in ("SIZE_MISMATCH", "HASH_MISMATCH") and result.abstentions[0]["code"] == "EXON_TABLE_UNAVAILABLE"


def test_a_table_that_is_not_verified_open_is_not_used(tmp_path):
    result = pin_exon_table(register_for(tmp_path, sb1_text("data/synthetic_exons.tsv"), status="CANDIDATE"), "SYN-E01", tmp_path, "exons.tsv")
    assert result.pinned is None and result.degraded == "NOT_VERIFIED"


def test_the_published_bed_names_every_assessed_exon_and_starts_with_the_notice(tmp_path):
    from genoarch_variants_ext import published_bed

    pinned = pin_exon_table(register_for(tmp_path, sb1_text("data/synthetic_exons.tsv")), "SYN-E01", tmp_path, "exons.tsv").pinned
    rows = published_bed(pinned).splitlines()
    assert rows[0] == "SYNTHETIC, not a real person" and "chrSYN1\t1100\t1202\tSYN_TX_A.1|2" in rows


def test_the_exon_pin_row_for_the_report_has_the_pin_facts(tmp_path):
    from genoarch_variants_ext import exon_pin_resource_row

    pinned = pin_exon_table(register_for(tmp_path, sb1_text("data/synthetic_exons.tsv")), "SYN-E01", tmp_path, "exons.tsv").pinned
    row = exon_pin_resource_row(pinned, "2026-12-25T00:00:00.000Z")
    assert row == {"name": "SYN-E01", "released": None, "retrieved_utc": "2026-12-25T00:00:00.000Z", "sha256": pinned.sha256, "version": "syn-0"}


# --- registry (SB1-06) -------------------------------------------------------------------------------------------------------------------------
REG_HEAD = "SYNTHETIC, not a real person\nregistry_id\tname\tplatforms\tbuilds\tentry_points\tlicence_class\tlink\treleases\tdate_read\n"
REG_ROW = "{i}\tN\tshort_read\tGRCh38\tVCF\t{c}\thttps://example.invalid/{i}\tv1|2026-01-01;v2|2026-06-01\t2026-12-01\n"


def test_registry_refusals():
    with pytest.raises(IngestError, match="NOT_MARKED_SYNTHETIC"):
        load_registry("registry_id\tname\n")
    with pytest.raises(IngestError, match="REGISTRY_HEADER"):
        load_registry("SYNTHETIC, not a real person\nid\tname\n")
    with pytest.raises(IngestError, match="REGISTRY_DUPLICATE_ID"):
        load_registry(REG_HEAD + REG_ROW.format(i="A", c="open") * 2)
    with pytest.raises(IngestError, match="REGISTRY_VALUE_NOT_ALLOWED"):
        load_registry(REG_HEAD + REG_ROW.format(i="A", c="open").replace("short_read", "satellite"))
    with pytest.raises(IngestError, match="REGISTRY_VALUE_NOT_ALLOWED"):
        load_registry(REG_HEAD + REG_ROW.format(i="A", c="free"))
    with pytest.raises(IngestError, match="REGISTRY_ROW_SHAPE"):
        load_registry(REG_HEAD + "A\tN\n")


def test_an_unread_licence_is_never_recommended_until_a_read_is_recorded():
    text = REG_HEAD + REG_ROW.format(i="A", c="unread")
    assert recommend(load_registry(text), platform="short_read") == []
    assert [r["registry_id"] for r in recommend(load_registry(text, licence_reads={"A": "READ-1"}), platform="short_read")] == ["A"]


def test_matches_are_sorted_by_id_never_by_a_score_and_release_follows_the_date():
    reg = load_registry(REG_HEAD + REG_ROW.format(i="B", c="open") + REG_ROW.format(i="A", c="open"))
    assert [r["registry_id"] for r in recommend(reg, platform="short_read", build="GRCh38", entry_point="VCF")] == ["A", "B"]
    assert recommend(reg, platform="short_read", build="GRCh38", entry_point="VCF")[0]["match_codes"] == ["PLATFORM_MATCH", "BUILD_MATCH", "ENTRY_MATCH"]
    entry = reg.get("A")
    assert release_as_of(entry, "2026-03-01") == ("v1", "2026-01-01") and release_as_of(entry, "2025-01-01") is None


# --- amend (SB1-01) ----------------------------------------------------------------------------------------------------------------------------
class StubReport:
    def __init__(self, tier="A", denovo=True, pipeline_state="complete", permit="ok", verdict="pass"):
        self.verdict, self.permits = verdict, {"singleton": True, "denovo": denovo}
        self._data = {
            "verdict": verdict,
            "qc_tier": tier,
            "permits": dict(self.permits),
            "qc": [],
            "abstentions": [],
            "pipeline": {"state": pipeline_state, "consequences": {"denovo_permit": permit}},
        }

    def model_dump(self, mode=None):
        return copy.deepcopy(self._data)


def test_the_three_to_three_mapping_never_raises_a_permit():
    assert set(denovo_mapping()) == {"ok", "limited", "not_assessed"}
    assert [apply_denovo(v, "limited") for v in (True, False, "n/a")] == ["limited", False, "n/a"]
    assert [apply_denovo(v, "ok") for v in (True, False, "n/a")] == [True, False, "n/a"]


def test_a_not_assessed_read_support_adds_an_unassessable_row_and_caps_the_tier():
    out = amend_report(StubReport(permit="not_assessed"))
    assert out["qc_tier"] == "B" and out["qc"][-1]["metric"] == "denovo_read_support" and out["qc"][-1]["state"] == "unassessable"
    assert "pipeline" not in out and "upstream" in out
    assert amend_report(StubReport(permit="not_assessed", denovo="n/a"))["qc_tier"] == "A"  # nothing to cap when de novo is not permitted anyway
    assert amend_report(StubReport(permit="limited"))["permits"]["denovo"] == "limited"


def test_an_abstained_report_is_only_renamed():
    out = amend_report(StubReport(verdict="abstained", tier=None))
    assert out["verdict"] == "abstained" and "upstream" in out and out["qc"] == []


def test_the_callable_handle_keeps_the_mask_in_memory_only():
    import json
    import pickle

    handle = CallableHandle(None, None, False)
    with pytest.raises(TypeError):
        pickle.dumps(handle)
    with pytest.raises(TypeError):
        handle.to_json()
    with pytest.raises(TypeError):
        json.dumps(handle.__getstate__())
    assert handle.query("chr1", 0, 10) == {"callable": 0, "known": 0, "total": 10, "unknown": 10}


# --- consumers (SB1-15) ------------------------------------------------------------------------------------------------------------------------
def test_only_the_three_reportable_states_reach_s17():
    lenses = [
        {"test_id": "T01", "gene": "G1", "state": "coverage_unknown", "callable_fraction": None, "unknown_fraction": None},
        {"test_id": "T01", "gene": "G2", "state": "assessed_with_gaps", "callable_fraction": 0.5, "unknown_fraction": 0.1},
    ]
    rows = s17_coverage_rows(lenses)
    assert [r["gene"] for r in rows] == ["G2"] and rows[0]["detail"] == "callable fraction 0.5; unknown fraction 0.1"
    with pytest.raises(Exception):
        CoverageRow(gene="G1", state="coverage_unknown", ref="SB1:T01")


def test_the_strongest_state_across_tests_is_sent():
    lenses = [{"test_id": "T01", "gene": "G", "state": "not_assessed"}, {"test_id": "RUN", "gene": "G", "state": "assessed_adequately"}]
    assert s17_coverage_rows(lenses)[0]["state"] == "assessed_adequately" and s17_coverage_rows(lenses)[0]["ref"] == "SB1:RUN"


def test_feeds_follow_the_s19_triage_rule():
    rows = [
        {"test_id": "T01", "method": "EXOME", "coverage": "PER_GENE_TABLE"},
        {"test_id": "T02", "method": "CMA", "coverage": "NONE"},
        {"test_id": "T03", "method": "EXOME", "coverage": "NONE"},
    ]
    assert feeds_s02_from_ledger(rows, pedigree_declared=True) == {
        "coverage_ingest_test_ids": ["T01"],
        "coverage_unknown_test_ids": ["T03"],
        "pedigree_declared": True,
    }


# --- panel (T-04) ------------------------------------------------------------------------------------------------------------------------------
def test_the_size_model_is_six_bytes_a_site():
    assert panel_size_bytes({"GRCh38": {("1", i): "A" for i in range(100_000)}}) == {"GRCh38": 600_000}


def test_the_panel_text_round_trips_through_the_imp22_reader():
    from genoarch_variants import BuildPanel

    panel = {"GRCh37": {("1", 5): "A", ("1", 9): "C"}, "GRCh38": {("2", 7): "G"}}
    assert BuildPanel.from_text(panel_text(panel)).sites == panel


def test_the_error_rate_bound_is_exact_and_the_grid_choice_rounds_up():
    assert eps0_upper_bound(100, 0) == pytest.approx(1 - 0.025 ** (1 / 100), rel=1e-6)  # P(X = 0) = (1 - p)^n = delta
    assert choose_eps0(2000, 3)["eps0"] == 0.005 and choose_eps0(2000, 20)["eps0"] == 0.02
    assert choose_eps0(100, 30) == {"eps0": None, "hits": 100, "mismatches": 30, "offered": False, "upper_bound": choose_eps0(100, 30)["upper_bound"]}
    with pytest.raises(IngestError, match="NO_HITS"):
        eps0_upper_bound(0, 0)


def test_the_self_check_counts_wrong_builds_and_abstentions():
    panel = {"GRCh38": {("1", 10 + i): "ACGT"[i % 4] for i in range(200)}, "GRCh37": {("1", 5000 + i): "ACGT"[i % 4] for i in range(200)}}
    ok = simulate_valid_files(panel, "GRCh38", assay="WES", n_files=50, hits_per_file=80, eps_true=0.005, seed=2)
    assert ok["wrong"] == 0 and ok["determined"] == 50 and ok["within_limit"] and ok["synthetic"]
    thin = simulate_valid_files(panel, "GRCh38", assay="WES", n_files=20, hits_per_file=10, eps_true=0.005, seed=2)
    assert thin["abstained"] == 20 and not thin["within_limit"]  # fewer hits than n_min: the test abstains, never guesses
    with pytest.raises(IngestError, match="ASSAY_UNKNOWN"):
        simulate_valid_files(panel, "GRCh38", assay="RNA", n_files=1, hits_per_file=10, eps_true=0.0, seed=1)
    with pytest.raises(IngestError, match="PANEL_TOO_SMALL"):
        simulate_valid_files(panel, "GRCh38", assay="WES", n_files=1, hits_per_file=500, eps_true=0.0, seed=1)


# --- liftover (T-07) ---------------------------------------------------------------------------------------------------------------------------
CHAIN = (
    "SYNTHETIC, not a real person\nchain 1000 chrSYN1 200 + 0 120 chrSYN1 300 + 50 170 1\n40 5 0\n75\n\nchain 900 chrSYN2 100 + 0 50 chrSYN2 100 - 0 50 2\n50\n"
)
TARGET = {("SYN1", p): "ACGT"[p % 4] for p in range(51, 171)} | {("SYN2", p): "ACGT"[(p + 1) % 4] for p in range(51, 101)}


def target(contig, pos):
    return TARGET.get((contig, pos))


@pytest.fixture(scope="module")
def chains():
    return parse_chains(CHAIN)


def test_a_snv_lifts_a_flipped_snp_is_recovered_and_orig_is_kept(chains):
    base = TARGET[("SYN1", 60)]
    lifted = lift_one({"contig": "chr1x".replace("1x", "SYN1"), "pos": 10, "ref": base, "alt": "A" if base != "A" else "C"}, chains, target)
    assert lifted["status"] == "lifted" and lifted["new"]["pos"] == 60 and lifted["orig"]["pos"] == 10
    swapped = lift_one({"contig": "SYN1", "pos": 10, "ref": "A" if base != "A" else "C", "alt": base}, chains, target)
    assert swapped["status"] == "swapped" and swapped["new"]["ref"] == base and swapped["orig"]["ref"] != base


def test_a_reverse_strand_chain_complements_the_alleles(chains):
    t = TARGET[("SYN2", 96)]
    comp = revcomp(t)
    out = lift_one({"contig": "SYN2", "pos": 5, "ref": comp, "alt": "A" if comp != "A" else "C"}, chains, target)
    assert out["status"] == "lifted" and out["new"] == {"alt": revcomp("A" if comp != "A" else "C"), "contig": "SYN2", "pos": 96, "ref": t}


def test_a_ref_that_differs_everywhere_is_never_silent(chains):
    base = TARGET[("SYN1", 60)]
    wrong = next(b for b in "ACGT" if b != base)
    other = next(b for b in "ACGT" if b not in (base, wrong))
    out = lift_one({"contig": "SYN1", "pos": 10, "ref": wrong, "alt": other}, chains, target)
    assert out["status"] == "ref_mismatch_unrecovered" and out["new"] is None


def test_a_span_over_a_gap_chrm_and_odd_alleles_do_not_lift(chains):
    assert lift_one({"contig": "SYN1", "pos": 40, "ref": "ACGTA", "alt": "A"}, chains, target)["reason"] == "NO_BLOCK_HOLDS_SPAN"
    assert lift_one({"contig": "chrM", "pos": 5, "ref": "A", "alt": "C"}, chains, target)["status"] == "held_out"
    assert lift_one({"contig": "SYN1", "pos": 10, "ref": "A", "alt": "<DEL>"}, chains, target)["reason"] == "ALLELE_NOT_SEQUENCE"
    assert lift_one({"contig": "SYN1", "pos": 500, "ref": "A", "alt": "C"}, chains, target)["reason"] == "NO_BLOCK_HOLDS_SPAN"


def test_the_failure_rate_decides_between_lifting_and_abstaining(chains):
    base = TARGET[("SYN1", 60)]
    good = {"contig": "SYN1", "pos": 10, "ref": base, "alt": "A" if base != "A" else "C"}
    bad = {"contig": "SYN1", "pos": 500, "ref": "A", "alt": "C"}
    many = [dict(good) for _ in range(60)]
    over = lift_variants(many[:40] + [bad], chains, target, chain_sha256="0" * 64, source_build="GRCh37")  # 1 of 41 is 2.4%, above the 2% limit
    assert (
        over["status"] == "abstained" and over["variants"] == [] and over["abstention"]["code"] == "LIFT_FAILURE" and over["lift"]["rate"] == round(1 / 41, 6)
    )
    under = lift_variants(many * 2 + [bad], chains, target, chain_sha256="0" * 64, source_build="GRCh37")  # 1 of 121 is 0.8%
    assert under["status"] == "lifted" and under["lift"]["failed"] == 1 and len(under["variants"]) == 120
    assert under["unlifted"] == [{"id": "SYN1-500-A-C", "reason": "NO_BLOCK_HOLDS_SPAN", "status": "failed"}]
    assert set(under["lift"]) == {"chain_sha256", "failed", "rate", "ref_mismatch_unrecovered"}


def test_chm13_and_unknown_builds_are_refused_and_same_build_passes_through(chains):
    for build, code in (("CHM13", "BUILD_UNSUPPORTED"), ("T2T-CHM13", "BUILD_UNSUPPORTED"), ("hg19", "BUILD_UNKNOWN")):
        with pytest.raises(IngestError, match=code):
            lift_variants([], chains, target, chain_sha256="0" * 64, source_build=build)
    out = lift_variants([{"contig": "SYN1", "pos": 1, "ref": "A", "alt": "C"}], chains, target, chain_sha256="0" * 64, source_build="GRCh38")
    assert out["status"] == "not_needed" and out["lift"] is None


def test_genotypes_flip_with_a_swap():
    assert flip_gt((0, 1)) == (1, 0) and flip_gt((None, 1)) == (None, 0) and flip_gt((1, 1)) == (0, 0)


@pytest.mark.parametrize(
    "text,code",
    [
        ("SYNTHETIC, not a real person\nchain 1 a 1 + 0 1 b 1 + 0 1\n", "CHAIN_HEADER"),
        ("SYNTHETIC, not a real person\n5\n", "CHAIN_BLOCK"),
        ("SYNTHETIC, not a real person\n", "CHAIN_EMPTY"),
        ("chain\n", "NOT_MARKED_SYNTHETIC"),
    ],
)
def test_chain_parser_refusals(text, code):
    with pytest.raises(IngestError, match=code):
        parse_chains(text)


def test_as_of_picks_the_older_archived_chain_or_says_approximate():
    manifest = [{"chain_sha256": "a" * 64, "upstream_date": "2013-01-01"}, {"chain_sha256": "b" * 64, "upstream_date": "2026-12-15"}]
    assert select_chain(manifest, "b" * 64, "2020-01-01") == {"as_of": "exact", "chain_sha256": "a" * 64}
    assert select_chain(manifest[1:], "b" * 64, "2020-01-01") == {"as_of": "approximate", "chain_sha256": "b" * 64}
    assert select_chain(manifest, "b" * 64, None)["as_of"] == "not_requested"
    with pytest.raises(IngestError, match="CHAIN_NOT_IN_ARCHIVE"):
        select_chain(manifest, "c" * 64, None)


# --- sealed (T-13) -----------------------------------------------------------------------------------------------------------------------------
def call(gt=(0, 1)):
    return SimpleNamespace(gt=gt, dp=30, gq=99, ad=(15, 15))


def variant(vid, contig="chr1", samples=("S1",)):
    return SimpleNamespace(id=vid, contig=contig, calls={s: call() for s in samples})


KEY = bytes(range(32, 64))
OPEN = Assumptions(legal_review_record="REVIEW-SYN-1")


def test_a_bundle_round_trips_and_the_manifest_holds_counts_only():
    bundle = seal(
        [variant("1-100-A-C"), variant("Y-5-A-C", "chrY"), variant("2-7-G-T", samples=("S1", "S2"))],
        {"synthetic": True},
        KEY,
        StandInCipher(),
        build="GRCh38",
        settings=OPEN,
    )
    manifest = bundle["manifest"]
    assert (
        manifest["n_variants"] == 2
        and manifest["n_y_dropped"] == 1
        and manifest["samples"] == ["S1", "S2"]
        and bundle["default_label"] == "DEFAULT_ASSUMED:D31"
    )
    payload = open_sealed(bundle, KEY, StandInCipher(), settings=OPEN)
    assert [r["id"] for r in payload["records"]] == ["1-100-A-C", "2-7-G-T"] and "Y-5-A-C" not in repr(payload)
    assert intersect_with_feed(payload, ["2-7-G-T", "9-9-A-A"]) == {"matches": ["2-7-G-T"], "n_bundle": 2, "n_feed": 2, "n_match": 1}
    assert "1-100-A-C" not in repr(bundle)  # positions stay inside the ciphertext


def test_the_tag_is_checked_before_anything_is_decrypted():
    bundle = seal([variant("1-100-A-C")], {"synthetic": True}, KEY, StandInCipher(), build="GRCh38", settings=OPEN)
    other_key = bytes(range(64, 96))
    with pytest.raises(IngestError, match="BUNDLE_TAG_MISMATCH"):
        open_sealed(bundle, other_key, StandInCipher(), settings=OPEN)
    flipped = dict(bundle, ciphertext_hex=("0" if bundle["ciphertext_hex"][0] != "0" else "1") + bundle["ciphertext_hex"][1:])
    with pytest.raises(IngestError, match="BUNDLE_TAG_MISMATCH"):
        open_sealed(flipped, KEY, StandInCipher(), settings=OPEN)
    with pytest.raises(IngestError, match="BUNDLE_MALFORMED"):
        open_sealed({"mac": "x"}, KEY, StandInCipher(), settings=OPEN)


def test_sealing_refusals():
    with pytest.raises(IngestError, match="CIPHER_REQUIRED"):
        seal([], {}, KEY, None, build="GRCh38", settings=OPEN)
    with pytest.raises(IngestError, match="KEY_TOO_SHORT"):
        seal([], {}, b"short", StandInCipher(), build="GRCh38", settings=OPEN)
    with pytest.raises(IngestError, match="SAMPLE_NOT_PSEUDONYM"):
        export_records([variant("1-1-A-C", samples=("real-name",))])
    with pytest.raises(IngestError, match="SEALED_NOT_ENABLED"):
        seal([], {}, KEY, StandInCipher(), build="GRCh38")


def test_the_bundle_text_never_holds_a_file_name_or_an_original_sample_name():
    bundle = seal([variant("1-100-A-C")], {"synthetic": True}, KEY, StandInCipher(), build="GRCh38", settings=OPEN)
    text = repr(bundle)
    assert "vcf" not in text.lower() and "sample_name" not in text and hashlib.sha256(KEY).hexdigest() not in text


# --- companion (T-15) --------------------------------------------------------------------------------------------------------------------------
def test_the_docker_argument_list_always_has_no_network_and_refuses_overrides():
    argv = docker_run_argv("img", "IN", "OUT")
    assert argv[argv.index("--network") + 1] == "none" and "--read-only" in argv and argv[-1] == "img"
    for flag in ("--network=host", "-p", "--publish", "--privileged", "--net"):
        with pytest.raises(IngestError, match="DOCKER_FLAG_REFUSED"):
            docker_run_argv("img", "IN", "OUT", extra=[flag])
    with pytest.raises(IngestError, match="DOCKER_IMAGE_INVALID"):
        docker_run_argv("two words", "IN", "OUT")


def test_isolation_needs_a_loopback_only_list():
    assert check_isolation(["lo"])["isolated"] and check_isolation(["lo0"])["isolated"]
    assert not check_isolation(["lo", "eth0"])["isolated"] and not check_isolation([])["isolated"]


def test_the_job_returns_only_the_screened_aggregate_report():
    ok = run_job("x", lambda text: {"counts": {"records": 3}, "synthetic": True}, interfaces=["lo"])
    assert ok["status"] == "ok" and ok["report"] == {"counts": {"records": 3}, "synthetic": True}
    not_isolated = run_job("x", lambda text: {}, interfaces=["lo", "eth0"])
    assert not_isolated["status"] == "refused" and not_isolated["code"] == "NOT_ISOLATED" and not_isolated["report"] is None


def test_a_report_holding_a_forbidden_name_is_refused_with_no_partial_output():
    leaky = run_job("x", lambda text: {"note": "sample MARKER-NAME-1 was here"}, forbidden=["MARKER-NAME-1"], interfaces=["lo"])
    assert leaky["status"] == "refused" and leaky["code"] == "EGRESS_REFUSED" and leaky["report"] is None and "MARKER-NAME-1" not in repr(leaky)


def test_an_egress_violation_inside_the_pipeline_becomes_a_refusal_not_a_crash():
    """VER11-002: sample names such as `S` or `pass` make the pipeline raise; here the companion turns it into the fixed refusal."""
    from genoarch_variants.egress import EgressViolation

    def raising(text):
        raise EgressViolation("FORBIDDEN_STRING in report")

    out = run_job("x", raising, interfaces=["lo"])
    assert out["status"] == "refused" and out["code"] == "EGRESS_REFUSED" and out["report"] is None and "FORBIDDEN" not in repr(out)


def test_routing_follows_the_assay_and_the_memory_budget():
    assert route("WGS")["route"] == "companion" and route("gvcf")["route"] == "companion" and route("WES")["route"] == "browser"
    assert route("WES", over_memory_budget=True)["route"] == "companion"


@pytest.mark.parametrize("bad", ["Start the patient on 50 mg daily and stop treatment", "T1", "t01", "T001", "", "T01 "])
def test_a_test_id_that_is_not_an_id_never_reaches_a_limitation_sentence(bad):
    # VER20-60-3: before the fix the text was "G1: coverage in <whatever the caller wrote> is unknown, ...".
    from genoarch_variants_ext.lens import limitation_for

    with pytest.raises(IngestError) as caught:
        gene_level_lenses(bad, [], ["SYN_GENE_A"], {"SYN_GENE_A": "SYN_TX_A.1"})
    assert caught.value.code == "TEST_ID_INVALID" and "50 mg" not in str(caught.value)
    lens = {"gene": "SYN_GENE_A", "test_id": bad, "state": "coverage_unknown", "assurance": "none", "exons": [], "transcript": "SYN_TX_A.1"}
    with pytest.raises(IngestError):
        limitation_for(lens)
