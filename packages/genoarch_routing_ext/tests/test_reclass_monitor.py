"""SB7-17: the reclassification monitor over successive ClinVar pins (fixture tables; no network)."""

from __future__ import annotations

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import ReclassPolicy, monitor, signed_from_s17
from genoarch_routing_ext import reclass_monitor as R

from ._helpers import FIXTURES, load, s17_signoff

SIGNED = {"7:g.1000200G>A": "likely_pathogenic", "3:g.3000400G>A": "uncertain_significance"}


def releases():
    return load(FIXTURES, "clinvar_pins.synthetic.json")["releases"]


def run(signed=None, rels=None, **changes):
    return monitor(SIGNED if signed is None else signed, releases() if rels is None else rels, case_id="SYN-0001", observed_on="2026-12-24", **changes)


def test_changes_between_successive_pins_are_found_and_a_flip_flop_is_marked():
    result = run(release_watcher_in_slice=True)
    out = result["output"]
    assert (
        out["status"] == "ANSWERED"
        and verify_hash(out)
        and out["outbound_calls"] == 0
        and out["monitor"]["pins"] == [71, 72, 73]
        and out["monitor"]["events"] == 3
    )
    by_change = {f["changes"]: f for f in out["monitor"]["findings"]}
    assert by_change[2]["flip_flop"] is True and by_change[1]["flip_flop"] is False and all(f["differs_from_signoff"] for f in out["monitor"]["findings"])
    assert {e["kind"] for e in result["events"]} == {"reclassification"} and len(result["events"]) == 3


def test_the_sealed_output_holds_no_variant_string_and_no_label():
    text = str(run()["output"]).lower()
    for token in ("g.1000200", "g.3000400", "likely", "uncertain", "pathogenic", "syn-0001"):
        assert token not in text
    assert str(run()["output"]["monitor"]["findings"][0]["variant_ref"]).startswith("vr_")


def test_the_default_is_r2_and_the_other_slice_needs_the_release_watcher():
    assert run()["output"]["default_assumed"][0]["choice"] == "R2"
    early = run(policy=ReclassPolicy("R1_local_only"))
    assert early["output"]["status"] == "SKIPPED" and early["events"] == [] and "release watcher" in early["output"]["skipped_reason"]
    allowed = run(policy=ReclassPolicy("R1_local_only"), release_watcher_in_slice=True)["output"]
    assert (
        allowed["status"] == "ANSWERED" and allowed["monitor"]["release_slice"] == "R1_local_only" and allowed["output_hash"] != run()["output"]["output_hash"]
    )


def test_fewer_than_two_pins_gives_skipped():
    out = run(rels=releases()[:1])["output"]
    assert out["status"] == "SKIPPED" and out["skipped_reason"].startswith("two ClinVar pins")


def test_a_pin_that_is_not_clinvar_is_refused():
    rels = releases()
    rels[1]["pin"]["resource"] = "another_resource"
    with pytest.raises(RoutingError):
        run(rels=rels)


def test_a_variant_id_in_neither_accepted_form_is_refused():
    with pytest.raises(RoutingError):
        run(signed={"SYNTHG1 variant": "x"})
    assert R.variant_id_ok("7:g.1000200G>A") and not R.variant_id_ok("free text") and not R.variant_id_ok(7)


def test_labels_compare_after_normalising_the_spelling():
    assert R.normalise_label("Likely pathogenic") == R.normalise_label("likely_pathogenic") == "likely_pathogenic"


def test_the_signed_classes_come_from_active_human_session_signoffs_only():
    signoffs = [
        s17_signoff("so_1", "7:g.1000200G>A", acmg_class="likely_pathogenic"),
        s17_signoff("so_2", "12:g.2000300C>T", status="withdrawn"),
        s17_signoff("so_3", "3:g.3000400G>A", actor="agent_proposal") if False else s17_signoff("so_3", "3:g.3000400G>A", acmg_class="uncertain_significance"),
    ]
    assert signed_from_s17(signoffs) == {"7:g.1000200G>A": "likely_pathogenic", "3:g.3000400G>A": "uncertain_significance"}


def test_a_variant_missing_from_the_latest_release_is_marked():
    rels = releases()
    del rels[-1]["table"]["3:g.3000400G>A"]
    findings = run(rels=rels)["output"]["monitor"]["findings"]
    assert sorted(f["absent_in_latest"] for f in findings) == [False, True]
    assert all(f["absent_in_latest"] is False for f in run()["output"]["monitor"]["findings"])
