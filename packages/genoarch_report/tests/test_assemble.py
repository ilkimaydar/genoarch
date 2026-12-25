"""Assembly of the synthetic example (S17 section 2 and 4): baseline numbers, determinism, order independence and every input refusal."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_report import ReportRefused, build_report, content_hash, verify_report
from genoarch_report.constants import RUO_NOTICE

from ._helpers import PREFIX, assemble, built, codes, dump, envelope, load_input


def test_baseline_matches_the_reference_assembler_of_the_spec():
    report = built()
    d = dump(report)
    assert d["verdict"]["status"] == "candidate"
    assert d["verdict"]["downgraded_by"] == {"stage": "S07", "label": "contradicted"}
    assert d["verdict"]["s08_routing_status"] == "ANSWERED"
    ledger = d["abstention_ledger"]
    assert len(ledger) == 17 and sum(1 for e in ledger if e["stage"] != "S17") == 5 and sum(1 for e in ledger if e["stage"] == "S17") == 12
    assert len(d["unverified_register"]) == 2
    assert d["investigator_review_summary"] == {"n_total": 3, "n_reviewed": 1, "n_stale": 1, "n_not_reviewed": 1}
    assert [v["investigator_review"]["state"] for v in d["variants"]] == ["live", "stale", "not_reviewed"]


def test_every_number_in_the_body_is_a_measured_value_with_evidence():
    d = dump(built())
    for h in d["hypotheses"]:
        assert set(h["posterior"]) == {"value", "unit", "prov", "label"} and h["posterior"]["prov"]
    assert d["hypotheses"][0]["posterior"]["label"] == "calibrated_marginal"  # S05's guarantee is marginal; the top rank carries the calibrated label
    assert all(h["posterior"]["label"] == "reported_by_source" for h in d["hypotheses"][1:])


def test_reassembly_is_byte_identical_and_the_hash_ignores_the_assembly_time():
    first, second = built(), built()
    assert json.dumps(dump(first), sort_keys=True) == json.dumps(dump(second), sort_keys=True)

    def later(raw):
        raw["assembled_at"] = "2026-12-24T08:00:00Z"

    other = built(later)
    assert other.header.assembled_at != first.header.assembled_at
    assert other.header.content_sha256 == first.header.content_sha256 == content_hash(dump(first))


def test_reordering_envelopes_pins_signoffs_and_checks_keeps_the_hash():
    def shuffle(raw):
        raw["envelopes"].reverse()
        raw["pins"].reverse()
        raw["signoffs"].reverse()
        raw["hgvs_checks"].reverse()

    assert built(shuffle).header.content_sha256 == built().header.content_sha256


def test_a_change_of_content_changes_the_hash():
    def other_posterior(raw):
        envelope(raw, "S05")["payload"]["hypotheses"][1]["posterior"] = 0.07

    assert built(other_posterior).header.content_sha256 != built().header.content_sha256


def test_the_report_verifies_against_its_input_and_a_changed_input_does_not():
    raw = load_input()
    report = build_report(raw)
    assert verify_report(dump(report), raw) == []
    changed = copy.deepcopy(raw)
    envelope(changed, "S05")["payload"]["hypotheses"][1]["posterior"] = 0.07
    assert verify_report(dump(report), changed) != []


def test_fewer_than_three_hypotheses_adds_the_fixed_statement():
    def two(raw):
        payload = envelope(raw, "S05")["payload"]
        payload["hypotheses"] = payload["hypotheses"][:2]
        payload["carry_forward"] = [1, 2]

    ids = [x.id for x in built(two).header.fixed]
    assert "fewer3" in ids
    assert "fewer3" not in [x.id for x in built().header.fixed]


def mutation(fn):
    return fn


def drop_s06(raw):
    raw["envelopes"].remove(envelope(raw, "S06"))


INPUT_REFUSALS = [
    ("missing S06 record", drop_s06, "INPUT"),
    ("S05 status and gate disagree", lambda raw: envelope(raw, "S05").__setitem__("status", "ABSTAINED"), "INPUT"),
    ("S05 and S08 disagree", lambda raw: envelope(raw, "S08")["payload"].__setitem__("cascade_status", "ABSTAINED"), "INPUT"),
    ("S07 candidate without a rank link", lambda raw: envelope(raw, "S07")["payload"]["candidates"][0].pop("rank"), "INPUT"),
    ("stage not research use only", lambda raw: envelope(raw, "S04").__setitem__("research_use_only", False), "INPUT"),
    ("stage hash that does not match", lambda raw: envelope(raw, "S05").__setitem__("output_hash", "sha256:" + "1" * 64), "INPUT"),
    ("unknown profile", lambda raw: raw.__setitem__("profile", "phase_z"), "INPUT"),
    ("pin published after the as-of date", lambda raw: raw["pins"][0].__setitem__("published_at", "2027-01-05"), "ASOF"),
    ("pin with an approximate date", lambda raw: raw["pins"][0].__setitem__("date_quality", "approximate"), "ASOF"),
    ("as-of date after the assembly date", lambda raw: raw.__setitem__("knowledge_asof", "2027-01-01"), "ASOF"),
    ("duplicate coverage row", lambda raw: raw["coverage"]["rows"].append(copy.deepcopy(raw["coverage"]["rows"][0])), "INPUT"),
    ("duplicate pin id", lambda raw: raw["pins"].append(copy.deepcopy(raw["pins"][0])), "INPUT"),
    ("coverage row with an untyped state", lambda raw: raw["coverage"]["rows"][0].__setitem__("state", "mostly_fine"), "INPUT"),
    ("coverage source reporting coverage_unknown", lambda raw: raw["coverage"]["rows"][0].__setitem__("state", "coverage_unknown"), "INPUT"),
    ("an extra field on the input", lambda raw: raw.__setitem__("diagnosis", "x"), "INPUT"),
    ("a signature field on an envelope", lambda raw: envelope(raw, "S01").__setitem__("signature", "x"), "INPUT"),
    ("the input is not an object", None, "INPUT"),
]


@pytest.mark.parametrize("name, mutate, code", INPUT_REFUSALS, ids=[n for n, _, _ in INPUT_REFUSALS])
def test_input_refusals(name, mutate, code):
    if mutate is None:
        report, refusals = build_input_not_object()
    else:
        report, refusals = assemble(mutate)
    assert report is None
    assert codes(refusals) == [code], (name, [(r.code, r.message) for r in refusals])
    assert all(r.code.startswith(PREFIX) and r.message for r in refusals)


def build_input_not_object():
    from genoarch_report import assemble_or_refuse

    return assemble_or_refuse(["not", "an", "object"])


def test_a_refusal_names_the_field_and_never_repeats_the_value():
    secret_like = "".join(["tok", "en-", "abcdefghijklmnop"])

    def bad(raw):
        raw["profile"] = secret_like
        raw["case_id"] = secret_like

    _, refusals = assemble(bad)
    assert refusals and all(secret_like not in r.message and secret_like not in r.pointer for r in refusals)


def test_build_report_raises_with_every_reason():
    raw = load_input()
    raw["knowledge_asof"] = "2027-01-01"
    with pytest.raises(ReportRefused) as caught:
        build_report(raw)
    assert caught.value.codes == ["ASOF"]
    assert caught.value.refusals and "Report not assembled" in str(caught.value)


def test_the_assembled_report_opens_and_closes_with_the_notice_and_names_eight_sections():
    d = dump(built())
    assert d["header"]["ruo_notice"] == RUO_NOTICE and len(d["header"]["layout"]) == 8
    assert d["verdict"]["composed_guarantee"] == "none_claimed" and d["cascade"]["end_to_end_guarantee"] == "none_claimed"


def test_a_failed_stage_and_a_missing_gate_abstain_instead_of_guessing():
    def failed(raw):
        env = envelope(raw, "S05")
        env["status"] = "FAILED"
        env["payload"]["gate"] = None
        env["payload"]["hypotheses"] = []

    report, refusals = assemble(failed)
    if report is None:
        assert codes(refusals) in (["INPUT"], ["HYPOTHESES"])
    else:
        assert report.verdict.status == "abstained" and report.verdict.answer_withheld
