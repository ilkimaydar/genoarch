"""SB2-08 (service lane S) and SB2-09 (registry read lane R) for sub-step 3b. Workers and registries here are tables, not services."""

import copy

import pytest
from genoarch_annotate.hgvs3b import Reference, run_3b
from genoarch_annotate_ext.decisions import RegistryPolicy, ServicePolicy
from genoarch_annotate_ext.egress import Egress, GateDecision, ReplayStore
from genoarch_annotate_ext.lanes import RegistryReader, RegistryWriteRefused, ServiceRefused, run_3b_lanes
from genoarch_annotate_ext.replay import StaticRegistry, StaticWorker

from ._helpers import RUN_UTC, fixture

REFERENCE = Reference(fixture("synthetic_reference.json"))
CASES = fixture("hgvs_cases.json")
ITEMS = [{"ref": c["id"], "text": c["text"], "origin": c.get("origin", "patient")} for c in CASES["cases"]]
ON = ServicePolicy(service="on")
ANSWERS = {"SYNT_000001.2:c.4C>T": "91-34-C-T", "SYNT_000003.1:c.5G>A": "91-34-G-T"}  # B17 agrees with the pinned genome, B18 does not, B19 is silent
PUBLIC_ONLY = RegistryPolicy(registry_read="public_only")  # the default of SB2-D3
NO_REGISTRY = RegistryPolicy(registry_read="off")


def make_door(allowed=("self_hosted_worker", "registry"), answers=ANSWERS, caids=None):
    worker = StaticWorker("synthetic-worker", "0.0-synthetic", answers)
    registry = StaticRegistry(caids or {"91-100-T-C": "CA-SYN-000042", "91-34-C-T": "CA-SYN-000001"})
    gate = lambda level, dest: GateDecision(level == "E2" and dest in allowed, "" if dest in allowed else "NOT_LISTED")  # noqa: E731
    return Egress(gate, {"self_hosted_worker": worker, "registry": registry}), worker, registry


def run(service=None, registry=None, **kwargs):
    return run_3b_lanes(REFERENCE, ITEMS, case_id="SYN-0003", build=CASES["case_build"], run_utc=RUN_UTC, service=service, registry=registry, **kwargs)


def by_ref(out):
    return {c["ref"]: c for c in out["checks"]}


def test_with_the_service_off_and_no_door_the_output_is_the_r12_output_plus_the_labels():
    base = run_3b(REFERENCE, ITEMS, case_id="SYN-0003", build=CASES["case_build"], run_utc=RUN_UTC)
    out = run()
    assert out["lanes"] == {"service": "off", "registry_read": "public_only", "egress_door": "not supplied"}
    assert {k: v for k, v in out.items() if k not in ("lanes", "default_assumed")} == base
    assert [s["label"] for s in out["default_assumed"]] == ["DEFAULT_ASSUMED", "DEFAULT_ASSUMED"]
    assert [s["decision_id"] for s in out["default_assumed"]] == ["SB2-D1", "SB2-D3"]


def test_the_service_lane_sends_only_strings_that_the_offline_pass_left_not_pinned():
    egress, worker, _ = make_door()
    out = run(ON, NO_REGISTRY, egress=egress, workers={"self_hosted_worker": worker})
    sent = [c for c in out["checks"] if c["status"] == "UNRESOLVED" or c["lane"] == "S"]
    assert egress.calls == [("self_hosted_worker", 1)] * 3 and out["lane_counts"]["service_sent"] == 3
    # B16 (unversioned) and the protein-only, out-of-domain and invalid strings stay local
    assert by_ref(out)["B16"]["codes"] == ["HGVS_UNVERSIONED"] and by_ref(out)["B16"]["lane"] == "L"
    assert {c["ref"] for c in sent} >= {"B16", "B17", "B18", "B19"}


