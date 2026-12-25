"""VER22-012: in the time split the cutoff day belongs to train and the day after it to test (the docstring of family_time_split says so)."""

from genoarch_target_ext import labels

NOTICE = "SYNTHETIC, not a real person"
CUTOFF = "2024-12-31"


def _row(gene, family, snapshot):
    return {"gene": gene, "disease": "SYNTH:DIS_1", "source": "g2p", "snapshot": snapshot, "family": family, "mechanism": "LoF"}


def _split(rows):
    return labels.family_time_split(labels.parse_records({"synthetic_notice": NOTICE, "records": rows}), CUTOFF)


def test_a_record_on_the_cutoff_day_is_train_and_one_on_the_next_day_is_test():
    split = _split([_row("GENE_A", "FAM_A", CUTOFF), _row("GENE_B", "FAM_B", "2025-01-01"), _row("GENE_C", "FAM_C", "2024-12-30")])
    assert [r["gene"] for r in split["train"]] == ["GENE_A", "GENE_C"]
    assert [r["gene"] for r in split["test"]] == ["GENE_B"] and split["dropped_for_family_overlap"] == []


def test_a_cutoff_day_record_whose_family_has_a_test_record_is_dropped_and_counted_not_moved():
    split = _split([_row("GENE_B", "FAM_B", "2025-01-01"), _row("GENE_D", "FAM_B", CUTOFF)])
    assert split["train"] == [] and [r["gene"] for r in split["test"]] == ["GENE_B"]
    assert [r["gene"] for r in split["dropped_for_family_overlap"]] == ["GENE_D"]
