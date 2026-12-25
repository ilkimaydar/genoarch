"""Dated, hashed snapshots, the as-of index and the thinned track (S20-07, D-S20-1 and O3)."""

import json
from pathlib import Path

import pytest
from genoarch_svcnv_ext import DEFAULT_SETTINGS, SnapshotIndex, take_snapshot, thin_gnomad_sv_sites
from genoarch_svcnv_ext.fixtures import strip_notice
from genoarch_svcnv_ext.snapshots import AsOfRefused, SnapshotError, count_rows, dosage_changes, due, plan

FIX = Path(__file__).resolve().parent / "fixtures"
DOSAGE = strip_notice((FIX / "dosage_snapshot.synthetic.tsv").read_text(encoding="utf-8"))
VCF = (
    "SYNTHETIC, not a real person\n#header\n"
    "3\t100\t.\tN\t<DEL>\t.\tPASS\tSVTYPE=DEL;END=500;AF=0.0123456\n"
    "chr5\t10\t.\tN\t<DUP>\t.\tPASS\tSVTYPE=DUP;END=90;AF=0.5\n"
    "3\t7\t.\tN\t<DEL>\t.\tPASS\tEND=9\n"
)


def test_default_keeps_only_the_digest_of_a_class_d_source():
    body = DOSAGE.encode("utf-8")
    record, kept = take_snapshot("clingen_dosage", "gene_curation", body, taken_on="2026-12-01", build="GRCh38")
    assert kept is None and record.storage == "digest_only" and record.licence_class == "D"
    assert record.size_bytes == len(body) and len(record.sha256) == 64 and record.row_count == 6
    assert record.version_label == "snapshot-2026-12-01"


def test_the_other_d_s20_1_value_keeps_the_body_and_a_class_b_source_always_does():
    body = DOSAGE.encode("utf-8")
    other = DEFAULT_SETTINGS.with_value("D-S20-1", "body_kept")
    record, kept = take_snapshot("clingen_dosage", "gene_curation", body, taken_on="2026-12-01", build="GRCh38", settings=other)
    assert kept == body and record.storage == "body_kept"
    loci = json.dumps({"loci": [{"id": "L1"}, {"id": "L2"}]}).encode("utf-8")
    record_b, kept_b = take_snapshot("strchive", "str_loci", loci, taken_on="2026-12-02", version_label="v0.0.0-synthetic")
    assert kept_b == loci and record_b.row_count == 2 and record_b.licence_class == "B" and record_b.version_label == "v0.0.0-synthetic"


@pytest.mark.parametrize(
    "args,kwargs",
    [
        (("nope", "gene_curation", b""), {"taken_on": "2026-12-01"}),
        (("clingen_dosage", "str_loci", b""), {"taken_on": "2026-12-01", "build": "GRCh38"}),
        (("clingen_dosage", "gene_curation", b""), {"taken_on": "2026-12-01"}),
        (("clingen_dosage", "gene_curation", b""), {"taken_on": "2026-13-01", "build": "GRCh38"}),
        (("clingen_dosage", "gene_curation", b""), {"taken_on": "2026-12-01", "build": "GRCh36"}),
    ],
)
def test_bad_snapshot_requests_are_refused(args, kwargs):
    with pytest.raises(SnapshotError):
        take_snapshot(*args, **kwargs)


def test_str_loci_file_must_hold_a_list():
    with pytest.raises(SnapshotError):
        count_rows("str_loci", b'{"loci": 3}')
    assert count_rows("str_loci", b"[1, 2, 3]") == 3


def _index(*days: str) -> SnapshotIndex:
    index = SnapshotIndex()
    for day in days:
        record, body = take_snapshot("clingen_dosage", "gene_curation", f"row {day}\n".encode(), taken_on=day, build="GRCh38")
        index = index.append(record, body)
    return index


def test_as_of_takes_the_newest_snapshot_not_later_and_refuses_before_the_first():
    index = _index("2026-11-01", "2026-11-15", "2026-12-01")
    assert index.resolve("clingen_dosage", "gene_curation", "GRCh38", "2026-11-20").taken_on == "2026-11-15"
    assert index.resolve("clingen_dosage", "gene_curation", "GRCh38", "2026-12-01").taken_on == "2026-12-01"
    with pytest.raises(AsOfRefused):
        index.resolve("clingen_dosage", "gene_curation", "GRCh38", "2026-10-31")
    with pytest.raises(SnapshotError):
        index.resolve("clingen_dosage", "gene_curation", "GRCh38", "yesterday")


