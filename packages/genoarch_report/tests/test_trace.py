"""Claim-to-evidence traceability: every claim resolves to an evidence id and a provenance record, or the build fails (S17 tasks 7 to 9)."""

from __future__ import annotations

import copy
import json
import re

import pytest
from genoarch_prov import ProvenanceLog
from genoarch_report import build_report, content_hash, verify_report
from genoarch_report.errors import ReportRefused
from genoarch_report.provenance import ProvenanceIndex
from genoarch_report.trace import bare_numbers, is_measured

from ._helpers import assemble, built, codes, dump, envelope, load_input


def stored_and_raw(mutate_raw=None):
    raw = load_input()
    if mutate_raw:
        mutate_raw(raw)
    return dump(build_report(raw)), raw


def verify_codes(stored, raw, mutate, rehash=True):
    document = copy.deepcopy(stored)
    mutate(document)
    if rehash:
        document["header"]["content_sha256"] = content_hash(document)
    return sorted({r.code[len("S17-REFUSE-") :] for r in verify_report(document, raw)})


def test_every_claim_cites_evidence_and_every_evidence_id_resolves_to_a_record():
    d = dump(built())
    index = {e["evidence_id"]: e for e in d["trace"]["evidence_index"]}
    assert d["trace"]["claims"] and index
    for claim in d["trace"]["claims"]:
        assert claim["evidence_ids"], claim
        assert all(e in index for e in claim["evidence_ids"]), claim
    cited = {e for c in d["trace"]["claims"] for e in c["evidence_ids"]}
    assert cited == set(index)  # no evidence record without a claim, none missing


def test_every_measured_value_in_the_body_is_in_the_claim_register_and_no_number_is_bare():
    d = dump(built())
    body = {k: v for k, v in d.items() if k not in ("trace",)}
    assert bare_numbers(body) == []
    pointers = {c["pointer"] for c in d["trace"]["claims"]}
    for pointer in ("/hypotheses/0/posterior", "/pins/0/age_days_at_asof", "/variants/0/platform_assessment/points_total"):
        assert pointer in pointers


def test_a_bare_number_in_a_free_field_is_refused():
    stored, raw = stored_and_raw()
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["verdict"]["resolving_evidence"][0].__setitem__("gain", 0.5))
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["methods"].__setitem__("n_extra", 3))


@pytest.mark.parametrize("bad", [[], ["prov_event:9999"], ["pin:999"], ["ledger:S99"], ["event 1"], ["prov_event:3001", "prov_event:9999"]])
def test_a_measured_value_whose_evidence_is_missing_unknown_or_malformed_is_refused(bad):
    stored, raw = stored_and_raw()
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["hypotheses"][0]["posterior"].__setitem__("prov", bad))


def test_a_calibrated_label_needs_a_calibrating_guarantee_from_the_stage():
    def no_guarantee(raw):
        envelope(raw, "S05")["risk_ledger"].update({"guarantee": "none", "stratum": None, "n_cal": None})

    stored, raw = stored_and_raw(no_guarantee)
    assert stored["hypotheses"][0]["posterior"]["label"] == "reported_by_source"
    assert "LABEL" in verify_codes(stored, raw, lambda d: d["hypotheses"][0]["posterior"].__setitem__("label", "calibrated_marginal"))
    marginal, raw_marginal = stored_and_raw()
    assert marginal["hypotheses"][0]["posterior"]["label"] == "calibrated_marginal"
    assert verify_codes(marginal, raw_marginal, lambda d: None) == []


def test_a_change_to_a_calibrated_label_on_another_rank_is_still_caught_by_the_rebuild():
    stored, raw = stored_and_raw()
    assert verify_codes(stored, raw, lambda d: d["hypotheses"][1]["posterior"].__setitem__("label", "calibrated_marginal")) == ["HASH"]


@pytest.mark.parametrize("licence_class", ["D", "U"])
def test_a_cited_pin_of_class_d_or_u_refuses_but_the_pin_table_may_list_it(licence_class):
    def listed_only(raw):
        raw["pins"][0]["licence_class"] = licence_class

    assert built(listed_only).pins[0].licence_class == licence_class  # listing the pin in the table is allowed

    def cited(raw):
        listed_only(raw)
        envelope(raw, "S05")["payload"]["hypotheses"][0]["evidence_ids"].append("pin:41")

    report, refusals = assemble(cited)
    assert report is None and "LICENCE" in codes(refusals)


def test_a_cited_pin_of_an_allowed_class_builds():
    def cited(raw):
        envelope(raw, "S05")["payload"]["hypotheses"][0]["evidence_ids"].append("pin:41")

    report = built(cited)
    assert "pin:41" in report.hypotheses[0].posterior.prov


