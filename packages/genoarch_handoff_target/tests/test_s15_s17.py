"""S15 and S17 shared types (IFC03 rows 83 to 88; VER14 F18): the pin, the envelope and the provenance id, converted in both directions."""

from __future__ import annotations

from datetime import date, datetime, timezone

import genoarch_report.model as s17
import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.s15_s17 import (
    ATTRIBUTION_UNVERIFIED,
    envelope_to_s15,
    envelope_to_s17,
    pin_to_pinref,
    pin_to_s15,
    pin_to_s17,
    prov_to_int,
    prov_to_text,
)
from genoarch_handoff_target.stubs import not_built_envelope
from genoarch_translation.dossier import Pin as S15Pin

DIGEST = "sha256:" + "0" * 64


def s15_pin(**changes):
    base = {
        "pin_id": 3,
        "resource": "SYNTH resource",
        "version_label": "v1",
        "version_kind": "reported_by_stage",
        "published_at": date(2026, 9, 1),
        "retrieved_at": datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc),
        "digest": DIGEST,
        "date_quality": "release",
        "licence_class": "A",
        "verified": False,
        "licence_verified": False,
    }
    base.update(changes)
    return S15Pin(**base)


def test_pin_round_trip_s15_to_s17_and_back_keeps_what_both_hold():
    original = s15_pin()
    there = pin_to_s17(original, {"SYNTH resource": "SYNTHETIC attribution"})
    assert there.date_quality == "exact" and there.attribution_req == "SYNTHETIC attribution" and there.published_at == "2026-09-01"
    back = pin_to_s15(there, digest=DIGEST, version_kind="reported_by_stage")
    assert back == original


def test_an_attribution_that_s15_does_not_carry_is_unverified_not_invented():
    assert pin_to_s17(s15_pin()).attribution_req == ATTRIBUTION_UNVERIFIED


def test_a_pin_without_a_release_date_stays_unknown_both_ways():
    undated = s15_pin(published_at=None, date_quality="unknown")
    there = pin_to_s17(undated)
    assert there.date_quality == "unknown" and there.published_at == "2026-12-23"
    assert pin_to_s15(there, digest=DIGEST, version_kind="reported_by_stage").published_at is None


def test_approximate_reads_as_unknown_never_as_a_release():
    approximate = s17.Pin(
        pin_id=1,
        resource="R",
        version_label="v",
        published_at="2026-09-01",
        retrieved_at="2026-12-23T10:00:00Z",
        date_quality="approximate",
        licence_class="A",
        attribution_req="x",
    )
    assert pin_to_s15(approximate, digest=DIGEST, version_kind="k").date_quality == "unknown"


def test_negative_licence_class_u_has_no_s15_word():
    unresolved = s17.Pin(
        pin_id=1,
        resource="R",
        version_label="v",
        published_at="2026-09-01",
        retrieved_at="2026-12-23T10:00:00Z",
        date_quality="exact",
        licence_class="U",
        attribution_req="x",
    )
    with pytest.raises(HandoffRefused) as caught:
        pin_to_s15(unresolved, digest=DIGEST, version_kind="k")
    assert caught.value.refusal.code == "HO_PENDING_OWNER_DECISION"


def test_both_pins_convert_to_the_shipped_boundary_type():
    from_s15 = pin_to_pinref(s15_pin())
    assert from_s15.sha256 == "0" * 64 and from_s15.pin_id == 3 and from_s15.resource_id == "synth_resource"
    from_s17 = pin_to_pinref(pin_to_s17(s15_pin()))
    assert from_s17.sha256 is None and from_s17.version_label == "v1"
    with pytest.raises(HandoffRefused):
        pin_to_pinref("not a pin")


def test_provenance_references_convert_both_ways_and_other_text_is_refused():
    assert prov_to_int(["prov_event:1120", "prov_event:7"]) == [1120, 7]
    assert prov_to_text([1120, 7]) == ["prov_event:1120", "prov_event:7"]
    for bad in ("prov_event:", "prov_event:1x", "event:1", "pin:1"):
        with pytest.raises(HandoffRefused):
            prov_to_int([bad])


def test_envelope_round_trip_through_s17():
    original = not_built_envelope("S13", date(2026, 12, 25))
    there = envelope_to_s17(original)
    assert there.model_version == "NOT_BUILT" and there.status == "ABSTAINED"
    back = envelope_to_s15(there, case_date=date(2026, 12, 25))
    assert back.model_dump(mode="json") == original.model_dump(mode="json")


def test_an_s17_envelope_without_a_version_is_refused_unless_one_is_passed():
    there = envelope_to_s17(not_built_envelope("S12", date(2026, 12, 25))).model_copy(update={"model_version": None})
    with pytest.raises(HandoffRefused):
        envelope_to_s15(there, case_date=None)
    assert envelope_to_s15(there, case_date=None, version_if_missing="0.1.0").stage_version == "0.1.0"


def test_an_s17_state_with_no_s15_word_is_refused():
    pending = envelope_to_s17(not_built_envelope("S12", date(2026, 12, 25))).model_copy(update={"status": "PENDING"})
    with pytest.raises(HandoffRefused):
        envelope_to_s15(pending, case_date=None)