def test_the_index_is_append_only_and_its_digest_follows_every_record():
    index = _index("2026-11-01")
    old = index.digest()
    longer = _index("2026-11-01", "2026-11-08")
    assert longer.digest() != old and len(index.records) == 1  # append returned a new index
    record, _ = take_snapshot("clingen_dosage", "gene_curation", b"x\n", taken_on="2026-11-01", build="GRCh38")
    with pytest.raises(SnapshotError):
        index.append(record, None)  # a date may not repeat
    record2, _ = take_snapshot("clingen_dosage", "gene_curation", b"x\n", taken_on="2026-11-09", build="GRCh38")
    with pytest.raises(SnapshotError):
        index.append(record2, b"x\n")  # digest_only record with a body
    assert index.manifest()["index_digest"] == old and index.manifest()["default_assumed"][0]["decision"] == "D-S20-1"
    assert index.manifest(DEFAULT_SETTINGS.with_value("D-S20-1", "body_kept"))["default_assumed"][0]["label"] == "NON_DEFAULT_ASSUMED"
    assert index.verify_body(index.records[0], b"row 2026-11-01\n") and not index.verify_body(index.records[0], b"other")


def test_a_kept_body_must_match_its_digest():
    other = DEFAULT_SETTINGS.with_value("D-S20-1", "body_kept")
    record, body = take_snapshot("clingen_dosage", "gene_curation", b"abc\n", taken_on="2026-11-01", build="GRCh38", settings=other)
    index = SnapshotIndex().append(record, body)
    assert index.body_of(record) == b"abc\n"
    record2, _ = take_snapshot("clingen_dosage", "gene_curation", b"abd\n", taken_on="2026-11-08", build="GRCh38", settings=other)
    with pytest.raises(SnapshotError):
        index.append(record2, b"abc\n")


def test_weekly_due_rule_has_an_edge_at_seven_days():
    index = _index("2026-12-01")
    assert due(index, "clingen_dosage", "gene_curation", "GRCh38", "2026-12-07") is False
    assert due(index, "clingen_dosage", "gene_curation", "GRCh38", "2026-12-08") is True
    assert due(index, "clingen_dosage", "gene_curation", "GRCh37", "2026-12-01") is True  # no snapshot of that build yet


def test_dosage_changes_list_changed_added_and_removed_genes():
    new = DOSAGE.replace("GENE_B\t9000002\t3p26.1\tchr3:1100001-1110000\tNot yet evaluated", "GENE_B\t9000002\t3p26.1\tchr3:1100001-1110000\t3", 1)
    changes = dosage_changes(DOSAGE, new, synthetic=True)
    assert [c["gene"] for c in changes] == ["GENE_B"] and changes[0]["change"] == "changed"
    lines = [line for line in DOSAGE.split("\n") if not line.startswith("GENE_F")]
    gone = dosage_changes(DOSAGE, "\n".join(lines), synthetic=True)
    assert gone == [{"gene": "GENE_F", "change": "removed"}]
    assert dosage_changes(DOSAGE, DOSAGE, synthetic=True) == []


def test_thinned_track_is_off_under_the_default_and_on_under_the_other_o3_value():
    default = thin_gnomad_sv_sites(VCF)
    assert default.text is None and (default.n_in, default.n_out, default.n_dropped) == (3, 0, 1) and "O3" in default.reason
    assert default.default_assumed[0]["label"] == "DEFAULT_ASSUMED" and default.default_assumed[0]["decision"] == "O3"
    other = thin_gnomad_sv_sites(VCF, settings=DEFAULT_SETTINGS.with_value("O3", "thinned_track"))
    assert other.default_assumed[0]["label"] == "NON_DEFAULT_ASSUMED"
    assert other.n_out == 2 and other.n_dropped == 1 and other.text.splitlines()[1:] == ["3\t100\t500\tDEL\t0.0123", "5\t10\t90\tDUP\t0.5000"]


def test_plan_labels_both_decisions_and_opens_no_address():
    out = plan()
    assert {r["decision"] for r in out["default_assumed"]} == {"D-S20-1", "O3"} and out["interval_days"] == 7
    by = {(s["resource_id"], s["kind"], s["build"]): s for s in out["sources"]}
    assert by[("clingen_dosage", "gene_curation", "GRCh38")]["storage"] == "digest_only" and by[("strchive", "str_loci", None)]["storage"] == "body_kept"
    assert all("http" not in s["locator"] for s in out["sources"])
    assert plan(DEFAULT_SETTINGS.with_value("D-S20-1", "body_kept"))["sources"][0]["storage"] == "body_kept"
