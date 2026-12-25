"""Label files and folds (B8), the as-of inventory and pinned loading (B11)."""

import hashlib

import pytest
from genoarch_connectors.errors import ConnectorError
from genoarch_resources import Pin
from genoarch_target_ext import asof_mode, labels

NOTICE = "SYNTHETIC, not a real person"


def _records(n=10, per_family=2, mechanism="LoF"):
    return [
        {"gene": f"GENE_{i}", "disease": "SYNTH:DIS_1", "source": "g2p", "snapshot": "2024-01-01", "family": f"FAM_{i // per_family}", "mechanism": mechanism}
        for i in range(n)
    ]


def _parsed(rows):
    return labels.parse_records({"synthetic_notice": NOTICE, "records": rows})


# ---- labels ----------------------------------------------------------------------------------------------------------------------------------------


def test_a_label_file_without_the_exact_notice_is_refused():
    with pytest.raises(labels.LabelFileError):
        labels.parse_records({"records": _records(2)})
    with pytest.raises(labels.LabelFileError):
        labels.parse_records({"synthetic_notice": "synthetic", "records": _records(2)})


@pytest.mark.parametrize("change", [{"source": "somewhere"}, {"mechanism": "other"}, {"hi_score": 7}, {"snapshot": "yesterday"}, {"extra": 1}])
def test_a_malformed_record_is_refused_without_echoing_the_value(change):
    rows = _records(2)
    rows[0].update(change)
    with pytest.raises(labels.LabelFileError) as caught:
        _parsed(rows)
    for value in change.values():
        assert str(value) not in str(caught.value)


def test_no_family_is_split_across_folds_and_unfamilied_rows_are_set_aside():
    rows = _records(12, per_family=3)
    rows[5]["family"] = None
    records = _parsed(rows)
    kept, quarantined = labels.split_missing_family(records)
    assert len(quarantined) == 1 and len(kept) == 11
    folds = labels.family_disjoint_folds(kept, 3)
    seen = {}
    for index, fold in enumerate(folds["folds"]):
        for r in fold:
            assert seen.setdefault(r["family"], index) == index


def test_folds_do_not_depend_on_the_order_of_the_records():
    records = _parsed(_records(12))
    a = labels.folds_digest(labels.family_disjoint_folds(records, 3))
    b = labels.folds_digest(labels.family_disjoint_folds(list(reversed(records)), 3))
    assert a == b


def test_time_split_keeps_the_cutoff_in_train_and_drops_overlapping_families():
    rows = _records(6, per_family=2)
    rows[1]["snapshot"] = "2025-06-01"  # FAM_0 now has a late member: its early member must leave train
    rows[4]["snapshot"] = "2025-06-01"
    rows[0]["snapshot"] = "2024-12-31"
    split = labels.family_time_split(_parsed(rows), "2024-12-31")
    train_families = {r["family"] for r in split["train"]}
    test_families = {r["family"] for r in split["test"]}
    assert not train_families & test_families
    assert len(split["dropped_for_family_overlap"]) >= 1


def test_the_held_out_gene_count_gates_the_coverage_check():
    few = labels.at2_eligible_classes(_parsed(_records(49)))
    many = labels.at2_eligible_classes(_parsed(_records(50)))
    assert few["LoF"] is False and many["LoF"] is True and many["GoF"] is False


def test_the_majority_baseline_is_arithmetic_on_the_split():
    train = [{"mechanism": "LoF"}, {"mechanism": "LoF"}, {"mechanism": "GoF"}]
    test = [{"mechanism": "LoF"}, {"mechanism": "GoF"}, {"mechanism": None}]
    base = labels.majority_baseline(train, test)
    assert base["majority_class"] == "LoF" and base["hits"] == 1 and base["n_test"] == 2


def test_the_novel_gene_mask_drops_tier_fields_and_label_derived_features():
    evidence = {
        "tier1": {"x": 1},
        "tier2": {"y": 2},
        "hi_label": "sufficient",
        "features": {"a": {"derived_from": ["clingen"]}, "b": {"derived_from": []}},
        "keep": 1,
    }
    masked = labels.novel_gene_mask(evidence)
    assert "tier1" not in masked and masked["features"].keys() == {"b"} and masked["dropped_features"] == ["a"]


def test_label_sources_stay_unverified_readings():
    readings = labels.licence_readings(_parsed(_records(2)))
    assert readings and all(r["status"] == "UNVERIFIED" for r in readings)


# ---- as-of inventory (B11) -------------------------------------------------------------------------------------------------------------------------


def _sources():
    return {
        "open_targets": {"history": "listed", "releases": [{"label": "SYN-23.12", "released": "2023-12-15"}, {"label": "SYN-24.03", "released": "2024-03-20"}]},
        "clingen": {"history": "listed", "releases": [{"label": "SYN-20240115", "released": "2024-01-15"}]},
    }


