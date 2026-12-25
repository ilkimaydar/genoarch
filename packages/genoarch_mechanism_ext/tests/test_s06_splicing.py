"""S06 task 7: eligibility, the MANE Select check, score to LLR through injected tables, and the SpliceVault lookup (no model is run)."""

from __future__ import annotations

import pytest
from genoarch_mechanism import CalibrationTables
from genoarch_mechanism_ext import LicenceRead, ManeTranscript, PrecomputedSplice, SpliceVaultTable, junction_distance, mane_check, run_splicing
from genoarch_mechanism_ext.example import read_example_json
from helpers import EXAMPLES
from pydantic import ValidationError

EXONS = ((100, 200), (300, 400), (500, 600))
TABLES = CalibrationTables.model_validate(read_example_json(EXAMPLES / "reference" / "ext_calibration.synthetic.json"))
MANE = {"GENE_A": ManeTranscript(gene="GENE_A", transcript="TX1", chrom="5", exons=((1, 500), (1001, 1500), (2001, 2500)))}
KEY = "5-501-A-G"


def row(module="spliceai", tx="TX1", dist=1, dl=0.7):
    return PrecomputedSplice(module=module, ds_ag=0.0, ds_al=0.0, ds_dg=0.0, ds_dl=dl, annotation_transcript=tx, annotation_distance=dist)


@pytest.mark.parametrize(
    "position, kind, distance, side",
    [
        (100, "exonic", 101, "donor_side"),
        (150, "exonic", 51, "donor_side"),
        (200, "exonic", 1, "donor_side"),
        (300, "exonic", 1, "acceptor_side"),
        (201, "intronic", 1, "donor_side"),
        (299, "intronic", 1, "acceptor_side"),
        (250, "intronic", 50, "donor_side"),
        (600, "exonic", 101, "acceptor_side"),
        (50, "outside", None, None),
        (700, "outside", None, None),
    ],
)
def test_junction_distance(position, kind, distance, side):
    result = junction_distance(position, EXONS)  # position 100 is the first base of the first exon: the transcript start is not a junction
    assert (result.kind, result.distance, result.side) == (kind, distance, side)


def test_a_single_exon_transcript_has_no_junction():
    assert junction_distance(50, ((1, 100),)).distance is None


@pytest.mark.parametrize(
    "exons",
    [(), ((10, 5),), ((1, 10), (5, 20)), ((1, 10), (10, 20)), ((1, 10), (30, 20))],
)
def test_mane_transcript_exons_must_be_ordered_and_apart(exons):
    with pytest.raises(ValidationError):
        ManeTranscript(gene="G", transcript="T", chrom="1", exons=exons)


@pytest.mark.parametrize("field, value", [("ds_ag", 1.1), ("ds_al", -0.1), ("ds_dg", 2), ("ds_dl", -1)])
def test_scores_are_between_zero_and_one(field, value):
    with pytest.raises(ValidationError) as err:
        PrecomputedSplice(**{**row().model_dump(), field: value})
    assert "input_value" not in str(err.value)


@pytest.mark.parametrize(
    "gene, position, pre, status",
    [
        ("GENE_Q", 501, row(), "no_mane_record"),
        ("GENE_A", 5000, row(), "outside_transcript"),
        ("GENE_A", 501, row(tx="OTHER"), "annotation_mismatch"),
        ("GENE_A", 501, row(dist=7), "distance_mismatch"),
        ("GENE_A", 501, row(), "consistent"),
        ("GENE_A", 501, row(dist=None), "consistent"),
    ],
)
def test_mane_check_statuses(gene, position, pre, status):
    check = mane_check(position, gene, pre, MANE)
    assert check.status == status and check.usable == (status == "consistent")


def test_a_coding_variant_far_from_a_junction_is_not_eligible():
    result = run_splicing("5-1250-C-T", "GENE_A", "missense_variant", mane=MANE, precomputed={}, tables=TABLES, case_profile="non_commercial_org")
    assert not result.eligible and result.items == () and result.family_llr is None


def test_a_counted_score_goes_through_the_injected_table():
    result = run_splicing(KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={"spliceai": row()}, tables=TABLES, case_profile="non_commercial_org")
    item = next(i for i in result.items if i.module == "spliceai")
    assert item.status == "counted" and item.llr == 1.5 and item.detail == {"bin": "V3", "mane": "consistent"} and result.family_llr == 1.5
    assert item.persisted is False  # class D derived values are never kept under OD-002 option A


def test_an_inconsistent_mane_row_is_shown_but_not_counted():
    result = run_splicing(
        KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={"spliceai": row(tx="OTHER")}, tables=TABLES, case_profile="non_commercial_org"
    )
    item = next(i for i in result.items if i.module == "spliceai")
    assert item.status == "unusable" and item.llr is None and result.family_llr is None and result.mane.status == "annotation_mismatch"


def test_without_a_table_the_score_is_shown_not_counted():
    result = run_splicing(KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={"spliceai": row()}, tables=None, case_profile="non_commercial_org")
    item = next(i for i in result.items if i.module == "spliceai")
    assert item.status == "shown_not_counted" and item.score == 0.7 and item.llr is None


def test_the_commercial_profile_blocks_every_module_of_the_family():
    result = run_splicing(KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={"spliceai": row()}, tables=TABLES, case_profile="commercial")
    assert {i.status for i in result.items} == {"blocked"} and len(result.blocks) == 3 and result.family_llr is None


def test_the_vault_lookup_is_shown_never_counted():
    vault = SpliceVaultTable.model_validate(
        {
            "label": "SYNTHETIC lookup",
            "sites": {KEY: [{"kind": "exon_skipping", "fraction": 0.6}, {"kind": "cryptic_donor", "offset_bp": -12, "fraction": 0.2}]},
        }
    )
    result = run_splicing(KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={}, vault=vault, tables=TABLES, case_profile="non_commercial_org")
    item = next(i for i in result.items if i.module == "splicevault")
    assert item.status == "shown_not_counted" and item.detail["top_event"] == "exon_skipping" and result.family_llr is None


def test_a_site_missing_from_the_vault_is_no_record_not_clear():
    vault = SpliceVaultTable.model_validate({"label": "SYNTHETIC lookup", "sites": {}})
    item = next(
        i
        for i in run_splicing(KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={}, vault=vault, tables=TABLES, case_profile="non_commercial_org").items
        if i.module == "splicevault"
    )
    assert item.status == "no_record"


def test_a_human_read_of_class_a_makes_the_derived_value_persistable_only_if_not_class_d():
    from datetime import date

    reads = {"pangolin": LicenceRead(module="pangolin", licence_class="A", read_by_role="reviewer", read_on=date(2026, 12, 24), evidence_ref="SYNTH-1")}
    result = run_splicing(
        KEY, "GENE_A", "intron_variant", mane=MANE, precomputed={"pangolin": row("pangolin")}, tables=TABLES, case_profile="non_commercial_org", reads=reads
    )
    item = next(i for i in result.items if i.module == "pangolin")
    assert item.status == "counted" and item.class_source == "human_read" and item.persisted is True


def test_the_family_llr_is_the_best_counted_one():
    pre = {"spliceai": row(dl=0.9), "pangolin": row("pangolin", dl=0.1)}
    result = run_splicing(KEY, "GENE_A", "intron_variant", mane=MANE, precomputed=pre, tables=TABLES, case_profile="non_commercial_org")
    assert result.family_llr == max(i.llr for i in result.items if i.llr is not None)


def test_the_window_note_says_it_is_a_pick():
    from genoarch_mechanism_ext.s06_splicing import window_note

    assert "my pick" in window_note()