def test_an_answer_that_agrees_with_the_pinned_genome_is_kept_with_its_lane_and_validator():
    egress, worker, _ = make_door()
    out = run(ON, egress=egress, workers={"self_hosted_worker": worker})
    check = by_ref(out)["B17"]
    assert check["status"].startswith("VALID") and check["lane"] == "S" and check["codes"][0] == "HGVS_VIA_SERVICE"
    assert check["replay"] == "replay_stored_output" and check["input"] == "SYNT_000001.2:c.4C>T"
    assert check["validator"] == {"name": "synthetic-worker", "version": "0.0-synthetic", "run_utc": RUN_UTC}
    allele = next(a for a in out["alleles"] if a["key"] == "91-34-C-T")
    assert {"text": "SYNT_000001.2:c.4C>T", "kind": "hgvs_c", "as_written": True} in allele["forms"]
    assert any(r["endpoint"] == "self_hosted_worker" for r in out["resources"])


def test_an_answer_that_disagrees_with_the_genome_is_dropped_and_the_item_stays_unresolved():
    egress, worker, _ = make_door()
    out = run(ON, egress=egress, workers={"self_hosted_worker": worker})
    check = by_ref(out)["B18"]
    assert check["status"] == "UNRESOLVED" and "HGVS_SERVICE_DISAGREES" in check["codes"] and check.get("lane") != "S"
    assert not any("91-34-G-T" in str(a["key"]) for a in out["alleles"])
    row = next(r for r in out["abstentions"] if r["code"] == "HGVS_SERVICE_DISAGREES")
    assert row["refs"] == ["B18"] and "SYNT_000003.1:c.5G>A" in row["message"]


def test_a_silent_worker_gives_a_no_answer_row_and_the_not_pinned_text_is_not_kept_for_a_string_that_was_sent():
    egress, worker, _ = make_door()
    out = run(ON, egress=egress, workers={"self_hosted_worker": worker})
    assert any(r["code"] == "HGVS_SERVICE_NO_ANSWER" and r["refs"] == ["B19"] for r in out["abstentions"])
    not_pinned = [r for r in out["abstentions"] if r["code"] == "HGVS_NOT_PINNED"]
    assert all(not {"B17", "B18", "B19"} & set(r["refs"]) for r in not_pinned)  # "nothing was sent off your device" would be false for these


def test_a_closed_gate_gives_the_refused_code_and_nothing_is_sent():
    egress, worker, _ = make_door(allowed=())
    out = run(ON, egress=egress, workers={"self_hosted_worker": worker})
    assert egress.calls == [] and worker.asked == 0 and out["lane_counts"]["service_sent"] == 0
    assert "HGVS_SERVICE_REFUSED" in by_ref(out)["B17"]["codes"] and by_ref(out)["B17"]["status"] == "UNRESOLVED"
    assert any(r["code"] == "HGVS_NOT_PINNED" and "B17" in r["refs"] for r in out["abstentions"])  # still true: it never left


def test_a_worker_that_fails_is_a_silent_worker_and_the_string_counts_as_sent():
    class Broken:
        name, version = "broken", "0"

        def validate(self, variants):
            raise RuntimeError("down")

    egress = Egress(lambda level, dest: GateDecision(True), {"self_hosted_worker": Broken()})
    out = run(ON, egress=egress)
    assert out["lane_counts"]["service_sent"] == 3 and out["lane_counts"]["service_failed"]["HGVS_SERVICE_NO_ANSWER"] == 3


def test_the_service_decision_changes_the_output():
    egress, worker, _ = make_door()
    off = run()
    on = run(ON, egress=egress, workers={"self_hosted_worker": worker})
    assert by_ref(off)["B17"]["status"] == "UNRESOLVED" and by_ref(on)["B17"]["status"].startswith("VALID")
    assert on["counts"]["keyed"] == off["counts"]["keyed"] + 1 and on["lanes"]["service"] == "on"


def test_the_public_rest_service_needs_the_terms_to_be_recorded_by_a_person():
    egress, worker, _ = make_door()
    external = ServicePolicy(service="on", destination="external_rest")
    with pytest.raises(ServiceRefused) as caught:
        run(external, egress=egress)
    assert caught.value.code == "SERVICE_TERMS_NOT_RECORDED" and egress.calls == []
    egress2 = Egress(lambda level, dest: GateDecision(True), {"external_rest": StaticWorker("rest", "0", ANSWERS)})
    out = run(ServicePolicy(service="on", destination="external_rest", web_terms_recorded=True), egress=egress2)
    assert by_ref(out)["B17"]["lane"] == "S"


