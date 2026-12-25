"""SB3-08: open-only filter, pair store, dosage through the S20 snapshot, guards of the resolver. SYNTHETIC data only."""

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_mito_validity import GenCCRow, PinInfo
from genoarch_svcnv import DosageSnapshot as S20Snapshot
from genoarch_svcnv import SnapshotRef
from genoarch_svcnv.dosage import DosageRow

from ._helpers import example_case


def _rows():
    return [GenCCRow(**r) for r in example_case()["s4c"]["rows"]]


def _pin():
    return PinInfo(**example_case()["s4c"]["pin"])


def test_filter_open_only_drops_the_marker_submitters_and_reports():
    kept, report = ext.filter_open_only(_rows())
    assert report.applied and report.rows_in == 7 and report.rows_kept == 6 and report.dropped_submitters == ("SYN_PANELAPP_LIKE",)
    assert all("panelapp" not in r.submitter.lower() for r in kept)
    same, off = ext.filter_open_only(_rows(), ext.Settings(open_only=False))
    assert len(same) == 7 and not off.applied


def test_filter_digest_depends_on_what_is_kept():
    assert ext.filter_open_only(_rows())[1].kept_digest != ext.filter_open_only(_rows(), ext.Settings(open_only=False))[1].kept_digest


def test_pair_store_counts_and_digest_ignore_row_order():
    store = ext.PairStore(_rows())
    assert store.counts_by_state()["CONFLICT"] >= 1 and "GENE_A" in store.genes() and store.unmapped_terms() == ()
    assert ext.PairStore(list(reversed(_rows()))).digest() == store.digest()


def test_pair_store_names_a_term_it_cannot_map():
    odd = GenCCRow(gene="G", disease="D", moi="AD", submitter="S", term="Mystery", evaluated="2023-01-01", pmids=[])
    assert "Mystery" in ext.PairStore([odd]).unmapped_terms()


def test_guards_abstain_on_an_empty_gene_list_and_an_empty_table():
    # review finding VER12-015: this guard also covers the open-only step; the base resolver abstains for both since the IMP85 fix
    none = ext.resolve_validity([], _rows(), _pin())
    assert none.verdict == "abstained" and none.abstentions[0].code == "GENES_MISSING" and none.base is None
    empty = ext.resolve_validity(["GENE_A"], [], _pin())
    assert empty.abstentions[0].code == "GENCC_TABLE_EMPTY"
    only_restricted = [r for r in _rows() if "PANELAPP" in r.submitter]
    after_filter = ext.resolve_validity(["GENE_E"], only_restricted, _pin())
    assert after_filter.abstentions[0].code == "GENCC_TABLE_EMPTY" and "not a statement about any gene" in after_filter.abstentions[0].message


def test_resolver_runs_and_carries_the_notice_and_digest():
    result = ext.resolve_validity(["GENE_A", "GENE_B", "GENE_C"], _rows(), _pin())
    assert result.verdict == "complete" and result.notice == ext.NOTICE
    states = {g.hgnc: g.s04_flag.state for g in result.base.genes}
    assert states == {"GENE_A": "CONFLICT", "GENE_B": "OK", "GENE_C": "UNKNOWN"}
    again = ext.resolve_validity(["GENE_A", "GENE_B", "GENE_C"], _rows(), _pin())
    assert again.output_digest == result.output_digest


def test_invalid_input_is_refused_without_echo():
    with pytest.raises(ext.InputRefused) as caught:
        ext.resolve_validity(["bad gene name with spaces SECRET-VALUE"], _rows(), _pin())
    assert "SECRET-VALUE" not in str(caught.value)


def test_as_of_without_archive_is_refused_and_with_archive_exact():
    refused = ext.resolve_validity(["GENE_A"], _rows(), _pin(), as_of="2023-12-31")
    assert refused.verdict == "abstained" or refused.base.abstentions
    rows_by_2023 = [r for r in _rows() if r.evaluated <= "2023-06-01" and r.submitter == "S1"]
    archive = (
        ext.ArchivedTable(pin_date="2023-06-01", pin=PinInfo(pin="syn_archive", last_modified="2023-06-01", sha256="a" * 64), rows=tuple(rows_by_2023))
        if hasattr(ext, "ArchivedTable")
        else None
    )
    if archive is None:
        from genoarch_mito_validity import ArchivedTable

        archive = ArchivedTable(pin_date="2023-06-01", pin=PinInfo(pin="syn_archive", last_modified="2023-06-01", sha256="a" * 64), rows=tuple(rows_by_2023))
    exact = ext.resolve_validity(["GENE_A"], _rows(), _pin(), as_of="2023-12-31", archives=[archive])
    assert exact.base.genes[0].pairs[0].asof == "exact"


def _snapshots():
    row = lambda sym, hi, ts, day: DosageRow(symbol=sym, hi=hi, ts=ts, date_last_evaluated=day)  # noqa: E731
    a = S20Snapshot("v1", "2023-01-01", {"GENE_A": row("GENE_A", 3, 0, "2022-12-01")}, [], "d" * 64, True)
    b = S20Snapshot("v2", "2024-01-01", {"GENE_A": row("GENE_A", 1, 0, "2023-12-01")}, [], "e" * 64, True)
    index = [SnapshotRef("v1", "2023-01-01", "d" * 64), SnapshotRef("v2", "2024-01-01", "e" * 64)]
    return index, {"v1": a, "v2": b}


def test_dosage_as_of_picks_the_newest_snapshot_not_later_than_the_date():
    index, snaps = _snapshots()
    newest, _ = ext.dosage_asof(index, snaps, None)
    middle, _ = ext.dosage_asof(index, snaps, "2023-06-01")
    assert newest.genes["GENE_A"].hi == "1" and middle.genes["GENE_A"].hi == "3"
    assert newest.pin.endswith("@v2") and newest.sha256 == "e" * 64


def test_dosage_before_the_first_snapshot_is_an_abstention():
    index, snaps = _snapshots()
    snapshot, abstention = ext.dosage_asof(index, snaps, "2022-01-01")
    assert snapshot is None and abstention.code == "DOSAGE_ASOF_REFUSED"
    assert ext.dosage_asof([], snaps, None)[1].code == "DOSAGE_ASOF_REFUSED"


def test_dosage_digest_mismatch_is_an_error():
    index, snaps = _snapshots()
    bad = [SnapshotRef("v1", "2023-01-01", "0" * 64)]
    with pytest.raises(ValueError):
        ext.dosage_asof(bad, snaps, None)


def test_dosage_enters_the_resolver_output():
    index, snaps = _snapshots()
    snapshot, _ = ext.dosage_asof(index, snaps, None)
    result = ext.resolve_validity(["GENE_A"], _rows(), _pin(), dosage=snapshot)
    assert result.base.genes[0].dosage is not None and result.base.genes[0].dosage.hi == "1"
