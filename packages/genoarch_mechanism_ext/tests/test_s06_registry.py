"""S06 task 2: the module registry, licence gate, pins, taint and attribution."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_mechanism.registry import MODULES
from genoarch_mechanism_ext import (
    GtexDateRecord,
    LicenceRead,
    attribution_for,
    effective_licence,
    gate_module,
    resolve_pin_ext,
    resource_rows,
    taint_decision,
)
from genoarch_mechanism_ext.s06_registry import SPEC_STATUS
from pydantic import ValidationError

READ = dict(read_by_role="reviewer", read_on=date(2026, 12, 24), evidence_ref="SYNTH-READ-1")
BLOCKED_COMMERCIAL = {"alphagenome", "pangolin", "spliceai", "splicevault"}


def test_every_module_has_a_spec_status():
    assert set(SPEC_STATUS) >= set(MODULES)


@pytest.mark.parametrize("module", sorted(MODULES))
def test_commercial_gate(module):
    block = gate_module(module, "commercial")
    assert (block is not None) == (module in BLOCKED_COMMERCIAL)


@pytest.mark.parametrize("module", sorted(MODULES))
def test_non_commercial_vehicle_allows_every_module_without_a_hard_block(module):
    assert gate_module(module, "non_commercial_org") is None


@pytest.mark.parametrize("module", ["gtex", "pangolin", "splicevault"])
def test_unverified_modules_are_class_d_by_default(module):
    licence = effective_licence(module)
    assert licence.licence_class == "D" and licence.class_source == "DEFAULT_ASSUMED:OD-031"
    assert licence.persist_raw is False and licence.persist_derived is False


@pytest.mark.parametrize("module, letter", [("gtex", "B"), ("pangolin", "A"), ("hpa", "D")])
def test_a_human_read_wins_over_the_default(module, letter):
    licence = effective_licence(module, {module: LicenceRead(module=module, licence_class=letter, **READ)})
    assert licence.licence_class == letter and licence.class_source == "human_read" and licence.blocked is None


def test_a_class_d_read_does_not_run_on_the_commercial_profile():
    reads = {"pangolin": LicenceRead(module="pangolin", licence_class="D", **READ)}
    assert gate_module("pangolin", "commercial", reads) is not None
    assert gate_module("pangolin", "non_commercial_org", reads) is None


@pytest.mark.parametrize(
    "bad",
    [
        {"licence_class": "E"},
        {"licence_class": "U"},
        {"read_by_role": "anyone"},
        {"read_on": "not-a-date"},
        {"evidence_ref": ""},
        {"unknown_field": 1},
    ],
)
def test_licence_read_validation_rejects_without_echoing_the_value(bad):
    fields = {"module": "gtex", "licence_class": "B", **READ, **bad}
    with pytest.raises(ValidationError) as err:
        LicenceRead(**fields)
    assert "input_value" not in str(err.value)


@pytest.mark.parametrize("bad", [{"recorded_by_role": "x"}, {"published_at": "soon"}, {"dataset_id": ""}])
def test_gtex_date_record_validation(bad):
    fields = {
        "dataset_id": "gtex_v8",
        "published_at": "2020-01-01",
        "recorded_by_role": "reviewer",
        "recorded_on": "2026-12-24",
        "evidence_ref": "SYNTH-1",
        **bad,
    }
    with pytest.raises(ValidationError):
        GtexDateRecord(**fields)


def _record(published):
    return GtexDateRecord(dataset_id="gtex_v8", published_at=published, recorded_by_role="reviewer", recorded_on=date(2026, 12, 24), evidence_ref="SYNTH-1")


def test_gtex_is_excluded_from_an_as_of_run_without_a_recorded_date():
    pin, block = resolve_pin_ext("gtex", date(2026, 12, 23), {})
    assert pin is None and block is not None


def test_a_recorded_date_before_the_as_of_date_pins_gtex():
    pin, block = resolve_pin_ext("gtex", date(2026, 12, 23), {}, [_record(date(2020, 1, 1))])
    assert block is None and pin.version == "gtex_v8" and pin.pin_kind == "recorded_by_human" and pin.snapshot_gap_days > 0


def test_a_recorded_date_after_the_as_of_date_denies_gtex():
    pin, block = resolve_pin_ext("gtex", date(2019, 1, 1), {}, [_record(date(2020, 1, 1))])
    assert pin is None and "published after" in block.reason


def test_other_modules_keep_the_imp28_resolver():
    pin, block = resolve_pin_ext("string", None, {"string": [{"version": "12.0", "published_at": "2024-01-01"}]})
    assert block is None and pin.version == "12.0"


def test_taint_names_the_licence_and_the_panel():
    decision = taint_decision(["hpa", "string"], True)
    assert decision.included == ("hpa",) and decision.panel == "share_alike_panel" and decision.watermark.startswith("licence_taint: ")


def test_taint_ignores_non_share_alike_modules():
    decision = taint_decision(["string", "ucsc"], True)
    assert decision.included == () and decision.excluded == () and decision.licence_taint is None and decision.panel is None


def test_attribution_reports_missing_text_and_never_invents_it():
    result = attribution_for(["hpa", "string"], {"STRING": "SYNTHETIC text"})
    assert result.missing == ("HPA",) and not result.complete and "HPA" not in result.rendered


def test_a_human_read_can_supply_the_attribution_text():
    reads = {"hpa": LicenceRead(module="hpa", licence_class="C", attribution_text="SYNTHETIC attribution", **READ)}
    result = attribution_for(["hpa"], {}, reads)
    assert result.complete and result.rendered["HPA"] == "SYNTHETIC attribution"


def test_resource_rows_carry_the_class_source_and_labels():
    rows = resource_rows(["gtex", "string"], {}, {"STRING": "SYNTHETIC text"})
    by_name = {row["name"]: row for row in rows}
    assert by_name["GTEx"]["class_source"] == "DEFAULT_ASSUMED:OD-031" and by_name["GTEx"]["persist_raw"] is False
    assert by_name["STRING"]["attribution_req"] == "SYNTHETIC text"
    assert by_name["GTEx"]["default_assumed"]
