"""SB9-09: the MaveDB count adapter (replay only, SYNTHETIC fixtures), the per-dataset class and the `used` rule.
No score value is read and no host is contacted."""

from __future__ import annotations

import datetime as dt
import re

import pytest
from genoarch_connectors.errors import FixtureMissingError
from genoarch_target.models import MaveDataset
from genoarch_target_sub_ext import mave
from genoarch_target_sub_ext.settings import DEFAULT_SETTINGS

from ._helpers import example_doc

DOC = example_doc()["mave"]
CLOCK = lambda: dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc)  # noqa: E731
REGISTRY = {gene: [MaveDataset(**d) for d in rows] for gene, rows in DOC["registry"].items()}


def panel(gene, settings=DEFAULT_SETTINGS, registry=REGISTRY):
    transport = mave.synthetic_transport(DOC["fixture"])
    return mave.mave_panel_ext(gene, mave.fetch_count(gene, transport, CLOCK), registry, settings)


def test_the_adapter_runs_against_a_replay_transport_only_and_names_a_reserved_test_host():
    fetched = mave.fetch_count("SYNTH:GENE_D", mave.synthetic_transport(DOC["fixture"]), CLOCK)
    assert fetched.origin.startswith("replay") and fetched.licence_class == "D" and [r.dataset_id for r in fetched.datasets] == ["SYN-MAVE-1", "SYN-MAVE-2"]
    assert mave.POLICY.host.endswith(".example.test") and mave.POLICY.licence_class == "D" and mave.POLICY.unverified


def test_a_gene_without_a_fixture_raises_and_nothing_falls_back_to_the_network():
    with pytest.raises(FixtureMissingError):
        mave.fetch_count("SYNTH:GENE_Z", mave.synthetic_transport(DOC["fixture"]), CLOCK)


def test_only_a_gene_id_can_be_put_into_a_request():
    adapter = mave.MaveDbCount()
    assert adapter.build_request(gene_id="SYNTH:GENE_D").params
    for value in ("SYN-V3", "case_synth0001", "a free text query", 7):
        with pytest.raises(ValueError):
            adapter.build_request(gene_id=value)


def test_used_needs_a_reviewed_dataset_with_recorded_semantics_and_a_cc0_reading():
    d, e = panel("SYNTH:GENE_D"), panel("SYNTH:GENE_E")
    assert d["used"] is False and e["used"] is True
    assert {r["id"]: r["licence_class"] for r in d["datasets"]} == {
        "SYN-MAVE-1": "D",
        "SYN-MAVE-2": "A",
    }  # an unread licence is class D; a read CC0 one is class A
    for change in ({"reviewed": False}, {"semantics_recorded": False}, {"licence": "UNREAD"}):
        row = {**DOC["registry"]["SYNTH:GENE_E"][0], **change}
        assert panel("SYNTH:GENE_E", registry={"SYNTH:GENE_E": [MaveDataset(**row)]})["used"] is False, change


def test_no_score_value_is_read_and_the_panel_holds_counts_and_ids_only():
    out = panel("SYNTH:GENE_D")
    assert out["score_values_read"] is False and all(
        set(r) == {"id", "licence_class", "reviewed", "semantics_recorded", "used", "n_scored"} for r in out["datasets"]
    )
    assert (
        out["retrieval"]["origin"].startswith("replay")
        and re.fullmatch(r"sha256:[0-9a-f]{64}", out["retrieval"]["content_hash"])
        and re.fullmatch(r"[a-z0-9]+:[0-9a-f]{64}", out["retrieval"]["request_digest"])
    )


def test_count_only_drops_the_per_dataset_counts_and_the_used_flag():
    full = panel("SYNTH:GENE_E")
    counted = panel("SYNTH:GENE_E", DEFAULT_SETTINGS.with_values(sb9_d4_mave_depth="count_only"))
    assert full["datasets"][0]["n_scored"] == 45 and counted["datasets"][0]["n_scored"] is None
    assert full["used"] is True and counted["used"] is False and counted["available"] == full["available"]
    assert counted["assumptions"][0]["label"] == "CALLER_CHOICE"


def test_a_gene_with_neither_a_fetch_nor_a_registry_row_has_no_datasets():
    out = mave.mave_panel_ext("SYNTH:GENE_Q", None, None)
    assert out["available"] is None and out["datasets"] == [] and out["used"] is False and out["source"] is None
