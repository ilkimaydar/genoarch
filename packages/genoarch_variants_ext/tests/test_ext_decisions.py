"""R13 rule 9: every choice that waits for the owner sits in one settings object, every output built under it carries `DEFAULT_ASSUMED:<id>`, and another
value changes the output. One test per decision."""

import dataclasses

import pytest
from ext_helpers import StandInCipher, register_for, sb1_text
from genoarch_variants_ext import (
    DECISIONS,
    DEFAULTS,
    Assumptions,
    IngestError,
    abstentions_from_feeds,
    amend_report,
    lift_policy,
    lift_variants,
    load_registry,
    parse_chains,
    pin_exon_table,
    route,
    seal,
)
from genoarch_variants_ext.ingest import parse_target_design_bed, refuse_prior_report_file
from genoarch_variants_ext.panel import check_source
from genoarch_variants_ext.registry import link_of
from test_ext_tasks import CHAIN, KEY, REG_HEAD, REG_ROW, StubReport, target  # noqa: I001


def test_every_setting_has_a_decision_id_and_a_label_while_at_its_default():
    labels = DEFAULTS.labels()
    assert set(labels) == {f.name for f in dataclasses.fields(Assumptions)}
    assert all(v.startswith("DEFAULT_ASSUMED:D") for v in labels.values())
    assert {v.split(":")[1] for v in labels.values()} <= set(DECISIONS)


def test_a_changed_value_drops_the_label():
    assert "release_split" not in Assumptions(release_split="all_in_r1").labels() and "release_split" in DEFAULTS.labels()


def test_d26_chain_policy_depends_on_profile_and_licence_record():
    assert (
        lift_policy(origin="UCSC") == {"enabled": False, "label": "DEFAULT_ASSUMED:D26", "notice": lift_policy(origin="UCSC")["notice"]}
        and lift_policy(origin="UCSC")["notice"]
    )
    assert lift_policy(Assumptions(chain_licence_record="REC-1"), origin="UCSC")["enabled"] is True
    assert lift_policy(Assumptions(chain_licence_record="REC-1", operator_profile="commercial"), origin="UCSC")["enabled"] is False
    assert lift_policy(origin="synthetic")["enabled"] is True  # a synthetic chain holds nothing of UCSC


def test_d26_with_the_terms_unmet_a_grch37_set_passes_through_with_a_notice():
    chains = parse_chains(CHAIN)
    variants = [{"contig": "SYN1", "pos": 10, "ref": "A", "alt": "C"}]
    off = lift_variants(variants, chains, target, chain_sha256="0" * 64, source_build="GRCh37", origin="UCSC")
    assert off["status"] == "disabled" and off["variants"] == variants and off["notice"] and off["lift"] is None
    on = lift_variants(
        variants, chains, target, chain_sha256="0" * 64, source_build="GRCh37", origin="UCSC", settings=Assumptions(chain_licence_record="REC-1")
    )
    assert on["status"] != "disabled" and on["notice"] is None


def test_d29_companion_routing_follows_the_setting():
    assert route("WGS")["route"] == "companion"
    assert route("WGS", settings=Assumptions(companion_assays=()))["route"] == "browser"  # option (c): drop the companion
    assert route("WES", settings=Assumptions(companion_assays=("WES",)))["route"] == "companion"


def test_d31_sealed_export_is_off_until_a_review_record_is_set():
    with pytest.raises(IngestError, match="SEALED_NOT_ENABLED"):
        seal([], {}, KEY, StandInCipher(), build="GRCh38")
    bundle = seal([], {}, KEY, StandInCipher(), build="GRCh38", settings=Assumptions(legal_review_record="REVIEW-SYN-1"))
    assert bundle["legal_review_record"] == "REVIEW-SYN-1" and bundle["default_label"] == "DEFAULT_ASSUMED:D31"


def test_d166_the_ledger_home_changes_the_coverage_abstentions():
    feeds = {"coverage_ingest_test_ids": [], "coverage_unknown_test_ids": ["T09"]}
    assert [a["code"] for a in abstentions_from_feeds(feeds, [], 3)] == ["COVERAGE_UNKNOWN"]
    assert abstentions_from_feeds(feeds, [], 3, settings=Assumptions(ledger_home="s19")) == []


def test_d167_a_missing_pipeline_is_capped_blocked_or_ignored_by_the_setting():
    absent = StubReport(pipeline_state="absent", permit="not_assessed")
    assert amend_report(absent)["qc_tier"] == "B"
    blocked = amend_report(absent, settings=Assumptions(missing_pipeline="block"))
    assert blocked["verdict"] == "abstained" and blocked["qc_tier"] is None and blocked["abstentions"][-1]["code"] == "PIPELINE_UNDECLARED"
    ignored = amend_report(absent, settings=Assumptions(missing_pipeline="ignore"))
    assert ignored["qc_tier"] == "A" and ignored["qc"] == []


