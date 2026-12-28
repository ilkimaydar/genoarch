"""Dosage snapshots, regions, recurrent-region table, flags and the as-of resolver (S20 §3, §4.2, §6)."""

import pytest
from genoarch_svcnv.dosage import (
    AsOfRefused,
    RecurrentTable,
    SnapshotRef,
    TableError,
    direction_consistent,
    dosage_flags,
    load_dosage_snapshot,
    parse_score,
    resolve_snapshot,
)

from ._helpers import EXAMPLES

REGIONS = (
    "#SYNTHETIC region table\n#Region Name\tGenomic Location\tHaploinsufficiency Score\tTriplosensitivity Score\n"
    "REG_HI\tchr1:1001-2000\t3\t0\nREG_BENIGN\tchr1:5001-6000\t40\t40\n"
)


def snapshot(regions=REGIONS):
    text = (EXAMPLES / "synthetic_dosage_snapshot.tsv").read_text(encoding="utf-8")
    return load_dosage_snapshot(text, version="v1", released="2026-12-01", region_text=regions, synthetic=True)


def test_scores_parse():
    assert [parse_score(x) for x in ("3", "30", "40", "0", " 2 ", "-1", "Not yet evaluated", "")] == [3, 30, 40, 0, 2, None, None, None]


def test_shipped_snapshot_rows():
    snap = snapshot()
    assert snap.row("GENE_A").hi == 3 and snap.row("GENE_C").hi == 30 and snap.row("GENE_B").hi is None and snap.row("NOPE") is None
    assert snap.row("GENE_D").date_last_evaluated == "2025-02-01"
    assert snap.resource()["sha256"] == snap.digest and snap.resource()["name"] == "dosage snapshot (synthetic)"


def test_digest_changes_with_the_text():
    text = (EXAMPLES / "synthetic_dosage_snapshot.tsv").read_text(encoding="utf-8")
    a = load_dosage_snapshot(text, version="v", released="2026-12-01", synthetic=True)
    b = load_dosage_snapshot(
        text.replace("GENE_F\t9000006\t3p25.3\tchr3:3200001-3230000\t0", "GENE_F\t9000006\t3p25.3\tchr3:3200001-3230000\t3"),
        version="v",
        released="2026-12-01",
        synthetic=True,
    )
    assert a.digest != b.digest and b.row("GENE_F").hi == 3


def test_regions_query():
    snap = snapshot()
    assert [r.region_id for r in snap.regions_overlapping("1", 1500, 5500)] == ["REG_HI", "REG_BENIGN"]
    assert snap.regions_overlapping("2", 1, 10**6) == []


@pytest.mark.parametrize(
    "gene_text, region_text",
    [
        ("GENE\t1\n", None),  # data before the header
        ("#Gene Symbol\tHaploinsufficiency Score\n\t3\n", None),
        ("#Gene Symbol\tHaploinsufficiency Score\nG\t3\nG\t3\n", None),
        ("#Gene Symbol\n", "#Region Name\tGenomic Location\nR\tchrQ:1-5\n"),
        ("#Gene Symbol\n", "#Region Name\tGenomic Location\nR\tchr1:9-5\n"),
        ("#Gene Symbol\n", "#Region Name\tGenomic Location\n\tchr1:1-5\n"),
    ],
)
def test_bad_tables_raise(gene_text, region_text):
    with pytest.raises(TableError):
        load_dosage_snapshot(gene_text, version="v", released="2026-12-01", region_text=region_text, synthetic=True)


def test_flags_follow_the_event_direction():
    snap = snapshot()
    loss = dosage_flags(["GENE_A", "GENE_B", "GENE_C", "GENE_Z"], snap, "loss")
    assert [(f["gene"], f["flag"]) for f in loss] == [("GENE_A", "HI_ESTABLISHED"), ("GENE_C", "HI_RECESSIVE")]
    assert dosage_flags(["GENE_A"], snap, "gain")[0]["flag"] == "TS_SCORE_0" and dosage_flags(["GENE_A"], snap, None) == []
    assert direction_consistent("loss", loss) is True and direction_consistent("gain", dosage_flags(["GENE_A"], snap, "gain")) is False
    assert direction_consistent(None, []) is None and direction_consistent("loss", []) is False


def test_recurrent_table_matches_by_reciprocal_overlap():
    text = (EXAMPLES / "toy_recurrent_regions.tsv").read_text(encoding="utf-8")
    table = RecurrentTable.from_text(text, "v1", resource_id="synthetic_recurrent_regions")
    assert [r.region_id for r in table.matches("9", 300501, 419600, 0.8)] == ["SYN_REC2"]
    assert table.matches("9", 300501, 330000, 0.8) == [] and table.matches("8", 300501, 419600, 0.8) == []
    assert len(table.digest) == 64


@pytest.mark.parametrize("line", ["R\t1\t100\t200", "R\tchrQ\t1\t2\tlabel", "R\t1\t9\t2\tlabel", "R\t1\tx\t2\tlabel"])
def test_bad_recurrent_rows(line):
    with pytest.raises(TableError):
        RecurrentTable.from_text(line + "\n", "v", resource_id="synthetic_recurrent_regions")


def test_as_of_resolver():
    index = [SnapshotRef("v2", "2026-06-01", "b" * 64), SnapshotRef("v1", "2026-01-01", "a" * 64), SnapshotRef("v3", "2026-12-01", "c" * 64)]
    assert resolve_snapshot(index, "2026-06-01").version == "v2"  # on the day counts
    assert resolve_snapshot(index, "2026-12-31").version == "v3" and resolve_snapshot(index, "2026-05-31").version == "v1"
    with pytest.raises(AsOfRefused):
        resolve_snapshot(index, "2025-12-31")
    with pytest.raises(AsOfRefused):
        resolve_snapshot([], "2026-01-01")