def test_the_service_lane_switched_on_without_a_door_is_refused_and_the_default_registry_read_without_a_door_reads_nothing():
    with pytest.raises(ServiceRefused) as caught:
        run(ON)
    assert caught.value.code == "SERVICE_NO_DOOR"
    out = run(None, PUBLIC_ONLY)
    assert out["lanes"]["egress_door"] == "not supplied" and all(a["caid"] is None for a in out["alleles"])


def test_a_stored_answer_replays_without_any_call_and_gives_the_same_checks():
    store = ReplayStore()
    egress, worker, _ = make_door()
    first = run(ON, egress=egress, workers={"self_hosted_worker": worker}, replay_store=store)
    assert len(store) == 3
    replayed = run(ON, replay_store=store, replay_only=True, workers={"self_hosted_worker": worker})
    assert replayed["checks"] == first["checks"] and replayed["abstentions"] == first["abstentions"]
    assert replayed["lane_counts"]["service_sent"] == 0 and replayed["lane_counts"]["service_replayed"] == 3


def test_replay_only_with_nothing_stored_gives_no_answer_and_makes_no_call():
    egress, worker, _ = make_door()
    out = run(ON, egress=egress, replay_only=True, replay_store=ReplayStore())
    assert egress.calls == [] and out["lane_counts"]["service_failed"]["HGVS_SERVICE_NO_ANSWER"] == 3


def test_the_registry_lane_reads_public_alleles_only_and_never_a_patient_allele():
    egress, worker, registry = make_door()
    out = run(egress=egress)  # the defaults of both decisions
    assert registry.asked == ["91-100-T-C"]  # 91-34-C-T also has patient forms (B01), so it is not looked up although B41 is public
    by_key = {a["key"]: a for a in out["alleles"]}
    assert by_key["91-100-T-C"]["caid"] == {"id": "CA-SYN-000042", "looked_up": "2026-12-25"}
    assert by_key["91-34-C-T"]["caid"] is None and by_key["91-34-C-T"]["origin"] == "patient"
    assert any("Registry" in r["name"] for r in out["resources"])


def test_the_registry_decision_changes_the_output():
    egress, _, registry = make_door()
    assert all(a["caid"] is None for a in run(None, NO_REGISTRY, egress=egress)["alleles"]) and registry.asked == []
    assert any(a["caid"] for a in run(None, PUBLIC_ONLY, egress=egress)["alleles"])
    assert NO_REGISTRY.stamp()["label"] == "OWNER_VALUE_NOT_THE_DEFAULT" and PUBLIC_ONLY.stamp()["label"] == "DEFAULT_ASSUMED"


def test_a_malformed_registry_answer_is_ignored():
    egress, _, _ = make_door(caids={"91-100-T-C": "not an id; drop"})
    assert all(a["caid"] is None for a in run(None, PUBLIC_ONLY, egress=egress)["alleles"])


def test_writing_to_the_registry_is_refused_by_construction():
    egress, _, registry = make_door()
    reader = RegistryReader(egress)
    with pytest.raises(RegistryWriteRefused):
        reader.register("91-100-T-C")
    assert not hasattr(reader, "put") and not hasattr(reader, "post") and registry.asked == []


def test_counts_and_verdict_follow_the_final_checks():
    egress, worker, _ = make_door()
    out = run(ON, egress=egress, workers={"self_hosted_worker": worker})
    checks = out["checks"]
    assert out["counts"]["in"] == len(ITEMS) and sum(out["counts"]["by_status"].values()) == len(ITEMS)
    assert out["counts"]["keyed"] == sum(1 for c in checks if c["status"] in ("VALID", "VALID_NORMALIZED", "VALID_ASSUMED"))
    assert out["verdict"] in ("partial", "abstained", "complete") and out["notice"].startswith("Research use only")


def test_the_input_items_are_not_changed():
    before = copy.deepcopy(ITEMS)
    egress, worker, _ = make_door()
    run(ON, egress=egress, workers={"self_hosted_worker": worker})
    assert ITEMS == before