def test_d169_a_grch37_exon_table_is_used_only_when_the_setting_allows_it(tmp_path):
    register = register_for(tmp_path, sb1_text("data/synthetic_exons.tsv"), build="GRCh37")
    refused = pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv")
    assert refused.pinned is None and refused.degraded == "BUILD_GRCh37_NOT_PINNED" and refused.labels["builds"] == "DEFAULT_ASSUMED:D169"
    allowed = pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv", settings=Assumptions(exon_table_builds=("GRCh38", "GRCh37")))
    assert allowed.pinned is not None and "builds" not in allowed.labels


def test_d170_the_registry_size_and_links_only_follow_the_setting():
    text = REG_HEAD + REG_ROW.format(i="A", c="open") + REG_ROW.format(i="B", c="open") + REG_ROW.format(i="C", c="open")
    with pytest.raises(IngestError, match="REGISTRY_TOO_LARGE"):
        load_registry(text, settings=Assumptions(registry_max_entries=2))
    registry = load_registry(text)
    assert link_of(registry, "A") == "https://example.invalid/A"
    with pytest.raises(IngestError, match="LINKS_ONLY_IS_THE_DEFAULT"):
        link_of(registry, "A", Assumptions(registry_links_only=False))


def test_d172_prior_report_input_follows_the_setting():
    assert refuse_prior_report_file("PDF")["code"] == "CODED_ENTRY_ONLY"
    assert refuse_prior_report_file("PDF", Assumptions(prior_report_input="parse_pdf"))["code"] == "PRIOR_REPORT_PARSER_NOT_BUILT"


def test_d173_a_vendor_registry_design_file_is_refused_by_default():
    text = sb1_text("data/synthetic_target_design.bed")
    assert parse_target_design_bed(text, test_id="T01", build="GRCh38").kind == "TARGET_DESIGN_BED"
    with pytest.raises(IngestError, match="DESIGN_BED_SOURCE_NOT_ALLOWED"):
        parse_target_design_bed(text, test_id="T01", build="GRCh38", source="vendor_registry")
    assert (
        parse_target_design_bed(text, test_id="T01", build="GRCh38", source="vendor_registry", settings=Assumptions(design_bed_source="vendor_registry")).kind
        == "TARGET_DESIGN_BED"
    )


def test_d174_the_release_split_label_follows_the_setting(tmp_path):
    register = register_for(tmp_path, sb1_text("data/synthetic_exons.tsv"))
    assert pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv").labels["release_split"] == "DEFAULT_ASSUMED:D174"
    assert "release_split" not in pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv", settings=Assumptions(release_split="all_in_r1")).labels


def test_d175_the_transcript_basis_filters_rows_by_the_mane_status_column(tmp_path):
    header = "transcript\tgene\tstrand\texon_rank\tcontig\tstart\tend\tcds_start\tcds_end\tmane_status\n"
    rows = "T_A.1\tG_A\t+\t1\tc1\t100\t200\t100\t200\tMANE Select\nT_B.1\tG_B\t+\t1\tc1\t300\t400\t300\t400\tMANE Plus Clinical\n"
    register = register_for(tmp_path, "SYNTHETIC, not a real person\n" + header + rows)
    default = pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv")
    assert default.pinned.dropped_by_basis == 1 and default.pinned.table.genes() == ["G_A"] and default.labels["basis"] == "DEFAULT_ASSUMED:D175"
    both = pin_exon_table(register, "SYN-E01", tmp_path, "exons.tsv", settings=Assumptions(transcript_basis=("MANE Select", "MANE Plus Clinical")))
    assert both.pinned.dropped_by_basis == 0 and sorted(both.pinned.table.genes()) == ["G_A", "G_B"]


def test_d25_and_d30_the_panel_source_denylist_follows_the_setting():
    for name in ("gnomAD", "GNOMAD", " gnomad "):
        with pytest.raises(IngestError, match="PANEL_SOURCE_REFUSED"):
            check_source(name)
    check_source("synthetic fixture")
    check_source("gnomAD", Assumptions(panel_source_denylist=()))


def test_a_decision_row_names_its_source_and_default():
    for decision in DECISIONS.values():
        assert decision.decision_id.startswith("D") and decision.spec_name and decision.default_text and decision.task_ids
