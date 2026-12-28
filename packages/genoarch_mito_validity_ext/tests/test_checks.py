"""A3 and A4 style checks. SYNTHETIC data only."""

from datetime import date

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_mito_validity import ArchivedTable, GenCCRow, PinInfo

from ._helpers import example_case


def _rows():
    return [GenCCRow(**r) for r in example_case()["s4c"]["rows"]]


def _pin():
    return PinInfo(**example_case()["s4c"]["pin"])


def test_a3_passes_for_a_clean_table_and_fails_for_bad_genes_and_terms():
    clean = [GenCCRow(gene="HGNC:1", disease="MONDO:0000001", moi="AD", submitter="S", term="Strong", evaluated="2023-01-01", pmids=[])]
    assert {c.status for c in ext.check_gencc_rows(clean)} == {"PASS"}
    names = {c.name: c.status for c in ext.check_gencc_rows(_rows())}
    assert names["gene_ids_are_hgnc"] == "FAIL" and names["zero_unmapped_terms"] == "PASS"
    assert {c.name: c.status for c in ext.check_gencc_rows(_rows(), require_hgnc=False)}["gene_ids_are_hgnc"] == "PASS"
    assert ext.check_gencc_rows([])[0].status == "FAIL"


def test_levels_check():
    ok = ext.check_levels(_rows(), {"GENE_A": (True, True, True)})
    bad = ext.check_levels(_rows(), {"GENE_A": (False, False, False)})
    assert ok[0].status == "PASS" and bad[0].status == "FAIL"


def test_spread_dates():
    dates = ext.spread_dates("2020-01-01", "2025-06-01", 20)
    assert len(dates) == 20 and dates[0] == "2020-01-01" and dates[-1] == "2025-06-01" and list(dates) == sorted(dates)
    with pytest.raises(ValueError):
        ext.spread_dates("2025-01-01", "2020-01-01")
    with pytest.raises(ValueError):
        ext.spread_dates("2020-01-01", "2025-01-01", 1)


def test_a4_without_archives_never_says_exact_and_refuses_while_the_filter_is_not_admitted():
    dates = ext.spread_dates("2020-01-01", "2025-06-01", 20)
    rows = ext.asof_harness(_rows(), _pin(), dates=dates)
    assert {r.status for r in rows} == {"PASS"} and "'exact': 0" in rows[0].detail and "'refused': 20" in rows[0].detail


def test_a4_approximate_only_with_an_admitted_filter():
    dates = ["2022-01-01", "2024-01-01"]
    admitted = ext.asof_harness(_rows(), _pin(), dates=dates, row_filter_admitted=True)
    assert admitted[0].status == "PASS" and "'approximate': 2" in admitted[0].detail


def test_a4_reports_the_open_finding_when_a_late_date_is_exact():
    archive = ArchivedTable(
        pin_date="2023-06-01", pin=PinInfo(pin="syn", last_modified="2023-06-01", sha256="b" * 64), rows=tuple(r for r in _rows() if r.submitter == "S1")
    )
    rows = ext.asof_harness(_rows(), _pin(), archives=[archive], dates=["2023-07-01", "2025-01-01", "2019-01-01"])
    assert any(r.status == "OPEN_FINDING" and r.name.startswith("VER12-018") for r in rows)
    assert not any(r.status == "FAIL" for r in rows)


def test_run_checks_and_render_are_deterministic():
    kwargs = dict(rows=_rows(), pin=_pin(), genes=["GENE_A", "GENE_B"], require_hgnc=False, dates=ext.spread_dates("2021-01-01", "2024-01-01", 5))
    a, b = ext.run_checks(**kwargs), ext.run_checks(**kwargs)
    assert ext.render_checks(a) == ext.render_checks(b) and ext.render_checks(a).endswith("open findings\n")
    assert date.fromisoformat("2021-01-01")