def test_tampering_with_the_claim_register_is_caught():
    stored, raw = stored_and_raw()
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["trace"]["claims"].pop(0))
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["trace"]["claims"][0].__setitem__("evidence_ids", ["prov_event:3001"]))
    assert "PROVENANCE" in verify_codes(
        stored,
        raw,
        lambda d: d["trace"]["claims"].append(
            {"claim_id": "clm-9999", "kind": "number", "pointer": "/hypotheses/0/posterior", "evidence_ids": ["prov_event:3001"]}
        ),
    )
    assert "INPUT" in verify_codes(stored, raw, lambda d: d["trace"]["claims"][0].__setitem__("evidence_ids", []))


def test_tampering_with_the_evidence_index_is_caught():
    stored, raw = stored_and_raw()
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["trace"]["evidence_index"].pop(0))
    extra = {"evidence_id": "prov_event:77", "kind": "prov_event", "stage": "S05", "source": "input_envelope", "digest": None}
    assert "PROVENANCE" in verify_codes(stored, raw, lambda d: d["trace"]["evidence_index"].append(extra))


def test_the_hash_covers_the_trace_and_a_hash_that_does_not_match_is_refused():
    stored, raw = stored_and_raw()
    assert verify_codes(stored, raw, lambda d: d["header"].__setitem__("content_sha256", "sha256:" + "0" * 64), rehash=False) == ["HASH"]
    assert verify_codes(stored, raw, lambda d: d["trace"]["claims"].pop(0), rehash=False).count("HASH") == 1


def small_event_ids(raw):
    """The example input with its event ids renumbered 1..n, so that a log of n events can hold them (an id must equal the `seq` of a log event)."""
    ids = sorted({n for e in raw["envelopes"] for n in e["prov_events"]})
    mapping = {old: i + 1 for i, old in enumerate(ids)}
    text = re.sub(r"prov_event:(\d+)", lambda m: f"prov_event:{mapping[int(m.group(1))]}", json.dumps(raw))
    renumbered = json.loads(text)
    for env in renumbered["envelopes"]:
        env["prov_events"] = [mapping[n] for n in env["prov_events"]]
    return renumbered, len(ids)


def write_log(path, run_id, count):
    log = ProvenanceLog(path)
    for _ in range(count):
        log.append("stage_abstained", run_id=run_id, at="2026-12-23T10:00:00.000Z")
    return log.events()


def test_a_stage_that_lists_an_event_the_provenance_log_does_not_hold_is_refused(tmp_path):
    raw, count = small_event_ids(load_input())
    events = write_log(tmp_path / "log.jsonl", raw["run_id"], count - 1)  # one event short
    report, refusals = assemble_with(raw, events)
    assert report is None and codes(refusals) == ["PROVENANCE"]


def assemble_with(raw, events):
    from genoarch_report import assemble_or_refuse

    return assemble_or_refuse(raw, provenance_log=events)


def test_a_log_that_holds_every_event_gives_the_evidence_records_a_digest(tmp_path):
    raw, count = small_event_ids(load_input())
    events = write_log(tmp_path / "log.jsonl", raw["run_id"], count)
    report, refusals = assemble_with(raw, events)
    assert report is not None, [(r.code, r.message) for r in refusals]
    records = [e for e in report.trace.evidence_index if e.kind == "prov_event"]
    assert records and all(e.source == "provenance_log" and e.digest and e.digest.startswith("sha256:") or e.digest for e in records)
    assert all(e.source == "provenance_log" for e in records)
    assert verify_report(dump(report), raw, provenance_log=events) == []


def test_a_log_of_another_run_or_a_broken_chain_is_refused(tmp_path):
    raw, count = small_event_ids(load_input())
    other = write_log(tmp_path / "other.jsonl", "OTHER-RUN", count)
    assert codes(assemble_with(raw, other)[1]) == ["PROVENANCE"]
    events = write_log(tmp_path / "log.jsonl", raw["run_id"], count)
    broken = copy.deepcopy(events)
    broken[1]["at"] = "2026-12-24T10:00:00.000Z"  # content changed, hash not
    assert codes(assemble_with(raw, broken)[1]) == ["PROVENANCE"]


def test_the_input_only_index_resolves_events_and_pins_of_the_input():
    from genoarch_report.inputs import validate_input

    inp, _ = validate_input(load_input())
    assert inp is not None
    index = ProvenanceIndex.from_input(inp)
    assert index.resolve("prov_event:3001") is not None and index.resolve("prov_event:424242") is None
    assert index.resolve("pin:41") is not None and index.resolve("pin:999") is None
    assert index.resolve("ledger:S05") is not None and index.resolve("ledger:S17") is None  # no own ledger entries counted yet
    assert index.with_own_ledger(3).resolve("ledger:S17") is not None
    assert index.licence_class("pin:41") == "B" and index.licence_class("prov_event:3001") is None
    with pytest.raises(ReportRefused):
        ProvenanceIndex.from_chain(inp, [{"seq": 1}])


def test_is_measured_recognises_exactly_the_four_field_shape():
    assert is_measured({"value": 1, "unit": "u", "prov": ["pin:1"], "label": "derived"})
    assert not is_measured({"value": 1, "unit": "u"})
    assert not is_measured({"value": 1, "unit": "u", "prov": ["pin:1"], "label": "derived", "extra": 1})
