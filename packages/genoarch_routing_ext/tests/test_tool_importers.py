"""SB7-09: tables from four external tools, read as text (columns are placeholders; the tools were not read)."""

from __future__ import annotations

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import ImporterPolicy
from genoarch_routing_ext import tool_importers as T

from ._helpers import FIXTURES

PARAMS = {"cohort_families": 40, "min_families": 30, "tested_genes": 18000, "correction": "bonferroni", "alpha": 0.05}


def table(tool):
    return (FIXTURES / "tools" / (tool + ".synthetic.tsv")).read_text(encoding="utf-8")


@pytest.mark.parametrize("tool", T.TOOLS)
def test_each_tool_table_gives_six_rows_and_three_closed_rejections(tool):
    imported = T.import_table(tool, table(tool))
    assert [r["gene_symbol"] for r in imported["rows"]] == ["SYNTHG" + str(i) for i in range(1, 7)]
    assert [r["reason"] for r in imported["rejected"]] == ["gene_symbol_invalid", "p_not_in_unit_interval", "duplicate_gene"]
    assert imported["column_map_status"].startswith("UNVERIFIED")
    assert imported["rows"][0]["p"] == pytest.approx(1e-9, rel=1e-3) and imported["rows"][1]["p"] == pytest.approx(0.004, rel=1e-3)


def test_the_log_scale_column_is_converted_to_a_p_value():
    rows = T.import_table("regenie", table("regenie"))["rows"]
    assert all(0 < r["p"] <= 1 for r in rows) and rows[-1]["p"] == pytest.approx(1.0)


def test_a_supplied_column_map_is_used_and_recorded():
    text = "SYNTHETIC, not a real person\nsym\tpval\tfam\nSYNTHG1\t0.01\t3\n"
    imported = T.import_table("ramedies", text, {"gene": "sym", "p": "pval", "p_kind": "p", "families": "fam"})
    assert imported["rows"] == [{"gene_symbol": "SYNTHG1", "p": 0.01, "families": 3, "line": 3}] and imported["column_map_status"] == "supplied_by_person"


def test_a_wrong_column_count_and_an_unknown_tool_are_refused():
    imported = T.import_table("ramedies", "gene\tp_value\tn_families\nSYNTHG1\t0.5\n")
    assert imported["rejected"] == [{"line": 2, "reason": "wrong_column_count"}] and imported["rows"] == []
    with pytest.raises(RoutingError):
        T.import_table("unknown_tool", "x")


def test_the_summary_applies_the_declared_multiplicity_and_hands_on_gene_symbols_only():
    out = T.summarise(T.import_table("ramedies", table("ramedies")), PARAMS)
    assert out["status"] == "ANSWERED" and verify_hash(out) and out["handoff_8a"] == ["SYNTHG1"] and out["integration"] == "tables_only_separate_process"
    by_gene = {g["gene_symbol"]: g for g in out["genes"]}
    assert (
        by_gene["SYNTHG1"]["significant"] is True
        and by_gene["SYNTHG1"]["p_adj"] == pytest.approx(1.8e-5, rel=1e-3)
        and by_gene["SYNTHG2"]["significant"] is False
    )
    assert out["multiplicity"] == {"correction": "bonferroni", "tested_genes": 18000, "alpha": 0.05} and out["rejected_rows"] == 3


def test_the_correction_setting_changes_the_adjusted_values():
    imported = T.import_table("ramedies", table("ramedies"))
    bonferroni = T.summarise(imported, {**PARAMS, "tested_genes": 6})
    bh = T.summarise(imported, {**PARAMS, "tested_genes": 6, "correction": "bh"})
    assert [g["p_adj"] for g in bh["genes"]] != [g["p_adj"] for g in bonferroni["genes"]] and bh["output_hash"] != bonferroni["output_hash"]


def test_small_counts_are_suppressed_in_the_export():
    out = T.summarise(T.import_table("ramedies", table("ramedies")), PARAMS)
    shown = {row["gene_symbol"]: row["families"] for row in out["summary_export"]}
    assert shown["SYNTHG1"] == 7 and shown["SYNTHG2"] == "<5" and shown["SYNTHG5"] == 5 and shown["SYNTHG6"] == 0


def test_a_small_cohort_abstains():
    out = T.summarise(T.import_table("ramedies", table("ramedies")), {**PARAMS, "cohort_families": 12})
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "cohort_too_small" and out["genes"] == [] and out["handoff_8a"] == []


def test_a_neutral_control_outside_its_bounds_abstains():
    params = {**PARAMS, "syn_observed": 520, "syn_expected": 400.0, "syn_ratio_bounds": [0.8, 1.2]}
    out = T.summarise(T.import_table("ramedies", table("ramedies")), params)
    assert out["abstention"]["reason"] == "control_mismatch" and out["cohort"]["syn_ratio"] == pytest.approx(1.3)
    ok = T.summarise(T.import_table("ramedies", table("ramedies")), {**params, "syn_observed": 410})
    assert ok["status"] == "ANSWERED" and ok["cohort"]["syn_ratio"] == pytest.approx(1.025)


@pytest.mark.parametrize("changes", [{"correction": "none"}, {"alpha": 1.5}, {"tested_genes": 3}])
def test_parameters_outside_their_ranges_are_refused(changes):
    with pytest.raises(RoutingError):
        T.summarise(T.import_table("ramedies", table("ramedies")), {**PARAMS, **changes})


def test_the_licence_reading_setting_changes_the_label_only():
    imported = T.import_table("trapd", table("trapd"))
    base = T.summarise(imported, PARAMS)
    read = T.summarise(imported, PARAMS, policy=ImporterPolicy(tool_licences_read_by_person=True))
    assert base["genes"] == read["genes"] and base["default_assumed"] != read["default_assumed"] and "UNVERIFIED" in base["default_assumed"][0]["choice"]


@pytest.mark.parametrize("cell", ["\u00b2", "\u0661\u0662", "\uff11\uff12"])
def test_a_families_cell_with_non_ascii_digits_is_rejected_with_the_closed_reason_and_never_raised(cell):
    text = "SYNTHETIC, not a real person\nsym\tpval\tfam\nSYNTHG1\t0.01\t" + cell + "\n"
    imported = T.import_table("ramedies", text, {"gene": "sym", "p": "pval", "p_kind": "p", "families": "fam"})
    assert imported["rows"] == [] and imported["rejected"] == [{"line": 3, "reason": "families_not_a_count"}]