def test_exact_when_every_source_has_a_release_by_the_date():
    record = asof_mode.knowledge_asof("2024-06-30", _sources())
    assert record["status"] == "exact" and {r["selected"]["label"] for r in record["sources"]} == {"SYN-24.03", "SYN-20240115"}
    assert any(r["reading"] == "LIC-OT-RETENTION" and r["status"] == "UNVERIFIED" for r in record["licence_readings"])


def test_lower_bound_when_only_the_evidence_rows_were_date_filtered():
    assert asof_mode.knowledge_asof("2024-06-30", _sources(), evidence_date_filter_only=True)["status"] == "lower_bound"


def test_a_date_before_every_release_is_not_reproducible_not_empty():
    record = asof_mode.knowledge_asof("2020-01-01", _sources())
    assert record["status"] == "not_reproducible" and {r["status"] for r in record["sources"]} == {"no_snapshot"}


@pytest.mark.parametrize("history,status", [("none", "no_history"), ("unverified", "history_unverified")])
def test_a_source_without_known_history_is_not_reproducible(history, status):
    sources = {**_sources(), "gtex": {"history": history}}
    record = asof_mode.knowledge_asof("2024-06-30", sources)
    assert record["status"] == "not_reproducible" and {r["status"] for r in record["sources"] if r["source"] == "gtex"} == {status}


def test_two_releases_on_the_newest_date_are_ambiguous_not_guessed():
    sources = {"open_targets": {"history": "listed", "releases": [{"label": "A", "released": "2024-03-20"}, {"label": "B", "released": "2024-03-20"}]}}
    assert asof_mode.knowledge_asof("2024-06-30", sources)["sources"][0]["status"] == "ambiguous_release"


def test_a_claim_that_changed_between_two_dates_is_listed():
    earlier = [
        {"claim": "no_essentiality", "status": "CONFIRMED_ABSENT", "as_of": "2023-01-01"},
        {"claim": "same", "status": "NOT_ASSESSABLE", "as_of": "2023-01-01"},
    ]
    later = [{"claim": "no_essentiality", "status": "PRESENT", "as_of": "2025-01-01"}, {"claim": "same", "status": "NOT_ASSESSABLE", "as_of": "2025-01-01"}]
    changes = asof_mode.claim_changes(earlier, later)
    assert [c["claim"] for c in changes] == ["no_essentiality"] and changes[0]["status_earlier"] != changes[0]["status_later"]


def test_bulk_and_archive_paths_are_built_from_checked_labels_only():
    assert asof_mode.ot_bulk_url("SYN-24.03", "target").endswith("/SYN-24.03/output/target")
    assert asof_mode.clingen_archive_url("2024-01-15").split("/archive/")[1].startswith("20240115/")
    for bad in ("../x", "a b", "", "a/b"):
        with pytest.raises(ValueError):
            asof_mode.ot_bulk_url(bad, "target")
    with pytest.raises(ValueError):
        asof_mode.clingen_archive_url("15 January")


def _pin(body: bytes, url="https://example.invalid/pinned.jsonl") -> Pin:
    return Pin(path="pinned.jsonl", sha256=hashlib.sha256(body).hexdigest(), size=len(body), url=url)


def test_a_pinned_file_loads_only_when_size_and_digest_match():
    body = b'{"a": 1}\n{"a": 2}\n'
    pin = _pin(body)
    transport = asof_mode.replay_for_pins([(pin, body)])
    assert asof_mode.load_pinned(transport, pin) == body
    wrong_size = pin.model_copy(update={"size": pin.size + 1})
    with pytest.raises(asof_mode.PinnedLoadError):
        asof_mode.load_pinned(transport, wrong_size)
    wrong_digest = pin.model_copy(update={"sha256": "0" * 64})
    with pytest.raises(asof_mode.PinnedLoadError):
        asof_mode.load_pinned(transport, wrong_digest)


def test_a_missing_fixture_is_a_pinned_load_error_not_a_network_call():
    pin = _pin(b"x", url="https://example.invalid/other.jsonl")
    with pytest.raises(asof_mode.PinnedLoadError):
        asof_mode.load_pinned(asof_mode.replay_for_pins([]), pin)


def test_json_lines_and_csv_are_read_and_parquet_is_a_typed_gap():
    assert asof_mode.read_table(b'{"a": 1}\n{"a": 2}\n', "jsonl") == [{"a": 1}, {"a": 2}]
    assert asof_mode.read_table(b"a,b\n1,2\n", "csv") == [{"a": "1", "b": "2"}]
    import importlib.util

    if importlib.util.find_spec("pyarrow") is None:
        with pytest.raises(asof_mode.ParquetUnavailable):
            asof_mode.read_table(b"PAR1" + b"\0" * 8 + b"PAR1", "parquet")
    assert asof_mode.is_parquet(b"PAR1" + b"\0" * 8 + b"PAR1")
    with pytest.raises(asof_mode.PinnedLoadError):
        asof_mode.read_table(b"x", "xlsx")


def test_the_parquet_gap_is_a_pinned_load_error_and_not_a_connector_error():
    assert issubclass(asof_mode.ParquetUnavailable, asof_mode.PinnedLoadError)
    assert not issubclass(asof_mode.PinnedLoadError, ConnectorError)
